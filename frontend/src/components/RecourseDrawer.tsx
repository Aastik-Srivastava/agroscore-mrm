import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { LockKeyhole, X } from 'lucide-react'
import { useWorkbench } from '../context/workbench'
import { current, num, pct } from '../lib/telemetry'
import { ProvenanceBadge } from './ProvenanceBadge'

export function RecourseDrawer({
  index,
  cutoff,
  close,
}: {
  index: number
  cutoff: number
  close: () => void
}) {
  const { api, dataMode } = useWorkbench()
  const ref = useRef<HTMLDialogElement>(null)
  const query = useQuery({
    queryKey: ['recourse', dataMode, index, cutoff],
    queryFn: () => api.recourse({ profile_index: index, pd_cutoff: cutoff }),
    staleTime: 0,
  })
  const result = current(query)
  const r = result?.data
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label="Counterfactual recourse"
      className="drawer recourse"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <div className="sheet">
        <div className="heading">
          <span className="eyebrow">Counterfactual recourse</span>
          <button aria-label="Close recourse" onClick={close}>
            <X size={18} />
          </button>
        </div>
        <div className="heading">
          <h2>
            Profile <code>{index}</code>
          </h2>
          {result && <ProvenanceBadge mode={result.mode} meta={result.meta} />}
        </div>
        {query.error ? (
          <div className="empty">
            {query.error.message}
            <button onClick={() => void query.refetch()}>Retry</button>
          </div>
        ) : !r ? (
          <p>Calculating recourse…</p>
        ) : r.profile_index !== index ? (
          <p role="alert">Response profile does not match the selection.</p>
        ) : (
          <>
            <div className="pd-flow">
              <h3>Initial → achieved PD</h3>
              <strong className="metric">
                {pct(r.initial_pd)} → {pct(r.achieved_pd)}
              </strong>
              <div
                className="pd-track"
                aria-label="Probability scale from zero to one"
              >
                <i style={{ width: pct(r.initial_pd) }} />
                <i
                  style={{
                    width: pct(r.achieved_pd),
                    background: r.feasible
                      ? 'var(--color-pass)'
                      : 'var(--color-watch)',
                  }}
                />
                <b style={{ left: pct(r.pd_cutoff) }} />
              </div>
              <div className="heading">
                <span>
                  Cutoff <code>{pct(r.pd_cutoff)}</code>
                </span>
                <span>
                  Total cost <code>{num(r.total_cost, 4)}</code>
                </span>
              </div>
            </div>
            {!r.feasible && (
              <p className="unavailable" role="status">
                No feasible recourse found under the locked constraints.
                Returned changes do not constitute an approval path.
              </p>
            )}
            <h3>{r.feasible ? 'Feature changes' : 'Solver output'}</h3>
            {r.changes.length ? (
              <div className="overflow-x-auto">
                <table>
                  <thead>
                    <tr>
                      <th>Feature</th>
                      <th>Before</th>
                      <th>After</th>
                      <th>Delta</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.changes.map((change) => (
                      <tr key={change.feature}>
                        <td>{change.feature}</td>
                        <td>{num(change.before, 5)}</td>
                        <td>{num(change.after, 5)}</td>
                        <td>
                          {change.delta > 0 ? '+' : ''}
                          {num(change.delta, 5)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="note">No feature changes returned.</p>
            )}
            <div className="locked">
              <LockKeyhole size={15} />
              <p>
                Locked constraints · 20 immutable features. The engine
                recomputes <code>climate_debt_stress</code> jointly with its
                inputs.
              </p>
            </div>
            <details>
              <summary>Full before / after profile</summary>
              <div className="overflow-x-auto">
                <table>
                  <thead>
                    <tr>
                      <th>Feature</th>
                      <th>Before</th>
                      <th>After</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      ...new Set([
                        ...Object.keys(r.before),
                        ...Object.keys(r.after),
                      ]),
                    ].map((key) => (
                      <tr key={key}>
                        <td>{key}</td>
                        <td>{num(r.before[key], 5)}</td>
                        <td>{num(r.after[key], 5)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </>
        )}
      </div>
    </dialog>
  )
}
