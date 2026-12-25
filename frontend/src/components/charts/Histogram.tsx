import type { EChartsOption } from 'echarts'
import { EChartCard } from '../EChartCard'
import { useWorkbench } from '../../context/workbench'
import { chartColors } from '../../lib/echartsTheme'
import { num } from '../../lib/telemetry'

interface Props {
  label: string
  edges: number[]
  counts: number[]
  threshold: number
  markers: { name: string; value: number; color: string }[]
}
export function Histogram({ label, edges, counts, threshold, markers }: Props) {
  const { theme } = useWorkbench()
  const c = chartColors(theme)
  if (
    !counts.length ||
    edges.length !== counts.length + 1 ||
    !edges.every((x, i) => Number.isFinite(x) && (!i || x > edges[i - 1]))
  )
    return <div className="empty">No usable histogram bins returned.</div>
  const min = Math.min(edges[0], ...markers.map((m) => m.value))
  const max = Math.max(edges[edges.length - 1], ...markers.map((m) => m.value))
  const option: EChartsOption = {
    animation: false,
    grid: { left: 52, top: 24, right: 18, bottom: 36 },
    xAxis: {
      type: 'value',
      min,
      max,
      splitNumber: 6,
      axisLabel: {
        hideOverlap: true,
        formatter: (x: number) => String(+x.toPrecision(4)),
      },
      splitLine: { show: false },
    },
    yAxis: { type: 'value', min: 0, minInterval: 1, splitNumber: 4 },
    tooltip: {
      trigger: 'item',
      confine: true,
      renderMode: 'richText',
      formatter: (p) => {
        const i = (Array.isArray(p) ? p[0] : p).dataIndex
        return (
          num(edges[i], 4) +
          ' – ' +
          num(edges[i + 1], 4) +
          '\nCount   ' +
          counts[i]
        )
      },
    },
    series: [
      {
        type: 'custom',
        encode: { x: [0, 1], y: 2 },
        data: counts.map((n, i) => [edges[i], edges[i + 1], n]),
        renderItem: ({ dataIndex: i }, api) => {
          const [left, top] = api.coord([edges[i], counts[i]])
          const [right, bottom] = api.coord([edges[i + 1], 0])
          const cut = Math.min(
            right,
            Math.max(left, api.coord([threshold, 0])[0]),
          )
          // Split only the fill, never the observed count of a straddling bin.
          const rect = (x: number, end: number, fill: string) => ({
            type: 'rect' as const,
            shape: {
              x,
              y: top,
              width: Math.max(0, end - x),
              height: bottom - top,
            },
            style: { fill, opacity: 0.78, stroke: c.panel, lineWidth: 0.5 },
          })
          return {
            type: 'group',
            children: [rect(left, cut, '#3D7A5A'), rect(cut, right, '#B24C3D')],
          }
        },
      },
      {
        type: 'line',
        silent: true,
        data: [],
        markArea: {
          silent: true,
          itemStyle: { color: '#B24C3D', opacity: 0.06 },
          data: [[{ xAxis: threshold }, { xAxis: max }]],
        },
        markLine: {
          symbol: 'none',
          silent: true,
          label: { show: false },
          data: markers.map((m) => ({
            name: m.name,
            xAxis: m.value,
            lineStyle: { color: m.color, type: 'dashed' as const, width: 1.4 },
          })),
        },
      },
    ],
  }
  return (
    <>
      <div className="cluster chart-key">
        {markers.map((m) => (
          <span key={m.name} title={String(m.value)}>
            <i style={{ background: m.color }} />
            {m.name} <code>{num(m.value, 4)}</code>
          </span>
        ))}
      </div>
      <EChartCard label={label} option={option} height={246} />
    </>
  )
}
