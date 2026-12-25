/**
 * Static export contract: each JSON file contains the original {meta,data}.
 * Preserve district case and filename extensions (e.g. foo.csv.json).
 * /replay/health.json
 * /replay/climate/{district}.json  (90 days)
 * /replay/mandi/{district}.json    (all commodities)
 * /replay/calibration.json
 * /replay/stress/{scenario_id}.json
 * /replay/drift/{scenario_id}.json
 * /replay/shap/{scenario_id}.json
 * /replay/ood/{scenario_id}.json
 * /replay/recourse_candidates.json (cutoff 0.20, limit 25)
 * /replay/recourse/{profile_index}.json (cutoff 0.20)
 * /replay/runs.json (limit 50, summaries only)
 * /replay/audit/{scenario_id}.json (Lucknow, preset only)
 * /replay/benchmarks/index.json
 * /replay/benchmarks/{filename}.json
 */
import type * as T from './types'

export type DataMode = 'LIVE' | 'REPLAY'
export type ResponseMode = DataMode | 'CACHED' | 'OFFLINE'
export type Result<TData> = T.ApiResponse<TData> & { mode: ResponseMode }
export const replayOnly = import.meta.env.VITE_REPLAY_ONLY === 'true'
const base = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/+$/, '')
const segment = encodeURIComponent

export class ApiError extends Error {
  readonly mode = 'OFFLINE'
  readonly status: number
  constructor(message: string, status = 0) {
    super(message)
    this.status = status
  }
}

export function createClient(mode: DataMode) {
  const replay = replayOnly || mode === 'REPLAY'
  async function request<D>(
    route: string,
    file: string | null,
    body?: object,
  ): Promise<Result<D>> {
    if (replay && !file)
      throw new ApiError('This request has no static replay. Use Live mode.')
    const url = replay ? '/replay/' + file + '.json' : base + '/api/v1/' + route
    const init: RequestInit =
      replay || !body
        ? {}
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
          }
    try {
      const res = await fetch(url, init)
      const value = await res.json().catch(() => null)
      if (!res.ok)
        throw new ApiError(
          typeof value?.detail === 'string'
            ? value.detail
            : 'HTTP ' +
                res.status +
                ' · ' +
                JSON.stringify(value?.detail ?? url),
          res.status,
        )
      const meta = value?.meta
      if (
        !meta ||
        typeof meta.is_cached !== 'boolean' ||
        typeof meta.source !== 'string' ||
        typeof meta.run_id !== 'string' ||
        typeof meta.input_sha256 !== 'string' ||
        value.data == null
      )
        throw new ApiError('Invalid API envelope at ' + url, res.status)
      return {
        meta,
        data: value.data,
        mode: replay
          ? 'REPLAY'
          : meta.source.startsWith('degraded_empty')
            ? 'OFFLINE'
            : meta.is_cached
              ? 'CACHED'
              : 'LIVE',
      }
    } catch (error) {
      if (error instanceof ApiError) throw error
      throw new ApiError('Could not reach ' + url + ' · ' + String(error))
    }
  }
  function scenario<D>(route: string, folder: string) {
    return (body: T.ScenarioOrShockRequest = {}) =>
      request<D>(
        route,
        body.shock
          ? null
          : folder + '/' + segment(body.scenario_id ?? 'baseline'),
        body,
      )
  }
  return {
    health: () => request<T.HealthData>('health', 'health'),
    climate: (district: string, windowDays = 90) =>
      request<T.ClimateTelemetryData>(
        'telemetry/climate?district=' +
          segment(district) +
          '&window_days=' +
          windowDays,
        windowDays === 90 ? 'climate/' + segment(district) : null,
      ),
    mandi: (district: string, commodity = '') =>
      request<T.MandiTelemetryData>(
        'telemetry/mandi?district=' +
          segment(district) +
          '&commodity=' +
          segment(commodity),
        commodity ? null : 'mandi/' + segment(district),
      ),
    calibration: () => request<T.CalibrationData>('calibration', 'calibration'),
    stress: scenario<T.StressTestData>('stress/run', 'stress'),
    drift: scenario<T.DriftData>('drift', 'drift'),
    shap: scenario<T.ShapConformanceData>('shap/conformance', 'shap'),
    ood: scenario<T.OODCheckData>('ood/check', 'ood'),
    recourseCandidates: (pdCutoff = 0.2, limit = 25) =>
      request<T.RecourseCandidatesData>(
        'recourse/candidates?pd_cutoff=' + pdCutoff + '&limit=' + limit,
        pdCutoff === 0.2 && limit === 25 ? 'recourse_candidates' : null,
      ),
    recourse: (body: T.RecourseRequest) =>
      request<T.RecourseData>(
        'recourse',
        (body.pd_cutoff ?? 0.2) === 0.2
          ? 'recourse/' + body.profile_index
          : null,
        body,
      ),
    runs: (limit = 50) =>
      request<T.RiskRunSummary[]>(
        'runs?limit=' + limit,
        limit === 50 ? 'runs' : null,
      ),
    run: (id: string) => request<T.RiskRunDetail>('runs/' + segment(id), null),
    auditExport: (body: T.AuditExportRequest) =>
      request<T.AuditExportData>(
        'audit/export',
        body.shock ||
          body.run_id != null ||
          (body.district ?? 'Lucknow') !== 'Lucknow'
          ? null
          : 'audit/' + segment(body.scenario_id ?? 'baseline'),
        body,
      ),
    benchmarks: (file?: string) =>
      request<T.BenchmarksData>(
        file ? 'benchmarks?file=' + segment(file) : 'benchmarks',
        'benchmarks/' + (file ? segment(file) : 'index'),
      ),
  }
}
