import { AuditBenchmarksPage } from './pages/AuditBenchmarksPage'
import { StressLabPage } from './pages/StressLabPage'
import { IntegrityPage } from './pages/IntegrityPage'
import { ChevronDown, SlidersHorizontal } from 'lucide-react'
import { Layout } from './components/Layout'
import { OverviewPage } from './pages/OverviewPage'
import { DriftTelemetryPage } from './pages/DriftTelemetryPage'
import { scenarios, useWorkbench, views } from './context/workbench'
import type { Scenario } from './context/workbench'
const descriptions = {
  overview: 'Climate-aware credit risk and model governance',
  drift:
    'Compare district telemetry with climatology and track cohort drift separately.',
  stress: 'Evaluate credit losses under climate and price shocks.',
  integrity:
    'Review calibration, out-of-distribution checks and feature attribution.',
  audit: 'Inspect saved runs, paper benchmarks and RBI MRM Guidance (2026) memos.',
}
export default function App() {
  const w = useWorkbench()
  return (
    <Layout>
      <div className="page-heading">
        <div>
          <h1>
            {w.activeView === 'overview'
              ? 'Governance Pulse'
              : views[w.activeView]}
          </h1>
          <p>{descriptions[w.activeView]}</p>
        </div>
        {w.activeView === 'overview' && (
          <label className="preset">
            <SlidersHorizontal size={15} />
            Scenario
            <select
              aria-label="Scenario"
              value={w.scenarioId}
              onChange={(e) => w.setScenarioId(e.target.value as Scenario)}
            >
              {Object.entries(scenarios).map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            <ChevronDown size={13} />
          </label>
        )}
      </div>
      {w.activeView === 'overview' ? (
        <OverviewPage />
      ) : w.activeView === 'drift' ? (
        <DriftTelemetryPage />
      ) : w.activeView === 'stress' ? (
        <StressLabPage key={w.dataMode} />
      ) : w.activeView === 'integrity' ? (
        <IntegrityPage key={w.dataMode} />
      ) : (
        <AuditBenchmarksPage />
      )}
    </Layout>
  )
}
