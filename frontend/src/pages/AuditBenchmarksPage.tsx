import { useState } from 'react'
import { GovernanceMemo } from '../components/GovernanceMemo'
import { PaperBenchmarks } from '../components/PaperBenchmarks'
import { McpGuide } from '../components/McpGuide'
import { useWorkbench } from '../context/workbench'
export function AuditBenchmarksPage() {
  const [tab, choose] = useState(0)
  const { dataMode, district } = useWorkbench()
  return (
    <>
      <div
        className="audit-tabs no-print"
        role="group"
        aria-label="Audit sections"
      >
        {[
          'Governance Memo & Run Replay',
          'Paper Benchmarks',
          'MCP Server v2 Integration',
        ].map((name, i) => (
          <button key={name} aria-pressed={tab === i} onClick={() => choose(i)}>
            {name}
          </button>
        ))}
      </div>
      <div hidden={tab !== 0}>
        <GovernanceMemo key={dataMode + district} />
      </div>
      {tab === 1 && <PaperBenchmarks key={dataMode} />}
      {tab === 2 && <McpGuide />}
    </>
  )
}
