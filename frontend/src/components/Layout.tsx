import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  Activity,
  BookOpen,
  ChevronDown,
  Database,
  FlaskConical,
  LayoutGrid,
  MapPin,
  Menu,
  Moon,
  PanelLeft,
  Search,
  ShieldCheck,
  Sun,
  X,
} from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { districts, useWorkbench, views } from '../context/workbench'
import type { District, View } from '../context/workbench'
import { replayOnly } from '../api/client'
import { CommandPalette } from './CommandPalette'
import { ProvenanceBadge } from './ProvenanceBadge'

const icons = {
  overview: LayoutGrid,
  drift: Activity,
  stress: FlaskConical,
  integrity: ShieldCheck,
  audit: BookOpen,
}
function Navigation({ close }: { close?: () => void }) {
  const { activeView } = useWorkbench()
  return (
    <>
      <div className="brand">
        <svg
          width="29"
          height="29"
          viewBox="0 0 32 32"
          aria-hidden="true"
          fill="currentColor"
        >
          <path d="M1 25 15 2h5L6 25zM10 25 22 5l2.5 4.5L15 25zM19 25l7.5-12.5L31 25zM1 28h30v2H1z" />
        </svg>
        <span>
          AgroScore <small>MRM</small>
        </span>
        {close && (
          <button
            className="ml-auto"
            aria-label="Close navigation"
            onClick={close}
          >
            <X size={16} />
          </button>
        )}
      </div>
      <nav>
        <div className="eyebrow">Workbench</div>
        {(Object.keys(views) as View[]).map((key) => {
          const Icon = icons[key]
          return (
            <a
              key={key}
              href={'#' + key}
              title={views[key]}
              aria-label={views[key]}
              onClick={close}
              aria-current={activeView === key ? 'page' : undefined}
            >
              <Icon size={17} />
              <span>{views[key]}</span>
            </a>
          )
        })}
      </nav>
      <footer className="mt-auto">
        <svg
          viewBox="0 0 220 112"
          fill="none"
          stroke="currentColor"
          strokeWidth=".7"
          aria-hidden="true"
        >
          {Array.from({ length: 19 }, (_, i) => (
            <path
              key={i}
              d={`M-5 ${55 + i * 3} C55 ${-14 + i * 6} 85 ${105 - i * 3} 140 ${50 + i * 2} S210 ${15 + i * 5} 230 ${20 + i * 5}`}
            />
          ))}
        </svg>
        <div className="metric">
          agroscore-mrm-0.1.0
          <br />
          oot_80_20 · 28 feats
        </div>
      </footer>
    </>
  )
}

export function Layout({ children }: { children: ReactNode }) {
  const w = useWorkbench()
  const [collapsed, collapse] = useState(false)
  const drawer = useRef<HTMLDialogElement>(null)
  const health = useQuery({
    queryKey: ['health', w.dataMode],
    queryFn: w.api.health,
  })
  const response = health.isPlaceholderData ? undefined : health.data
  useEffect(() => {
    drawer.current?.close()
  }, [w.activeView, w.commandPaletteOpen])
  return (
    <div className={collapsed ? 'shell compact' : 'shell'}>
      <aside>
        <Navigation />
      </aside>
      <dialog
        className="drawer"
        aria-label="Navigation"
        ref={drawer}
        onClick={(e) => {
          if (e.currentTarget === e.target) drawer.current?.close()
        }}
      >
        <div className="flex h-full flex-col">
          <Navigation close={() => drawer.current?.close()} />
        </div>
      </dialog>
      <div className="min-w-0">
        <header>
          <button
            className="desktop icon"
            aria-expanded={!collapsed}
            aria-label="Toggle navigation"
            onClick={() => collapse(!collapsed)}
          >
            <PanelLeft size={17} />
          </button>
          <button
            className="mobile icon"
            aria-label="Open navigation"
            onClick={() => drawer.current?.showModal()}
          >
            <Menu size={18} />
          </button>
          <label className="district">
            <MapPin size={15} />
            <select
              aria-label="District"
              value={w.district}
              onChange={(e) => w.setDistrict(e.target.value as District)}
            >
              {districts.map((d) => (
                <option key={d}>{d}</option>
              ))}
            </select>
            <ChevronDown size={13} />
          </label>
          <span className="boundary">
            <Database size={13} /> Synthetic Cohort ·{' '}
            {w.dataMode === 'LIVE' ? 'Live' : 'Replay'} ERA5/Agmarknet
          </span>
          <div className="switch ml-auto">
            {(['LIVE', 'REPLAY'] as const).map((mode) => (
              <button
                disabled={mode === 'LIVE' && replayOnly}
                key={mode}
                aria-pressed={w.dataMode === mode}
                onClick={() => w.setDataMode(mode)}
              >
                {mode === 'LIVE' ? 'Live' : 'Replay'}
              </button>
            ))}
          </div>
          <button
            className="shortcut"
            aria-label="Open command palette"
            onClick={() => w.setCommandPaletteOpen(true)}
          >
            <Search size={14} />
            <kbd>⌘K</kbd>
          </button>
          <button
            className="icon"
            aria-label="Toggle theme"
            onClick={w.toggleTheme}
          >
            {w.theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}
          </button>
        </header>
        <main>
          {children}
          <div
            className="connection flex flex-wrap items-center gap-3 text-xs text-muted"
            aria-live="polite"
          >
            <span>
              {w.dataMode === 'LIVE' ? 'API health' : 'Replay health'}
            </span>
            {health.error ? (
              <>
                <ProvenanceBadge mode="OFFLINE" error={health.error.message} />
                <span className="truncate" title={health.error.message}>
                  {health.error.message}
                </span>
              </>
            ) : response ? (
              <>
                <ProvenanceBadge mode={response.mode} meta={response.meta} />
                <span className="metric">
                  {response.data.model_version} · DuckDB{' '}
                  {response.data.duckdb_status}
                </span>
              </>
            ) : (
              'Checking…'
            )}
            <button
              className="ml-auto underline"
              disabled={health.isFetching}
              onClick={() => void health.refetch()}
            >
              Refresh
            </button>
          </div>
        </main>
      </div>
      {w.commandPaletteOpen && <CommandPalette />}
    </div>
  )
}
