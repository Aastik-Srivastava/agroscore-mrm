import type {
  CalibrationData,
  OODCheckData,
  ShapConformanceData,
} from '../../api/types'
import { chartColors, mono } from '../../lib/echartsTheme'
import { num, pct } from '../../lib/telemetry'
import { useWorkbench } from '../../context/workbench'
import { EChartCard } from '../EChartCard'
import { Histogram } from './Histogram'

const percentage = (v: number) => pct(v, 0)
export function Calibration({ data: d }: { data: CalibrationData }) {
  const c = chartColors(useWorkbench().theme)
  const bins = d.reliability_bins
  const points = bins
    .filter((b) => b.count > 0)
    .sort((a, b) => a.mean_pred - b.mean_pred)
  const axis = {
    type: 'value' as const,
    min: 0,
    max: 1,
    interval: 0.25,
    axisLabel: { formatter: percentage, hideOverlap: true },
  }
  return (
    <>
      <div className="readouts">
        {Object.entries({
          'Brier score': num(d.brier_score, 4),
          'Brier skill': num(d.brier_skill_score, 4),
          'Log loss': num(d.log_loss, 4),
          'ECE-10': pct(d.ece_10),
          'O/E ratio': num(d.oe_ratio, 3),
        }).map(([k, v]) => (
          <div key={k}>
            {k}
            <strong className="metric">{v}</strong>
          </div>
        ))}
      </div>
      <div className="calibration">
        <div>
          <h3>Observed default rate</h3>
          <div className="square-grid">
            <EChartCard
              height="100%"
              label="Observed default rate versus mean predicted PD, with counts below"
              option={{
                grid: [
                  {
                    left: 54,
                    right: 20,
                    top: 16,
                    bottom: 120,
                    outerBoundsMode: 'none',
                  },
                  {
                    left: 54,
                    right: 20,
                    bottom: 34,
                    height: 56,
                    outerBoundsMode: 'none',
                  },
                ],
                xAxis: [
                  { ...axis, axisLabel: { show: false } },
                  { ...axis, gridIndex: 1 },
                ],
                yAxis: [
                  axis,
                  {
                    type: 'value',
                    gridIndex: 1,
                    splitNumber: 2,
                    minInterval: 1,
                    splitLine: { show: false },
                  },
                ],
                tooltip: {
                  confine: true,
                  renderMode: 'richText',
                  formatter: (p) => {
                    const item = Array.isArray(p) ? p[0] : p
                    const b = (item.seriesIndex === 2 ? bins : points)[
                      item.dataIndex
                    ]
                    return (
                      pct(b.bin_low) +
                      ' – ' +
                      pct(b.bin_high) +
                      '\nCount   ' +
                      b.count +
                      (b.count
                        ? '\nPredicted   ' +
                          pct(b.mean_pred) +
                          '\nObserved   ' +
                          pct(b.empirical_rate)
                        : '')
                    )
                  },
                },
                series: [
                  {
                    type: 'line',
                    silent: true,
                    symbol: 'none',
                    lineStyle: { type: 'dashed', color: c.muted, width: 1 },
                    data: [
                      [0, 0],
                      [1, 1],
                    ],
                  },
                  {
                    type: 'line',
                    symbol: 'circle',
                    symbolSize: 7,
                    color: c.baseline,
                    data: points.map((b) => [b.mean_pred, b.empirical_rate]),
                  },
                  {
                    type: 'custom',
                    xAxisIndex: 1,
                    yAxisIndex: 1,
                    encode: { x: [0, 1], y: 2 },
                    data: bins.map((b) => [b.bin_low, b.bin_high, b.count]),
                    renderItem: ({ dataIndex: i }, api) => {
                      const b = bins[i]
                      const [x, y] = api.coord([b.bin_low, b.count])
                      const [end, bottom] = api.coord([b.bin_high, 0])
                      return {
                        type: 'rect',
                        shape: {
                          x: x + 1,
                          y,
                          width: Math.max(0, end - x - 2),
                          height: bottom - y,
                        },
                        style: { fill: c.baseline, opacity: 0.36 },
                      }
                    },
                  },
                ],
              }}
            />
          </div>
          <p className="note text-center">
            Predicted PD · bin counts below reliability curve
          </p>
        </div>
        <div className="cal-notes">
          <span className="eyebrow">Out-of-time cohort</span>
          <h2>
            {d.observed_rate > d.expected_rate
              ? 'Under-prediction'
              : d.observed_rate < d.expected_rate
                ? 'Over-prediction'
                : 'Rates aligned'}
          </h2>
          <dl>
            <div>
              <dt>Observed rate</dt>
              <dd>{pct(d.observed_rate)}</dd>
            </div>
            <div>
              <dt>Expected rate</dt>
              <dd>{pct(d.expected_rate)}</dd>
            </div>
            <div>
              <dt>Observed − expected</dt>
              <dd>{num((d.observed_rate - d.expected_rate) * 100)} pp</dd>
            </div>
          </dl>
          <p className="note">
            The dashed diagonal shows perfect calibration. Above it, observed
            defaults exceed predicted probabilities.
          </p>
        </div>
      </div>
    </>
  )
}

export function OODDiagnostics({ data: d }: { data: OODCheckData }) {
  const c = chartColors(useWorkbench().theme)
  const distances = d.queried_points.map((p) => p.distance)
  const min = Math.min(...distances, d.threshold),
    max = Math.max(...distances, d.threshold)
  const width = (max - min || 1) / 20
  const edges = Array.from({ length: 21 }, (_, i) => min + i * width)
  edges[20] = max === min ? min + 1 : max
  const counts = Array<number>(20).fill(0)
  for (const distance of distances)
    counts[Math.min(19, Math.floor((distance - min) / width))]++
  return (
    <>
      <div className="cluster diagnostics">
        <span>
          99th percentile{' '}
          <code title={String(d.threshold)}>{num(d.threshold, 4)}</code>
        </span>
        <span>
          OOD rate <code>{pct(d.ood_rate)}</code>
        </span>
        <span>
          Outside support{' '}
          <code>
            {d.n_ood} / {d.n_total}
          </code>
        </span>
      </div>
      <div className="paired">
        <div>
          <h3>PCA projection</h3>
          <div className="cluster chart-key">
            <span>
              <i style={{ background: c.baseline }} />
              Baseline
            </span>
            <span>
              <i style={{ background: '#3D7A5A' }} />
              Query
            </span>
            <span>
              <i className="diamond" />
              OOD
            </span>
          </div>
          <EChartCard
            height={246}
            label="First two principal components of the baseline and query samples"
            option={{
              animation: false,
              grid: { top: 22, bottom: 48, left: 50, right: 15 },
              xAxis: {
                type: 'value',
                name: 'PC1',
                nameLocation: 'middle',
                nameGap: 29,
                scale: true,
              },
              yAxis: { type: 'value', name: 'PC2', scale: true },
              tooltip: {
                confine: true,
                renderMode: 'richText',
                formatter: (p) => {
                  const item = Array.isArray(p) ? p[0] : p
                  const point = (
                    item.seriesIndex === 0 ? d.baseline_ring : d.queried_points
                  )[item.dataIndex]
                  return (
                    item.seriesName +
                    ' · ' +
                    (point.is_ood ? 'OOD' : 'In support') +
                    '\nDistance   ' +
                    num(point.distance, 4) +
                    '\nPC1   ' +
                    num(point.x) +
                    '    PC2   ' +
                    num(point.y)
                  )
                },
              },
              series: [
                {
                  type: 'scatter',
                  name: 'Baseline',
                  symbolSize: 5,
                  itemStyle: { color: c.baseline, opacity: 0.38 },
                  data: d.baseline_ring.map((p) => [p.x, p.y]),
                },
                {
                  type: 'scatter',
                  name: 'Query',
                  data: d.queried_points.map((p) => ({
                    value: [p.x, p.y, p.distance],
                    symbol: p.is_ood ? 'diamond' : 'circle',
                    symbolSize: p.is_ood ? 10 : 6,
                    itemStyle: {
                      color: p.is_ood ? '#B24C3D' : '#3D7A5A',
                      opacity: p.is_ood
                        ? 1
                        : 0.35 +
                          0.6 * Math.min(1, p.distance / (d.threshold || 1)),
                    },
                  })),
                },
              ],
            }}
          />
        </div>
        <div>
          <h3>Mahalanobis distance · 28D</h3>
          {distances.length ? (
            <Histogram
              label="Sampled query distances against the 99th percentile"
              counts={counts}
              edges={edges}
              threshold={d.threshold}
              markers={[
                { name: 'Cutoff', value: d.threshold, color: '#B24C3D' },
              ]}
            />
          ) : (
            <p className="empty">No query points returned</p>
          )}
        </div>
      </div>
      <p className="note">
        Charts use <code>{distances.length}</code> returned query points. Counts
        above cover the full cohort. The cutoff applies in 28 standardized
        dimensions. PCA shows only two.
      </p>
    </>
  )
}

export function RankAudit({ data: d }: { data: ShapConformanceData }) {
  const c = chartColors(useWorkbench().theme)
  const rows = [...d.rank_table].sort(
    (a, b) => a.baseline_rank - b.baseline_rank,
  )
  const diff = [
    ['Entered', d.stressed_top5.filter((f) => !d.baseline_top5.includes(f))],
    ['Exited', d.baseline_top5.filter((f) => !d.stressed_top5.includes(f))],
  ] as const
  return (
    <>
      <div className="cluster diagnostics">
        <span>
          Spearman ρ <code>{num(d.spearman_rho, 4)}</code>
        </span>
        <span>
          Kendall τ <code>{num(d.kendall_tau, 4)}</code>
        </span>
        <span>
          Top-5 Jaccard <code>{num(d.top5_jaccard, 3)}</code>
        </span>
      </div>
      <div className="cluster">
        {diff.map(([label, items]) => (
          <span className="pill" key={label}>
            {label} top 5 · {items.join(', ') || 'None'}
          </span>
        ))}
      </div>
      <div className="cluster chart-key">
        <span>
          <i style={{ background: c.baseline }} />
          Baseline rank
        </span>
        <span>
          <i style={{ background: '#B8862D' }} />
          Moved
        </span>
        <span>
          <i className="diamond" />
          Crossed top 5
        </span>
      </div>
      <div className="rank-scroll">
        {rows.length ? (
          <EChartCard
            label="Feature rank shifts ordered by baseline importance"
            height={rows.length * 24 + 56}
            className="rank-plot"
            option={{
              animation: false,
              grid: {
                left: 176,
                right: 34,
                top: 38,
                bottom: 12,
                outerBoundsMode: 'none',
              },
              xAxis: {
                type: 'value',
                position: 'top',
                min: 1,
                max: Math.max(
                  2,
                  ...rows.flatMap((r) => [r.baseline_rank, r.stressed_rank]),
                ),
                minInterval: 1,
                splitNumber: 9,
              },
              yAxis: {
                type: 'category',
                inverse: true,
                data: rows.map((r) => r.feature),
                axisLabel: { interval: 0, fontSize: 11 },
                splitLine: { show: false },
              },
              tooltip: {
                trigger: 'axis',
                confine: true,
                renderMode: 'richText',
                formatter: (p) => {
                  const r = rows[(Array.isArray(p) ? p[0] : p).dataIndex]
                  return (
                    r.feature +
                    '\nRank   ' +
                    r.baseline_rank +
                    ' → ' +
                    r.stressed_rank +
                    '\nShift   ' +
                    r.rank_shift +
                    '\nMean |SHAP|   ' +
                    num(r.baseline_mean_abs_shap, 5) +
                    ' → ' +
                    num(r.stressed_mean_abs_shap, 5)
                  )
                },
              },
              series: [
                {
                  type: 'custom',
                  encode: { x: [0, 1], y: 2 },
                  data: rows.map((r, i) => [
                    r.baseline_rank,
                    r.stressed_rank,
                    i,
                  ]),
                  renderItem: ({ dataIndex: i }, api) => {
                    const row = rows[i]
                    const [x, y] = api.coord([row.baseline_rank, i])
                    const end = api.coord([row.stressed_rank, i])[0]
                    const flip =
                      row.baseline_rank <= 5 !== row.stressed_rank <= 5
                    const color = flip
                      ? '#B24C3D'
                      : x === end
                        ? c.baseline
                        : '#B8862D'
                    return {
                      type: 'group',
                      children: [
                        {
                          type: 'line',
                          shape: { x1: x, x2: end, y1: y, y2: y },
                          style: { stroke: color, lineWidth: 1.5 },
                        },
                        {
                          type: 'circle',
                          shape: { cx: x, cy: y, r: 4 },
                          style: { fill: c.baseline },
                        },
                        {
                          type: 'polygon',
                          shape: {
                            points: [
                              [end, y - 5],
                              [end + 5, y],
                              [end, y + 5],
                              [end - 5, y],
                            ],
                          },
                          style: { fill: color, opacity: x === end ? 0 : 1 },
                        },
                        {
                          type: 'text',
                          style: {
                            x: Math.max(x, end) + 9,
                            y,
                            text: row.rank_shift
                              ? (row.rank_shift > 0 ? '+' : '') + row.rank_shift
                              : '',
                            font: '10px ' + mono,
                            fill: c.muted,
                            verticalAlign: 'middle',
                          },
                        },
                      ],
                    }
                  },
                },
              ],
            }}
          />
        ) : (
          <div className="empty">No feature ranks returned</div>
        )}
      </div>
    </>
  )
}
