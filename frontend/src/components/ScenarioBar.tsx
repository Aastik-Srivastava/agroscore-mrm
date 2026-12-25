import { useWorkbench } from '../context/workbench'
import type { Scenario } from '../context/workbench'
const labels = {
  baseline: 'Baseline',
  el_nino_2023: '2023 El Niño',
  severe_drought: 'Severe Drought',
  price_crash: 'Price Crash',
  stagflation: 'Stagflation',
}
export function ScenarioBar({
  custom = false,
  onSelect,
}: {
  custom?: boolean
  onSelect?: (s: Scenario) => void
}) {
  const w = useWorkbench()
  return (
    <div className="tabs" role="group" aria-label="Scenario presets">
      {(Object.keys(labels) as Scenario[]).map((id) => (
        <button
          key={id}
          aria-pressed={!custom && w.scenarioId === id}
          onClick={() => (onSelect ?? w.setScenarioId)(id)}
        >
          {labels[id]}
        </button>
      ))}
    </div>
  )
}
