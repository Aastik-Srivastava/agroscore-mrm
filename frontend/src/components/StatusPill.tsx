import type { DriftStatus } from '../api/types'
export function StatusPill({ status }: { status: DriftStatus }) {
  return (
    <span className="pill" data-status={status}>
      <i />
      {status}
    </span>
  )
}
