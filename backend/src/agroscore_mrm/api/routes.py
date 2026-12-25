"""FastAPI v1 routes for AgroScore MRM."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request

from agroscore_mrm.audit.memo_builder import build_sr11_7_memo
from agroscore_mrm.config import DISTRICT_TO_REGION, settings
from agroscore_mrm.data_feeds.agmarknet import fetch_agmarknet_prices
from agroscore_mrm.data_feeds.http_client import TelemetryFetchError
from agroscore_mrm.data_feeds.open_meteo import (
    attach_anomaly_zscores,
    fetch_district_live_weather,
)
from agroscore_mrm.engine.calibration import compute_calibration_report
from agroscore_mrm.engine.drift import compute_cohort_drift
from agroscore_mrm.engine.manifest import MODEL_VERSION, sha256_bytes
from agroscore_mrm.engine.paper_adapter import FEATURES
from agroscore_mrm.engine.recourse import find_counterfactual_recourse
from agroscore_mrm.engine.shap_audit import (
    compare_shap_rankings,
    compute_treeshap_matrix,
)
from agroscore_mrm.engine.stress import (
    CANONICAL_SCENARIOS,
    ShockVector,
    apply_all_shocks,
    run_stress_test,
)
from agroscore_mrm.schemas import (
    ApiResponse,
    AuditExportData,
    AuditExportRequest,
    BenchmarkFileInfo,
    BenchmarksData,
    CalibrationData,
    ClimateTelemetryData,
    ClimateTelemetryRow,
    DriftData,
    FeatureChangeOut,
    FeatureDriftOut,
    FeatureRankShiftOut,
    HealthData,
    MandiTelemetryData,
    MandiTelemetryRow,
    OODCheckData,
    OODPoint,
    ProvenanceMeta,
    RecourseCandidate,
    RecourseCandidatesData,
    RecourseData,
    RecourseRequest,
    ReliabilityBinOut,
    RiskRunDetail,
    RiskRunSummary,
    ScenarioOrShockRequest,
    ShapConformanceData,
    ShockVectorInput,
    StressTestData,
)
from agroscore_mrm.storage import TelemetryStore

router = APIRouter()


def _resolve_shock(req: ScenarioOrShockRequest) -> tuple[ShockVector, str | None]:
    if req.scenario_id is not None:
        if req.scenario_id not in CANONICAL_SCENARIOS:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown scenario_id '{req.scenario_id}'.",
            )
        return CANONICAL_SCENARIOS[req.scenario_id], req.scenario_id
    if req.shock is not None:
        return (
            ShockVector(
                rainfall_shock_pct=req.shock.rainfall_shock_pct,
                temp_shock_c=req.shock.temp_shock_c,
                price_shock_pct=req.shock.price_shock_pct,
                soil_moisture_shock_pct=req.shock.soil_moisture_shock_pct,
                lgd_pct=req.shock.lgd_pct,
                pd_cutoff=req.shock.pd_cutoff,
                rho=req.shock.rho,
            ),
            None,
        )
    return CANONICAL_SCENARIOS["baseline"], "baseline"


def _shock_to_schema(shock: ShockVector) -> ShockVectorInput:
    return ShockVectorInput(
        rainfall_shock_pct=shock.rainfall_shock_pct,
        temp_shock_c=shock.temp_shock_c,
        price_shock_pct=shock.price_shock_pct,
        soil_moisture_shock_pct=shock.soil_moisture_shock_pct,
        lgd_pct=shock.lgd_pct,
        pd_cutoff=shock.pd_cutoff,
        rho=shock.rho,
    )


def _df_sha256(df: pd.DataFrame) -> str:
    return sha256_bytes(df.to_csv(index=False).encode("utf-8"))


def _snapshot_has_rows(path: Path) -> bool:
    return path.is_file() and len(pd.read_parquet(path, columns=[])) > 0


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@router.get("/health", response_model=ApiResponse[HealthData])
def get_health(request: Request) -> ApiResponse[HealthData]:
    store: TelemetryStore = request.app.state.store
    duckdb_status = "ok"
    try:
        store.list_risk_runs(limit=1)
    except OSError:
        duckdb_status = "error"

    snap_dir = settings.snapshots_dir
    snapshots = {
        "open_meteo_5dist": _snapshot_has_rows(
            snap_dir / "open_meteo_5dist.parquet"
        ),
        "open_meteo_baseline_5dist": _snapshot_has_rows(
            snap_dir / "open_meteo_baseline_5dist.parquet"
        ),
        "agmarknet_5dist": _snapshot_has_rows(
            snap_dir / "agmarknet_5dist.parquet"
        ),
    }
    manifest_sha: str = request.app.state.manifest_sha256
    data = HealthData(
        duckdb_status=duckdb_status,
        manifest_sha256=manifest_sha,
        model_version=MODEL_VERSION,
        snapshots=snapshots,
    )
    meta = ProvenanceMeta(
        source="agroscore_mrm_api",
        is_cached=False,
        input_sha256=manifest_sha,
    )
    return ApiResponse(meta=meta, data=data)


# ---------------------------------------------------------------------------
# Telemetry: Climate & Mandi
# ---------------------------------------------------------------------------
@router.get("/telemetry/climate", response_model=ApiResponse[ClimateTelemetryData])
async def get_climate_telemetry(
    request: Request,
    district: str = Query(default="Lucknow"),
    window_days: int = Query(default=90, ge=7, le=365),
) -> ApiResponse[ClimateTelemetryData]:
    if district not in DISTRICT_TO_REGION:
        raise HTTPException(status_code=404, detail=f"Unknown district '{district}'.")

    store: TelemetryStore = request.app.state.store
    cache_key = f"climate:{district}:{window_days}"
    is_cached = False
    fallback_reason: str | None = None
    source = "open_meteo_era5_forecast_seam"
    df = pd.DataFrame()
    snap_dir = settings.snapshots_dir
    normals_path = snap_dir / "open_meteo_baseline_5dist.parquet"
    normals_df = (
        pd.read_parquet(normals_path) if normals_path.exists() else pd.DataFrame()
    )

    if store.is_cache_fresh(cache_key, ttl_hours=6):
        cached = store.get_climate_daily(district)
        if not cached.empty:
            df = cached.tail(window_days).reset_index(drop=True)
            is_cached = True
            source = "duckdb_climate_cache"

    if df.empty:
        try:
            df, prov = await fetch_district_live_weather(
                district,
                rolling_days=window_days,
            )
            source = str(prov.get("source", source))
            is_cached = bool(prov.get("is_cached", False))
            fallback_reason = prov.get("fallback_reason")
            if not df.empty:
                store.upsert_climate_daily(df)
                store.record_fetch(
                    cache_key,
                    feed_name=source,
                    row_count=len(df),
                    input_sha256=str(prov.get("input_sha256", "")),
                )
        except (TelemetryFetchError, OSError, ValueError) as exc:
            is_cached = True
            fallback_reason = f"offline_or_upstream_error: {type(exc).__name__}"
            live_path = snap_dir / "open_meteo_5dist.parquet"
            if live_path.exists():
                live_all = pd.read_parquet(live_path)
                snapshot_columns = [
                    "district",
                    "obs_date",
                    "source",
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "temperature_2m_mean",
                    "precipitation_sum",
                    "et0_fao_evapotranspiration",
                    "soil_moisture_0_to_100cm",
                ]
                available_columns = [
                    column for column in snapshot_columns if column in live_all.columns
                ]
                df = live_all.loc[
                    live_all["district"] == district, available_columns
                ].tail(window_days).reset_index(drop=True)
                source = "parquet_snapshot_open_meteo_5dist"
            else:
                df = pd.DataFrame()
                source = "degraded_empty_climate"

    if not df.empty:
        df = df.copy()
        df["obs_date"] = pd.to_datetime(df["obs_date"]).dt.strftime("%Y-%m-%d")
        df = attach_anomaly_zscores(df, normals_df)

    df = df.rename(
        columns={
            "obs_date": "date",
            "temperature_2m_mean": "temp_mean_c",
            "precipitation_sum": "precip_mm",
            "et0_fao_evapotranspiration": "et0_mm",
            "soil_moisture_0_to_100cm": "soil_moisture_m3",
            "temperature_2m_mean_z": "temp_mean_c_z",
            "precipitation_sum_z": "precip_mm_z",
            "et0_fao_evapotranspiration_z": "et0_mm_z",
            "soil_moisture_0_to_100cm_z": "soil_moisture_m3_z",
            "temperature_2m_mean_p10": "p10",
            "temperature_2m_mean_p90": "p90",
            "source": "source_layer",
        }
    )

    rows: list[ClimateTelemetryRow] = []
    for _, r in df.iterrows():
        rows.append(
            ClimateTelemetryRow(
                date=str(r.get("date", "")),
                district=str(r.get("district", district)),
                temp_mean_c=float(r["temp_mean_c"]) if pd.notna(r.get("temp_mean_c")) else None,
                precip_mm=float(r["precip_mm"]) if pd.notna(r.get("precip_mm")) else None,
                et0_mm=float(r["et0_mm"]) if pd.notna(r.get("et0_mm")) else None,
                soil_moisture_m3=(
                    float(r["soil_moisture_m3"]) if pd.notna(r.get("soil_moisture_m3")) else None
                ),
                temp_mean_c_z=(
                    float(r["temp_mean_c_z"]) if pd.notna(r.get("temp_mean_c_z")) else None
                ),
                precip_mm_z=float(r["precip_mm_z"]) if pd.notna(r.get("precip_mm_z")) else None,
                et0_mm_z=float(r["et0_mm_z"]) if pd.notna(r.get("et0_mm_z")) else None,
                soil_moisture_m3_z=(
                    float(r["soil_moisture_m3_z"])
                    if pd.notna(r.get("soil_moisture_m3_z"))
                    else None
                ),
                p10=float(r["p10"]) if pd.notna(r.get("p10")) else None,
                p90=float(r["p90"]) if pd.notna(r.get("p90")) else None,
                source_layer=(
                    str(r["source_layer"]) if pd.notna(r.get("source_layer")) else None
                ),
            )
        )

    meta = ProvenanceMeta(
        source=source,
        is_cached=is_cached,
        fallback_reason=fallback_reason,
        input_sha256=_df_sha256(df),
    )
    return ApiResponse(
        meta=meta,
        data=ClimateTelemetryData(
            district=district,
            window_days=window_days,
            row_count=len(rows),
            rows=rows,
        ),
    )


@router.get("/telemetry/mandi", response_model=ApiResponse[MandiTelemetryData])
async def get_mandi_telemetry(
    request: Request,
    district: str = Query(default="Lucknow"),
    commodity: str = Query(default=""),
) -> ApiResponse[MandiTelemetryData]:
    if district not in DISTRICT_TO_REGION:
        raise HTTPException(status_code=404, detail=f"Unknown district '{district}'.")

    store: TelemetryStore = request.app.state.store
    cache_key = f"mandi:{district}"
    is_cached = False
    fallback_reason: str | None = None
    source = "data_gov_in_agmarknet"
    df = pd.DataFrame()

    if store.is_cache_fresh(cache_key, ttl_hours=24):
        cached = store.get_mandi_daily(district)
        if not cached.empty:
            df = cached
            is_cached = True
            source = "duckdb_mandi_cache"

    if df.empty:
        df, prov = await fetch_agmarknet_prices(districts=[district])
        source = str(prov.get("source", source))
        is_cached = bool(prov.get("is_cached", False))
        fallback_reason = prov.get("fallback_reason")
        if not df.empty and not is_cached:
            store.upsert_mandi_daily(df)
            store.record_fetch(
                cache_key,
                feed_name=source,
                row_count=len(df),
                input_sha256=str(prov.get("input_sha256", "")),
            )

    if commodity.strip() and not df.empty and "commodity" in df.columns:
        df = df[df["commodity"].str.lower() == commodity.strip().lower()].reset_index(drop=True)

    rows: list[MandiTelemetryRow] = []
    for _, r in df.iterrows():
        rows.append(
            MandiTelemetryRow(
                market_date=str(r.get("market_date", "")),
                district=str(r.get("district", district)),
                state=str(r["state"]) if pd.notna(r.get("state")) else None,
                market=str(r["market"]) if pd.notna(r.get("market")) else None,
                commodity=str(r.get("commodity", "")),
                variety=str(r["variety"]) if pd.notna(r.get("variety")) else None,
                min_price=float(r["min_price"]) if pd.notna(r.get("min_price")) else None,
                max_price=float(r["max_price"]) if pd.notna(r.get("max_price")) else None,
                modal_price=float(r["modal_price"]) if pd.notna(r.get("modal_price")) else None,
            )
        )

    meta = ProvenanceMeta(
        source=source,
        is_cached=is_cached,
        fallback_reason=fallback_reason,
        input_sha256=_df_sha256(df),
    )
    return ApiResponse(
        meta=meta,
        data=MandiTelemetryData(
            district=district,
            commodity=commodity or None,
            row_count=len(rows),
            rows=rows,
        ),
    )


# ---------------------------------------------------------------------------
# Drift, Calibration, Stress
# ---------------------------------------------------------------------------
@router.post("/drift", response_model=ApiResponse[DriftData])
def post_drift(request: Request, body: ScenarioOrShockRequest) -> ApiResponse[DriftData]:
    shock, scenario_id = _resolve_shock(body)
    test_df: pd.DataFrame = request.app.state.test_df
    stressed_df = apply_all_shocks(test_df, shock)
    features, worst_status = compute_cohort_drift(test_df, stressed_df, FEATURES)
    max_psi = max((f.psi for f in features), default=0.0)

    meta = ProvenanceMeta(
        source="engine_drift_psi_ks_wasserstein",
        input_sha256=sha256_bytes(json.dumps(body.model_dump(), sort_keys=True).encode("utf-8")),
    )
    return ApiResponse(
        meta=meta,
        data=DriftData(
            scenario_id=scenario_id,
            worst_status=worst_status,
            max_psi=max_psi,
            features=[
                FeatureDriftOut(
                    feature=f.feature,
                    psi=f.psi,
                    status=f.status,
                    ks_stat=f.ks_stat,
                    ks_pvalue=f.ks_pvalue,
                    wasserstein_norm=f.wasserstein_norm,
                    bin_edges=f.bin_edges,
                    p_bins=f.p_bins,
                    q_bins=f.q_bins,
                    psi_bins=f.psi_bins,
                )
                for f in features
            ],
        ),
    )


@router.get("/calibration", response_model=ApiResponse[CalibrationData])
def get_calibration(request: Request) -> ApiResponse[CalibrationData]:
    preds_df: pd.DataFrame = request.app.state.preds_df
    oot_preds = preds_df[preds_df["split"] == "test"] if "split" in preds_df.columns else preds_df
    y_true = oot_preds["y_true"].to_numpy(dtype=int)
    y_prob = oot_preds["y_prob"].to_numpy(dtype=float)

    report = compute_calibration_report(y_true, y_prob)
    meta = ProvenanceMeta(
        source="engine_calibration_oot",
        is_cached=True,
        input_sha256=request.app.state.manifest_sha256,
    )
    return ApiResponse(
        meta=meta,
        data=CalibrationData(
            brier_score=report.brier_score,
            brier_skill_score=report.brier_skill_score,
            log_loss=report.log_loss,
            ece_10=report.ece_10,
            observed_rate=report.observed_rate,
            expected_rate=report.expected_rate,
            oe_ratio=report.oe_ratio,
            reliability_bins=[
                ReliabilityBinOut(
                    bin_low=b.bin_low,
                    bin_high=b.bin_high,
                    mean_pred=b.mean_pred,
                    empirical_rate=b.empirical_rate,
                    count=b.count,
                )
                for b in report.reliability_bins
            ],
        ),
    )


@router.post("/stress/run", response_model=ApiResponse[StressTestData])
def post_stress_run(request: Request, body: ScenarioOrShockRequest) -> ApiResponse[StressTestData]:
    shock, scenario_id = _resolve_shock(body)
    test_df: pd.DataFrame = request.app.state.test_df
    booster = request.app.state.booster
    store: TelemetryStore = request.app.state.store

    res = run_stress_test(booster, test_df, shock)
    run_id = uuid.uuid4().hex[:12]
    input_sha = sha256_bytes(json.dumps(body.model_dump(), sort_keys=True).encode("utf-8"))

    data = StressTestData(
        scenario_id=scenario_id,
        shock=_shock_to_schema(shock),
        mean_pd_baseline=res.mean_pd_baseline,
        mean_pd_stressed=res.mean_pd_stressed,
        approval_rate_baseline=res.approval_rate_baseline,
        approval_rate_stressed=res.approval_rate_stressed,
        baseline_el=res.baseline_el,
        climate_delta=res.climate_delta,
        price_delta=res.price_delta,
        lgd_delta=res.lgd_delta,
        stressed_el=res.stressed_el,
        var_95=res.var_95,
        var_99=res.var_99,
        es_95=res.es_95,
        loss_hist_edges=res.loss_hist_edges,
        loss_hist_counts=res.loss_hist_counts,
        worst_drift_status=res.worst_drift_status,
        max_psi=res.max_psi,
        drift_features=[
            FeatureDriftOut(
                feature=f.feature,
                psi=f.psi,
                status=f.status,
                ks_stat=f.ks_stat,
                ks_pvalue=f.ks_pvalue,
                wasserstein_norm=f.wasserstein_norm,
                bin_edges=f.bin_edges,
                p_bins=f.p_bins,
                q_bins=f.q_bins,
                psi_bins=f.psi_bins,
            )
            for f in res.drift_features
        ],
        inversion_warning=res.inversion_warning,
        inversion_note=res.inversion_note,
    )

    meta = ProvenanceMeta(
        run_id=run_id,
        source="engine_stress_test",
        input_sha256=input_sha,
    )
    store.insert_risk_run(
        run_id=run_id,
        source=meta.source,
        model_version=meta.model_version,
        data_boundary=meta.data_boundary,
        input_sha256=input_sha,
        payload=data.model_dump(),
    )
    return ApiResponse(meta=meta, data=data)


# ---------------------------------------------------------------------------
# OOD & SHAP
# ---------------------------------------------------------------------------
@router.post("/ood/check", response_model=ApiResponse[OODCheckData])
def post_ood_check(request: Request, body: ScenarioOrShockRequest) -> ApiResponse[OODCheckData]:
    shock, scenario_id = _resolve_shock(body)
    test_df: pd.DataFrame = request.app.state.test_df
    ood_detector = request.app.state.ood_detector
    baseline_ood = request.app.state.baseline_ood

    stressed_df = apply_all_shocks(test_df, shock)
    stressed_ood = ood_detector.score(stressed_df, FEATURES)

    step = max(1, len(baseline_ood.distances) // 150)
    baseline_ring = [
        OODPoint(
            x=float(baseline_ood.pca_2d[i, 0]),
            y=float(baseline_ood.pca_2d[i, 1]),
            distance=float(baseline_ood.distances[i]),
            is_ood=bool(baseline_ood.is_ood[i]),
        )
        for i in range(0, len(baseline_ood.distances), step)
    ]
    queried_points = [
        OODPoint(
            x=float(stressed_ood.pca_2d[i, 0]),
            y=float(stressed_ood.pca_2d[i, 1]),
            distance=float(stressed_ood.distances[i]),
            is_ood=bool(stressed_ood.is_ood[i]),
        )
        for i in range(0, len(stressed_ood.distances), step)
    ]

    meta = ProvenanceMeta(
        source="engine_ood_ledoit_wolf",
        input_sha256=sha256_bytes(json.dumps(body.model_dump(), sort_keys=True).encode("utf-8")),
    )
    return ApiResponse(
        meta=meta,
        data=OODCheckData(
            scenario_id=scenario_id,
            threshold=stressed_ood.threshold,
            ood_rate=stressed_ood.ood_rate,
            n_total=len(stressed_ood.is_ood),
            n_ood=int(np.sum(stressed_ood.is_ood)),
            baseline_ring=baseline_ring,
            queried_points=queried_points,
        ),
    )


@router.post("/shap/conformance", response_model=ApiResponse[ShapConformanceData])
def post_shap_conformance(
    request: Request, body: ScenarioOrShockRequest
) -> ApiResponse[ShapConformanceData]:
    shock, scenario_id = _resolve_shock(body)
    test_df: pd.DataFrame = request.app.state.test_df
    booster = request.app.state.booster

    stressed_df = apply_all_shocks(test_df, shock)
    base_shap = compute_treeshap_matrix(booster, test_df)
    stress_shap = compute_treeshap_matrix(booster, stressed_df)
    report = compare_shap_rankings(base_shap, stress_shap)

    meta = ProvenanceMeta(
        source="engine_treeshap_conformance",
        input_sha256=sha256_bytes(json.dumps(body.model_dump(), sort_keys=True).encode("utf-8")),
    )
    return ApiResponse(
        meta=meta,
        data=ShapConformanceData(
            scenario_id=scenario_id,
            spearman_rho=report.spearman_rho,
            kendall_tau=report.kendall_tau,
            top5_jaccard=report.top5_jaccard,
            baseline_top5=report.baseline_top5,
            stressed_top5=report.stressed_top5,
            rank_table=[
                FeatureRankShiftOut(
                    feature=r.feature,
                    baseline_mean_abs_shap=r.baseline_mean_abs_shap,
                    stressed_mean_abs_shap=r.stressed_mean_abs_shap,
                    baseline_rank=r.baseline_rank,
                    stressed_rank=r.stressed_rank,
                    rank_shift=r.rank_shift,
                )
                for r in report.rank_table
            ],
        ),
    )


# ---------------------------------------------------------------------------
# Recourse
# ---------------------------------------------------------------------------
@router.get("/recourse/candidates", response_model=ApiResponse[RecourseCandidatesData])
def get_recourse_candidates(
    request: Request,
    pd_cutoff: float = Query(default=0.20, gt=0.0, lt=1.0),
    limit: int = Query(default=25, ge=1, le=200),
) -> ApiResponse[RecourseCandidatesData]:
    test_df: pd.DataFrame = request.app.state.test_df
    preds_df: pd.DataFrame = request.app.state.preds_df
    oot_preds = (
        preds_df[preds_df["split"] == "test"].reset_index(drop=True)
        if "split" in preds_df.columns
        else preds_df.reset_index(drop=True)
    )

    probs = oot_preds["y_prob"].to_numpy(dtype=float)
    rejected_idx = np.where(probs >= pd_cutoff)[0]
    candidates = [
        RecourseCandidate(
            profile_index=int(idx),
            baseline_pd=float(probs[idx]),
            region=str(test_df.iloc[idx]["region"]) if "region" in test_df.columns else None,
        )
        for idx in rejected_idx[:limit]
    ]

    meta = ProvenanceMeta(
        source="engine_recourse_candidates",
        is_cached=True,
        input_sha256=request.app.state.manifest_sha256,
    )
    return ApiResponse(
        meta=meta,
        data=RecourseCandidatesData(
            pd_cutoff=pd_cutoff,
            total_rejected=len(rejected_idx),
            candidates=candidates,
        ),
    )


@router.post("/recourse", response_model=ApiResponse[RecourseData])
def post_recourse(request: Request, body: RecourseRequest) -> ApiResponse[RecourseData]:
    test_df: pd.DataFrame = request.app.state.test_df
    if body.profile_index >= len(test_df):
        raise HTTPException(
            status_code=404,
            detail=f"profile_index {body.profile_index} out of range (max {len(test_df) - 1}).",
        )

    row = test_df.iloc[body.profile_index]
    res = find_counterfactual_recourse(
        request.app.state.booster,
        row,
        pd_cutoff=body.pd_cutoff,
    )
    meta = ProvenanceMeta(
        source="engine_counterfactual_recourse",
        input_sha256=sha256_bytes(json.dumps(body.model_dump(), sort_keys=True).encode("utf-8")),
    )
    return ApiResponse(
        meta=meta,
        data=RecourseData(
            profile_index=body.profile_index,
            feasible=res.feasible,
            initial_pd=res.initial_pd,
            achieved_pd=res.achieved_pd,
            pd_cutoff=res.pd_cutoff,
            total_cost=res.total_cost,
            changes=[
                FeatureChangeOut(
                    feature=c.feature,
                    before=c.before,
                    after=c.after,
                    delta=c.delta,
                )
                for c in res.changes
            ],
            before=res.before,
            after=res.after,
        ),
    )


# ---------------------------------------------------------------------------
# Benchmarks (strictly allowlisted inside artifacts/paper_results/)
# ---------------------------------------------------------------------------
@router.get("/benchmarks", response_model=ApiResponse[BenchmarksData])
def get_benchmarks(
    file: str | None = Query(default=None),
) -> ApiResponse[BenchmarksData]:
    base_dir = (settings.artifacts_dir / "paper_results").resolve()
    allowed_files: list[BenchmarkFileInfo] = []
    if base_dir.exists():
        for p in sorted(base_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in {".csv", ".json"}:
                fmt = "csv" if p.suffix.lower() == ".csv" else "json"
                allowed_files.append(
                    BenchmarkFileInfo(
                        filename=p.name,
                        format=fmt,  # type: ignore[arg-type]
                        size_bytes=p.stat().st_size,
                    )
                )

    content: Any = None
    selected_file: str | None = None
    if file is not None:
        if "/" in file or "\\" in file or ".." in file:
            raise HTTPException(status_code=400, detail="Invalid benchmark filename.")
        candidate = (base_dir / file).resolve()
        if not candidate.is_relative_to(base_dir) or not candidate.is_file():
            raise HTTPException(status_code=404, detail=f"Benchmark file '{file}' not found.")
        if candidate.suffix.lower() not in {".csv", ".json"}:
            raise HTTPException(status_code=400, detail="Unsupported benchmark file format.")
        selected_file = candidate.name
        if candidate.suffix.lower() == ".json":
            content = json.loads(candidate.read_text(encoding="utf-8"))
        else:
            content = pd.read_csv(candidate).to_dict(orient="records")

    meta = ProvenanceMeta(
        source="artifacts_paper_results",
        is_cached=True,
        input_sha256=sha256_bytes((selected_file or "index").encode("utf-8")),
    )
    return ApiResponse(
        meta=meta,
        data=BenchmarksData(
            files=allowed_files,
            selected_file=selected_file,
            content=content,
        ),
    )


# ---------------------------------------------------------------------------
# Persisted Risk Runs
# ---------------------------------------------------------------------------
@router.get("/runs", response_model=ApiResponse[list[RiskRunSummary]])
def list_runs(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> ApiResponse[list[RiskRunSummary]]:
    store: TelemetryStore = request.app.state.store
    rows = store.list_risk_runs(limit=limit)
    meta = ProvenanceMeta(
        source="duckdb_risk_runs",
        is_cached=True,
        input_sha256=sha256_bytes(f"runs:{limit}".encode()),
    )
    return ApiResponse(
        meta=meta,
        data=[RiskRunSummary(**r) for r in rows],
    )


@router.get("/runs/{run_id}", response_model=ApiResponse[RiskRunDetail])
def get_run(request: Request, run_id: str) -> ApiResponse[RiskRunDetail]:
    store: TelemetryStore = request.app.state.store
    row = store.get_risk_run(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    meta = ProvenanceMeta(
        run_id=row["run_id"],
        source=row["source"],
        is_cached=True,
        input_sha256=row["input_sha256"],
        model_version=row["model_version"],
        data_boundary=row["data_boundary"],
    )
    return ApiResponse(meta=meta, data=RiskRunDetail(**row))


# ---------------------------------------------------------------------------
# Audit Export (RBI MRM Guidance 2026 Memo)
# ---------------------------------------------------------------------------
@router.post("/audit/export", response_model=ApiResponse[AuditExportData])
def post_audit_export(
    request: Request,
    body: AuditExportRequest,
) -> ApiResponse[AuditExportData]:
    if body.district not in DISTRICT_TO_REGION:
        raise HTTPException(status_code=404, detail=f"Unknown district '{body.district}'.")

    store: TelemetryStore = request.app.state.store
    run_id: str | None = body.run_id
    input_sha: str | None = None
    scenario_id: str | None = body.scenario_id
    shock: ShockVector | None = None

    if run_id is not None:
        persisted = store.get_risk_run(run_id)
        if persisted is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
        payload = persisted["payload"]
        scenario_id = payload.get("scenario_id")
        input_sha = persisted["input_sha256"]
        if "shock" in payload and isinstance(payload["shock"], dict):
            shock = ShockVector(**payload["shock"])
    elif body.shock is not None:
        shock = ShockVector(
            rainfall_shock_pct=body.shock.rainfall_shock_pct,
            temp_shock_c=body.shock.temp_shock_c,
            price_shock_pct=body.shock.price_shock_pct,
            soil_moisture_shock_pct=body.shock.soil_moisture_shock_pct,
            lgd_pct=body.shock.lgd_pct,
            pd_cutoff=body.shock.pd_cutoff,
            rho=body.shock.rho,
        )
    elif scenario_id is not None and scenario_id not in CANONICAL_SCENARIOS:
        raise HTTPException(status_code=404, detail=f"Unknown scenario_id '{scenario_id}'.")

    markdown, memo_meta = build_sr11_7_memo(
        booster=request.app.state.booster,
        train_df=request.app.state.train_df,
        test_df=request.app.state.test_df,
        preds_df=request.app.state.preds_df,
        ood_detector=request.app.state.ood_detector,
        manifest=request.app.state.manifest,
        manifest_sha256=request.app.state.manifest_sha256,
        district=body.district,
        scenario_id=scenario_id,
        shock=shock,
        run_id=run_id,
        input_sha256=input_sha,
    )
    final_run_id = memo_meta["run_id"]
    filename = f"rbi_mrm_2026_memo_{final_run_id}.md"
    meta = ProvenanceMeta(
        run_id=final_run_id,
        source="audit_sr11_7_memo_builder",
        is_cached=run_id is not None,
        input_sha256=memo_meta["input_sha256"],
    )
    return ApiResponse(
        meta=meta,
        data=AuditExportData(
            run_id=final_run_id,
            filename=filename,
            verdict=memo_meta["verdict"],
            markdown=markdown,
        ),
    )
