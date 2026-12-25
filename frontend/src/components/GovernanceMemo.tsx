import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Download, Printer, RefreshCw } from 'lucide-react'
import type { AuditExportData, AuditExportRequest } from '../api/types'
import { useWorkbench } from '../context/workbench'
import { current, num } from '../lib/telemetry'
import { isStressPayload } from '../lib/savedRun'
import { MarkdownMemoViewer } from './MarkdownMemoViewer'
import { CopyButton } from './CopyButton'
import { ProvenanceBadge } from './ProvenanceBadge'

function download(m: AuditExportData) {
  const url = URL.createObjectURL(
    new Blob([m.markdown], { type: 'text/markdown;charset=utf-8' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = m.filename.replace(/[/\\]/g, '_')
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
function metric(value: unknown) {
  return typeof value === 'number' ? num(value, 5) : '—'
}

export function GovernanceMemo() {
  const w = useWorkbench()
  const live = w.dataMode === 'LIVE'
  const [selected, select] = useState<string | null>(
    live ? w.activeReplayRunId : null,
  )
  const list = useQuery({
    queryKey: ['runs', w.dataMode],
    queryFn: () => w.api.runs(),
    staleTime: 0,
  })
  const detail = useQuery({
    queryKey: ['run', w.dataMode, selected],
    queryFn: () => w.api.run(selected!),
    enabled: live && !!selected,
    staleTime: Infinity,
  })
  const runs = current(list)?.data
  const record = current(detail)?.data
  const payload = record?.run_id === selected ? record?.payload : undefined
  const memo = useMutation({
    mutationFn: (body: AuditExportRequest) => w.api.auditExport(body),
  })
  const output = memo.data?.data
  const canPreview = live || w.district === 'Lucknow'
  function generate(body: AuditExportRequest) {
    memo.mutate({ ...body, district: w.district })
  }
  return (
    <div className="audit-grid">
      <div className="history no-print">
        <section className="panel">
          <div className="heading">
            <h2>DuckDB run history</h2>
            <button
              className="action"
              disabled={list.isFetching}
              onClick={() => void list.refetch()}
            >
              <RefreshCw size={13} />
              Refresh
            </button>
          </div>
          {!live && (
            <p className="note">
              Static Replay includes summaries only. Live mode is required for
              individual run details and hydration.
            </p>
          )}
          {runs?.length ? (
            <div className="audit-table run-table">
              <table>
                <thead>
                  <tr>
                    <th>Run ID</th>
                    <th>Created</th>
                    <th>Source</th>
                    <th>Model version</th>
                    <th>Input SHA-256</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr
                      key={r.run_id}
                      data-active={selected === r.run_id}
                      onClick={() => {
                        if (live) {
                          select(r.run_id)
                          memo.reset()
                        }
                      }}
                    >
                      <td>
                        <button
                          disabled={!live}
                          aria-pressed={selected === r.run_id}
                        >
                          {r.run_id}
                        </button>
                      </td>
                      <td>
                        <time dateTime={r.created_at} title={r.created_at}>
                          {r.created_at.replace(
                            /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2}).*$/,
                            '$1\n$2',
                          )}
                        </time>
                      </td>
                      <td>{r.source}</td>
                      <td>{r.model_version}</td>
                      <td title={r.input_sha256}>
                        {r.input_sha256.slice(0, 10)}…
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="empty">
              {list.error?.message ??
                (runs
                  ? 'No persisted runs yet. Use a scenario below.'
                  : 'Reading run history…')}
            </p>
          )}
          {selected && (
            <div className="run-summary">
              <div className="heading">
                <code>{selected}</code>
                <span className="eyebrow">Selected run</span>
              </div>
              {payload ? (
                <>
                  <dl>
                    <div>
                      <dt>Scenario</dt>
                      <dd>
                        {typeof payload.scenario_id === 'string'
                          ? payload.scenario_id
                          : payload.scenario_id === null
                            ? 'Custom'
                            : '—'}
                      </dd>
                    </div>
                    <div>
                      <dt>Max PSI</dt>
                      <dd>{metric(payload.max_psi)}</dd>
                    </div>
                    <div>
                      <dt>Stressed EL</dt>
                      <dd>{metric(payload.stressed_el)}</dd>
                    </div>
                    <div>
                      <dt>Inversion</dt>
                      <dd>
                        <span
                          className="pill"
                          data-status={
                            payload.inversion_warning === true
                              ? 'BREACH'
                              : undefined
                          }
                        >
                          <i />
                          {typeof payload.inversion_warning === 'boolean'
                            ? payload.inversion_warning
                              ? 'Warning'
                              : 'None'
                            : 'Unknown'}
                        </span>
                      </dd>
                    </div>
                  </dl>
                  <div className="cluster">
                    <button
                      className="action solid"
                      disabled={memo.isPending}
                      onClick={() => generate({ run_id: selected })}
                    >
                      Generate RBI MRM Memo
                    </button>
                    <button
                      className="action"
                      disabled={!isStressPayload(payload)}
                      onClick={() => {
                        w.setActiveReplayRunId(selected)
                        w.setActiveView('stress')
                      }}
                    >
                      Hydrate in Stress Lab <ArrowUpRight size={13} />
                    </button>
                  </div>
                  {!isStressPayload(payload) && (
                    <p className="note">
                      Hydration requires a complete saved stress result.
                    </p>
                  )}
                </>
              ) : (
                <p className="note">
                  {detail.error?.message ??
                    (record
                      ? 'Unexpected run identifier'
                      : 'Retrieving run payload…')}
                </p>
              )}
            </div>
          )}
        </section>
        <section className="panel">
          <div className="heading">
            <h2>Scenario memo</h2>
            <span>{w.district}</span>
          </div>
          <div className="cluster">
            {(['severe_drought', 'el_nino_2023'] as const).map((id) => (
              <button
                key={id}
                className="action"
                disabled={memo.isPending || !canPreview}
                onClick={() => {
                  select(null)
                  generate({ scenario_id: id })
                }}
              >
                {id === 'severe_drought' ? 'Severe Drought' : '2023 El Niño'}
              </button>
            ))}
            {!live &&
              w.scenarioId !== 'severe_drought' &&
              w.scenarioId !== 'el_nino_2023' && (
                <button
                  className="action"
                  disabled={!canPreview || memo.isPending}
                  onClick={() => generate({ scenario_id: w.scenarioId })}
                >
                  {w.scenarioId}
                </button>
              )}
          </div>
          {!canPreview && (
            <p className="note">
              Only Lucknow memos are available in the replay export.{' '}
              <button
                className="action"
                onClick={() => w.setDistrict('Lucknow')}
              >
                Select Lucknow
              </button>
            </p>
          )}
        </section>
      </div>
      <section className="memo-panel panel">
        <div className="heading no-print">
          <h2>Governance memo</h2>
          {memo.data && (
            <ProvenanceBadge mode={memo.data.mode} meta={memo.data.meta} />
          )}
        </div>
        {output ? (
          <>
            <div className="cluster no-print">
              <CopyButton text={output.markdown} label="Copy Markdown" />
              <button className="action" onClick={() => download(output)}>
                <Download size={13} />
                Download .md
              </button>
              <button className="action" onClick={() => window.print()}>
                <Printer size={13} />
                Print / Save PDF
              </button>
            </div>
            <MarkdownMemoViewer
              markdown={output.markdown}
              runId={output.run_id}
              verdict={output.verdict}
            />
          </>
        ) : (
          <div className="empty" role="status">
            {memo.error?.message ??
              (memo.isPending
                ? 'Preparing committee memo…'
                : 'Select a saved run or generate a scenario memo to review the RBI MRM Guidance (2026) report.')}
          </div>
        )}
      </section>
    </div>
  )
}
