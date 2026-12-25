import type { StressTestData, RiskRunDetail } from '../api/types'
import type { Result } from '../api/client'

function numbers(value: unknown): value is number[] {
  return Array.isArray(value) && value.every(Number.isFinite)
}
// Run payloads are untyped dictionaries. Reject incompatible historical records
// before passing them to the stress controls and chart components.
export function isStressPayload(
  p: Record<string, unknown>,
): p is Record<string, unknown> & StressTestData {
  const shock = p.shock
  return (
    !!shock &&
    typeof shock === 'object' &&
    [
      'rainfall_shock_pct',
      'temp_shock_c',
      'price_shock_pct',
      'soil_moisture_shock_pct',
      'lgd_pct',
      'pd_cutoff',
      'rho',
    ].every((k) => Number.isFinite((shock as Record<string, unknown>)[k])) &&
    [
      'mean_pd_baseline',
      'mean_pd_stressed',
      'approval_rate_baseline',
      'approval_rate_stressed',
      'baseline_el',
      'stressed_el',
      'climate_delta',
      'price_delta',
      'lgd_delta',
      'es_95',
      'var_95',
      'var_99',
      'max_psi',
    ].every((k) => Number.isFinite(p[k])) &&
    numbers(p.loss_hist_edges) &&
    numbers(p.loss_hist_counts) &&
    p.loss_hist_edges.length === p.loss_hist_counts.length + 1 &&
    (p.worst_drift_status === 'PASS' ||
      p.worst_drift_status === 'WATCH' ||
      p.worst_drift_status === 'BREACH') &&
    typeof p.inversion_warning === 'boolean' &&
    (p.inversion_note == null || typeof p.inversion_note === 'string') &&
    p.unit === 'normalized_exposure_units' &&
    p.drift_domain === 'stressed_vs_baseline_cohort' &&
    Array.isArray(p.drift_features) &&
    (p.scenario_id === null || typeof p.scenario_id === 'string')
  )
}
export function savedStress(
  run: Result<RiskRunDetail>,
): Result<StressTestData> {
  if (!isStressPayload(run.data.payload))
    throw new Error('This run does not contain a complete stress result.')
  return { ...run, data: run.data.payload }
}
