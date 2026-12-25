import { useEffect, useLayoutEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { createClient, replayOnly } from '../api/client'
import type { DataMode } from '../api/client'
import { WorkbenchContext, views } from './workbench'
import type { View, District, Scenario, Theme } from './workbench'
function route(): View {
  const key = location.hash.slice(1)
  return Object.hasOwn(views, key) ? (key as View) : 'overview'
}
export function WorkbenchProvider({ children }: { children: ReactNode }) {
  const [district, setDistrict] = useState<District>('Lucknow')
  const [scenarioId, setScenarioId] = useState<Scenario>('baseline')
  const [dataMode, changeMode] = useState<DataMode>(
    replayOnly ? 'REPLAY' : 'LIVE',
  )
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
  )
  const [activeView, navigate] = useState(route)
  const [activeReplayRunId, setActiveReplayRunId] = useState<string | null>(
    null,
  )
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false)
  const api = useMemo(() => createClient(dataMode), [dataMode])
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('mrm.theme', theme)
    } catch {
      /* Session-only theme when storage is disabled. */
    }
  }, [theme])
  useEffect(() => {
    function onHash() {
      navigate(route())
    }
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        if (!e.repeat) setCommandPaletteOpen((open) => !open)
      }
    }
    window.addEventListener('hashchange', onHash)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('hashchange', onHash)
      window.removeEventListener('keydown', onKey)
    }
  }, [])
  return (
    <WorkbenchContext.Provider
      value={{
        district,
        setDistrict,
        scenarioId,
        setScenarioId: (id) => {
          setActiveReplayRunId(null)
          setScenarioId(id)
        },
        theme,
        api,
        dataMode,
        setDataMode: (mode) => {
          changeMode(replayOnly ? 'REPLAY' : mode)
          setActiveReplayRunId(null)
        },
        toggleTheme: () => setTheme((t) => (t === 'dark' ? 'light' : 'dark')),
        activeView,
        setActiveView: (view) => {
          location.hash = view
        },
        activeReplayRunId,
        setActiveReplayRunId,
        commandPaletteOpen,
        setCommandPaletteOpen,
      }}
    >
      {children}
    </WorkbenchContext.Provider>
  )
}
