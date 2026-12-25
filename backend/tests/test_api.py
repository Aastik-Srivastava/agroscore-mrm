"""FastAPI v1 integration tests with temporary DuckDB and mocked outbound HTTP feeds."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from agroscore_mrm.api.main import create_app
from agroscore_mrm.config import settings
from agroscore_mrm.data_feeds.http_client import TelemetryFetchError


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(db_path=tmp_path / "test_api.duckdb")
    with TestClient(app) as tc:
        yield tc


def _assert_envelope(payload: dict[str, Any]) -> None:
    assert "meta" in payload
    assert "data" in payload
    meta = payload["meta"]
    for key in (
        "run_id",
        "source",
        "fetched_at",
        "is_cached",
        "input_sha256",
        "model_version",
        "data_boundary",
    ):
        assert key in meta
    assert meta["data_boundary"] == "synthetic_cohort_live_telemetry"


def test_health_and_cors(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    body = resp.json()
    _assert_envelope(body)
    assert body["data"]["service"] == "agroscore-mrm"
    assert body["data"]["duckdb_status"] == "ok"
    assert set(body["data"]["snapshots"]) == {
        "open_meteo_5dist",
        "open_meteo_baseline_5dist",
        "agmarknet_5dist",
    }


def test_health_does_not_report_empty_agmarknet_snapshot(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "snapshots_dir", tmp_path)
    pd.DataFrame(
        columns=[
            "market_date",
            "state",
            "district",
            "market",
            "commodity",
            "variety",
            "min_price",
            "max_price",
            "modal_price",
        ]
    ).to_parquet(tmp_path / "agmarknet_5dist.parquet", index=False)

    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["data"]["snapshots"]["agmarknet_5dist"] is False


def test_calibration_matches_manifest(client: TestClient) -> None:
    resp = client.get("/api/v1/calibration")
    assert resp.status_code == 200
    body = resp.json()
    _assert_envelope(body)
    data = body["data"]
    assert data["brier_score"] == pytest.approx(0.1308, abs=0.005)
    assert data["ece_10"] == pytest.approx(0.0521, abs=0.005)
    assert len(data["reliability_bins"]) == 10


def test_stress_run_severe_drought_and_runs_roundtrip(client: TestClient) -> None:
    resp = client.post("/api/v1/stress/run", json={"scenario_id": "severe_drought"})
    assert resp.status_code == 200
    body = resp.json()
    _assert_envelope(body)
    data = body["data"]
    assert data["inversion_warning"] is True
    assert data["inversion_note"] is not None
    assert data["unit"] == "normalized_exposure_units"
    assert data["drift_domain"] == "stressed_vs_baseline_cohort"

    run_id = body["meta"]["run_id"]

    list_resp = client.get("/api/v1/runs")
    assert list_resp.status_code == 200
    assert any(r["run_id"] == run_id for r in list_resp.json()["data"])

    detail_resp = client.get(f"/api/v1/runs/{run_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()["data"]
    assert detail["run_id"] == run_id
    assert detail["payload"]["inversion_warning"] is True


def test_drift_ood_and_shap_endpoints(client: TestClient) -> None:
    drift_resp = client.post("/api/v1/drift", json={"scenario_id": "el_nino_2023"})
    assert drift_resp.status_code == 200
    assert drift_resp.json()["data"]["drift_domain"] == "stressed_vs_baseline_cohort"

    ood_resp = client.post("/api/v1/ood/check", json={"scenario_id": "el_nino_2023"})
    assert ood_resp.status_code == 200
    assert ood_resp.json()["data"]["threshold"] > 0.0

    shap_resp = client.post("/api/v1/shap/conformance", json={"scenario_id": "el_nino_2023"})
    assert shap_resp.status_code == 200
    assert -1.0 <= shap_resp.json()["data"]["spearman_rho"] <= 1.0


def test_recourse_candidates_and_counterfactual(client: TestClient) -> None:
    cand_resp = client.get("/api/v1/recourse/candidates?pd_cutoff=0.20&limit=5")
    assert cand_resp.status_code == 200
    cands = cand_resp.json()["data"]["candidates"]
    assert len(cands) > 0

    idx = cands[0]["profile_index"]
    rec_resp = client.post("/api/v1/recourse", json={"profile_index": idx, "pd_cutoff": 0.20})
    assert rec_resp.status_code == 200
    rec = rec_resp.json()["data"]
    assert rec["profile_index"] == idx
    assert rec["initial_pd"] >= 0.20


def test_benchmarks_and_path_traversal_rejected(client: TestClient) -> None:
    idx_resp = client.get("/api/v1/benchmarks")
    assert idx_resp.status_code == 200
    assert isinstance(idx_resp.json()["data"]["files"], list)

    trav_resp = client.get("/api/v1/benchmarks?file=../model_manifest.json")
    assert trav_resp.status_code in (400, 404)


def test_errors_404_and_422(client: TestClient) -> None:
    assert client.get("/api/v1/runs/nonexistent_id").status_code == 404
    assert client.get("/api/v1/telemetry/climate?district=Atlantis").status_code == 404
    assert client.get("/api/v1/telemetry/mandi?district=Atlantis").status_code == 404
    assert (
        client.post(
            "/api/v1/stress/run",
            json={"shock": {"rainfall_shock_pct": -999.0}},
        ).status_code
        == 422
    )


def test_climate_telemetry_offline_snapshot_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise TelemetryFetchError("offline")

    monkeypatch.setattr("agroscore_mrm.api.routes.fetch_district_live_weather", _boom)

    resp = client.get("/api/v1/telemetry/climate?district=Lucknow&window_days=30")
    assert resp.status_code == 200
    body = resp.json()
    _assert_envelope(body)
    assert body["meta"]["is_cached"] is True
    assert body["meta"]["fallback_reason"] is not None
    assert body["data"]["drift_domain"] == "live_telemetry_vs_10yr_climatology"
    assert body["data"]["row_count"] > 0
    row = body["data"]["rows"][-1]
    assert row["temp_mean_c"] is not None
    assert row["temp_mean_c_z"] is not None
    assert row["p10"] is not None
    assert row["p90"] is not None
    assert row["source_layer"] == "open_meteo_archive"


def test_climate_telemetry_duckdb_cache_keeps_anomalies_and_iso_dates(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = pd.read_parquet(
        settings.snapshots_dir / "open_meteo_5dist.parquet"
    )
    live_rows = snapshot.loc[
        snapshot["district"] == "Lucknow",
        [
            "district",
            "obs_date",
            "source",
            "temperature_2m_max",
            "temperature_2m_min",
            "temperature_2m_mean",
            "precipitation_sum",
            "et0_fao_evapotranspiration",
            "soil_moisture_0_to_100cm",
        ],
    ].tail(90)
    assert not live_rows.empty

    fetch_calls = 0

    async def _fetch(*_args: Any, **_kwargs: Any) -> tuple[pd.DataFrame, dict[str, Any]]:
        nonlocal fetch_calls
        fetch_calls += 1
        return live_rows.copy(), {
            "source": "open_meteo_era5_forecast_seam",
            "input_sha256": "fixture",
        }

    monkeypatch.setattr(
        "agroscore_mrm.api.routes.fetch_district_live_weather", _fetch
    )

    url = "/api/v1/telemetry/climate?district=Lucknow&window_days=90"
    first = client.get(url)
    assert first.status_code == 200
    assert first.json()["meta"]["source"] == "open_meteo_era5_forecast_seam"

    second = client.get(url)
    assert second.status_code == 200
    body = second.json()
    _assert_envelope(body)
    assert body["meta"]["source"] == "duckdb_climate_cache"
    assert body["meta"]["is_cached"] is True
    assert fetch_calls == 1

    rows = body["data"]["rows"]
    assert rows
    assert all(
        pd.Timestamp(row["date"]).strftime("%Y-%m-%d") == row["date"]
        for row in rows
    )
    latest = rows[-1]
    for field in (
        "temp_mean_c_z",
        "precip_mm_z",
        "et0_mm_z",
        "soil_moisture_m3_z",
        "p10",
        "p90",
        "source_layer",
    ):
        assert latest[field] is not None
    assert latest["source_layer"] == "open_meteo_archive"


def test_audit_export_by_scenario_and_run_id(client: TestClient) -> None:
    # 1. Export directly by scenario_id=severe_drought
    exp_resp = client.post(
        "/api/v1/audit/export",
        json={"scenario_id": "severe_drought", "district": "Lucknow"},
    )
    assert exp_resp.status_code == 200
    exp_body = exp_resp.json()
    _assert_envelope(exp_body)
    md = exp_body["data"]["markdown"]
    assert exp_body["data"]["verdict"] == "RED"
    assert "RBI MRM Guidance (2026) Model Validation" in md
    assert "Fed SR 26-2 (April 17, 2026; superseded SR 11-7)" in md
    assert "synthetic_cohort_live_telemetry" in md
    assert "inversion_warning=True" in md
    assert "Reproducibility Appendix (SHA-256)" in md

    # 2. Export by persisted run_id
    stress_resp = client.post("/api/v1/stress/run", json={"scenario_id": "el_nino_2023"})
    run_id = stress_resp.json()["meta"]["run_id"]
    run_exp = client.post("/api/v1/audit/export", json={"run_id": run_id})
    assert run_exp.status_code == 200
    assert run_exp.json()["data"]["run_id"] == run_id
