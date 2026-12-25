#!/usr/bin/env python3
"""Export deterministic API responses and saved telemetry as static Replay JSON."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pandas as pd
from agroscore_mrm.api import routes
from agroscore_mrm.api.main import create_app
from agroscore_mrm.config import DISTRICT_COORDINATES, REPO_ROOT, settings
from agroscore_mrm.data_feeds.agmarknet import MANDI_COLUMNS
from agroscore_mrm.engine.manifest import sha256_bytes
from fastapi.testclient import TestClient

DISTRICTS = tuple(DISTRICT_COORDINATES)
SCENARIOS = (
    "baseline",
    "el_nino_2023",
    "severe_drought",
    "price_crash",
    "stagflation",
)
CLIMATE_COLUMNS = (
    "district",
    "obs_date",
    "source",
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "soil_moisture_0_to_100cm",
)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def _request(
    client: TestClient,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = (
        client.get(path)
        if method == "GET"
        else client.post(path, json=body or {})
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload.get("meta"), dict) or not isinstance(
        payload.get("data"), (dict, list)
    ):
        raise TypeError(f"{method} {path} returned an invalid ApiResponse envelope")
    return payload


def _static_weather_fetch(snapshot: pd.DataFrame):
    async def fetch(
        district: str,
        *,
        rolling_days: int = 90,
        normals_df: pd.DataFrame | None = None,
        client: Any = None,
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        del normals_df, client
        rows = snapshot.loc[
            snapshot["district"] == district, list(CLIMATE_COLUMNS)
        ].tail(rolling_days).reset_index(drop=True)
        if rows.empty:
            raise ValueError(f"No saved ERA5 rows for {district}")
        return rows, {
            "source": "parquet_snapshot_open_meteo_5dist",
            "is_cached": True,
            "fallback_reason": "static_replay_snapshot",
            "input_sha256": sha256_bytes(rows.to_csv(index=False).encode("utf-8")),
        }

    return fetch


def _static_mandi_fetch(snapshot_path: Path):
    async def fetch(
        districts: list[str] | None = None,
        **_kwargs: Any,
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        if not snapshot_path.is_file():
            rows = pd.DataFrame(columns=MANDI_COLUMNS)
            source = "agmarknet_empty"
            fallback_reason = "missing_api_key_and_snapshot"
        else:
            rows = pd.read_parquet(snapshot_path).reindex(columns=MANDI_COLUMNS)
            if districts and not rows.empty:
                wanted = {district.casefold() for district in districts}
                rows = rows[
                    rows["district"].astype("string").str.casefold().isin(wanted)
                ].reset_index(drop=True)
            if rows.empty:
                source = "agmarknet_empty"
                fallback_reason = "empty_or_unmatched_agmarknet_snapshot"
            else:
                source = "agmarknet_snapshot"
                fallback_reason = "static_replay_snapshot"

        return rows, {
            "source": source,
            "is_cached": True,
            "fallback_reason": fallback_reason,
            "input_sha256": sha256_bytes(rows.to_csv(index=False).encode("utf-8")),
        }

    return fetch


def _export(client: TestClient, output_dir: Path) -> None:
    _write_json(output_dir / "health.json", _request(client, "GET", "/api/v1/health"))

    for district in DISTRICTS:
        encoded = quote(district, safe="")
        _write_json(
            output_dir / "climate" / f"{district}.json",
            _request(
                client,
                "GET",
                f"/api/v1/telemetry/climate?district={encoded}&window_days=90",
            ),
        )
        _write_json(
            output_dir / "mandi" / f"{district}.json",
            _request(
                client,
                "GET",
                f"/api/v1/telemetry/mandi?district={encoded}",
            ),
        )

    _write_json(
        output_dir / "calibration.json",
        _request(client, "GET", "/api/v1/calibration"),
    )

    for scenario_id in SCENARIOS:
        body = {"scenario_id": scenario_id}
        for folder, route in (
            ("stress", "stress/run"),
            ("drift", "drift"),
            ("shap", "shap/conformance"),
            ("ood", "ood/check"),
        ):
            _write_json(
                output_dir / folder / f"{scenario_id}.json",
                _request(client, "POST", f"/api/v1/{route}", body),
            )
        _write_json(
            output_dir / "audit" / f"{scenario_id}.json",
            _request(
                client,
                "POST",
                "/api/v1/audit/export",
                {"scenario_id": scenario_id, "district": "Lucknow"},
            ),
        )

    candidates = _request(
        client,
        "GET",
        "/api/v1/recourse/candidates?pd_cutoff=0.2&limit=25",
    )
    _write_json(output_dir / "recourse_candidates.json", candidates)
    for candidate in candidates["data"]["candidates"][:10]:
        profile_index = candidate["profile_index"]
        _write_json(
            output_dir / "recourse" / f"{profile_index}.json",
            _request(
                client,
                "POST",
                "/api/v1/recourse",
                {"profile_index": profile_index, "pd_cutoff": 0.2},
            ),
        )

    _write_json(
        output_dir / "runs.json",
        _request(client, "GET", "/api/v1/runs?limit=50"),
    )

    index = _request(client, "GET", "/api/v1/benchmarks")
    _write_json(output_dir / "benchmarks" / "index.json", index)
    for file in index["data"]["files"]:
        filename = file["filename"]
        _write_json(
            output_dir / "benchmarks" / f"{filename}.json",
            _request(
                client,
                "GET",
                "/api/v1/benchmarks?file=" + quote(filename, safe=""),
            ),
        )


def main() -> None:
    live_path = settings.snapshots_dir / "open_meteo_5dist.parquet"
    normals_path = settings.snapshots_dir / "open_meteo_baseline_5dist.parquet"
    if not live_path.is_file() or not normals_path.is_file():
        raise FileNotFoundError("Saved Open-Meteo live and baseline snapshots are required")

    weather = pd.read_parquet(live_path)
    normals = pd.read_parquet(normals_path)
    if weather.empty or normals.empty:
        raise ValueError("Saved Open-Meteo live and baseline snapshots must be non-empty")
    missing_columns = set(CLIMATE_COLUMNS).difference(weather.columns)
    if missing_columns:
        raise ValueError(f"Live climate snapshot is missing columns: {sorted(missing_columns)}")

    output_dir = REPO_ROOT / "frontend" / "public" / "replay"
    original_weather_fetch = routes.fetch_district_live_weather
    original_mandi_fetch = routes.fetch_agmarknet_prices
    routes.fetch_district_live_weather = _static_weather_fetch(weather)
    routes.fetch_agmarknet_prices = _static_mandi_fetch(
        settings.snapshots_dir / "agmarknet_5dist.parquet"
    )
    try:
        with tempfile.TemporaryDirectory(prefix="agroscore-static-replay-") as temp_dir:
            app = create_app(db_path=Path(temp_dir) / "replay.duckdb")
            with TestClient(app) as client:
                _export(client, output_dir)
    finally:
        routes.fetch_district_live_weather = original_weather_fetch
        routes.fetch_agmarknet_prices = original_mandi_fetch

    files = list(output_dir.rglob("*.json"))
    total_bytes = sum(path.stat().st_size for path in files)
    print(
        f"Exported {len(files)} replay bundles to {output_dir} "
        f"({total_bytes / (1024 * 1024):.2f} MB)"
    )


if __name__ == "__main__":
    main()
