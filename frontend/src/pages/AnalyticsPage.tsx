import { useMemo, useState } from 'react'
import { useAnalyticsOverview } from '../api/hooks'
import type { TrendBucket } from '../api/types'
import { ErrorPanel } from '../components/ErrorPanel'
import { SyntheticBadge } from '../components/SyntheticBadge'
import { TrendChart } from '../components/TrendChart'
import { formatTimestamp, type SeriesPoint } from '../lib/telemetry'

function KpiCard({
  label,
  value,
  detail,
}: {
  label: string
  value: string | number
  detail?: string
}) {
  return (
    <div className="nv-kpi">
      <span className="nv-kpi__label">{label}</span>
      <span className="nv-kpi__value">{value}</span>
      {detail && <span className="nv-kpi__detail">{detail}</span>}
    </div>
  )
}

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

/** datetime-local value (local wall clock) from a Date. */
function toLocalInput(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function toIso(local: string): string | undefined {
  if (!local) return undefined
  const d = new Date(local)
  return Number.isNaN(d.getTime()) ? undefined : d.toISOString()
}

function bucketPoints(buckets: TrendBucket[]): SeriesPoint[] {
  return buckets.map((b) => ({
    t: Date.parse(b.bucket_start),
    label: formatTimestamp(b.bucket_start),
    latency: b.avg_latency_ms,
    loss: b.avg_packet_loss_pct,
    cpu: null,
    memory: null,
    util: null,
    bandwidthIn: null,
    bandwidthOut: null,
  }))
}

function fmtSec(v: number | null): string {
  if (v === null) return '—'
  return v >= 60 ? `${(v / 60).toFixed(1)} min` : `${Math.round(v)} s`
}

function fmtPct(v: number | null): string {
  return v === null ? '—' : `${Math.round(v * 10) / 10}%`
}

interface WindowForm {
  from: string
  to: string
}

function defaultWindow(): WindowForm {
  const now = new Date()
  const from = new Date(now.getTime() - 24 * 3600 * 1000)
  return { from: toLocalInput(from), to: toLocalInput(now) }
}

export function AnalyticsPage() {
  const [form, setForm] = useState<WindowForm>(defaultWindow)
  const [applied, setApplied] = useState<WindowForm>(form)

  const params = useMemo(
    () => ({ from: toIso(applied.from), to: toIso(applied.to) }),
    [applied],
  )
  const query = useAnalyticsOverview(params, {
    enabled: params.from !== undefined && params.to !== undefined,
  })

  const data = query.data
  const trendPoints = useMemo(
    () => bucketPoints(data?.trends.items ?? []),
    [data?.trends.items],
  )

  const fmtTime = (iso: string) => new Date(iso).toLocaleString()

  return (
    <section aria-labelledby="analytics-heading">
      <header className="nv-page-head">
        <h1 id="analytics-heading">Analytics</h1>
        <SyntheticBadge />
      </header>
      <p className="nv-muted">
        Read-only overview computed from in-app synthetic telemetry and alert events — gaps
        are reported as coverage, never as zero.
      </p>

      <form
        className="nv-filters"
        onSubmit={(e) => {
          e.preventDefault()
          setApplied(form)
        }}
      >
        <label htmlFor="ana-from">From</label>
        <input
          id="ana-from"
          type="datetime-local"
          value={form.from}
          onChange={(e) => setForm({ ...form, from: e.target.value })}
        />
        <label htmlFor="ana-to">To</label>
        <input
          id="ana-to"
          type="datetime-local"
          value={form.to}
          onChange={(e) => setForm({ ...form, to: e.target.value })}
        />
        <button type="submit" className="btn btn--primary">
          Apply window
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => {
            const w = defaultWindow()
            setForm(w)
            setApplied(w)
          }}
        >
          Last 24 h
        </button>
      </form>

      <ErrorPanel
        error={query.error}
        hint="The window is required and `to` must be after `from` (422 otherwise)."
      />

      {query.isPending && (
        <p role="status" className="nv-muted">
          Computing overview…
        </p>
      )}

      {data && (
        <>
          <p className="nv-note">
            Window {fmtTime(data.window_from)} → {fmtTime(data.window_to)} · sampling grid{' '}
            {data.interval_seconds}s · bucket {data.availability.bucket_seconds}s
          </p>

          <div className="nv-kpi-grid">
            <KpiCard
              label="MTTR"
              value={fmtSec(data.mttr.mttr_seconds)}
              detail={
                data.mttr.mttr_seconds === null
                  ? (data.mttr.note ?? 'No completed incidents in window')
                  : `over ${data.mttr.sample_size} incident(s)`
              }
            />
            <KpiCard
              label="Incidents"
              value={data.mttr.sample_size}
              detail="completed inside the window"
            />
            <KpiCard
              label="Devices"
              value={data.availability.items.length}
              detail="with telemetry in window"
            />
            <KpiCard
              label="Flapping"
              value={data.flapping.items.length}
              detail="devices with open events"
            />
          </div>

          <section aria-labelledby="availability-heading">
            <h2 id="availability-heading">Availability</h2>
            <p className="nv-note">{data.availability.basis}</p>
            <table className="nv-table">
              <caption className="nv-visually-hidden">Per-device availability</caption>
              <thead>
                <tr>
                  <th scope="col">Device</th>
                  <th scope="col">Availability</th>
                  <th scope="col">Coverage</th>
                  <th scope="col">Buckets</th>
                  <th scope="col">Interface samples</th>
                </tr>
              </thead>
              <tbody>
                {data.availability.items.map((a) => (
                  <tr key={a.device_id}>
                    <td>{a.hostname}</td>
                    <td>
                      {a.availability_pct === null ? (
                        <span title="No interface-level samples in this window">
                          — <span className="nv-muted">(no evidence)</span>
                        </span>
                      ) : (
                        fmtPct(a.availability_pct)
                      )}
                    </td>
                    <td>{fmtPct(a.coverage_pct)}</td>
                    <td>
                      {a.buckets_covered}/{a.buckets_total}
                    </td>
                    <td>{a.interface_samples}</td>
                  </tr>
                ))}
                {data.availability.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="nv-muted">
                      No device telemetry in this window.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>

          <section aria-labelledby="trends-heading">
            <h2 id="trends-heading">Latency &amp; packet loss</h2>
            <p className="nv-note">{data.trends.basis}</p>
            {trendPoints.length === 0 ? (
              <p className="nv-muted">No samples in this window.</p>
            ) : (
              <TrendChart
                title="Average latency (ms) / packet loss (%)"
                points={trendPoints}
                fields={[
                  { key: 'latency', name: 'avg_latency_ms', color: '#4fc3f7' },
                  { key: 'loss', name: 'avg_packet_loss_pct', color: '#ef5350' },
                ]}
                ariaUnit=" ms/%"
              />
            )}
          </section>

          <section aria-labelledby="topif-heading">
            <h2 id="topif-heading">Top interfaces by utilisation</h2>
            <p className="nv-note">{data.top_interfaces.basis}</p>
            <table className="nv-table">
              <caption className="nv-visually-hidden">
                Most utilised interfaces in window
              </caption>
              <thead>
                <tr>
                  <th scope="col">#</th>
                  <th scope="col">Interface</th>
                  <th scope="col">Device</th>
                  <th scope="col">Avg util</th>
                  <th scope="col">Max util</th>
                  <th scope="col">Samples</th>
                </tr>
              </thead>
              <tbody>
                {data.top_interfaces.items.map((i, idx) => (
                  <tr key={i.interface_id}>
                    <td>{idx + 1}</td>
                    <td>
                      <code>{i.name}</code>
                    </td>
                    <td>{i.hostname}</td>
                    <td>{fmtPct(i.avg_util_pct)}</td>
                    <td>{fmtPct(i.max_util_pct)}</td>
                    <td>{i.samples}</td>
                  </tr>
                ))}
                {data.top_interfaces.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="nv-muted">
                      No interface samples in this window.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>

          <section aria-labelledby="flapping-heading">
            <h2 id="flapping-heading">Flapping devices</h2>
            <p className="nv-note">{data.flapping.basis}</p>
            <table className="nv-table">
              <caption className="nv-visually-hidden">Devices with most alert events</caption>
              <thead>
                <tr>
                  <th scope="col">Device</th>
                  <th scope="col">Events</th>
                  <th scope="col">Critical</th>
                  <th scope="col">Warning</th>
                </tr>
              </thead>
              <tbody>
                {data.flapping.items.map((f) => (
                  <tr key={f.device_id}>
                    <td>{f.hostname}</td>
                    <td>{f.events}</td>
                    <td>{f.critical}</td>
                    <td>{f.warning}</td>
                  </tr>
                ))}
                {data.flapping.items.length === 0 && (
                  <tr>
                    <td colSpan={4} className="nv-muted">
                      No alert events in this window.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>

          <section aria-labelledby="mttr-heading">
            <h2 id="mttr-heading">Mean time to resolve</h2>
            <p className="nv-note">{data.mttr.basis}</p>
            {data.mttr.mttr_seconds === null ? (
              <p className="nv-muted">{data.mttr.note ?? 'No completed incidents in window.'}</p>
            ) : (
              <p>
                <strong>{fmtSec(data.mttr.mttr_seconds)}</strong> over{' '}
                {data.mttr.sample_size} incident(s).
              </p>
            )}
          </section>
        </>
      )}
    </section>
  )
}
