export type DriftDomain =
  'live_telemetry_vs_10yr_climatology' | 'stressed_vs_baseline_cohort'
export type DriftStatus = 'PASS' | 'WATCH' | 'BREACH'

export interface ProvenanceMeta {
  run_id: string
  source: string
  fetched_at: string
  is_cached: boolean
  fallback_reason: string | null
  input_sha256: string
  model_version: string
  data_boundary: string
}

export interface ApiResponse<T> {
  meta: ProvenanceMeta
  data: T
}

export interface ErrorResponse {
  detail: string
  status_code: number
  error_type: string
}

export interface HealthData {
  service: string
  status: string
  duckdb_status: string
  manifest_sha256: string
  model_version: string
  snapshots: Record<
    'open_meteo_5dist' | 'open_meteo_baseline_5dist' | 'agmarknet_5dist',
    boolean
  >
}

export interface ClimateTelemetryRow {
  date: string
  district: string
  temp_mean_c: number | null
  precip_mm: number | null
  et0_mm: number | null
  soil_moisture_m3: number | null
  temp_mean_c_z: number | null
  precip_mm_z: number | null
  et0_mm_z: number | null
  soil_moisture_m3_z: number | null
  p10: number | null
  p90: number | null
  source_layer: string | null
}

export interface ClimateTelemetryData {
  district: string
  window_days: number
  drift_domain: DriftDomain
  row_count: number
  rows: ClimateTelemetryRow[]
}

export interface MandiTelemetryRow {
  market_date: string
  district: string
  state: string | null
  market: string | null
  commodity: string
  variety: string | null
  min_price: number | null
  max_price: number | null
  modal_price: number | null
}

export interface MandiTelemetryData {
  district: string
  commodity: string | null
  drift_domain: DriftDomain
  row_count: number
  rows: MandiTelemetryRow[]
}

export interface ShockVectorInput {
  rainfall_shock_pct?: number
  temp_shock_c?: number
  price_shock_pct?: number
  soil_moisture_shock_pct?: number
  lgd_pct?: number
  pd_cutoff?: number
  rho?: number
}

export interface ScenarioOrShockRequest {
  scenario_id?: string | null
  shock?: ShockVectorInput | null
}

export interface FeatureDriftOut {
  feature: string
  psi: number
  status: DriftStatus
  ks_stat: number
  ks_pvalue: number
  wasserstein_norm: number
  bin_edges: number[]
  p_bins: number[]
  q_bins: number[]
  psi_bins: number[]
}

export interface DriftData {
  drift_domain: DriftDomain
  scenario_id: string | null
  worst_status: DriftStatus
  max_psi: number
  features: FeatureDriftOut[]
}

export interface StressTestData {
  scenario_id: string | null
  shock: Required<ShockVectorInput>
  drift_domain: DriftDomain
  unit: 'normalized_exposure_units'
  mean_pd_baseline: number
  mean_pd_stressed: number
  approval_rate_baseline: number
  approval_rate_stressed: number
  baseline_el: number
  climate_delta: number
  price_delta: number
  lgd_delta: number
  stressed_el: number
  var_95: number
  var_99: number
  es_95: number
  loss_hist_edges: number[]
  loss_hist_counts: number[]
  worst_drift_status: DriftStatus
  max_psi: number
  drift_features: FeatureDriftOut[]
  inversion_warning: boolean
  inversion_note: string | null
}

export interface ReliabilityBinOut {
  bin_low: number
  bin_high: number
  mean_pred: number
  empirical_rate: number
  count: number
}

export interface CalibrationData {
  brier_score: number
  brier_skill_score: number
  log_loss: number
  ece_10: number
  observed_rate: number
  expected_rate: number
  oe_ratio: number
  reliability_bins: ReliabilityBinOut[]
}

export interface OODPoint {
  x: number
  y: number
  distance: number
  is_ood: boolean
}

export interface OODCheckData {
  scenario_id: string | null
  threshold: number
  ood_rate: number
  n_total: number
  n_ood: number
  baseline_ring: OODPoint[]
  queried_points: OODPoint[]
}

export interface FeatureRankShiftOut {
  feature: string
  baseline_mean_abs_shap: number
  stressed_mean_abs_shap: number
  baseline_rank: number
  stressed_rank: number
  rank_shift: number
}

export interface ShapConformanceData {
  scenario_id: string | null
  spearman_rho: number
  kendall_tau: number
  top5_jaccard: number
  baseline_top5: string[]
  stressed_top5: string[]
  rank_table: FeatureRankShiftOut[]
}

export interface RecourseCandidate {
  profile_index: number
  baseline_pd: number
  region: string | null
}

export interface RecourseCandidatesData {
  pd_cutoff: number
  total_rejected: number
  candidates: RecourseCandidate[]
}

export interface RecourseRequest {
  profile_index: number
  pd_cutoff?: number
}

export interface FeatureChangeOut {
  feature: string
  before: number
  after: number
  delta: number
}

export interface RecourseData {
  profile_index: number
  feasible: boolean
  initial_pd: number
  achieved_pd: number
  pd_cutoff: number
  total_cost: number
  changes: FeatureChangeOut[]
  before: Record<string, number>
  after: Record<string, number>
}

export interface BenchmarkFileInfo {
  filename: string
  format: 'csv' | 'json'
  size_bytes: number
}

export interface BenchmarksData {
  files: BenchmarkFileInfo[]
  selected_file: string | null
  content: unknown
}

export interface RiskRunSummary {
  run_id: string
  created_at: string
  source: string
  model_version: string
  data_boundary: string
  input_sha256: string
}

export interface RiskRunDetail extends RiskRunSummary {
  payload: Record<string, unknown>
}

export interface AuditExportRequest {
  run_id?: string | null
  scenario_id?: string | null
  district?: string
  shock?: ShockVectorInput | null
}

export interface AuditExportData {
  run_id: string
  filename: string
  verdict: string
  markdown: string
}
