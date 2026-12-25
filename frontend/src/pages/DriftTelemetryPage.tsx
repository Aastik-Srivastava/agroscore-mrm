import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { scenarios, useWorkbench } from '../context/workbench'
import type { Scenario } from '../context/workbench'
import { current, num } from '../lib/telemetry'
import { StatusPill } from '../components/StatusPill'
import { ProvenanceBadge } from '../components/ProvenanceBadge'
import { ClimateChart, MandiChart } from '../components/charts/TelemetryCharts'
import { DriftDetail } from '../components/charts/DriftDetail'

const columns = {
  feature: 'Feature',
  psi: 'PSI',
  ks_stat: 'KS D-Stat',
  ks_pvalue: 'p-value',
  wasserstein_norm: 'Wasserstein / IQR',
  status: 'Status',
}
type Key = keyof typeof columns
const severity = { PASS: 0, WATCH: 1, BREACH: 2 }
function CohortDrift() {
  const { scenarioId, setScenarioId, api, dataMode } = useWorkbench()
  const query = useQuery({
    queryKey: ['drift', dataMode, scenarioId],
    queryFn: () => api.drift({ scenario_id: scenarioId }),
  })
  const result = current(query)
  const [key, sort] = useState<Key>('psi')
  const [descending, reverse] = useState(true)
  const [selection, select] = useState('')
  const features = [...(result?.data.features ?? [])].sort((a, b) => {
    const order =
      key === 'feature'
        ? a.feature.localeCompare(b.feature)
        : key === 'status'
          ? severity[a.status] - severity[b.status]
          : a[key] - b[key]
    return descending ? -order : order
  })
  const selected = features.find((f) => f.feature === selection) ?? features[0]
  return (
    <>
      <div className="heading cohort-actions">
        <div className="tabs">
          {(Object.keys(scenarios) as Scenario[]).map((id) => (
            <button
              key={id}
              aria-pressed={scenarioId === id}
              onClick={() => setScenarioId(id)}
            >
              {scenarios[id]}
            </button>
          ))}
        </div>
        {result && <ProvenanceBadge mode={result.mode} meta={result.meta} />}
      </div>
      {selected ? (
        <div className="master">
          <section className="panel feature-list">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    {(Object.keys(columns) as Key[]).map((k) => (
                      <th
                        key={k}
                        aria-sort={
                          key === k
                            ? descending
                              ? 'descending'
                              : 'ascending'
                            : 'none'
                        }
                      >
                        <button
                          onClick={() => {
                            sort(k)
                            reverse(key === k ? !descending : k !== 'feature')
                          }}
                        >
                          {columns[k]}{' '}
                          {key === k ? (descending ? '↓' : '↑') : ''}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {features.map((f) => (
                    <tr
                      key={f.feature}
                      data-selected={f === selected}
                      onClick={() => select(f.feature)}
                    >
                      <td>
                        <button
                          aria-pressed={f === selected}
                          onClick={() => select(f.feature)}
                        >
                          {f.feature}
                        </button>
                      </td>
                      <td>{num(f.psi, 4)}</td>
                      <td>{num(f.ks_stat, 4)}</td>
                      <td>
                        {f.ks_pvalue > 0 && f.ks_pvalue < 0.0001
                          ? f.ks_pvalue.toExponential(2)
                          : num(f.ks_pvalue, 4)}
                      </td>
                      <td>{num(f.wasserstein_norm, 4)}</td>
                      <td>
                        <StatusPill status={f.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <DriftDetail feature={selected} />
        </div>
      ) : (
        <div className="panel empty">
          {query.error?.message ??
            (result
              ? 'No feature distributions returned.'
              : 'Loading cohort drift…')}
          {query.error && (
            <button onClick={() => void query.refetch()}>
              Retry cohort drift
            </button>
          )}
        </div>
      )}
    </>
  )
}
export function DriftTelemetryPage() {
  return (
    <>
      <div className="domain">
        <span className="eyebrow">A · Physical units</span>
        <h2>
          Live telemetry vs 10-year climatology <time>2015–2024</time>
        </h2>
      </div>
      <ClimateChart />
      <MandiChart />
      <div className="domain">
        <span className="eyebrow">B · Paper units</span>
        <h2>Cohort feature drift</h2>
        <code>stressed_vs_baseline_cohort</code>
      </div>
      <CohortDrift />
    </>
  )
}
