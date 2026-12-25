import { useQuery } from '@tanstack/react-query'
import type { DriftStatus, StressTestData } from '../api/types'
import { KpiCard } from '../components/KpiCard'
import { StatusPill } from '../components/StatusPill'
import { AnomalyMatrix } from '../components/charts/AnomalyMatrix'
import { scenarios, useWorkbench } from '../context/workbench'
import { manifest } from '../lib/reference'
import { current, num, ordered, pct, useMandi } from '../lib/telemetry'

function FeedLedger() {
  const { api, dataMode, district } = useWorkbench()
  const health = current(
    useQuery({ queryKey: ['health', dataMode], queryFn: api.health }),
  )?.data
  const climate = current(
    useQuery({
      queryKey: ['climate', dataMode, district],
      queryFn: () => api.climate(district),
    }),
  )
  const mandi = useMandi()
  const prices = current(mandi)
  const rows = ordered(climate?.data.rows)
  const hash = health?.manifest_sha256 ?? manifest.sha256
  const snapshot = (key: keyof NonNullable<typeof health>['snapshots']) => {
    const exists = health?.snapshots[key]
    return (
      <div className="heading">
        <code>{key}</code>
        <span
          className="pill"
          data-status={exists == null ? undefined : exists ? 'PASS' : 'WATCH'}
        >
          <i />
          {exists == null ? 'Unknown' : exists ? 'Present' : 'Missing'}
        </span>
      </div>
    )
  }
  return (
    <section className="panel ledger">
      <h2>Feed health & governance</h2>
      <div>
        {snapshot('open_meteo_5dist')}
        <p>
          {district} ·{' '}
          <time>
            {rows.length
              ? rows[0].date + ' – ' + rows.at(-1)!.date
              : 'Dates unavailable'}
          </time>
        </p>
        <p>
          Daily soil moisture ·{' '}
          <span className="metric">
            {rows.filter((r) => r.soil_moisture_m3 != null).length} /{' '}
            {rows.length}
          </span>{' '}
          returned days
        </p>
      </div>
      <div>
        {snapshot('open_meteo_baseline_5dist')}
        <p>
          Climatology · <time>2015-01-01 – 2024-12-31</time>
        </p>
        <p>Reference period · actual coverage unreported</p>
      </div>
      <div>
        {snapshot('agmarknet_5dist')}
        <p>
          {district} ·{' '}
          {prices?.data.rows.length ? (
            <span className="metric">
              {prices.data.row_count} quotes · {prices.mode}
            </span>
          ) : mandi.isPending ? (
            'Checking…'
          ) : prices?.mode === 'REPLAY' ? (
            'No live quotes bundled · Agmarknet snapshot unavailable'
          ) : (
            prices?.meta.fallback_reason ??
            (mandi.error
              ? 'Feed unavailable'
              : 'Quotes unavailable')
          )}
        </p>
      </div>
      <div>
        <div className="heading">
          <b>Model manifest</b>
          <code title={hash} className="pill">
            {health ? 'API' : 'File'} SHA-256 · {hash.slice(0, 10)}…
          </code>
        </div>
        {health && hash !== manifest.sha256 && (
          <p>API checksum differs from bundled file.</p>
        )}
        <p className="metric">
          Git {manifest.git_sha} · seed={manifest.random_seed} ·{' '}
          {manifest.split_type}
        </p>
        <p className="metric">
          Train {pct(manifest.train_prevalence)} → test{' '}
          {pct(manifest.test_prevalence)}
        </p>
      </div>
    </section>
  )
}

// Local review policy. PSI classification is supplied by the engine.
function posture(s: StressTestData, ece: number, ood: number): DriftStatus {
  const highest = Math.max(ece, ood)
  if (s.worst_drift_status === 'BREACH' || highest >= 0.1) return 'BREACH'
  if (
    s.worst_drift_status === 'WATCH' ||
    highest >= 0.05 ||
    s.inversion_warning
  )
    return 'WATCH'
  return 'PASS'
}

export function OverviewPage() {
  const { api, scenarioId, dataMode } = useWorkbench()
  const body = { scenario_id: scenarioId }
  // The live stress POST persists a run. Reuse it across navigation and avoid automatic reruns.
  const stress = useQuery({
    queryKey: ['stress', dataMode, scenarioId],
    queryFn: () => api.stress(body),
    staleTime: Infinity,
    refetchOnReconnect: false,
  })
  const calibration = useQuery({
    queryKey: ['calibration', dataMode],
    queryFn: api.calibration,
  })
  const ood = useQuery({
    queryKey: ['ood', dataMode, scenarioId],
    queryFn: () => api.ood(body),
  })
  const s = current(stress)?.data,
    c = current(calibration)?.data,
    o = current(ood)?.data
  const complete =
    s &&
    c &&
    o &&
    [s.max_psi, c.ece_10, o.ood_rate].every(Number.isFinite) &&
    typeof s.inversion_warning === 'boolean' &&
    s.worst_drift_status
  const status = complete ? posture(s, c.ece_10, o.ood_rate) : null
  const gap = s ? (manifest.test_prevalence - s.mean_pd_baseline) * 100 : 0
  const queries = [stress, calibration, ood]
  const failed = queries.filter((q) => q.isError)
  return (
    <>
      <section className="ribbon" aria-live="polite">
        <div className="heading">
          <div className="cluster">
            <b>RBI MRM Guidance (2026) posture</b>
            {status ? (
              <StatusPill status={status} />
            ) : (
              <span className="pill">
                {queries.some((q) => q.isFetching) ? 'ASSESSING' : 'UNASSESSED'}
              </span>
            )}
            <span className="metric">
              OOD {pct(o?.ood_rate)} · Inversion{' '}
              {s ? (s.inversion_warning ? 'Yes' : 'No') : '—'}
            </span>
          </div>
          <div className="cluster">
            <a href="#stress">Stress Lab ↗</a>
            <a href="#audit">Audit Memo ↗</a>
          </div>
        </div>
        <details>
          <summary>Review rules & inputs</summary>
          <p>
            Local screen using the highest severity. Max PSI uses the engine
            status. ECE-10 or OOD at 5% triggers WATCH and at 10% triggers
            BREACH. An inversion triggers at least WATCH. PASS requires all four
            checks to clear.
          </p>
          {queries.map((q, i) => (
            <p key={i} className="metric">
              {['Stress', 'Calibration', 'OOD'][i]} ·{' '}
              {q.error?.message ??
                (q.isPlaceholderData || !q.data
                  ? 'Pending'
                  : q.data.mode + ' · ' + q.data.meta.run_id)}
            </p>
          ))}
        </details>
        {s?.inversion_warning && (
          <p>
            {s.inversion_note ?? 'Review the stress inversion before sign-off.'}
          </p>
        )}
        {!!failed.length && (
          <div className="cluster">
            <span>Missing inputs prevent a complete assessment.</span>
            <button onClick={() => failed.forEach((q) => void q.refetch())}>
              Retry inputs
            </button>
          </div>
        )}
      </section>
      <section className="kpis pulse">
        <KpiCard label="Portfolio Mean PD" value={pct(s?.mean_pd_stressed)}>
          <p>
            <code>{pct(s?.mean_pd_baseline)}</code> baseline → stressed
          </p>
          <p>
            OOT test prevalence <code>16.5%</code>
          </p>
          {s && (
            <p
              className="metric"
              title="Test prevalence minus baseline mean PD"
            >
              {num(Math.abs(gap))} pp{' '}
              {gap > 0
                ? 'under-prediction'
                : gap < 0
                  ? 'over-prediction'
                  : 'gap'}
            </p>
          )}
        </KpiCard>
        <KpiCard label="Max Feature PSI" value={num(s?.max_psi, 4)}>
          <div className="cluster">
            {s && <StatusPill status={s.worst_drift_status} />}
            <span>{scenarios[scenarioId]}</span>
          </div>
          {s && (
            <div
              className="meter"
              data-status={s.worst_drift_status}
              title="Engine severity"
            >
              <i />
              <i />
              <i />
            </div>
          )}
        </KpiCard>
        <KpiCard label="Calibration ECE-10" value={pct(c?.ece_10)}>
          <p>
            Brier score <code>{num(c?.brier_score, 4)}</code>
          </p>
          <p>
            O/E ratio <code>{num(c?.oe_ratio, 3)}</code>
          </p>
        </KpiCard>
        <KpiCard label="ES₉₅ Tail Loss" value={num(s?.es_95, 4)}>
          <p>
            VaR₉₉ <code>{num(s?.var_99, 4)}</code>
          </p>
          <p>
            <code>{s?.unit ?? 'normalized_exposure_units'}</code>
          </p>
        </KpiCard>
      </section>
      <div className="panels">
        <AnomalyMatrix />
        <FeedLedger />
      </div>
      <div className="boundary-strip">
        <code>synthetic_cohort_live_telemetry</code> · Credit outcomes use the
        synthetic paper cohort. Weather and mandi data come from external feeds
        and may be cached or replayed.
      </div>
    </>
  )
}
