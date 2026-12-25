import { createContext, useContext } from 'react'
import type { DataMode, createClient } from '../api/client'
export const districts = [
  'Lucknow',
  'Ludhiana',
  'Nashik',
  'Sehore',
  'Davanagere',
] as const
export const scenarios = {
  baseline: 'Baseline',
  el_nino_2023: 'El Niño 2023',
  severe_drought: 'Severe drought',
  price_crash: 'Price crash',
  stagflation: 'Stagflation',
}
export const views = {
  overview: 'Overview',
  drift: 'Drift & Telemetry',
  stress: 'Stress Lab',
  integrity: 'Model Integrity',
  audit: 'Audit & Benchmarks',
}
export type View = keyof typeof views
export type District = (typeof districts)[number]
export type Scenario = keyof typeof scenarios
export type Theme = 'light' | 'dark'
interface Workbench {
  district: District
  setDistrict: (district: District) => void
  scenarioId: Scenario
  setScenarioId: (scenario: Scenario) => void
  dataMode: DataMode
  setDataMode: (mode: DataMode) => void
  theme: Theme
  toggleTheme: () => void
  activeView: View
  setActiveView: (view: View) => void
  activeReplayRunId: string | null
  setActiveReplayRunId: (id: string | null) => void
  commandPaletteOpen: boolean
  setCommandPaletteOpen: (open: boolean) => void
  api: ReturnType<typeof createClient>
}
export const WorkbenchContext = createContext<Workbench | null>(null)
export function useWorkbench() {
  const value = useContext(WorkbenchContext)
  if (!value) throw new Error('WorkbenchProvider is missing')
  return value
}
