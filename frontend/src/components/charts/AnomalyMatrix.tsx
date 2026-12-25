import { useQueries } from '@tanstack/react-query'
import { districts, useWorkbench } from '../../context/workbench'
import {
  current,
  latest,
  ordered,
  signed,
  variables,
} from '../../lib/telemetry'
import { chartColors, mono } from '../../lib/echartsTheme'
import { EChartCard } from '../EChartCard'
import { ProvenanceBadge } from '../ProvenanceBadge'

const regions = ['UP', 'Punjab', 'Maharashtra', 'MP', 'Karnataka']
export function AnomalyMatrix() {
  const w = useWorkbench()
  const colors = chartColors(w.theme)
  const queries = useQueries({
    queries: districts.map((d) => ({
      queryKey: ['climate', w.dataMode, d],
      queryFn: () => w.api.climate(d),
    })),
  })
  const results = queries.map((q) => current(q))
  const cells = results.flatMap((result, y) => {
    const rows = ordered(result?.data.rows)
    return variables.flatMap((v, x) => {
      const row = latest(rows, v)
      if (!row) return []
      const z = row[v.z]!
      return [{ value: [x, y, z], date: row.date, layer: row.source_layer }]
    })
  })
  return (
    <section className="panel matrix">
      <div className="heading">
        <h2>Climate anomaly matrix</h2>
        <span>Latest available · z-score</span>
      </div>
      <div className="overflow-x-auto">
        <div className="matrix-grid">
          <div>
            {districts.map((d, i) => {
              const r = results[i]
              return (
                <button
                  key={d}
                  aria-pressed={w.district === d}
                  onClick={() => w.setDistrict(d)}
                  title={
                    queries[i].error?.message ?? r?.meta.fallback_reason ?? d
                  }
                >
                  <span>
                    {d}
                    <small>{regions[i]}</small>
                  </span>
                  {r ? (
                    <ProvenanceBadge mode={r.mode} meta={r.meta} />
                  ) : (
                    <span className="metric text-xs">
                      {queries[i].isPending ? '…' : 'Offline'}
                    </span>
                  )}
                </button>
              )
            })}
          </div>
          <EChartCard
            label="District anomalies by variable, in standard deviations"
            height={300}
            onPointClick={(i) => {
              const cell = cells[i]
              if (cell) w.setDistrict(districts[cell.value[1]])
            }}
            option={{
              animation: false,
              grid: {
                left: 0,
                right: 0,
                top: 40,
                bottom: 0,
                outerBoundsMode: 'none',
              },
              xAxis: {
                type: 'category',
                position: 'top',
                data: variables.map((v) => v.short),
                axisLabel: { interval: 0 },
                splitLine: { show: false },
              },
              yAxis: {
                type: 'category',
                inverse: true,
                data: [...districts],
                show: false,
              },
              visualMap: {
                show: false,
                min: -3,
                max: 3,
                dimension: 2,
                inRange: { color: [colors.baseline, colors.panel, '#B8862D'] },
              },
              tooltip: {
                renderMode: 'richText',
                confine: true,
                formatter: (p) => {
                  if (Array.isArray(p)) return ''
                  const cell = cells[p.dataIndex]
                  const [x, y, z] = cell.value
                  return (
                    districts[y] +
                    ' · ' +
                    variables[x].label +
                    '\n' +
                    cell.date +
                    '   ' +
                    signed(z) +
                    ' σ\n' +
                    (cell.layer ?? 'Source unspecified')
                  )
                },
              },
              series: [
                {
                  type: 'heatmap',
                  data: cells.map((c) => ({
                    ...c,
                    label: {
                      color:
                        c.value[2] < -1.7
                          ? '#FFFFFF'
                          : c.value[2] > 1.7
                            ? '#16181A'
                            : colors.ink,
                    },
                  })),
                  label: {
                    show: true,
                    fontFamily: mono,
                    fontSize: 11,
                    formatter: (p) => signed(cells[p.dataIndex].value[2]),
                  },
                  itemStyle: { borderColor: colors.line, borderWidth: 1 },
                  emphasis: {
                    itemStyle: { borderColor: colors.ink, borderWidth: 1 },
                  },
                },
              ],
            }}
          />
          {!cells.length && (
            <p className="matrix-empty">
              {queries.some((q) => q.isPending)
                ? 'Loading observations…'
                : 'No standardized observations available'}
            </p>
          )}
        </div>
      </div>
      <div className="scale metric">
        <span>−3σ</span>
        <i />
        <span>0</span>
        <i />
        <span>+3σ</span>
      </div>
      <p className="note">
        Zero marks the seasonal mean. Blank cells indicate missing data. Select
        a district to inspect its <a href="#drift">telemetry ↗</a>
      </p>
    </section>
  )
}
