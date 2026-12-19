import { useMemo, useState } from 'react'
import {
  useDevices,
  useDeviceSeries,
  useLatestSamples,
  useScenarios,
} from '../api/hooks'
import { SyntheticBadge } from '../components/SyntheticBadge'
import { StatusLabel } from '../components/StatusLabel'
import { TrendChart } from '../components/TrendChart'
import { buildSeries } from '../lib/telemetry'

const POLL_MS = 12_000 // 12 s poll; paused automatically while the tab is hidden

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

export function DashboardPage() {
  const devicesQuery = useDevices({ page_size: 100 }, { refetchInterval: POLL_MS })
  const scenariosQuery = useScenarios({ page_size: 20 }, { refetchInterval: POLL_MS })
  const latestQuery = useLatestSamples({ page_size: 100 }, { refetchInterval: POLL_MS })

  const devices = useMemo(() => devicesQuery.data?.items ?? [], [devicesQuery.data])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const activeDeviceId = selectedId ?? devices[0]?.id ?? null

  const seriesQuery = useDeviceSeries(
    activeDeviceId,
    { limit: 200 },
    { refetchInterval: POLL_MS },
  )

  const refreshAll = () => {
    void devicesQuery.refetch()
    void scenariosQuery.refetch()
    void latestQuery.refetch()
    void seriesQuery.refetch()
  }

  const counts = useMemo(() => {
    const c = { online: 0, offline: 0, degraded: 0 }
    for (const d of devices) {
      if (d.status === 'ONLINE') c.online += 1
      else if (d.status === 'OFFLINE') c.offline += 1
      else if (d.status === 'DEGRADED') c.degraded += 1
    }
    return c
  }, [devices])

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
  const device = devices.find((d) => d.id === activeDeviceId) ?? null

  return (
    <section aria-labelledby="dashboard-heading">
      <header className="nv-page-head">
        <h1 id="dashboard-heading">Monitoring dashboard</h1>
        <SyntheticBadge />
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
          label="Active scenario"
          value={activeScenario ? activeScenario.name : 'None'}
          detail={activeScenario ? `mode: ${activeScenario.mode}` : 'baseline traffic'}
        />
        <KpiCard
          label="Latest sample"
          value={latestAt ? new Date(latestAt).toISOString().replace('T', ' ').slice(0, 19) + 'Z' : '—'}
          detail={latestAt ? undefined : 'no samples yet'}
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
        />
        <TrendChart
          title="Packet loss (%)"
          points={points}
          fields={[{ key: 'loss', name: 'packet_loss_pct', color: '#ef5350' }]}
          ariaUnit=" %"
        />
        <TrendChart
          title="CPU / memory (%)"
          points={points}
          fields={[
            { key: 'cpu', name: 'cpu_pct', color: '#66bb6a' },
            { key: 'memory', name: 'memory_pct', color: '#ffa726' },
          ]}
          ariaUnit=" %"
        />
        <TrendChart
          title="Bandwidth utilisation (%)"
          points={points}
          fields={[{ key: 'util', name: 'bandwidth_util_pct', color: '#ab47bc' }]}
          ariaUnit=" %"
        />
      </div>
    </section>
  )
}
