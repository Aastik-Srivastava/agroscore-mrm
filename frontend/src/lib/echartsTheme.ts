import type { Theme } from '../context/workbench'
export const mono = '"JetBrains Mono", monospace'
export function chartColors(theme: Theme) {
  return theme === 'dark'
    ? {
        baseline: '#6E93AF',
        ink: '#EDEBE6',
        muted: '#8C919A',
        line: '#262B31',
        panel: '#15181C',
      }
    : {
        baseline: '#2B4C65',
        ink: '#16181A',
        muted: '#5E6268',
        line: '#E3DFD6',
        panel: '#FFFFFF',
      }
}
export function echartsTheme(theme: Theme) {
  const c = chartColors(theme)
  const axis = {
    axisLabel: { fontFamily: 'Inter', color: c.muted, fontSize: 11, margin: 10 },
    axisTick: { show: false },
    axisLine: { show: false },
    splitLine: { lineStyle: { color: c.line } },
  }
  return {
    color: [c.baseline, '#3D7A5A', '#B8862D', '#B24C3D'],
    backgroundColor: 'transparent',
    textStyle: { color: c.ink, fontFamily: mono },
    categoryAxis: axis,
    valueAxis: axis,
    timeAxis: axis,
    logAxis: axis,
    legend: { textStyle: { color: c.muted, fontFamily: 'Inter' } },
    tooltip: {
      backgroundColor: c.panel,
      borderColor: c.line,
      borderWidth: 1,
      borderRadius: 6,
      padding: [8, 10],
      textStyle: {
        color: c.ink,
        fontFamily: 'Inter',
        fontSize: 12,
        lineHeight: 18,
      },
      axisPointer: {
        type: 'line',
        lineStyle: { color: c.muted, width: 1, type: 'dashed' },
      },
    },
  }
}
