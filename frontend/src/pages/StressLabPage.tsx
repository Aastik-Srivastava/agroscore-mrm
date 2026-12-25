import { useEffect, useState } from 'react'
import {
  keepPreviousData,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { ArrowUpRight, Check, RotateCcw } from 'lucide-react'
import type { StressTestData } from '../api/types'
import { ScenarioBar } from '../components/ScenarioBar'
import { StressAnalytics } from '../components/charts/StressAnalytics'
import { useWorkbench } from '../context/workbench'
import type { Scenario } from '../context/workbench'
import { savedStress } from '../lib/savedRun'
import { num } from '../lib/telemetry'

type Shock = StressTestData['shock']
const defaults: Shock = {
  rainfall_shock_pct: 0,
  temp_shock_c: 0,
  price_shock_pct: 0,
  soil_moisture_shock_pct: 0,
  lgd_pct: 45,
  pd_cutoff: 0.2,
  rho: 0.15,
}
const controls = [
  ['rainfall_shock_pct', 'Rainfall shock', -60, 40, 1, '%'],
  ['temp_shock_c', 'Temperature shock', -2, 6, 0.1, '°C'],
  ['price_shock_pct', 'Mandi price shock', -50, 30, 1, '%'],
  ['soil_moisture_shock_pct', 'Soil moisture shock', -50, 30, 1, '%'],
  ['lgd_pct', 'LGD', 10, 90, 1, '%'],
  ['pd_cutoff', 'PD cutoff', 0.05, 0.5, 0.01, ''],
  ['rho', 'Asset correlation ρ', 0, 0.4, 0.01, ''],
] as const
function Slider({
  control,
  value,
  disabled,
  change,
}: {
  control: (typeof controls)[number]
  value: number
  disabled: boolean
  change: (x: number) => void
}) {
  const [key, label, min, max, step, unit] = control
  const format = (n: number) =>
    (min < 0 && n > 0 ? '+' : '') +
    num(n, step === 1 ? 0 : step === 0.1 ? 1 : 2)
  const pos = (n: number) => ((n - min) / (max - min)) * 100
  const zero = pos(Math.max(0, min))
  return (
    <div className="slider">
      <div className="heading">
        <label htmlFor={key}>{label}</label>
        <output className="metric" htmlFor={key}>
          {format(value)}
          {unit}
        </output>
      </div>
      <div className="track">
        <i
          style={{
            left: Math.min(zero, pos(value)) + '%',
            width: Math.abs(pos(value) - zero) + '%',
          }}
        />
        <input
          type="range"
          id={key}
          min={min}
          max={max}
          step={step}
          disabled={disabled}
          value={value}
          aria-valuetext={format(value) + unit}
          onChange={(e) => change(e.target.valueAsNumber)}
        />
      </div>
      <div className="limits metric">
        <span>{format(min)}</span>
        {min < 0 && <span style={{ left: zero + '%' }}>0</span>}
        <span>{format(max)}</span>
      </div>
    </div>
  )
}
export function StressLabPage() {
  const w = useWorkbench()
  const { setActiveReplayRunId } = w
  const cache = useQueryClient()
  const [preset, setPreset] = useState(w.scenarioId)
  const [draft, edit] = useState<Shock | null>(null)
  const [submitted, submit] = useState<Shock | null>(null)
  const replay = w.dataMode === 'REPLAY'
  function clear(id: Scenario) {
    setPreset(id)
    edit(null)
    submit(null)
  }
  // Palette navigation and direct preset clicks must discard any custom override.
  if (preset !== w.scenarioId) clear(w.scenarioId)
  function choose(id: Scenario) {
    clear(id)
    w.setScenarioId(id)
  }
  useEffect(() => {
    if (!draft || replay) return
    const timer = window.setTimeout(() => {
      submit(draft)
      setActiveReplayRunId(null)
    }, 150)
    return () => window.clearTimeout(timer)
  }, [draft, replay, setActiveReplayRunId])
  const savedId = replay || submitted ? null : w.activeReplayRunId
  const run = useQuery({
    queryKey: savedId
      ? ['savedStress', savedId]
      : ['stress', w.dataMode, submitted ?? w.scenarioId],
    queryFn: async () => {
      if (savedId) {
        const detail = await cache.fetchQuery({
          queryKey: ['run', 'LIVE', savedId],
          queryFn: () => w.api.run(savedId),
          staleTime: Infinity,
        })
        if (detail.data.run_id !== savedId)
          throw new Error('Unexpected run identifier')
        return savedStress(detail)
      }
      const response = await w.api.stress(
        submitted ? { shock: submitted } : { scenario_id: w.scenarioId },
      )
      if (!replay) void cache.invalidateQueries({ queryKey: ['runs', 'LIVE'] })
      return response
    },
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    refetchOnReconnect: false,
  })
  const busy = run.isFetching || draft !== submitted
  const id = run.data?.meta.run_id
  const active = !!id && !busy && !run.isPlaceholderData && !run.error
  const shock = draft ?? run.data?.data.shock ?? defaults
  function audit() {
    if (!active || !id) return
    setActiveReplayRunId(replay ? null : id)
    w.setActiveView('audit')
  }
  function slider(control: (typeof controls)[number]) {
    const key = control[0]
    return (
      <Slider
        key={key}
        control={control}
        value={shock[key]}
        disabled={replay || (!draft && (!run.data || run.isPlaceholderData))}
        change={(x) => edit({ ...shock, [key]: x })}
      />
    )
  }
  return (
    <div className="lab">
      <div className="heading lab-tools">
        <ScenarioBar custom={!!draft || !!savedId} onSelect={choose} />
        <div className="cluster">
          <button className="reset" onClick={() => choose('baseline')}>
            <RotateCcw size={13} />
            Reset
          </button>
          <span className="pill" title={run.data?.meta.input_sha256}>
            {busy && id ? 'Prior' : 'Run'} {id ?? '—'}
          </span>
          <button className="primary" disabled={!active} onClick={audit}>
            Export Memo <ArrowUpRight size={14} />
          </button>
        </div>
      </div>
      <div className="lab-grid">
        <section className="panel levers">
          <div className="heading">
            <h2>Shock vector</h2>
            <span className="eyebrow">
              {draft
                ? 'Custom'
                : savedId
                  ? 'Saved run'
                  : replay
                    ? 'Replay'
                    : 'Preset'}
            </span>
          </div>
          {replay && (
            <p className="note">
              Custom sliders require Live API mode. Select a recorded preset
              above.
            </p>
          )}
          {controls.slice(0, 4).map(slider)}
          <details>
            <summary>Advanced credit parameters</summary>
            {controls.slice(4).map(slider)}
          </details>
          <div className="run-log">
            <p className="note">
              {replay
                ? 'Recorded run · read only'
                : 'Each completed live stress request is logged automatically.'}
            </p>
            <button disabled={!active} onClick={audit}>
              {active && <Check size={14} />}
              {replay ? 'Replay' : active ? 'Persisted' : 'Run log'} · Audit
              Trail <ArrowUpRight size={14} />
            </button>
          </div>
        </section>
        <div className="analytics" aria-busy={busy}>
          {run.isFetching && (
            <div
              className="progress"
              role="progressbar"
              aria-label="Updating stress results"
            />
          )}
          {run.error ? (
            <div role="alert" className="panel empty">
              {run.error.message}
              <button onClick={() => void run.refetch()}>Retry run</button>
            </div>
          ) : run.data ? (
            <StressAnalytics s={run.data.data} />
          ) : (
            <div className="panel empty">Waiting for the stress engine…</div>
          )}
        </div>
      </div>
    </div>
  )
}
