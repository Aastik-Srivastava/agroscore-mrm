import type { ReactNode } from 'react'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { EChartCard } from './EChartCard'
interface Props {
  label: string
  value: string | number
  delta?: number
  suffix?: string
  sparkline?: number[]
  caption?: string
  children?: ReactNode
}
export function KpiCard({
  label,
  value,
  delta,
  suffix = '',
  sparkline,
  caption,
  children,
}: Props) {
  const Arrow = !delta ? Minus : delta > 0 ? ArrowUpRight : ArrowDownRight
  return (
    <article className="kpi">
      <h3>{label}</h3>
      <div className="flex items-center justify-between gap-2">
        <strong className="metric">{value}</strong>
        {sparkline?.length ? (
          <EChartCard
            className="w-1/3"
            height={34}
            label={label + ' trend'}
            option={{
              animation: false,
              grid: { left: 1, right: 1, top: 3, bottom: 3 },
              xAxis: { type: 'category', show: false, boundaryGap: false },
              yAxis: { type: 'value', scale: true, show: false },
              series: [{ type: 'line', showSymbol: false, data: sparkline }],
            }}
          />
        ) : null}
      </div>
      {delta != null && (
        <span className="metric inline-flex items-center gap-1">
          <Arrow size={14} />
          {delta > 0 ? '+' : ''}
          {delta}
          {suffix}
        </span>
      )}
      {caption && <p>{caption}</p>}
      {children}
    </article>
  )
}
