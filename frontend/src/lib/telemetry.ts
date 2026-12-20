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

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** `HH:MMZ` — compact label for single-day series. */
export function formatTimestamp(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toISOString().slice(11, 16) + 'Z'
}

/** `Dec 18 16:02Z` — date-prefixed label used when the series crosses UTC midnight. */
function formatTimestampWithDate(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const s = d.toISOString()
  return `${MONTHS[Number(s.slice(5, 7)) - 1]} ${Number(s.slice(8, 10))} ${s.slice(11, 16)}Z`
}

function utcDay(iso: string): string {
  return new Date(iso).toISOString().slice(0, 10)
}

/**
 * Samples arrive oldest-first from the series endpoints, but we always sort
 * by full UTC epoch ascending so a mixed/stale payload can never scramble the
 * X axis. When the window spans more than one UTC day, time-only labels would
 * be ambiguous (16:02Z of day 1 sitting next to 14:57Z of day 2), so every
 * label gets a short date prefix instead.
 */
export function buildSeries(samples: Sample[]): SeriesPoint[] {
  const sorted = [...samples].sort(
    (a, b) => Date.parse(a.recorded_at) - Date.parse(b.recorded_at),
  )
  const crossesMidnight =
    sorted.length > 1 &&
    utcDay(sorted[0]!.recorded_at) !== utcDay(sorted[sorted.length - 1]!.recorded_at)
  return sorted.map((s) => ({
    t: Date.parse(s.recorded_at),
    label: crossesMidnight
      ? formatTimestampWithDate(s.recorded_at)
      : formatTimestamp(s.recorded_at),
    latency: s.latency_ms,
    loss: s.packet_loss_pct,
    cpu: s.cpu_pct,
    memory: s.memory_pct,
    util: s.bandwidth_util_pct,
    bandwidthIn: s.bandwidth_in_mbps,
    bandwidthOut: s.bandwidth_out_mbps,
  }))
}

/** Join a value with its unit; `%` sticks to the number (`9.14%`, never `9.14 %`). */
function withUnit(value: number, unit: string): string {
  const u = unit.trim()
  if (!u) return String(value)
  return u === '%' ? `${value}%` : `${value} ${u}`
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
  return `${values.length} samples, first ${withUnit(first, unit)}, last ${withUnit(last, unit)}, min ${withUnit(min, unit)}, max ${withUnit(max, unit)}`
}
