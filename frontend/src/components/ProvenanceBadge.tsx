import type { ProvenanceMeta } from '../api/types'
import type { ResponseMode } from '../api/client'
export function ProvenanceBadge({
  mode,
  meta,
  error,
}: {
  mode: ResponseMode
  meta?: ProvenanceMeta
  error?: string
}) {
  const detail = meta ? Object.values(meta).join(' · ') : error
  return (
    <span
      className="pill"
      data-mode={mode}
      title={detail}
      aria-label={[mode, detail].join(' ')}
    >
      <i />
      {mode}
    </span>
  )
}
