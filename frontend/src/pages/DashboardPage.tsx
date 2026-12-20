import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  useAlertEvents,
  useAlertRules,
  useDevices,
  useDeviceSeries,
  useLatestSamples,
  useScenarios,
} from '../api/hooks'
import { StatusLabel } from '../components/StatusLabel'
import { TrendChart, type ChartThresholds } from '../components/TrendChart'
import { buildSeries } from '../lib/telemetry'

const POLL_MS = 12_000 // 12 s poll; paused automatically while the tab is hidden

const WINDOW_OPTIONS = [
  { label: 'All', ms: 0 },
  { label: '1h', ms: 3_600_000 },
  { label: '6h', ms: 21_600_000 },
  { label: '24h', ms: 86_400_000 },
] as const

function KpiCard({
  label,
  value,
  detail,
  to,
}: {
  label: string
  value: string | number
  detail?: string
  to?: string
}) {
  const body = (
    <>
      <span className="nv-kpi__label">{label}</span>
      <span className="nv-kpi__value">{value}</span>
      {detail && <span className="nv-kpi__detail">{detail}</span>}
    </>
  )
  if (to) {
    return (
      <Link className="nv-kpi nv-kpi--link" to={to}>
        {body}
      </Link>
    )
  }
  return <div className="nv-kpi">{body}</div>
}

function relativeLabel(iso: string): string {
  const diffMs = Date.now() - Date.parse(iso)
  if (!Number.isFinite(diffMs) || diffMs < 60_000) return 'just now'
  const min = Math.floor(diffMs / 60_000)
  if (min < 60) return `${min}m ago`
  const h = Math.floor(min / 60)
  if (h < 24) return `${h}h ago`
  return `${Math.floor(h / 24)}d ago`
}

function utcClock(ms: number): string {
  return ms > 0 ? new Date(ms).toISOString().slice(11, 19) + 'Z' : '—'
}

export function DashboardPage() {
  const devicesQuery = useDevices({ page_size: 100 }, { refetchInterval: POLL_MS })
  const scenariosQuery = useScenarios({ page_size: 20 }, { refetchInterval: POLL_MS })
  const latestQuery = useLatestSamples({ page_size: 100 }, { refetchInterval: POLL_MS })
  const openAlertsQuery = useAlertEvents(
    { status: 'OPEN', page_size: 200 },
    { refetchInterval: POLL_MS },
  )
  const rulesQuery = useAlertRules({ page_size: 100 }, { refetchInterval: POLL_MS })

  const devices = useMemo(() => devicesQuery.data?.items ?? [], [devicesQuery.data])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const activeDeviceId = selectedId ?? devices[0]?.id ?? null
  const device = devices.find((d) => d.id === activeDeviceId) ?? null

  const [windowSel, setWindowSel] = useState<{ ms: number; from?: string }>({ ms: 0 })
  const seriesQuery = useDeviceSeries(
    activeDeviceId,
    { limit: 200, from: windowSel.from },
    { refetchInterval: POLL_MS },
  )

  const refreshAll = () => {
    void devicesQuery.refetch()
    void scenariosQuery.refetch()
    void latestQuery.refetch()
    void openAlertsQuery.refetch()
    void rulesQuery.refetch()
    void seriesQuery.refetch()
  }

  const lastUpdated = Math.max(
    devicesQuery.dataUpdatedAt,
    scenariosQuery.dataUpdatedAt,
    latestQuery.dataUpdatedAt,
    openAlertsQuery.dataUpdatedAt,
    rulesQuery.dataUpdatedAt,
    seriesQuery.dataUpdatedAt,
  )

  const counts = useMemo(() => {
    const c = { online: 0, offline: 0, degraded: 0 }
    for (const d of devices) {
      if (d.status === 'ONLINE') c.online += 1
      else if (d.status === 'OFFLINE') c.offline += 1
      else if (d.status === 'DEGRADED') c.degraded += 1
    }
    return c
  }, [devices])

  const openAlerts = useMemo(() => {
    const items = openAlertsQuery.data?.items ?? []
    return {
      total: openAlertsQuery.data?.total ?? null,
      warning: items.filter((e) => e.severity === 'WARNING').length,
      critical: items.filter((e) => e.severity === 'CRITICAL').length,
    }
  }, [openAlertsQuery.data])

  const activeScenario = scenariosQuery.data?.items.find((s) => s.is_active) ?? null
  const latestAt = useMemo(() => {
    const items = latestQuery.data?.items ?? []
    if (items.length === 0) return null
    return items
      .map((s) => s.recorded_at)
      .sort()
      .at(-1) ?? null
  }, [latestQuery.data])

  const points = useMemo(() => buildSeries(seriesQuery.data?.items ?? []), [seriesQuery.data])

  const chartThresholds = useMemo(() => {
    const rules = rulesQuery.data?.items ?? []
    const pick = (metrics: string[]): ChartThresholds | undefined => {
      for (const metric of metrics) {
        const rule = rules.find(
          (r) =>
            r.enabled &&
            r.metric === metric &&
            (r.scope_type === 'GLOBAL' ||
              (r.scope_type === 'DEVICE' && r.scope_ref === String(activeDeviceId)) ||
              (r.scope_type === 'DEVICE_TYPE' && device !== null && r.scope_ref === device.type)),
        )
        if (rule) {
          return { warning: rule.warning_threshold, critical: rule.critical_threshold }
        }
      }
      return undefined
    }
    return {
      latency: pick(['latency_ms']),
      loss: pick(['packet_loss_pct']),
      cpu: pick(['cpu_pct', 'memory_pct']),
      util: pick(['bandwidth_util_pct']),
    }
  }, [rulesQuery.data, activeDeviceId, device])

  return (
    <section aria-labelledby="dashboard-heading">
      <header className="nv-page-head">
        <h1 id="dashboard-heading">Monitoring dashboard</h1>
        <span
          className="nv-live"
          title={`Polling every ${POLL_MS / 1000} s while the tab is visible`}
        >
          <span className="nv-live__dot" aria-hidden="true" />
          live · {POLL_MS / 1000} s · updated {utcClock(lastUpdated)}
        </span>
        <button type="button" className="btn" onClick={refreshAll}>
          Refresh now
        </button>
      </header>

      <div className="nv-kpi-grid">
        <KpiCard label="Total devices" value={devicesQuery.data?.total ?? '…'} />
        <KpiCard label="Online" value={counts.online} detail="status ONLINE" />
        <KpiCard label="Offline" value={counts.offline} detail="status OFFLINE" />
        <KpiCard
          label="Degraded"
          value={counts.degraded}
          detail="status DEGRADED"
        />
        <KpiCard
          label="Open alerts"
          value={openAlerts.total ?? '…'}
          detail={`${openAlerts.warning} warning · ${openAlerts.critical} critical`}
          to="/alerts"
        />
        <KpiCard
          label="Active scenario"
          value={activeScenario ? activeScenario.name : 'No active scenario'}
          detail={activeScenario ? `mode: ${activeScenario.mode}` : 'historical data shown'}
        />
        <KpiCard
          label="Latest sample"
          value={latestAt ? relativeLabel(latestAt) : '—'}
          detail={
            latestAt
              ? new Date(latestAt).toISOString().replace('T', ' ').slice(0, 19) + 'Z'
              : 'no samples yet'
          }
        />
      </div>

      <div className="nv-device-picker">
        <label htmlFor="chart-device">Trend device</label>
        <select
          id="chart-device"
          value={activeDeviceId ?? ''}
          onChange={(e) => setSelectedId(Number(e.target.value))}
        >
          {devices.map((d) => (
            <option key={d.id} value={d.id}>
              {d.hostname} ({d.mgmt_ip}) — {d.status}
            </option>
          ))}
        </select>
        <label htmlFor="chart-window">Window</label>
        <select
          id="chart-window"
          value={windowSel.ms}
          onChange={(e) => {
            const ms = Number(e.target.value)
            setWindowSel(ms > 0 ? { ms, from: new Date(Date.now() - ms).toISOString() } : { ms })
          }}
        >
          {WINDOW_OPTIONS.map((o) => (
            <option key={o.ms} value={o.ms}>
              {o.label}
            </option>
          ))}
        </select>
        {device && <StatusLabel status={device.status} />}
        <span className="nv-muted">
          {points.length} sample{points.length === 1 ? '' : 's'} loaded
        </span>
      </div>

      <div className="nv-charts">
        <TrendChart
          title="Latency (ms)"
          points={points}
          fields={[{ key: 'latency', name: 'latency_ms', color: '#4fc3f7' }]}
          ariaUnit=" ms"
          thresholds={chartThresholds.latency}
        />
        <TrendChart
          title="Packet loss (%)"
          points={points}
          fields={[{ key: 'loss', name: 'packet_loss_pct', color: '#ef5350' }]}
          ariaUnit=" %"
          thresholds={chartThresholds.loss}
        />
        <TrendChart
          title="CPU / memory (%)"
          points={points}
          fields={[
            { key: 'cpu', name: 'cpu_pct', color: '#66bb6a' },
            { key: 'memory', name: 'memory_pct', color: '#ffa726' },
          ]}
          ariaUnit=" %"
          thresholds={chartThresholds.cpu}
        />
        <TrendChart
          title="Bandwidth utilisation (%)"
          points={points}
          fields={[{ key: 'util', name: 'bandwidth_util_pct', color: '#ab47bc' }]}
          ariaUnit=" %"
          thresholds={chartThresholds.util}
        />
      </div>
    </section>
  )
}
