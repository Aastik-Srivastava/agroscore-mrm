"""Pydantic v2 request/response schemas and ProvenanceMeta envelope for AgroScore MRM."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

from agroscore_mrm.engine.manifest import DATA_BOUNDARY, MODEL_VERSION

T = TypeVar("T")

DriftDomain = Literal[
    "live_telemetry_vs_10yr_climatology",
    "stressed_vs_baseline_cohort",
]
DriftStatus = Literal["PASS", "WATCH", "BREACH"]


class ProvenanceMeta(BaseModel):
    """Mandatory provenance envelope attached to every API response."""

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    source: str
    fetched_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    is_cached: bool = False
    fallback_reason: str | None = None
    input_sha256: str
    model_version: str = MODEL_VERSION
    data_boundary: str = DATA_BOUNDARY


class ApiResponse(BaseModel, Generic[T]):
    """Standardized { meta, data } envelope."""

    meta: ProvenanceMeta
    data: T


class ErrorResponse(BaseModel):
    """Structured JSON error payload."""

    detail: str
    status_code: int
    error_type: str


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
class HealthData(BaseModel):
    service: str = "agroscore-mrm"
    status: str = "ok"
    duckdb_status: str
    manifest_sha256: str
    model_version: str
    snapshots: dict[str, bool]


# ---------------------------------------------------------------------------
# Telemetry (Physical units / anomaly z-scores)
# ---------------------------------------------------------------------------
class ClimateTelemetryRow(BaseModel):
    date: str
    district: str
    temp_mean_c: float | None = None
    precip_mm: float | None = None
    et0_mm: float | None = None
    soil_moisture_m3: float | None = None
    temp_mean_c_z: float | None = None
    precip_mm_z: float | None = None
    et0_mm_z: float | None = None
    soil_moisture_m3_z: float | None = None
    p10: float | None = None
    p90: float | None = None
    source_layer: str | None = None


class ClimateTelemetryData(BaseModel):
    district: str
    window_days: int
    drift_domain: DriftDomain = "live_telemetry_vs_10yr_climatology"
    row_count: int
    rows: list[ClimateTelemetryRow]


class MandiTelemetryRow(BaseModel):
    market_date: str
    district: str
    state: str | None = None
    market: str | None = None
    commodity: str
    variety: str | None = None
    min_price: float | None = None
    max_price: float | None = None
    modal_price: float | None = None


class MandiTelemetryData(BaseModel):
    district: str
    commodity: str | None = None
    drift_domain: DriftDomain = "live_telemetry_vs_10yr_climatology"
    row_count: int
    rows: list[MandiTelemetryRow]


# ---------------------------------------------------------------------------
# Shock & Stress
# ---------------------------------------------------------------------------
class ShockVectorInput(BaseModel):
    rainfall_shock_pct: float = Field(default=0.0, ge=-60.0, le=40.0)
    temp_shock_c: float = Field(default=0.0, ge=-2.0, le=6.0)
    price_shock_pct: float = Field(default=0.0, ge=-50.0, le=30.0)
    soil_moisture_shock_pct: float = Field(default=0.0, ge=-50.0, le=30.0)
    lgd_pct: float = Field(default=45.0, ge=10.0, le=90.0)
    pd_cutoff: float = Field(default=0.20, gt=0.0, lt=1.0)
    rho: float = Field(default=0.15, ge=0.0, le=0.95)


class ScenarioOrShockRequest(BaseModel):
    scenario_id: str | None = None
    shock: ShockVectorInput | None = None


class FeatureDriftOut(BaseModel):
    feature: str
    psi: float
    status: DriftStatus
    ks_stat: float
    ks_pvalue: float
    wasserstein_norm: float
    bin_edges: list[float]
    p_bins: list[float]
    q_bins: list[float]
    psi_bins: list[float]


class DriftData(BaseModel):
    drift_domain: DriftDomain = "stressed_vs_baseline_cohort"
    scenario_id: str | None = None
    worst_status: DriftStatus
    max_psi: float
    features: list[FeatureDriftOut]


class StressTestData(BaseModel):
    scenario_id: str | None = None
    shock: ShockVectorInput
    drift_domain: DriftDomain = "stressed_vs_baseline_cohort"
    unit: Literal["normalized_exposure_units"] = "normalized_exposure_units"
    mean_pd_baseline: float
    mean_pd_stressed: float
    approval_rate_baseline: float
    approval_rate_stressed: float
    baseline_el: float
    climate_delta: float
    price_delta: float
    lgd_delta: float
    stressed_el: float
    var_95: float
    var_99: float
    es_95: float
    loss_hist_edges: list[float]
    loss_hist_counts: list[int]
    worst_drift_status: DriftStatus
    max_psi: float
    drift_features: list[FeatureDriftOut]
    inversion_warning: bool
    inversion_note: str | None = None


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------
class ReliabilityBinOut(BaseModel):
    bin_low: float
    bin_high: float
    mean_pred: float
    empirical_rate: float
    count: int


class CalibrationData(BaseModel):
    brier_score: float
    brier_skill_score: float
    log_loss: float
    ece_10: float
    observed_rate: float
    expected_rate: float
    oe_ratio: float
    reliability_bins: list[ReliabilityBinOut]


# ---------------------------------------------------------------------------
# OOD
# ---------------------------------------------------------------------------
class OODPoint(BaseModel):
    x: float
    y: float
    distance: float
    is_ood: bool


class OODCheckData(BaseModel):
    scenario_id: str | None = None
    threshold: float
    ood_rate: float
    n_total: int
    n_ood: int
    baseline_ring: list[OODPoint]
    queried_points: list[OODPoint]


# ---------------------------------------------------------------------------
# SHAP Conformance
# ---------------------------------------------------------------------------
class FeatureRankShiftOut(BaseModel):
    feature: str
    baseline_mean_abs_shap: float
    stressed_mean_abs_shap: float
    baseline_rank: int
    stressed_rank: int
    rank_shift: int


class ShapConformanceData(BaseModel):
    scenario_id: str | None = None
    spearman_rho: float
    kendall_tau: float
    top5_jaccard: float
    baseline_top5: list[str]
    stressed_top5: list[str]
    rank_table: list[FeatureRankShiftOut]


# ---------------------------------------------------------------------------
# Recourse
# ---------------------------------------------------------------------------
class RecourseCandidate(BaseModel):
    profile_index: int
    baseline_pd: float
    region: str | None = None


class RecourseCandidatesData(BaseModel):
    pd_cutoff: float
    total_rejected: int
    candidates: list[RecourseCandidate]


class RecourseRequest(BaseModel):
    profile_index: int = Field(ge=0)
    pd_cutoff: float = Field(default=0.20, gt=0.0, lt=1.0)


class FeatureChangeOut(BaseModel):
    feature: str
    before: float
    after: float
    delta: float


class RecourseData(BaseModel):
    profile_index: int
    feasible: bool
    initial_pd: float
    achieved_pd: float
    pd_cutoff: float
    total_cost: float
    changes: list[FeatureChangeOut]
    before: dict[str, float]
    after: dict[str, float]


# ---------------------------------------------------------------------------
# Benchmarks & Runs
# ---------------------------------------------------------------------------
class BenchmarkFileInfo(BaseModel):
    filename: str
    format: Literal["csv", "json"]
    size_bytes: int


class BenchmarksData(BaseModel):
    files: list[BenchmarkFileInfo]
    selected_file: str | None = None
    content: Any = None


class RiskRunSummary(BaseModel):
    run_id: str
    created_at: str
    source: str
    model_version: str
    data_boundary: str
    input_sha256: str


class RiskRunDetail(RiskRunSummary):
    payload: dict[str, Any]


# ---------------------------------------------------------------------------
# Audit Export
# ---------------------------------------------------------------------------
class AuditExportRequest(BaseModel):
    run_id: str | None = None
    scenario_id: str | None = None
    district: str = "Lucknow"
    shock: ShockVectorInput | None = None


class AuditExportData(BaseModel):
    run_id: str
    filename: str
    verdict: str
    markdown: str
