import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useWorkbench } from '../context/workbench'
import { current } from '../lib/telemetry'
import { BenchmarkChart } from './charts/BenchmarkChart'
import { ProvenanceBadge } from './ProvenanceBadge'

type Row = Record<string, unknown>
function cell(x: unknown) {
  return x == null ? '—' : typeof x === 'object' ? JSON.stringify(x) : String(x)
}
function ArchiveTable({ rows }: { rows: Row[] }) {
  const [sort, setSort] = useState({ column: '', direction: 1 })
  const columns = useMemo(
    () => [...new Set(rows.flatMap((row) => Object.keys(row)))],
    [rows],
  )
  const sorted = useMemo(() => {
    if (!sort.column) return rows
    return [...rows].sort((a, b) => {
      const x = a[sort.column],
        y = b[sort.column]
      return (
        sort.direction *
        (typeof x === 'number' && typeof y === 'number'
          ? x - y
          : cell(x).localeCompare(cell(y), undefined, { numeric: true }))
      )
    })
  }, [rows, sort])
  const [page, go] = useState(0)
  const size = 100
  return (
    <>
      <div className="heading">
        <code>
          {rows.length.toLocaleString('en-US')} rows · {columns.length} columns
        </code>
        {rows.length > size && (
          <div className="cluster">
            <button disabled={!page} onClick={() => go(page - 1)}>
              Previous
            </button>
            <code>
              {page + 1} / {Math.ceil(rows.length / size)}
            </code>
            <button
              disabled={(page + 1) * size >= rows.length}
              onClick={() => go(page + 1)}
            >
              Next
            </button>
          </div>
        )}
      </div>
      <div className="audit-table">
        <table>
          <thead>
            <tr>
              {columns.map((k) => (
                <th
                  key={k}
                  aria-sort={
                    sort.column !== k
                      ? 'none'
                      : sort.direction === 1
                        ? 'ascending'
                        : 'descending'
                  }
                >
                  <button
                    onClick={() => {
                      setSort({
                        column: k,
                        direction: sort.column === k ? -sort.direction : 1,
                      })
                      go(0)
                    }}
                  >
                    {k}
                    {sort.column === k
                      ? sort.direction === 1
                        ? ' ↑'
                        : ' ↓'
                      : ''}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.slice(page * size, (page + 1) * size).map((row, i) => (
              <tr key={i}>
                {columns.map((k) => (
                  <td key={k}>{Object.hasOwn(row, k) ? cell(row[k]) : '—'}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
function FileContent({ file, content }: { file: string; content: unknown }) {
  if (
    Array.isArray(content) &&
    content.length &&
    content.every(
      (row) => row && typeof row === 'object' && !Array.isArray(row),
    )
  ) {
    return (
      <>
        <BenchmarkChart file={file} rows={content} />
        <ArchiveTable rows={content} />
      </>
    )
  }
  return <pre className="json-view">{JSON.stringify(content, null, 2)}</pre>
}
export function PaperBenchmarks() {
  const { api, dataMode } = useWorkbench()
  const index = useQuery({
    queryKey: ['benchmarks', dataMode],
    queryFn: () => api.benchmarks(),
  })
  const files = current(index)?.data.files ?? []
  const [selection, pick] = useState('')
  const [filter, search] = useState('')
  const file =
    selection ||
    files.find((f) => f.filename === 'benchmark_oot.csv')?.filename ||
    files[0]?.filename
  const query = useQuery({
    queryKey: ['benchmarks', dataMode, file],
    queryFn: () => api.benchmarks(file),
    enabled: !!file,
  })
  const result = current(query)
  return (
    <>
      <p className="note archive-caption">
        Precomputed artifacts archived from AgroScore_Research_Paper (synthetic
        benchmark, Zenodo DOI 10.5281/zenodo.25302834).
      </p>
      <div className="archive-layout">
        <section className="panel files">
          <div className="heading">
            <h2>Paper archive</h2>
            <code>{files.length}</code>
          </div>
          <input
            type="search"
            aria-label="Filter files"
            placeholder="Filter files…"
            value={filter}
            onChange={(e) => search(e.target.value)}
          />
          <div>
            {files
              .filter((f) =>
                f.filename.toLowerCase().includes(filter.toLowerCase()),
              )
              .map((f) => (
                <button
                  key={f.filename}
                  title={f.size_bytes + ' bytes'}
                  aria-pressed={file === f.filename}
                  onClick={() => pick(f.filename)}
                >
                  {f.filename}
                </button>
              ))}
          </div>
          {index.error && (
            <button className="action" onClick={() => void index.refetch()}>
              Retry index
            </button>
          )}
        </section>
        <section className="panel archive-content">
          <div className="heading">
            <h2 className="metric">{file ?? 'Archive'}</h2>
            {result && (
              <ProvenanceBadge meta={result.meta} mode={result.mode} />
            )}
          </div>
          {result && result.data.selected_file === file ? (
            <FileContent key={file} file={file} content={result.data.content} />
          ) : (
            <div className="empty">
              {index.error?.message ??
                query.error?.message ??
                (result
                  ? 'Returned filename differs from selection.'
                  : index.isSuccess && !files.length
                    ? 'No files returned.'
                    : 'Reading archive…')}
              {query.error && (
                <button onClick={() => void query.refetch()}>Retry file</button>
              )}
            </div>
          )}
        </section>
      </div>
    </>
  )
}
