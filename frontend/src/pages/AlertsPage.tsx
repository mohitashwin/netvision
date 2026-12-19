import { useState } from 'react'
import {
  useAcknowledgeEvent,
  useAlertEvents,
  useAlertRules,
  usePatchAlertRule,
  useResolveEvent,
} from '../api/hooks'
import type { AlertEvent } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { ErrorPanel } from '../components/ErrorPanel'
import { StatusLabel } from '../components/StatusLabel'
import { SyntheticBadge } from '../components/SyntheticBadge'

function fmt(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : '—'
}

function fmtNum(v: number | null): string {
  return v === null ? '—' : String(Math.round(v * 100) / 100)
}

interface EventRowProps {
  event: AlertEvent
  canMutate: boolean
  pendingId: number | null
  onAck: (id: number) => void
  onResolve: (id: number) => void
}

function EventRow({ event, canMutate, pendingId, onAck, onResolve }: EventRowProps) {
  const busy = pendingId === event.id
  return (
    <tr>
      <td>{event.id}</td>
      <td>
        <StatusLabel status={event.severity} />
      </td>
      <td>
        <StatusLabel status={event.status} />
      </td>
      <td>{event.rule_name ?? `#${event.rule_id}`}</td>
      <td>
        <code>{event.scope_key}</code>
      </td>
      <td>{fmt(event.opened_at)}</td>
      <td>{event.occurrence_count}</td>
      <td>{fmtNum(event.value_peak)}</td>
      <td>
        {canMutate && (
          <span className="nv-row-actions">
            {event.status === 'OPEN' && (
              <button
                type="button"
                className="btn btn--small"
                disabled={busy}
                onClick={() => onAck(event.id)}
              >
                Acknowledge
              </button>
            )}
            {event.status !== 'RESOLVED' && (
              <button
                type="button"
                className="btn btn--small"
                disabled={busy}
                onClick={() => onResolve(event.id)}
              >
                Resolve
              </button>
            )}
          </span>
        )}
      </td>
    </tr>
  )
}

export function AlertsPage() {
  const { canMutate } = useAuth()
  const [statusFilter, setStatusFilter] = useState('')
  const [severityFilter, setSeverityFilter] = useState('')

  const rulesQuery = useAlertRules({ page_size: 100 })
  const eventsQuery = useAlertEvents({
    page_size: 100,
    status: statusFilter || undefined,
    severity: severityFilter || undefined,
  })

  const patchRule = usePatchAlertRule()
  const ack = useAcknowledgeEvent()
  const resolve = useResolveEvent()

  const pendingId = ack.isPending
    ? (ack.variables ?? null)
    : resolve.isPending
      ? (resolve.variables ?? null)
      : null
  const transitionError = ack.error ?? resolve.error
  const ruleError = patchRule.error

  return (
    <section aria-labelledby="alerts-heading">
      <header className="nv-page-head">
        <h1 id="alerts-heading">Alerts</h1>
        <SyntheticBadge />
      </header>
      <p className="nv-muted">
        Threshold rules evaluated against in-app synthetic telemetry — no real devices are
        contacted.
      </p>

      <section aria-labelledby="events-heading">
        <h2 id="events-heading">Events ({eventsQuery.data?.total ?? 0})</h2>

        <div className="nv-filters" role="group" aria-label="Event filters">
          <label htmlFor="event-status">Status</label>
          <select
            id="event-status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All</option>
            <option value="OPEN">OPEN</option>
            <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
            <option value="RECOVERED">RECOVERED</option>
            <option value="RESOLVED">RESOLVED</option>
          </select>
          <label htmlFor="event-severity">Severity</label>
          <select
            id="event-severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
          >
            <option value="">All</option>
            <option value="WARNING">WARNING</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
          {(statusFilter || severityFilter) && (
            <button
              type="button"
              className="btn"
              onClick={() => {
                setStatusFilter('')
                setSeverityFilter('')
              }}
            >
              Clear
            </button>
          )}
        </div>

        <ErrorPanel
          error={transitionError}
          hint="If the code is ALERT_NOT_OPEN (409), the event changed state — refresh the list."
        />

        {eventsQuery.isPending && (
          <p role="status" className="nv-muted">
            Loading events…
          </p>
        )}
        {!eventsQuery.isPending && (eventsQuery.data?.items.length ?? 0) === 0 && (
          <p className="nv-muted">No alert events match these filters.</p>
        )}

        {(eventsQuery.data?.items.length ?? 0) > 0 && (
          <table className="nv-table">
            <caption className="nv-visually-hidden">Alert events</caption>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Severity</th>
                <th scope="col">Status</th>
                <th scope="col">Rule</th>
                <th scope="col">Scope</th>
                <th scope="col">Opened</th>
                <th scope="col">Hits</th>
                <th scope="col">Peak</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(eventsQuery.data?.items ?? []).map((e) => (
                <EventRow
                  key={e.id}
                  event={e}
                  canMutate={canMutate}
                  pendingId={pendingId}
                  onAck={(id) => ack.mutate(id)}
                  onResolve={(id) => resolve.mutate(id)}
                />
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section aria-labelledby="rules-heading">
        <h2 id="rules-heading">Rules ({rulesQuery.data?.total ?? 0})</h2>

        <ErrorPanel error={rulesQuery.error} hint="Rule reads require the analytics:read permission." />
        <ErrorPanel error={ruleError} hint="Rule updates require alerts:write (operator/admin)." />

        {rulesQuery.isPending && (
          <p role="status" className="nv-muted">
            Loading rules…
          </p>
        )}
        {!rulesQuery.isPending && (rulesQuery.data?.items.length ?? 0) === 0 && (
          <p className="nv-muted">No alert rules defined yet.</p>
        )}

        {(rulesQuery.data?.items.length ?? 0) > 0 && (
          <table className="nv-table">
            <caption className="nv-visually-hidden">Threshold rules</caption>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Name</th>
                <th scope="col">Metric</th>
                <th scope="col">Scope</th>
                <th scope="col">Thresholds</th>
                <th scope="col">Window</th>
                <th scope="col">Persistence</th>
                <th scope="col">Enabled</th>
              </tr>
            </thead>
            <tbody>
              {(rulesQuery.data?.items ?? []).map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>{r.name}</td>
                  <td>
                    <code>{r.metric}</code>
                  </td>
                  <td>
                    {r.scope_type}
                    {r.scope_ref ? `:${r.scope_ref}` : ''}
                  </td>
                  <td>
                    {r.comparator} ≥ {r.warning_threshold} / {r.critical_threshold}
                  </td>
                  <td>{r.evaluation_window_seconds}s</td>
                  <td>{r.persistence_samples} samples</td>
                  <td>
                    {canMutate ? (
                      <button
                        type="button"
                        className="btn btn--small"
                        disabled={patchRule.isPending && patchRule.variables?.id === r.id}
                        aria-pressed={r.enabled}
                        onClick={() =>
                          patchRule.mutate({ id: r.id, patch: { enabled: !r.enabled } })
                        }
                      >
                        {r.enabled ? 'Disable' : 'Enable'}
                      </button>
                    ) : (
                      <span>{r.enabled ? 'Yes' : 'No'}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </section>
  )
}
