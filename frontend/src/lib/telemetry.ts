import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import type { ClimateTelemetryRow as Row } from '../api/types'
import { useWorkbench } from '../context/workbench'

export const variables = [
  {
    label: 'Temperature Mean',
    short: 'Temp',
    key: 'temp_mean_c',
    z: 'temp_mean_c_z',
    unit: '°C',
  },
  {
    label: 'Precipitation',
    short: 'Precip',
    key: 'precip_mm',
    z: 'precip_mm_z',
    unit: 'mm',
  },
  { label: 'ET₀', short: 'ET₀', key: 'et0_mm', z: 'et0_mm_z', unit: 'mm' },
  {
    label: 'Soil Moisture',
    short: 'Soil',
    key: 'soil_moisture_m3',
    z: 'soil_moisture_m3_z',
    unit: 'm³/m³',
  },
] as const
export type Variable = (typeof variables)[number]
export function source(row: Row) {
  const layer = row.source_layer?.toLowerCase() ?? ''
  if (layer.includes('forecast')) return 'forecast'
  if (/era5|archive/.test(layer)) return 'archive'
  return 'unknown'
}
export const ordered = (rows: Row[] = []) =>
  [...rows].sort((a, b) => a.date.localeCompare(b.date))
export function latest(rows: Row[], v: Variable) {
  return rows.findLast(
    (r) =>
      Number.isFinite(r[v.z]) &&
      (v.key !== 'soil_moisture_m3' || source(r) !== 'forecast'),
  )
}
export const num = (x: number | null | undefined, places = 2) =>
  x != null && Number.isFinite(x) ? x.toFixed(places) : '—'
export const pct = (x?: number, places = 2) =>
  x == null ? '—' : num(x * 100, places) + '%'
export const signed = (x: number) => (x > 0 ? '+' : '') + num(x)
export function current<T>(q: UseQueryResult<T>) {
  return q.isPlaceholderData || q.isError ? undefined : q.data
}
export function useMandi() {
  const { api, dataMode, district } = useWorkbench()
  return useQuery({
    queryKey: ['mandi', dataMode, district],
    queryFn: () => api.mandi(district),
  })
}
