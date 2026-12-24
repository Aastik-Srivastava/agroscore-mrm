"""Unit tests for Phase 1 data feeds and DuckDB storage (no live network calls)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd
import pytest

from agroscore_mrm.data_feeds.agmarknet import (
    fetch_agmarknet_prices,
    normalize_agmarknet_records,
)
from agroscore_mrm.data_feeds.http_client import fetch_json_with_retry
from agroscore_mrm.data_feeds.nasa_power import (
    compute_reanalysis_disagreement,
    fetch_nasa_power_daily,
)
from agroscore_mrm.data_feeds.open_meteo import splice_archive_and_forecast
from agroscore_mrm.storage import TelemetryStore


@pytest.mark.asyncio
async def test_http_retry_on_429(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx.Response(429, json={"error": "rate_limited"})
        return httpx.Response(200, json={"ok": True})

    async def _no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr("asyncio.sleep", _no_sleep)
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        data = await fetch_json_with_retry("https://example.test/api", client=client)
    assert data == {"ok": True}
    assert calls == 3


def test_open_meteo_seam_prefers_archive_and_blocks_forecast_soil_moisture() -> None:
    archive = pd.DataFrame(
        {
            "district": ["Lucknow", "Lucknow"],
            "obs_date": pd.to_datetime(["2026-01-01", "2026-01-02"]).date,
            "source": ["open_meteo_archive", "open_meteo_archive"],
            "temperature_2m_mean": [18.0, 19.0],
            "precipitation_sum": [0.0, 2.0],
            "soil_moisture_0_to_100cm": [0.25, 0.27],
        }
    )
    forecast = pd.DataFrame(
        {
            "district": ["Lucknow", "Lucknow"],
            "obs_date": pd.to_datetime(["2026-01-02", "2026-01-03"]).date,
            "source": ["open_meteo_forecast", "open_meteo_forecast"],
            "temperature_2m_mean": [99.0, 20.5],
            "precipitation_sum": [99.0, 1.0],
            "soil_moisture_0_to_100cm": [0.99, 0.99],
        }
    )
    spliced = splice_archive_and_forecast(archive, forecast)
    assert len(spliced) == 3
    row_jan2 = spliced[spliced["obs_date"] == pd.to_datetime("2026-01-02").date()].iloc[0]
    assert row_jan2["source"] == "open_meteo_archive"
    assert row_jan2["temperature_2m_mean"] == 19.0
    row_jan3 = spliced[spliced["obs_date"] == pd.to_datetime("2026-01-03").date()].iloc[0]
    assert row_jan3["source"] == "open_meteo_forecast"
    assert np.isnan(row_jan3["soil_moisture_0_to_100cm"])


@pytest.mark.asyncio
async def test_nasa_power_fill_cleanup_and_disagreement() -> None:
    payload: dict[str, Any] = {
        "properties": {
            "parameter": {
                "T2M": {"20260101": 20.0, "20260102": 22.0, "20260103": -999.0},
                "PRECTOTCORR": {"20260101": 0.0, "20260102": 5.0, "20260103": -999.0},
                "RH2M": {"20260101": 60.0, "20260102": 65.0, "20260103": -999.0},
            }
        }
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    async with httpx.AsyncClient(transport=transport) as client:
        nasa_df, prov = await fetch_nasa_power_daily(
            "Lucknow", "2026-01-01", "2026-01-03", client=client
        )
    assert prov["source"] == "nasa_power"
    assert np.isnan(nasa_df.loc[2, "t2m"])

    om_df = pd.DataFrame(
        {
            "obs_date": pd.to_datetime(["2026-01-01", "2026-01-02"]).date,
            "temperature_2m_mean": [20.5, 22.5],
            "precipitation_sum": [0.0, 4.0],
        }
    )
    dis = compute_reanalysis_disagreement(om_df, nasa_df)
    assert dis["overlap_days"] == 2
    assert dis["temp_mae"] == pytest.approx(0.5)
    assert dis["precip_mae"] == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_agmarknet_normalization_and_missing_key_fallback(tmp_path: Path) -> None:
    raw = [
        {
            "Arrival_Date": "20/01/2026",
            "State": "Uttar Pradesh",
            "District": "Lucknow",
            "Market": "Lucknow",
            "Commodity": "Wheat",
            "Variety": "Dara",
            "Min_Price": "2200",
            "Max_Price": "2400",
            "Modal_Price": "2300",
        }
    ]
    norm = normalize_agmarknet_records(raw)
    assert list(norm.columns) == [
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
    assert norm.loc[0, "modal_price"] == 2300.0

    # Missing key + missing snapshot -> explicit empty frame with fallback_reason
    df_empty, prov_empty = await fetch_agmarknet_prices(
        api_key="", snapshot_path=tmp_path / "missing.parquet"
    )
    assert df_empty.empty
    assert prov_empty["fallback_reason"] == "missing_api_key_and_snapshot"

    # Missing key + existing snapshot -> loads snapshot
    snap_path = tmp_path / "agmarknet_5dist.parquet"
    norm.to_parquet(snap_path, index=False)
    df_snap, prov_snap = await fetch_agmarknet_prices(api_key="", snapshot_path=snap_path)
    assert len(df_snap) == 1
    assert prov_snap["is_cached"] is True
    assert prov_snap["source"] == "agmarknet_snapshot"


def test_duckdb_ttl_and_risk_runs(tmp_path: Path) -> None:
    store = TelemetryStore(db_path=tmp_path / "test.duckdb")
    assert store.is_cache_fresh("om_lucknow", ttl_hours=12) is False
    store.record_fetch("om_lucknow", "open_meteo", 90, "abc123")
    assert store.is_cache_fresh("om_lucknow", ttl_hours=12) is True

    store.insert_risk_run(
        run_id="run-001",
        source="unit_test",
        model_version="0.1.0",
        data_boundary="synthetic_cohort_live_telemetry",
        input_sha256="deadbeef",
        payload={"psi": 0.05},
    )
    loaded = store.get_risk_run("run-001")
    assert loaded is not None
    assert loaded["payload"]["psi"] == 0.05
