import { useEffect, useRef, useState } from 'react'
import { CornerDownLeft, Search } from 'lucide-react'
import { districts, scenarios, useWorkbench, views } from '../context/workbench'
import type { View, Scenario } from '../context/workbench'
import { replayOnly } from '../api/client'

export function CommandPalette() {
  const w = useWorkbench()
  const dialog = useRef<HTMLDialogElement>(null)
  const [term, search] = useState('')
  const [index, select] = useState(0)
  const commands = [
    ...Object.entries(views).map(([key, label]) => ({
      group: 'View',
      label,
      run: () => w.setActiveView(key as View),
    })),
    ...districts.map((label) => ({
      group: 'District',
      label,
      run: () => w.setDistrict(label),
    })),
    ...Object.entries(scenarios).map(([key, label]) => ({
      group: 'Scenario',
      label,
      run: () => w.setScenarioId(key as Scenario),
    })),
    ...(!replayOnly
      ? [
          {
            group: 'Data',
            label:
              w.dataMode === 'LIVE' ? 'Switch to Replay' : 'Switch to Live',
            run: () => w.setDataMode(w.dataMode === 'LIVE' ? 'REPLAY' : 'LIVE'),
          },
        ]
      : []),
    {
      group: 'Theme',
      label:
        w.theme === 'light' ? 'Matte Obsidian · Dark' : 'Warm Ivory · Light',
      run: w.toggleTheme,
    },
  ]
  const normalize = (s: string) =>
    s
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replaceAll('_', ' ')
      .toLowerCase()
  const options = commands.filter((c) =>
    normalize(c.group + ' ' + c.label).includes(normalize(term.trim())),
  )
  function close() {
    w.setCommandPaletteOpen(false)
  }
  function execute(i: number) {
    if (options[i]) {
      options[i].run()
      close()
    }
  }
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    el.querySelector('input')?.focus()
    return () => el.close()
  }, [])
  useEffect(() => {
    document
      .getElementById('option-' + index)
      ?.scrollIntoView({ block: 'nearest' })
  }, [index, term])
  return (
    <dialog
      ref={dialog}
      aria-label="Commands"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <div
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            execute(index)
          }
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault()
            const n = options.length || 1
            select((index + (e.key === 'ArrowDown' ? 1 : -1) + n) % n)
          }
        }}
      >
        <label className="flex items-center gap-3 border-b p-4">
          <Search size={17} />
          <input
            role="combobox"
            aria-label="Search commands"
            aria-expanded
            aria-controls="commands"
            aria-activedescendant={
              options.length ? 'option-' + index : undefined
            }
            className="min-w-0 flex-1"
            placeholder="Search views, districts, scenarios…"
            value={term}
            onChange={(e) => {
              search(e.target.value)
              select(0)
            }}
          />
          <kbd>Esc</kbd>
        </label>
        <div
          id="commands"
          role="listbox"
          className="max-h-[54dvh] overflow-auto p-2"
        >
          {!options.length && <p className="p-4">No matching commands</p>}
          {options.map((c, i) => (
            <button
              type="button"
              role="option"
              id={'option-' + i}
              aria-selected={index === i}
              tabIndex={-1}
              key={c.group + c.label}
              onClick={() => execute(i)}
              onMouseMove={() => select(i)}
            >
              <span className="w-20 text-left text-xs text-muted">
                {c.group}
              </span>
              {c.label}
              {index === i && <CornerDownLeft size={15} className="ml-auto" />}
            </button>
          ))}
        </div>
      </div>
    </dialog>
  )
}
