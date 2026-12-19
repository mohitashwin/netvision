import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import {
  useDevice,
  useDeviceSeries,
  useInterfaceSeries,
  useInterfaces,
} from '../api/hooks'
import { ErrorPanel } from '../components/ErrorPanel'
import { StatusLabel } from '../components/StatusLabel'
import { SyntheticBadge } from '../components/SyntheticBadge'
import { TrendChart } from '../components/TrendChart'
import { buildSeries } from '../lib/telemetry'

interface WindowForm {
  from: string
  to: string
  interval: string
}

function toIsoOrNull(local: string): string | undefined {
  if (!local) return undefined
  const d = new Date(local)
  return Number.isNaN(d.getTime()) ? undefined : d.toISOString()
}

function InterfaceSeriesPanel({ interfaceId }: { interfaceId: number }) {
  const q = useInterfaceSeries(interfaceId, { limit: 200 })
  const points = useMemo(() => buildSeries(q.data?.items ?? []), [q.data])
  return (
    <div className="nv-if-series">
      <ErrorPanel error={q.error} />
      {q.isPending && (
        <p role="status" className="nv-muted">
          Loading interface series…
        </p>
      )}
      {!q.isPending && points.length === 0 && (
        <p className="nv-muted">No interface samples for this window.</p>
      )}
      {points.length > 0 && (
        <TrendChart
          title={`Interface ${interfaceId} — latency (ms) / utilisation (%)`}
          points={points}
          fields={[
            { key: 'latency', name: 'latency_ms', color: '#4fc3f7' },
            { key: 'util', name: 'bandwidth_util_pct', color: '#ab47bc' },
          ]}
          ariaUnit=" ms/%"
          height={180}
        />
      )}
    </div>
  )
}

export function DeviceDetailPage() {
  const { id } = useParams()
  const deviceId = Number(id)

  const deviceQuery = useDevice(Number.isFinite(deviceId) ? deviceId : null)
  const device = deviceQuery.data ?? null

  const [form, setForm] = useState<WindowForm>({ from: '', to: '', interval: '' })
  const [applied, setApplied] = useState<WindowForm>({ from: '', to: '', interval: '' })

  const seriesParams = useMemo(
    () => ({
      from: toIsoOrNull(applied.from),
      to: toIsoOrNull(applied.to),
      interval: applied.interval ? Number(applied.interval) : undefined,
      limit: 200,
    }),
    [applied],
  )

  const seriesQuery = useDeviceSeries(
    Number.isFinite(deviceId) ? deviceId : null,
    seriesParams,
    { enabled: Number.isFinite(deviceId) && device !== null },
  )
  const points = useMemo(() => buildSeries(seriesQuery.data?.items ?? []), [seriesQuery.data])

  const ifacesQuery = useInterfaces(
    { device_id: deviceId, page_size: 50 },
    { enabled: Number.isFinite(deviceId) && device !== null },
  )

  const [openInterface, setOpenInterface] = useState<number | null>(null)

  if (deviceQuery.isPending) {
    return (
      <p role="status" className="nv-muted">
        Loading device…
      </p>
    )
  }
  if (deviceQuery.error) {
    return (
      <section>
        <h1>Device not found</h1>
        <ErrorPanel
          error={deviceQuery.error}
          hint="The device id may not exist in inventory (404 DEVICE_NOT_FOUND)."
        />
      </section>
    )
  }
  if (!device) {
    return (
      <section>
        <h1>Device not found</h1>
        <p className="nv-muted">No device with id {id} exists in inventory.</p>
      </section>
    )
  }

  return (
    <section aria-labelledby="device-heading">
      <header className="nv-page-head">
        <h1 id="device-heading">{device.hostname}</h1>
        <StatusLabel status={device.status} />
        <span className="nv-muted">
          {device.type} · {device.vendor} {device.model} · {device.mgmt_ip}
        </span>
      </header>

      <ErrorPanel error={deviceQuery.error} />

      <dl className="nv-meta-grid">
        <dt>Location</dt>
        <dd>{device.location_id}</dd>
        <dt>Serial</dt>
        <dd>{device.serial ?? '—'}</dd>
        <dt>OS image</dt>
        <dd>{device.os_image ?? '—'}</dd>
        <dt>Notes</dt>
        <dd>{device.notes ?? '—'}</dd>
        <dt>Metadata</dt>
        <dd>
          {Object.keys(device.metadata).length === 0
            ? '—'
            : Object.entries(device.metadata)
                .map(([k, v]) => `${k}=${String(v)}`)
                .join(' · ')}
        </dd>
      </dl>

      <section aria-labelledby="telemetry-heading" className="nv-device-telemetry">
        <header className="nv-page-head">
          <h2 id="telemetry-heading">Telemetry window</h2>
          <SyntheticBadge />
        </header>

        <form
          className="nv-filters"
          onSubmit={(e) => {
            e.preventDefault()
            setApplied(form)
          }}
        >
          <label htmlFor="win-from">From</label>
          <input
            id="win-from"
            type="datetime-local"
            value={form.from}
            onChange={(e) => setForm({ ...form, from: e.target.value })}
          />
          <label htmlFor="win-to">To</label>
          <input
            id="win-to"
            type="datetime-local"
            value={form.to}
            onChange={(e) => setForm({ ...form, to: e.target.value })}
          />
          <label htmlFor="win-interval">Interval</label>
          <select
            id="win-interval"
            value={form.interval}
            onChange={(e) => setForm({ ...form, interval: e.target.value })}
          >
            <option value="">raw samples</option>
            <option value="60">1 min grid</option>
            <option value="300">5 min grid</option>
            <option value="600">10 min grid</option>
            <option value="3600">1 h grid</option>
          </select>
          <button type="submit" className="btn btn--primary">
            Apply window
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              const cleared = { from: '', to: '', interval: '' }
              setForm(cleared)
              setApplied(cleared)
            }}
          >
            Clear
          </button>
        </form>

        <ErrorPanel error={seriesQuery.error} hint="Check the time window (to must be after from)." />

        {points.length === 0 && !seriesQuery.isPending && (
          <p className="nv-muted">No samples in this window — try clearing the filters.</p>
        )}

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
            title="Bandwidth in / out (Mbps)"
            points={points}
            fields={[
              { key: 'bandwidthIn', name: 'bandwidth_in_mbps', color: '#26a69a' },
              { key: 'bandwidthOut', name: 'bandwidth_out_mbps', color: '#ec407a' },
            ]}
            ariaUnit=" Mbps"
          />
        </div>
      </section>

      <section aria-labelledby="interfaces-heading">
        <h2 id="interfaces-heading">Interfaces ({ifacesQuery.data?.total ?? 0})</h2>
        <ErrorPanel error={ifacesQuery.error} />
        <table className="nv-table">
          <caption className="nv-visually-hidden">
            Interfaces of {device.hostname}
          </caption>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Name</th>
              <th scope="col">Speed</th>
              <th scope="col">IP</th>
              <th scope="col">Admin</th>
              <th scope="col">Oper</th>
              <th scope="col">Series</th>
            </tr>
          </thead>
          <tbody>
            {(ifacesQuery.data?.items ?? []).map((i) => (
              <tr key={i.id}>
                <td>{i.id}</td>
                <td>{i.name}</td>
                <td>{i.speed_mbps} Mbps</td>
                <td>{i.ip_address ?? '—'}</td>
                <td>{i.admin_status}</td>
                <td>
                  <StatusLabel status={i.oper_status} />
                </td>
                <td>
                  <button
                    type="button"
                    className="btn btn--small"
                    aria-expanded={openInterface === i.id}
                    onClick={() =>
                      setOpenInterface(openInterface === i.id ? null : i.id)
                    }
                  >
                    {openInterface === i.id ? 'Hide series' : 'Show series'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {openInterface !== null && (
          <InterfaceSeriesPanel key={openInterface} interfaceId={openInterface} />
        )}
      </section>
    </section>
  )
}
