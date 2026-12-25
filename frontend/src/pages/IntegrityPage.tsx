import { useState } from 'react'
import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import type { Result } from '../api/client'
import type { RecourseCandidatesData } from '../api/types'
import { useWorkbench } from '../context/workbench'
import { current, pct } from '../lib/telemetry'
import { ScenarioBar } from '../components/ScenarioBar'
import { RecourseDrawer } from '../components/RecourseDrawer'
import { ProvenanceBadge } from '../components/ProvenanceBadge'
import {
  Calibration,
  OODDiagnostics,
  RankAudit,
} from '../components/charts/IntegrityCharts'

function Panel<T>({
  title,
  query,
  children,
  controls,
}: {
  title: string
  query: UseQueryResult<Result<T>>
  children: (data: T) => ReactNode
  controls?: ReactNode
}) {
  const result = current(query)
  return (
    <section className="panel">
      <div className="heading">
        <h2>{title}</h2>
        {result && <ProvenanceBadge mode={result.mode} meta={result.meta} />}
      </div>
      {controls}
      {result ? (
        children(result.data)
      ) : (
        <div className="empty">
          {query.error ? (
            <>
              {query.error.message}
              <button onClick={() => void query.refetch()}>Retry</button>
            </>
          ) : (
            'Loading diagnostics…'
          )}
        </div>
      )}
    </section>
  )
}
function Candidates({ data }: { data: RecourseCandidatesData }) {
  const [index, select] = useState<number | null>(null)
  return (
    <>
      <p className="note">
        Showing <code>{data.candidates.length}</code> of{' '}
        <code>{data.total_rejected}</code> rejected profiles at a{' '}
        <code>{pct(data.pd_cutoff)}</code> PD cutoff. Select a profile for
        recourse.
      </p>
      {data.candidates.length ? (
        <div className="candidate-scroll">
          <table>
            <thead>
              <tr>
                <th>profile_index</th>
                <th>baseline_pd</th>
                <th>region</th>
              </tr>
            </thead>
            <tbody>
              {data.candidates.map((c) => (
                <tr
                  key={c.profile_index}
                  onClick={() => select(c.profile_index)}
                >
                  <td>
                    <button
                      onClick={() => select(c.profile_index)}
                      aria-haspopup="dialog"
                    >
                      {c.profile_index}
                    </button>
                  </td>
                  <td>{pct(c.baseline_pd)}</td>
                  <td>{c.region ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">No candidates returned at this cutoff.</p>
      )}
      {index != null && (
        <RecourseDrawer
          index={index}
          cutoff={data.pd_cutoff}
          close={() => select(null)}
        />
      )}
    </>
  )
}
export function IntegrityPage() {
  const { api, dataMode, scenarioId } = useWorkbench()
  const body = { scenario_id: scenarioId }
  const calibration = useQuery({
    queryKey: ['calibration', dataMode],
    queryFn: api.calibration,
  })
  const ood = useQuery({
    queryKey: ['ood', dataMode, scenarioId],
    queryFn: () => api.ood(body),
  })
  const shap = useQuery({
    queryKey: ['shap', dataMode, scenarioId],
    queryFn: () => api.shap(body),
  })
  const candidates = useQuery({
    queryKey: ['recourseCandidates', dataMode],
    queryFn: () => api.recourseCandidates(),
  })
  return (
    <div className="integrity">
      <Panel title="A · Calibration reliability" query={calibration}>
        {(data) => <Calibration data={data} />}
      </Panel>
      <Panel
        title="B · Ledoit-Wolf Mahalanobis diagnostics"
        query={ood}
        controls={<ScenarioBar />}
      >
        {(data) => <OODDiagnostics data={data} />}
      </Panel>
      <Panel title="C · SHAP rank stability" query={shap}>
        {(data) => <RankAudit data={data} />}
      </Panel>
      <Panel title="D · Counterfactual recourse" query={candidates}>
        {(data) => <Candidates data={data} />}
      </Panel>
    </div>
  )
}
