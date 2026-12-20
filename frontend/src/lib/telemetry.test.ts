import { describe, expect, it } from 'vitest'
import { buildSeries, formatTimestamp, seriesSummary } from './telemetry'
import { makeSample } from '../test/fixtures'

describe('formatTimestamp', () => {
  it('renders HH:MMZ for ISO timestamps', () => {
    expect(formatTimestamp('2026-12-18T00:10:00Z')).toBe('00:10Z')
  })

  it('returns the raw value for unparseable input', () => {
    expect(formatTimestamp('not-a-date')).toBe('not-a-date')
  })
})

describe('buildSeries', () => {
  it('maps samples oldest-first into chart points', () => {
    const points = buildSeries([
      makeSample(1, '2026-12-18T00:00:00Z'),
      makeSample(1, '2026-12-18T00:10:00Z'),
    ])
    expect(points).toHaveLength(2)
    expect(points[0]!.label).toBe('00:00Z')
    expect(points[0]!.latency).toBe(5.2)
    expect(points[1]!.cpu).toBe(20.5)
    expect(points[0]!.t).toBeLessThan(points[1]!.t)
  })

  it('sorts by full UTC epoch ascending regardless of input order', () => {
    const points = buildSeries([
      makeSample(1, '2026-12-19T15:16:00Z'),
      makeSample(1, '2026-12-18T16:02:00Z'),
      makeSample(1, '2026-12-19T00:20:00Z'),
    ])
    expect(points.map((p) => p.t)).toEqual(
      [Date.parse('2026-12-18T16:02:00Z'), Date.parse('2026-12-19T00:20:00Z'), Date.parse('2026-12-19T15:16:00Z')],
    )
    expect(points[0]!.label).toBe('Dec 18 16:02Z')
    expect(points[1]!.label).toBe('Dec 19 00:20Z')
    expect(points[2]!.label).toBe('Dec 19 15:16Z')
  })

  it('prefixes labels with the date when the series crosses UTC midnight', () => {
    const points = buildSeries([
      makeSample(1, '2026-12-18T23:50:00Z'),
      makeSample(1, '2026-12-19T00:10:00Z'),
    ])
    expect(points[0]!.label).toBe('Dec 18 23:50Z')
    expect(points[1]!.label).toBe('Dec 19 00:10Z')
  })

  it('keeps compact HH:MMZ labels for single-day series', () => {
    const points = buildSeries([
      makeSample(1, '2026-12-18T00:00:00Z'),
      makeSample(1, '2026-12-18T23:50:00Z'),
    ])
    expect(points[0]!.label).toBe('00:00Z')
    expect(points[1]!.label).toBe('23:50Z')
  })

  it('carries null metrics through as null (no fake zeros)', () => {
    const s = makeSample(1, '2026-12-18T00:00:00Z')
    s.latency_ms = null
    const [point] = buildSeries([s])
    expect(point!.latency).toBeNull()
  })
})

describe('seriesSummary', () => {
  it('summarises first/last/min/max as a text alternative', () => {
    const points = buildSeries([
      makeSample(1, '2026-12-18T00:00:00Z'),
      makeSample(1, '2026-12-18T00:10:00Z'),
    ])
    points[1]!.latency = 42
    const summary = seriesSummary(points, 'latency', ' ms')
    expect(summary).toContain('2 samples')
    expect(summary).toContain('first 5.2 ms')
    expect(summary).toContain('last 42 ms')
    expect(summary).toContain('max 42 ms')
  })

  it('reports an explicit empty state', () => {
    expect(seriesSummary([], 'latency', ' ms')).toBe('No latency samples in range')
  })

  it('glues percent values to the unit (no wrapping space)', () => {
    const points = buildSeries([makeSample(1, '2026-12-18T00:00:00Z')])
    points[0]!.loss = 9.14
    const summary = seriesSummary(points, 'loss', ' %')
    expect(summary).toContain('max 9.14%')
    expect(summary).not.toContain('9.14 %')
  })
})
