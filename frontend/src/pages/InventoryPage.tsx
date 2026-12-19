import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useDevices, useInterfaces, useLinks, useSubnets, useVlans } from '../api/hooks'
import { ErrorPanel } from '../components/ErrorPanel'
import { StatusLabel } from '../components/StatusLabel'

type TabKey = 'devices' | 'interfaces' | 'vlans' | 'subnets' | 'links'

const TABS: { key: TabKey; label: string }[] = [
  { key: 'devices', label: 'Devices' },
  { key: 'interfaces', label: 'Interfaces' },
  { key: 'vlans', label: 'VLANs' },
  { key: 'subnets', label: 'Subnets' },
  { key: 'links', label: 'Links' },
]

const PAGE_SIZE = 20

function Pager({
  page,
  total,
  onPage,
}: {
  page: number
  total: number
  onPage: (p: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  return (
    <div className="nv-pager" role="navigation" aria-label="Pagination">
      <button type="button" className="btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        ← Previous
      </button>
      <span>
        Page {page} of {pages} · {total} rows
      </span>
      <button
        type="button"
        className="btn"
        disabled={page >= pages}
        onClick={() => onPage(page + 1)}
      >
        Next →
      </button>
    </div>
  )
}

function TableShell({
  title,
  error,
  loading,
  empty,
  children,
  footer,
}: {
  title: string
  error: unknown
  loading: boolean
  empty: boolean
  children: ReactNode
  footer?: ReactNode
}) {
  return (
    <>
      <h2>{title}</h2>
      <ErrorPanel error={error} />
      {loading && (
        <p role="status" className="nv-muted">
          Loading…
        </p>
      )}
      {!loading && empty && <p className="nv-muted">No rows match the current filters.</p>}
      <div className="nv-table-wrap">{children}</div>
      {footer}
    </>
  )
}

function SearchField({
  id,
  value,
  onChange,
  placeholder,
}: {
  id: string
  value: string
  onChange: (v: string) => void
  placeholder: string
}) {
  return (
    <input
      id={id}
      type="search"
      value={value}
      placeholder={placeholder}
      onChange={(e) => onChange(e.target.value)}
      aria-label={placeholder}
    />
  )
}

function DevicesTable() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [type, setType] = useState('')
  const [status, setStatus] = useState('')
  const q = useDevices({ page, page_size: PAGE_SIZE, search, type, status })

  return (
    <TableShell
      title="Devices"
      error={q.error}
      loading={q.isPending}
      empty={(q.data?.items.length ?? 0) === 0}
      footer={<Pager page={page} total={q.data?.total ?? 0} onPage={setPage} />}
    >
      <div className="nv-filters">
        <SearchField id="dev-search" value={search} onChange={setSearch} placeholder="Search hostname / IP" />
        <label htmlFor="dev-type">Type</label>
        <select id="dev-type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All</option>
          <option>ROUTER</option>
          <option>SWITCH</option>
          <option>SERVER</option>
          <option>ENDPOINT</option>
        </select>
        <label htmlFor="dev-status">Status</label>
        <select id="dev-status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option>
          <option>ONLINE</option>
          <option>OFFLINE</option>
          <option>DEGRADED</option>
          <option>MAINTENANCE</option>
          <option>DECOMMISSIONED</option>
        </select>
      </div>
      <table className="nv-table">
        <caption className="nv-visually-hidden">Devices</caption>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Hostname</th>
            <th scope="col">Type</th>
            <th scope="col">Vendor / model</th>
            <th scope="col">Mgmt IP</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {(q.data?.items ?? []).map((d) => (
            <tr key={d.id}>
              <td>{d.id}</td>
              <td>
                <Link to={`/devices/${d.id}`}>{d.hostname}</Link>
              </td>
              <td>{d.type}</td>
              <td>
                {d.vendor} {d.model}
              </td>
              <td>{d.mgmt_ip}</td>
              <td>
                <StatusLabel status={d.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableShell>
  )
}

function InterfacesTable() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [oper, setOper] = useState('')
  const q = useInterfaces({ page, page_size: PAGE_SIZE, search, oper_status: oper })

  return (
    <TableShell
      title="Interfaces"
      error={q.error}
      loading={q.isPending}
      empty={(q.data?.items.length ?? 0) === 0}
      footer={<Pager page={page} total={q.data?.total ?? 0} onPage={setPage} />}
    >
      <div className="nv-filters">
        <SearchField id="if-search" value={search} onChange={setSearch} placeholder="Search name / IP" />
        <label htmlFor="if-oper">Oper status</label>
        <select id="if-oper" value={oper} onChange={(e) => setOper(e.target.value)}>
          <option value="">All</option>
          <option>UP</option>
          <option>DOWN</option>
          <option>TESTING</option>
        </select>
      </div>
      <table className="nv-table">
        <caption className="nv-visually-hidden">Interfaces</caption>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Device</th>
            <th scope="col">Name</th>
            <th scope="col">Speed (Mbps)</th>
            <th scope="col">IP</th>
            <th scope="col">Admin</th>
            <th scope="col">Oper</th>
          </tr>
        </thead>
        <tbody>
          {(q.data?.items ?? []).map((i) => (
            <tr key={i.id}>
              <td>{i.id}</td>
              <td>
                <Link to={`/devices/${i.device_id}`}>device {i.device_id}</Link>
              </td>
              <td>{i.name}</td>
              <td>{i.speed_mbps}</td>
              <td>{i.ip_address ?? '—'}</td>
              <td>{i.admin_status}</td>
              <td>
                <StatusLabel status={i.oper_status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableShell>
  )
}

function VlansTable() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const q = useVlans({ page, page_size: PAGE_SIZE, search })

  return (
    <TableShell
      title="VLANs"
      error={q.error}
      loading={q.isPending}
      empty={(q.data?.items.length ?? 0) === 0}
      footer={<Pager page={page} total={q.data?.total ?? 0} onPage={setPage} />}
    >
      <div className="nv-filters">
        <SearchField id="vlan-search" value={search} onChange={setSearch} placeholder="Search VLAN name" />
      </div>
      <table className="nv-table">
        <caption className="nv-visually-hidden">VLANs</caption>
        <thead>
          <tr>
            <th scope="col">VLAN ID</th>
            <th scope="col">Name</th>
            <th scope="col">Location</th>
            <th scope="col">Purpose</th>
          </tr>
        </thead>
        <tbody>
          {(q.data?.items ?? []).map((v) => (
            <tr key={v.id}>
              <td>{v.vlan_id}</td>
              <td>{v.name}</td>
              <td>{v.location_id}</td>
              <td>{v.purpose ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableShell>
  )
}

function SubnetsTable() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const q = useSubnets({ page, page_size: PAGE_SIZE, search })

  return (
    <TableShell
      title="Subnets"
      error={q.error}
      loading={q.isPending}
      empty={(q.data?.items.length ?? 0) === 0}
      footer={<Pager page={page} total={q.data?.total ?? 0} onPage={setPage} />}
    >
      <div className="nv-filters">
        <SearchField id="subnet-search" value={search} onChange={setSearch} placeholder="Search CIDR / gateway" />
      </div>
      <table className="nv-table">
        <caption className="nv-visually-hidden">Subnets</caption>
        <thead>
          <tr>
            <th scope="col">CIDR</th>
            <th scope="col">Gateway</th>
            <th scope="col">VLAN</th>
            <th scope="col">Location</th>
            <th scope="col">DHCP</th>
          </tr>
        </thead>
        <tbody>
          {(q.data?.items ?? []).map((s) => (
            <tr key={s.id}>
              <td>{s.cidr}</td>
              <td>{s.gateway_ip}</td>
              <td>{s.vlan_id ?? '—'}</td>
              <td>{s.location_id}</td>
              <td>{s.dhcp_enabled ? 'enabled' : 'disabled'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableShell>
  )
}

function LinksTable() {
  const [page, setPage] = useState(1)
  const [media, setMedia] = useState('')
  const q = useLinks({ page, page_size: PAGE_SIZE, media })

  return (
    <TableShell
      title="Links"
      error={q.error}
      loading={q.isPending}
      empty={(q.data?.items.length ?? 0) === 0}
      footer={<Pager page={page} total={q.data?.total ?? 0} onPage={setPage} />}
    >
      <div className="nv-filters">
        <label htmlFor="link-media">Media</label>
        <select id="link-media" value={media} onChange={(e) => setMedia(e.target.value)}>
          <option value="">All</option>
          <option>COPPER</option>
          <option>FIBRE</option>
          <option>SERIAL</option>
          <option>WIRELESS</option>
        </select>
      </div>
      <table className="nv-table">
        <caption className="nv-visually-hidden">Network links</caption>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Interfaces (A ↔ B)</th>
            <th scope="col">Media</th>
            <th scope="col">Speed (Mbps)</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {(q.data?.items ?? []).map((l) => (
            <tr key={l.id}>
              <td>{l.id}</td>
              <td>
                {l.a_interface_id} ↔ {l.b_interface_id}
              </td>
              <td>{l.media}</td>
              <td>{l.speed_mbps}</td>
              <td>
                <StatusLabel status={l.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableShell>
  )
}

export function InventoryPage() {
  const [tab, setTab] = useState<TabKey>('devices')

  return (
    <section aria-labelledby="inventory-heading">
      <header className="nv-page-head">
        <h1 id="inventory-heading">Inventory</h1>
      </header>
      <div className="nv-tabs" role="tablist" aria-label="Inventory resources">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            id={`tab-${t.key}`}
            aria-selected={tab === t.key}
            aria-controls={`panel-${t.key}`}
            className={tab === t.key ? 'nv-tab nv-tab--active' : 'nv-tab'}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id={`panel-${tab}`}
        aria-labelledby={`tab-${tab}`}
        className="nv-tabpanel"
      >
        {tab === 'devices' && <DevicesTable />}
        {tab === 'interfaces' && <InterfacesTable />}
        {tab === 'vlans' && <VlansTable />}
        {tab === 'subnets' && <SubnetsTable />}
        {tab === 'links' && <LinksTable />}
      </div>
    </section>
  )
}
