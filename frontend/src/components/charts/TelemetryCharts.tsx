import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import type { EChartsOption, LineSeriesOption } from 'echarts'
import type { MandiTelemetryRow } from '../../api/types'
import { useWorkbench } from '../../context/workbench'
import { chartColors, mono } from '../../lib/echartsTheme'
import {
  variables,
  source,
  current,
  ordered,
  latest,
  signed,
  num,
  pct,
  useMandi,
} from '../../lib/telemetry'
import { ProvenanceBadge } from '../ProvenanceBadge'
import { EChartCard } from '../EChartCard'

type Value = number | null
function envelope(
  low: Value[],
  high: Value[],
  color: string,
): LineSeriesOption[] {
  const valid = low.map((v, i) => v != null && high[i] != null && high[i]! >= v)
  const base: LineSeriesOption = {
    type: 'line',
    stack: 'range',
    stackStrategy: 'all',
    silent: true,
    showSymbol: false,
    lineStyle: { opacity: 0 },
    tooltip: { show: false },
    emphasis: { disabled: true },
  }
  return [
    { ...base, data: low.map((v, i) => (valid[i] ? v : null)) },
    {
      ...base,
      areaStyle: { color, opacity: 0.14 },
      data: high.map((v, i) => (valid[i] ? v! - low[i]! : null)),
    },
  ]
}
function timeline(
  dates: string[],
  info: (i: number) => string,
  color: string,
): EChartsOption {
  return {
    grid: { left: 64, right: 24, top: 35, bottom: 60 },
    xAxis: {
      type: 'category',
      data: dates,
      axisLabel: {
        formatter: (d: string) => d.slice(5, 10),
        hideOverlap: true,
      },
      splitLine: { show: false },
    },
    yAxis: { type: 'value', scale: true },
    tooltip: {
      trigger: 'axis',
      confine: true,
      renderMode: 'richText',
      formatter: (p) => {
        const i = (Array.isArray(p) ? p[0] : p)?.dataIndex
        return i == null ? '' : dates[i] + '\n' + info(i)
      },
    },
    dataZoom: [
      {
        type: 'slider',
        height: 8,
        bottom: 8,
        showDetail: false,
        showDataShadow: false,
        borderColor: 'transparent',
        backgroundColor: color + '22',
        fillerColor: color + '44',
        handleSize: 12,
        handleStyle: { color, borderColor: color },
        moveHandleSize: 0,
        brushSelect: false,
      },
    ],
  }
}
export function ClimateChart() {
  const { api, dataMode, district, theme } = useWorkbench()
  const query = useQuery({
    queryKey: ['climate', dataMode, district],
    queryFn: () => api.climate(district),
  })
  const result = current(query)
  const [index, setIndex] = useState(0)
  const v = variables[index]
  const soil = v.key === 'soil_moisture_m3'
  const temperature = v.key === 'temp_mean_c'
  const rows = ordered(result?.data.rows)
    .filter((r) => !soil || source(r) !== 'forecast')
    .slice(-90)
  const last = latest(rows, v)
  const color = chartColors(theme).baseline
  const seam = soil
    ? -1
    : rows.findIndex(
        (r, i) =>
          i > 0 &&
          source(rows[i - 1]) === 'archive' &&
          source(r) === 'forecast',
      )
  const band = temperature && rows.some((r) => r.p10 != null && r.p90 != null)
  const values = rows.map((r) => r[v.key])
  const option: EChartsOption = {
    ...timeline(
      rows.map((r) => r.date),
      (i) => {
        const r = rows[i]
        return (
          v.label +
          '   ' +
          num(r[v.key], soil ? 3 : 2) +
          ' ' +
          v.unit +
          '\nZ-score   ' +
          num(r[v.z]) +
          (temperature
            ? '\nP10   ' + num(r.p10) + '   P90   ' + num(r.p90)
            : '') +
          '\n' +
          (r.source_layer ?? 'Source unspecified')
        )
      },
      color,
    ),
    series: [
      ...(band
        ? envelope(
            rows.map((r) => r.p10),
            rows.map((r) => r.p90),
            color,
          )
        : []),
      {
        name: v.label,
        type: v.key === 'precip_mm' ? 'bar' : 'line',
        color,
        showSymbol: values.filter((v) => v != null).length === 1,
        lineStyle: { width: 1.8 },
        data: values,
        markLine:
          seam < 0
            ? undefined
            : {
                silent: true,
                symbol: 'none',
                lineStyle: {
                  type: 'dashed',
                  color: chartColors(theme).muted,
                  width: 1,
                },
                label: {
                  formatter: 'ERA5 → Forecast Seam',
                  position:
                    seam > rows.length / 2 ? 'insideEndTop' : 'insideEndBottom',
                  rotate: 0,
                  fontSize: 10,
                  fontFamily: mono,
                },
                data: [{ xAxis: seam }],
              },
      },
    ],
  }
  return (
    <section className="panel telemetry">
      <div className="heading">
        <div className="cluster">
          <h2>
            {district} · {v.label} <code>({v.unit})</code>
          </h2>
          {result && <ProvenanceBadge mode={result.mode} meta={result.meta} />}
          {soil && <span className="pill">ERA5 Archive Only</span>}
        </div>
        <span className="metric">
          Latest z {last ? signed(last[v.z]!) + ' · ' + last.date : '—'}
        </span>
      </div>
      <div className="tabs">
        {variables.map((item, i) => (
          <button
            key={item.key}
            aria-pressed={i === index}
            onClick={() => setIndex(i)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className="note">
        {temperature
          ? band
            ? 'Shaded band · seasonal P10–P90'
            : 'Seasonal band unavailable'
          : soil
            ? 'Daily archive observations'
            : 'Daily observations'}
        {seam >= 0 && (
          <>
            {' '}
            · ERA5 → Forecast Seam <time>{rows[seam].date}</time>
          </>
        )}
      </div>
      {values.some((n) => n != null) ? (
        <EChartCard
          label={v.label + ' · ' + district}
          height={305}
          option={option}
        />
      ) : (
        <div className="empty h-[305px]">
          {query.error?.message ??
            (!result
              ? 'Loading telemetry…'
              : 'No observations for this variable')}
        </div>
      )}
      {result?.meta.fallback_reason && (
        <p className="note">{result.meta.fallback_reason}</p>
      )}
    </section>
  )
}

function dailyQuotes(rows: MandiTelemetryRow[]) {
  const days = new Map<string, MandiTelemetryRow[]>()
  for (const row of rows) {
    const group = days.get(row.market_date) ?? []
    group.push(row)
    days.set(row.market_date, group)
  }
  return [...days]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, group]) => {
      const modal = group.flatMap((r) =>
        r.modal_price == null ? [] : [r.modal_price],
      )
      const lows = group.flatMap((r) =>
        r.min_price == null ? [] : [r.min_price],
      )
      const highs = group.flatMap((r) =>
        r.max_price == null ? [] : [r.max_price],
      )
      return {
        date,
        price: modal.length
          ? modal.reduce((a, b) => a + b, 0) / modal.length
          : null,
        min: lows.length ? Math.min(...lows) : null,
        max: highs.length ? Math.max(...highs) : null,
      }
    })
}
function volatility(prices: Value[]) {
  return prices.map((_, i) => {
    if (i < 7) return null
    const window = prices.slice(i - 7, i + 1)
    if (window.some((p) => p == null || p <= 0)) return null
    const changes = window.slice(1).map((p, j) => Math.log(p! / window[j]!))
    const mean = changes.reduce((a, b) => a + b, 0) / 7
    return Math.sqrt(
      changes.reduce((total, x) => total + (x - mean) ** 2, 0) / 6,
    )
  })
}
export function MandiChart() {
  const query = useMandi()
  const result = current(query)
  const { theme, district, dataMode } = useWorkbench()
  const [filter, setFilter] = useState('')
  const rows = result?.data.rows ?? []
  const commodities = [...new Set(rows.map((r) => r.commodity))].sort()
  const commodity = commodities.includes(filter) ? filter : commodities[0]
  const days = dailyQuotes(rows.filter((r) => r.commodity === commodity))
  const prices = days.map((d) => d.price)
  const vol = volatility(prices)
  const color = chartColors(theme).baseline
  const last = days.at(-1)
  const dates = days.map((d) => d.date)
  const option: EChartsOption = {
    ...timeline(
      dates,
      (i) =>
        'Mean modal   ' +
        num(prices[i]) +
        '\nMin / max   ' +
        num(days[i].min) +
        ' / ' +
        num(days[i].max) +
        '\nVolatility   ' +
        pct(vol[i] ?? undefined),
      color,
    ),
    series: [
      ...envelope(
        days.map((d) => d.min),
        days.map((d) => d.max),
        color,
      ),
      {
        type: 'line',
        data: prices,
        color,
        showSymbol: days.length < 12,
        lineStyle: { width: 1.7 },
      },
    ],
  }
  return (
    <section className="panel telemetry">
      <div className="heading">
        <div className="cluster">
          <h2>Agmarknet wholesale mandi prices</h2>
          {result && <ProvenanceBadge mode={result.mode} meta={result.meta} />}
        </div>
        {commodities.length > 0 && (
          <label>
            Commodity{' '}
            <select
              aria-label="Commodity"
              className="commodity"
              value={commodity}
              onChange={(e) => setFilter(e.target.value)}
            >
              {commodities.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      {result?.mode !== 'REPLAY' && result?.meta.fallback_reason && (
        <p className="note metric mt-3">{result.meta.fallback_reason}</p>
      )}
      {prices.some((p) => p != null) ? (
        <>
          <div className="cluster my-3">
            <span>Daily mean modal price · reported units</span>
            <code>
              Min / max {num(last?.min)} – {num(last?.max)}
            </code>
            <code>Rolling volatility {pct(vol.at(-1) ?? undefined)}</code>
          </div>
          <EChartCard
            option={option}
            label={district + ' · ' + commodity + ' modal prices'}
            height={230}
          />
          <p className="note">
            Shading spans reported daily lows and highs. Volatility uses the
            sample standard deviation of seven consecutive log returns and
            requires eight positive quotes.
          </p>
        </>
      ) : (
        <div className="empty">
          {!result && !query.error ? (
            'Checking wholesale quotes…'
          ) : (
            <>
              <b>No modal prices available for {district}</b>
              {query.error && <p>{query.error.message}</p>}
              <p>
                {dataMode === 'REPLAY'
                  ? 'No live quotes bundled · Agmarknet snapshot unavailable.'
                  : 'If Agmarknet is configured, refresh the local snapshot with '}
                {dataMode !== 'REPLAY' && (
                  <code>python scripts/refresh_snapshots.py</code>
                )}
              </p>
              {dataMode !== 'REPLAY' && (
                <button onClick={() => void query.refetch()}>Check again</button>
              )}
            </>
          )}
        </div>
      )}
    </section>
  )
}
