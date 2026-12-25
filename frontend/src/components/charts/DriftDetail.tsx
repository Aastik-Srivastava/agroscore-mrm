import type { EChartsOption } from 'echarts'
import type { FeatureDriftOut } from '../../api/types'
import { useWorkbench } from '../../context/workbench'
import { chartColors } from '../../lib/echartsTheme'
import { num, pct } from '../../lib/telemetry'
import { EChartCard } from '../EChartCard'
import { StatusPill } from '../StatusPill'

function edge(value: number) {
  return Number.isFinite(value) ? String(Number(value.toPrecision(5))) : '—'
}
export function DriftDetail({ feature: f }: { feature: FeatureDriftOut }) {
  const { theme } = useWorkbench()
  const blue = chartColors(theme).baseline
  const accent = f.status === 'BREACH' ? '#B24C3D' : '#B8862D'
  const n = f.psi_bins.length
  if (
    !n ||
    f.p_bins.length !== n ||
    f.q_bins.length !== n ||
    f.bin_edges.length !== n + 1
  )
    return <div className="empty">Incomplete bin data for {f.feature}</div>
  const biggest = f.psi_bins.indexOf(Math.max(...f.psi_bins))
  const range = (i: number) =>
    edge(f.bin_edges[i]) + ' → ' + edge(f.bin_edges[i + 1])
  const common: EChartsOption = {
    grid: { left: 52, right: 12, top: 15, bottom: 34 },
    xAxis: {
      type: 'category',
      data: f.psi_bins.map((_, i) => String(i + 1)),
      splitLine: { show: false },
    },
    tooltip: {
      trigger: 'axis',
      confine: true,
      renderMode: 'richText',
      formatter: (p) => {
        const i = (Array.isArray(p) ? p[0] : p)?.dataIndex
        return i == null
          ? ''
          : 'Bin ' +
              (i + 1) +
              ' · ' +
              range(i) +
              '\nBaseline  ' +
              pct(f.p_bins[i]) +
              '\nStressed  ' +
              pct(f.q_bins[i]) +
              '\nPSI       ' +
              num(f.psi_bins[i], 5)
      },
    },
  }
  return (
    <section className="panel detail">
      <div className="heading">
        <h2 className="metric">{f.feature}</h2>
        <StatusPill status={f.status} />
      </div>
      <div className="cluster my-3">
        <span>
          <i style={{ background: blue }} />
          Baseline
        </span>
        <span>
          <i style={{ background: accent }} />
          Stressed
        </span>
      </div>
      <EChartCard
        label={f.feature + ' baseline vs stressed bin shares'}
        height={204}
        option={{
          ...common,
          yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
          series: [
            {
              type: 'bar',
              name: 'Baseline',
              color: blue,
              barWidth: '72%',
              data: f.p_bins.map((x) => x * 100),
            },
            {
              type: 'bar',
              name: 'Stressed',
              barGap: '-100%',
              color: accent,
              itemStyle: { opacity: 0.62 },
              barWidth: '72%',
              data: f.q_bins.map((x) => x * 100),
            },
          ],
        }}
      />
      <h3>PSI contribution by bin</h3>
      <EChartCard
        label={f.feature + ' PSI contribution by bin'}
        height={158}
        option={{
          ...common,
          yAxis: {
            type: 'value',
            splitNumber: 3,
            axisLabel: {
              formatter: (v: number) => String(Number(v.toPrecision(3))),
            },
          },
          series: [
            {
              type: 'bar',
              barWidth: '60%',
              data: f.psi_bins.map((value, i) => ({
                value,
                itemStyle: { color: accent, opacity: i === biggest ? 1 : 0.45 },
              })),
            },
          ],
        }}
      />
      <p className="note metric">
        {f.psi_bins[biggest] > 0
          ? 'Largest · Bin ' +
            (biggest + 1) +
            ' · ' +
            range(biggest) +
            ' · PSI ' +
            num(f.psi_bins[biggest], 4)
          : 'No positive PSI contributions'}
      </p>
    </section>
  )
}
