import type { EChartsOption } from 'echarts'
import { useWorkbench } from '../../context/workbench'
import { chartColors, mono } from '../../lib/echartsTheme'
import { EChartCard } from '../EChartCard'
type Row = Record<string, unknown>
const districts = new Map([
  ['UP', 'Lucknow'],
  ['Punjab', 'Ludhiana'],
  ['Maharashtra', 'Nashik'],
  ['MP', 'Sehore'],
  ['Karnataka', 'Davanagere'],
])
function valid(rows: Row[], labels: string[], values: string[]) {
  return (
    rows.length > 0 &&
    rows.every(
      (r) =>
        labels.every((k) => typeof r[k] === 'string' && r[k].length > 0) &&
        values.every((k) => Number.isFinite(r[k])),
    )
  )
}
function chart(
  file: string,
  rows: Row[],
  blue: string,
  ink: string,
  border: string,
): { title: string; height: number; option: EChartsOption } | null {
  const tooltip = { confine: true, renderMode: 'richText' as const }
  if (file === 'benchmark_oot.csv' && valid(rows, ['model'], ['auc_roc'])) {
    const sorted = [...rows].sort(
      (a, b) => Number(b.auc_roc) - Number(a.auc_roc),
    )
    return {
      title: 'Out-of-time ROC AUC',
      height: Math.max(240, rows.length * 36 + 46),
      option: {
        grid: { top: 12, left: 170, right: 48, bottom: 38 },
        tooltip,
        xAxis: {
          type: 'value',
          min: 0,
          max: 1,
          axisLabel: { hideOverlap: true },
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: sorted.map((r) => String(r.model)),
          axisLabel: { interval: 0 },
          splitLine: { show: false },
        },
        series: [
          {
            type: 'bar',
            barMaxWidth: 16,
            name: 'ROC AUC',
            color: blue,
            data: sorted.map((r) => Number(r.auc_roc)),
            label: {
              show: true,
              position: 'right',
              color: ink,
              fontFamily: mono,
              fontSize: 10,
              formatter: (p) => Number(p.value).toFixed(4),
            },
          },
        ],
      },
    }
  }
  if (
    file === 'learning_curve_v2_summary.csv' &&
    valid(rows, ['experiment'], ['n', 'mean']) &&
    rows.every((r) => Number(r.n) > 0)
  ) {
    const sizes = [...new Set(rows.map((r) => Number(r.n)))].sort(
      (a, b) => a - b,
    )
    const groups = [...new Set(rows.map((r) => String(r.experiment)))]
    return {
      title: 'Learning curve · mean by sample size',
      height: 320,
      option: {
        tooltip: { ...tooltip, trigger: 'axis' },
        legend: { type: 'scroll', top: 0 },
        grid: { top: 50, bottom: 48, left: 65, right: 30 },
        xAxis: {
          type: 'category',
          data: sizes.map((n) => n.toLocaleString('en-US')),
          boundaryGap: false,
          axisLabel: { hideOverlap: true },
        },
        yAxis: { type: 'value', scale: true },
        series: groups.map((name) => ({
          type: 'line' as const,
          name,
          symbolSize: 6,
          data: sizes.map((n) => {
            const point = rows.find((r) => r.experiment === name && r.n === n)
            return point ? Number(point.mean) : null
          }),
        })),
      },
    }
  }
  if (
    file === 'regime_benchmark_summary.csv' &&
    valid(rows, ['regime', 'model'], ['mean_auc', 'sd_auc'])
  ) {
    const regimes = ['additive_logit', 'threshold', 'interaction', 'hybrid']
    const models = [...new Set(rows.map((r) => String(r.model)))]
    if (
      rows.length !== regimes.length * models.length ||
      !models.every((m) =>
        regimes.every((g) => rows.some((r) => r.model === m && r.regime === g)),
      )
    )
      return null
    return {
      title: 'Mean AUC by regime · hover for standard deviation',
      height: 342,
      option: {
        grid: { top: 58, left: 62, right: 55, bottom: 42 },
        legend: { type: 'scroll', top: 4 },
        tooltip: {
          ...tooltip,
          trigger: 'axis',
          formatter: (p) => {
            const values = Array.isArray(p) ? p : [p]
            const regime = regimes[values[0].dataIndex]
            return [
              regime,
              ...values.map((v) => {
                const row = rows.find(
                  (r) => r.model === v.seriesName && r.regime === regime,
                )!
                return (
                  v.seriesName +
                  '   ' +
                  Number(row.mean_auc).toFixed(4) +
                  ' ± ' +
                  Number(row.sd_auc).toFixed(4)
                )
              }),
            ].join('\n')
          },
        },
        xAxis: {
          type: 'category',
          data: regimes,
          axisLabel: { interval: 0, fontSize: 10 },
        },
        yAxis: { type: 'value', scale: true },
        series: models.map((name) => ({
          name,
          type: 'line' as const,
          symbolSize: 7,
          data: regimes.map((g) =>
            Number(
              rows.find((r) => r.model === name && r.regime === g)!.mean_auc,
            ),
          ),
        })),
      },
    }
  }
  const columns = ['default_rate', 'mean_predicted_pd', 'auc_roc', 'brier']
  if (file === 'regional.csv' && valid(rows, ['region'], columns)) {
    const regions = rows.map((r) => String(r.region))
    const labels = ['Default', 'Mean PD', 'ROC AUC', 'Brier']
    const ranges = columns.map((key) => rows.map((r) => Number(r[key])))
    return {
      title: 'Regional performance · linked telemetry districts in blue',
      height: rows.length * 40 + 60,
      option: {
        grid: {
          top: 42,
          bottom: 8,
          left: 184,
          right: 6,
          outerBoundsMode: 'none',
        },
        xAxis: {
          type: 'category',
          position: 'top',
          data: labels,
          axisLabel: { interval: 0 },
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: regions,
          axisLabel: {
            interval: 0,
            formatter: (r: string) =>
              districts.has(r)
                ? '{linked|' + r + ' · ' + districts.get(r) + '}'
                : r,
            rich: {
              linked: {
                fontFamily: mono,
                fontSize: 11,
                color: blue,
                fontWeight: 600,
              },
            },
          },
        },
        visualMap: {
          show: false,
          min: 0,
          max: 1,
          dimension: 2,
          inRange: { color: [blue + '08', blue + '50'] },
        },
        tooltip: {
          ...tooltip,
          formatter: (p) => {
            const i = (Array.isArray(p) ? p[0] : p).dataIndex
            return (
              regions[Math.floor(i / 4)] +
              ' · ' +
              labels[i % 4] +
              '\n' +
              String(rows[Math.floor(i / 4)][columns[i % 4]])
            )
          },
        },
        series: [
          {
            type: 'heatmap',
            data: rows.flatMap((r, y) =>
              columns.map((key, x) => {
                const vals = ranges[x],
                  lo = Math.min(...vals),
                  hi = Math.max(...vals)
                return [
                  x,
                  y,
                  (Number(r[key]) - lo) / (hi - lo || 1),
                  Number(r[key]),
                ]
              }),
            ),
            itemStyle: { borderWidth: 1, borderColor: border },
            label: {
              show: true,
              color: ink,
              fontFamily: mono,
              fontSize: 11,
              formatter: (p) => Number((p.value as number[])[3]).toFixed(4),
            },
          },
        ],
      },
    }
  }
  return null
}
export function BenchmarkChart({ file, rows }: { file: string; rows: Row[] }) {
  const c = chartColors(useWorkbench().theme)
  const plot = chart(file, rows, c.baseline, c.ink, c.line)
  if (!plot) return null
  return (
    <div className="archive-chart">
      <h3>{plot.title}</h3>
      <div className="overflow-x-auto">
        <div style={{ minWidth: 540 }}>
          <EChartCard
            label={plot.title}
            option={plot.option}
            height={plot.height}
          />
        </div>
      </div>
      {file === 'regional.csv' && (
        <p className="note">
          Shading scales independently within each column. Values are regional
          paper results.
        </p>
      )}
    </div>
  )
}
