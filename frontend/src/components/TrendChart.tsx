import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { seriesSummary, type SeriesPoint } from '../lib/telemetry'

export interface TrendField {
  key: keyof SeriesPoint
  name: string
  color: string
}

export interface ChartThresholds {
  warning?: number
  critical?: number
}

/**
 * Accessible trend panel: `role=group` + aria-label and a visible text
 * summary (first/last/min/max) so the data is never colour-only.
 */
export function TrendChart({
  title,
  points,
  fields,
  ariaUnit,
  thresholds,
  height = 220,
}: {
  title: string
  points: SeriesPoint[]
  fields: TrendField[]
  ariaUnit: string
  thresholds?: ChartThresholds
  height?: number
}) {
  const summary = fields
    .map((f) => `${f.name}: ${seriesSummary(points, f.key, ariaUnit)}`)
    .join('; ')
  return (
    <figure className="nv-chart" role="group" aria-label={`${title} — ${summary}`}>
      <figcaption>{title}</figcaption>
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={points} aria-label={summary}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--nv-grid)" />
          <XAxis dataKey="label" tick={{ fontSize: 11 }} />
          <YAxis tick={{ fontSize: 11 }} width={40} />
          <Tooltip />
          <Legend />
          {thresholds?.warning !== undefined && (
            <ReferenceLine
              y={thresholds.warning}
              stroke="#f0b429"
              strokeDasharray="6 4"
              label={{
                value: `warn ${thresholds.warning}`,
                position: 'insideTopRight',
                fontSize: 10,
                fill: '#f0b429',
              }}
            />
          )}
          {thresholds?.critical !== undefined && (
            <ReferenceLine
              y={thresholds.critical}
              stroke="#ff7b72"
              strokeDasharray="6 4"
              label={{
                value: `crit ${thresholds.critical}`,
                position: 'insideTopRight',
                fontSize: 10,
                fill: '#ff7b72',
              }}
            />
          )}
          {fields.map((f) => (
            <Line
              key={String(f.key)}
              type="monotone"
              dataKey={String(f.key)}
              name={f.name}
              stroke={f.color}
              dot={false}
              strokeWidth={2}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <figcaption className="nv-chart__alt">{summary}</figcaption>
    </figure>
  )
}
