import { useEffect, useRef, useState } from 'react'
import type { ECharts } from 'echarts/core'
import type { EChartsOption } from 'echarts'
import { echartsTheme } from '../lib/echartsTheme'
import { useWorkbench } from '../context/workbench'

async function loadEngine() {
  const [{ init, use: registerCharts }, { modules }] = await Promise.all([
    import('echarts/core'),
    import('../lib/chartModules'),
  ])
  registerCharts(modules)
  return { init }
}
let engine: ReturnType<typeof loadEngine> | undefined
interface Props {
  onPointClick?: (index: number) => void
  option: EChartsOption
  label: string
  height?: number | string
  className?: string
}
export function EChartCard({
  option,
  label,
  onPointClick,
  height = 300,
  className,
}: Props) {
  const { theme } = useWorkbench()
  const [renderer, setRenderer] =
    useState<Awaited<ReturnType<typeof loadEngine>>>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    engine ??= loadEngine()
    void engine.then(setRenderer, () => {
      engine = undefined
      setFailed(true)
    })
  }, [])
  const node = useRef<HTMLDivElement>(null)
  const chart = useRef<ECharts | null>(null)
  useEffect(() => {
    if (!renderer) return
    const element = node.current!
    const instance = renderer.init(element, echartsTheme(theme), {
      renderer: 'svg',
    })
    chart.current = instance
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(element)
    const resize = () => instance.resize()
    window.addEventListener('beforeprint', resize)
    return () => {
      observer.disconnect()
      window.removeEventListener('beforeprint', resize)
      instance.dispose()
      chart.current = null
    }
  }, [renderer, theme])
  useEffect(() => {
    chart.current?.setOption(
      { animationDuration: 150, animationDurationUpdate: 150, ...option },
      { notMerge: true },
    )
  }, [renderer, theme, option])
  useEffect(() => {
    const instance = chart.current
    if (!instance || !onPointClick) return
    const click = (event: { dataIndex: number }) =>
      onPointClick(event.dataIndex)
    instance.on('click', click)
    return () => {
      instance.off('click', click)
    }
  }, [renderer, theme, onPointClick])
  if (failed)
    return (
      <p role="alert" style={{ height }}>
        Chart unavailable. Reload to retry.
      </p>
    )
  return (
    <div
      ref={node}
      role="img"
      aria-label={label}
      className={className}
      style={{ height, minWidth: 0 }}
    />
  )
}
