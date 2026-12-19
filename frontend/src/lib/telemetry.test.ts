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
})
