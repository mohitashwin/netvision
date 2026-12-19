/** Chart helpers: pure transforms from API samples to Recharts points. */
import type { Sample } from '../api/types'

export interface SeriesPoint {
  t: number
  label: string
  latency: number | null
  loss: number | null
  cpu: number | null
  memory: number | null
  util: number | null
  bandwidthIn: number | null
  bandwidthOut: number | null
}

export function formatTimestamp(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toISOString().slice(11, 16) + 'Z'
}

/** Samples arrive oldest-first from the series endpoints. */
export function buildSeries(samples: Sample[]): SeriesPoint[] {
  return samples.map((s) => ({
    t: Date.parse(s.recorded_at),
    label: formatTimestamp(s.recorded_at),
    latency: s.latency_ms,
    loss: s.packet_loss_pct,
    cpu: s.cpu_pct,
    memory: s.memory_pct,
    util: s.bandwidth_util_pct,
    bandwidthIn: s.bandwidth_in_mbps,
    bandwidthOut: s.bandwidth_out_mbps,
  }))
}

/** Human summary for chart aria-labels (text alternative, not color-only). */
export function seriesSummary(points: SeriesPoint[], field: keyof SeriesPoint, unit: string): string {
  const values = points
    .map((p) => p[field])
    .filter((v): v is number => typeof v === 'number')
  if (values.length === 0) return `No ${String(field)} samples in range`
  const first = values[0]!
  const last = values[values.length - 1]!
  const min = Math.min(...values)
  const max = Math.max(...values)
  return `${values.length} samples, first ${first}${unit}, last ${last}${unit}, min ${min}${unit}, max ${max}${unit}`
}
