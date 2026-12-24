"""Thin MCP Python SDK v2 server wrapping AgroScore MRM engine, data_feeds, and storage."""

from __future__ import annotations

import argparse
import json
import uuid
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from mcp.server import MCPServer
from xgboost import Booster

from agroscore_mrm.config import DISTRICT_TO_REGION, settings
from agroscore_mrm.data_feeds.open_meteo import (
    attach_anomaly_zscores,
    compute_seasonal_normals,
)
from agroscore_mrm.engine.drift import compute_cohort_drift
from agroscore_mrm.engine.manifest import (
    DATA_BOUNDARY,
    MODEL_VERSION,
    sha256_bytes,
    sha256_file,
)
from agroscore_mrm.engine.ood import OODDetector
from agroscore_mrm.engine.paper_adapter import FEATURES
from agroscore_mrm.engine.shap_audit import (
    compare_shap_rankings,
    compute_treeshap_matrix,
)
from agroscore_mrm.engine.stress import (
    CANONICAL_SCENARIOS,
    EXPOSURE_UNIT,
    ShockVector,
    apply_all_shocks,
    run_stress_test,
)
from agroscore_mrm.storage import TelemetryStore

mcp = MCPServer("AgroScore MRM")


@lru_cache(maxsize=1)
def _load_runtime() -> dict[str, Any]:
    art = settings.artifacts_dir
    cohort_df = pd.read_parquet(art / "baseline_cohort.parquet")
    train_df = cohort_df[cohort_df["split"] == "train"].reset_index(drop=True)
    test_df = cohort_df[cohort_df["split"] == "test"].reset_index(drop=True)
    manifest_path = art / "model_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    booster = Booster()
    booster.load_model(str(art / "baseline_xgb.ubj"))
    ood = OODDetector().fit(train_df, FEATURES)
    return {
        "train_df": train_df,
        "test_df": test_df,
        "manifest": manifest,
        "manifest_sha256": sha256_file(manifest_path),
        "booster": booster,
        "ood": ood,
    }


def _get_store() -> TelemetryStore:
    return TelemetryStore(db_path=settings.duckdb_path)


def _validate_district(district: str) -> str:
    if district not in DISTRICT_TO_REGION:
        raise ValueError(f"Unknown district '{district}'. Valid: {sorted(DISTRICT_TO_REGION)}")
    return DISTRICT_TO_REGION[district]


@mcp.tool()
def get_climate_anomaly(district: str = "Lucknow", window_days: int = 90) -> dict[str, Any]:
    """Return latest physical climate anomaly z-scores for a monitored district."""
    _validate_district(district)
    store = _get_store()
    df = store.get_climate_daily(district)
    source = "duckdb_climate_cache"
    if df.empty:
        snap_path = settings.snapshots_dir / "era5_5dist_10yr.parquet"
        if not snap_path.exists():
            return {
                "district": district,
                "window_days": window_days,
                "drift_domain": "live_telemetry_vs_10yr_climatology",
                "source": "degraded_empty_climate",
                "is_cached": True,
                "fallback_reason": "missing_climate_cache_and_snapshot",
                "data_boundary": DATA_BOUNDARY,
                "latest_date": None,
                "temp_mean_c_z": None,
                "precip_mm_z": None,
                "et0_mm_z": None,
                "soil_moisture_m3_z": None,
            }
        snap_all = pd.read_parquet(snap_path)
        snap_dist = snap_all[snap_all["district"] == district].reset_index(drop=True)
        normals = compute_seasonal_normals(snap_dist)
        df = attach_anomaly_zscores(snap_dist.tail(window_days).reset_index(drop=True), normals)
        source = "parquet_snapshot_era5_5dist_10yr"
    latest = df.tail(1).iloc[0]
    return {
        "district": district,
        "window_days": window_days,
        "drift_domain": "live_telemetry_vs_10yr_climatology",
        "source": source,
        "is_cached": True,
        "data_boundary": DATA_BOUNDARY,
        "latest_date": str(latest.get("date", "")),
        "temp_mean_c_z": float(latest["temp_mean_c_z"]) if pd.notna(latest.get("temp_mean_c_z")) else None,
        "precip_mm_z": float(latest["precip_mm_z"]) if pd.notna(latest.get("precip_mm_z")) else None,
        "et0_mm_z": float(latest["et0_mm_z"]) if pd.notna(latest.get("et0_mm_z")) else None,
        "soil_moisture_m3_z": (
            float(latest["soil_moisture_m3_z"]) if pd.notna(latest.get("soil_moisture_m3_z")) else None
        ),
    }


@mcp.tool()
def compute_drift_report(
    district: str = "Lucknow", scenario_id: str = "el_nino_2023"
) -> dict[str, Any]:
    """Return live ERA5 anomaly summary plus stressed-vs-baseline cohort PSI/KS/Wasserstein drift."""
    if scenario_id not in CANONICAL_SCENARIOS:
        raise ValueError(f"Unknown scenario_id '{scenario_id}'.")
    climate = get_climate_anomaly(district=district, window_days=90)
    rt = _load_runtime()
    stressed_df = apply_all_shocks(rt["test_df"], CANONICAL_SCENARIOS[scenario_id])
    feats, worst = compute_cohort_drift(rt["test_df"], stressed_df, FEATURES)
    return {
        "district": district,
        "scenario_id": scenario_id,
        "data_boundary": DATA_BOUNDARY,
        "live_telemetry_domain": "live_telemetry_vs_10yr_climatology",
        "live_telemetry": climate,
        "cohort_drift_domain": "stressed_vs_baseline_cohort",
        "worst_status": worst,
        "max_psi": max((f.psi for f in feats), default=0.0),
        "top_features": [
            {"feature": f.feature, "psi": f.psi, "status": f.status, "ks_stat": f.ks_stat}
            for f in feats[:5]
        ],
    }


@mcp.tool()
def run_stress_scenario(
    rainfall_shock_pct: float,
    price_shock_pct: float,
    temp_shock_c: float = 0.0,
    soil_moisture_shock_pct: float = 0.0,
    lgd_pct: float = 45.0,
) -> dict[str, Any]:
    """Run deterministic stress test on OOT cohort, log to DuckDB risk_runs, and return EL/VaR/ES."""
    shock = ShockVector(
        rainfall_shock_pct=rainfall_shock_pct,
        temp_shock_c=temp_shock_c,
        price_shock_pct=price_shock_pct,
        soil_moisture_shock_pct=soil_moisture_shock_pct,
        lgd_pct=lgd_pct,
    )
    rt = _load_runtime()
    res = run_stress_test(rt["booster"], rt["test_df"], shock)
    run_id = uuid.uuid4().hex[:12]
    input_sha = sha256_bytes(json.dumps(shock.__dict__, sort_keys=True).encode())
    out = {
        "run_id": run_id,
        "unit": EXPOSURE_UNIT,
        "data_boundary": DATA_BOUNDARY,
        "mean_pd_baseline": res.mean_pd_baseline,
        "mean_pd_stressed": res.mean_pd_stressed,
        "baseline_el": res.baseline_el,
        "climate_delta": res.climate_delta,
        "price_delta": res.price_delta,
        "lgd_delta": res.lgd_delta,
        "stressed_el": res.stressed_el,
        "var_95": res.var_95,
        "var_99": res.var_99,
        "es_95": res.es_95,
        "max_psi": res.max_psi,
        "inversion_warning": res.inversion_warning,
        "inversion_note": res.inversion_note,
    }
    _get_store().insert_risk_run(
        run_id=run_id,
        source="mcp_run_stress_scenario",
        model_version=MODEL_VERSION,
        data_boundary=DATA_BOUNDARY,
        input_sha256=input_sha,
        payload={"shock": shock.__dict__, **out},
    )
    return out


@mcp.tool()
def check_shap_conformance(scenario_id: str = "el_nino_2023") -> dict[str, Any]:
    """Compare baseline vs stressed TreeSHAP feature rankings."""
    if scenario_id not in CANONICAL_SCENARIOS:
        raise ValueError(f"Unknown scenario_id '{scenario_id}'.")
    rt = _load_runtime()
    stressed_df = apply_all_shocks(rt["test_df"], CANONICAL_SCENARIOS[scenario_id])
    rep = compare_shap_rankings(
        compute_treeshap_matrix(rt["booster"], rt["test_df"]),
        compute_treeshap_matrix(rt["booster"], stressed_df),
    )
    return {
        "scenario_id": scenario_id,
        "spearman_rho": rep.spearman_rho,
        "kendall_tau": rep.kendall_tau,
        "top5_jaccard": rep.top5_jaccard,
        "baseline_top5": rep.baseline_top5,
        "stressed_top5": rep.stressed_top5,
    }


@mcp.tool()
def get_model_ood_status(district: str = "Lucknow") -> dict[str, Any]:
    """Return train-fitted Ledoit-Wolf OOD rate for the district's mapped OOT test region."""
    region = _validate_district(district)
    rt = _load_runtime()
    test_df: pd.DataFrame = rt["test_df"]
    sub = test_df[test_df["region"] == region].reset_index(drop=True) if "region" in test_df else test_df
    res = rt["ood"].score(sub, FEATURES)
    return {
        "district": district,
        "region": region,
        "data_boundary": DATA_BOUNDARY,
        "threshold": res.threshold,
        "ood_rate": res.ood_rate,
        "n_total": len(res.is_ood),
        "n_ood": int(np.sum(res.is_ood)),
    }


@mcp.resource("agroscore://manifest/current")
def resource_manifest() -> str:
    """Return the frozen model manifest JSON."""
    return json.dumps(_load_runtime()["manifest"], indent=2)


@mcp.resource("agroscore://runs/{run_id}")
def resource_run(run_id: str) -> str:
    """Return a persisted DuckDB risk run JSON by run_id."""
    row = _get_store().get_risk_run(run_id)
    if row is None:
        raise ValueError(f"Run '{run_id}' not found.")
    return json.dumps(row, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="AgroScore MRM MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
    )
    args = parser.parse_args()
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
