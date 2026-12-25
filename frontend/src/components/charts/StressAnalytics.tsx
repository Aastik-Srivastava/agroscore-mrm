import { memo } from 'react'
import { TriangleAlert } from 'lucide-react'
import type { StressTestData } from '../../api/types'
import { useWorkbench } from '../../context/workbench'
import { chartColors, mono } from '../../lib/echartsTheme'
import { num, pct, signed } from '../../lib/telemetry'
import { KpiCard } from '../KpiCard'
import { StatusPill } from '../StatusPill'
import { EChartCard } from '../EChartCard'
import { Histogram } from './Histogram'

function Bridge({ s }: { s: StressTestData }) {
  const c = chartColors(useWorkbench().theme)
  const values = [
    s.baseline_el,
    s.climate_delta,
    s.price_delta,
    s.lgd_delta,
    s.stressed_el,
  ]
  const names = ['Base', 'Climate', 'Price', 'LGD', 'Stress']
  const a = s.baseline_el,
    b = a + s.climate_delta,
    d = b + s.price_delta,
    e = d + s.lgd_delta
  const bars = [
    [0, a],
    [a, b],
    [b, d],
    [d, e],
    [0, s.stressed_el],
  ]
  return (
    <section className="panel">
      <h2>Expected loss bridge</h2>
      <p className="note">Cumulative change · normalized exposure units</p>
      <EChartCard
        label="Expected loss from baseline to stressed"
        height={240}
        option={{
          grid: { left: 45, top: 35, bottom: 35, right: 14 },
          animation: false,
          xAxis: {
            type: 'category',
            data: names,
            axisLabel: { interval: 0, fontSize: 10 },
            splitLine: { show: false },
          },
          yAxis: {
            type: 'value',
            splitNumber: 4,
            axisLabel: { formatter: (v: number) => String(+v.toPrecision(3)) },
          },
          tooltip: {
            confine: true,
            renderMode: 'richText',
            formatter: (p) => {
              const i = (Array.isArray(p) ? p[0] : p).dataIndex
              return (
                names[i] +
                '   ' +
                values[i] +
                '\n' +
                num(bars[i][0], 5) +
                ' → ' +
                num(bars[i][1], 5)
              )
            },
          },
          series: [
            {
              type: 'custom',
              encode: { x: 0, y: [1, 2] },
              data: bars.map(([from, to], i) => [i, from, to]),
              renderItem: ({ dataIndex: i }, api) => {
                const [x, start] = api.coord([i, bars[i][0]])
                const end = api.coord([i, bars[i][1]])[1]
                const step = Math.abs(
                  api.coord([1, 0])[0] - api.coord([0, 0])[0],
                )
                const width = step * 0.55
                const total = i === 0 || i === 4
                const value = values[i]
                const fill = total
                  ? c.baseline
                  : value > 0
                    ? '#B24C3D'
                    : '#3D7A5A'
                const top = Math.min(start, end)
                return {
                  type: 'group',
                  children: [
                    {
                      type: 'rect',
                      shape: {
                        x: x - width / 2,
                        y: top,
                        width,
                        height: Math.abs(start - end),
                      },
                      style: { fill },
                    },
                    {
                      type: 'line',
                      shape: {
                        x1: x - width / 2,
                        y1: end,
                        x2: x + width / 2,
                        y2: end,
                      },
                      style: { stroke: fill },
                    },
                    {
                      type: 'line',
                      shape: {
                        x1: x + width / 2,
                        y1: end,
                        x2: x + (i === 4 ? width / 2 : step - width / 2),
                        y2: end,
                      },
                      style: { stroke: c.muted, lineDash: [2, 2] },
                    },
                    {
                      type: 'text',
                      style: {
                        x,
                        y: top - 10,
                        text:
                          (!total && value > 0 ? '+' : '') +
                          String(+value.toPrecision(3)),
                        align: 'center',
                        verticalAlign: 'middle',
                        font: '10px ' + mono,
                        fill: c.ink,
                      },
                    },
                  ],
                }
              },
            },
          ],
        }}
      />
      {Math.abs(e - s.stressed_el) > 1e-6 && (
        <p className="note">
          Unallocated difference <code>{num(s.stressed_el - e, 6)}</code>
        </p>
      )}
    </section>
  )
}

export const StressAnalytics = memo(function StressAnalytics({
  s,
}: {
  s: StressTestData
}) {
  const c = chartColors(useWorkbench().theme)
  const draws = s.loss_hist_counts.reduce((a, b) => a + b, 0)
  const multiple = (x: number) =>
    s.stressed_el > 0 ? num(x / s.stressed_el) + '×' : '—'
  return (
    <>
      {s.inversion_warning && (
        <div role="alert" className="inversion">
          <TriangleAlert size={18} />
          <div>
            <b>Non-monotonicity breach</b>
            <p>{s.inversion_note}</p>
          </div>
        </div>
      )}
      <div className="kpis compact-kpis">
        <KpiCard label="Mean PD" value={pct(s.mean_pd_stressed)}>
          <code>
            {signed((s.mean_pd_stressed - s.mean_pd_baseline) * 10000)} bps
          </code>
        </KpiCard>
        <KpiCard label="Approval rate" value={pct(s.approval_rate_stressed)}>
          <code>
            {signed(
              (s.approval_rate_stressed - s.approval_rate_baseline) * 100,
            )}{' '}
            pp
          </code>
        </KpiCard>
        <KpiCard label="Expected loss" value={num(s.stressed_el, 4)}>
          <code>{signed(s.stressed_el - s.baseline_el)} vs base</code>
        </KpiCard>
        <KpiCard
          label="ES₉₅ / VaR₉₉"
          value={num(s.es_95) + ' / ' + num(s.var_99)}
        >
          <code>
            {multiple(s.es_95)} / {multiple(s.var_99)} EL
          </code>
        </KpiCard>
      </div>
      <div className="paired">
        <Bridge s={s} />
        <section className="panel">
          <h2>Portfolio shift</h2>
          <div className="cluster chart-key">
            <span>
              <i style={{ background: c.baseline }} />
              Baseline
            </span>
            <span>
              <i style={{ background: '#B8862D' }} />
              Stressed
            </span>
          </div>
          <EChartCard
            label="Mean PD and approval rate comparison"
            height={194}
            option={{
              grid: { left: 78, right: 52, top: 8, bottom: 34 },
              xAxis: {
                type: 'value',
                min: 0,
                max: 100,
                splitNumber: 4,
                axisLabel: { formatter: '{value}%', hideOverlap: true },
              },
              yAxis: {
                type: 'category',
                inverse: true,
                data: ['Mean PD', 'Approval'],
                splitLine: { show: false },
              },
              series: [
                [s.mean_pd_baseline, s.approval_rate_baseline],
                [s.mean_pd_stressed, s.approval_rate_stressed],
              ].map((v, i) => ({
                type: 'bar' as const,
                color: i ? '#B8862D' : c.baseline,
                data: v.map((x) => x * 100),
                barWidth: 14,
                label: {
                  show: true,
                  position: 'right' as const,
                  color: c.ink,
                  fontFamily: mono,
                  fontSize: 10,
                  formatter: (p: { dataIndex: number }) => pct(v[p.dataIndex]),
                },
              })),
            }}
          />
          <div className="cluster">
            <StatusPill status={s.worst_drift_status} />
            Max PSI <code>{num(s.max_psi, 4)}</code>
          </div>
        </section>
      </div>
      <section className="panel">
        <h2>Single-factor Gaussian copula · loss tail</h2>
        <Histogram
          label="Loss distribution with EL, VaR and expected shortfall"
          edges={s.loss_hist_edges}
          counts={s.loss_hist_counts}
          threshold={s.var_95}
          markers={[
            { name: 'EL', value: s.stressed_el, color: c.baseline },
            { name: 'VaR₉₅', value: s.var_95, color: '#B8862D' },
            { name: 'ES₉₅', value: s.es_95, color: c.ink },
            { name: 'VaR₉₉', value: s.var_99, color: '#B24C3D' },
          ]}
        />
        <p className="note metric">
          unit: {s.unit} · n_draws={draws.toLocaleString('en-US')} · ρ=
          {num(s.shock.rho)}
        </p>
      </section>
    </>
  )
})
