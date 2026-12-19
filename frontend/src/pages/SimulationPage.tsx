import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { useGenerate, useScenarios, useStartScenario, useStopScenario } from '../api/hooks'
import type { GenerateResult, TelemetryMode } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { ErrorPanel } from '../components/ErrorPanel'
import { StatusLabel } from '../components/StatusLabel'
import { SyntheticBadge } from '../components/SyntheticBadge'

const MODES: TelemetryMode[] = ['normal', 'degraded', 'link_failure', 'recovery']

export function SimulationPage() {
  const { canMutate } = useAuth()
  const scenariosQuery = useScenarios({ page_size: 20 })
  const startMutation = useStartScenario()
  const stopMutation = useStopScenario()
  const generateMutation = useGenerate()

  const [ticks, setTicks] = useState(1)
  const [mode, setMode] = useState<string>('') // '' = use active scenario server-side
  const [lastResult, setLastResult] = useState<GenerateResult | null>(null)
  const [actionError, setActionError] = useState<unknown>(null)
  const [lastAction, setLastAction] = useState<string | null>(null)

  const scenarios = scenariosQuery.data?.items ?? []
  const active = scenarios.find((s) => s.is_active) ?? null

  const hintFor = (err: unknown): string | undefined => {
    if (err instanceof ApiError) {
      if (err.code === 'SCENARIO_ALREADY_ACTIVE' || err.code === 'ACTIVE_SCENARIO_EXISTS') {
        return 'Stop the current scenario first, or refresh — only one scenario can run at a time.'
      }
      if (err.status === 403) {
        return 'Your role can view scenarios but not run them (Operator/Admin only).'
      }
    }
    return undefined
  }

  const onStart = async (id: number) => {
    setActionError(null)
    setLastAction(`start #${id}`)
    try {
      await startMutation.mutateAsync(id)
    } catch (err) {
      setActionError(err)
    }
  }

  const onStop = async (id: number) => {
    setActionError(null)
    setLastAction(`stop #${id}`)
    try {
      await stopMutation.mutateAsync(id)
    } catch (err) {
      setActionError(err)
    }
  }

  const onGenerate = async (e: FormEvent) => {
    e.preventDefault()
    setActionError(null)
    setLastResult(null)
    setLastAction('generate')
    try {
      const result = await generateMutation.mutateAsync({
        ticks,
        mode: mode === '' ? null : (mode as TelemetryMode),
      })
      setLastResult(result)
    } catch (err) {
      setActionError(err)
    }
  }

  return (
    <section aria-labelledby="simulation-heading">
      <header className="nv-page-head">
        <h1 id="simulation-heading">Simulation controls</h1>
        <SyntheticBadge />
      </header>

      <p className="nv-note">
        Synthetic-only lab: scenarios shape the in-app generator; nothing is sent to real
        devices. {!canMutate && ' Your role is read-only — controls below are disabled.'}
      </p>

      <ErrorPanel error={scenariosQuery.error} />

      <table className="nv-table">
        <caption className="nv-visually-hidden">Scenarios</caption>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Name</th>
            <th scope="col">Mode</th>
            <th scope="col">Seed</th>
            <th scope="col">State</th>
            <th scope="col">Started</th>
            <th scope="col">Action</th>
          </tr>
        </thead>
        <tbody>
          {scenarios.map((s) => (
            <tr key={s.id}>
              <td>{s.id}</td>
              <td>{s.name}</td>
              <td>{s.mode}</td>
              <td>{s.seed}</td>
              <td>
                {s.is_active ? (
                  <StatusLabel status="UP" />
                ) : (
                  <span className="nv-status nv-status--muted">
                    <span aria-hidden="true" className="nv-status__symbol">
                      ■
                    </span>
                    IDLE
                  </span>
                )}
              </td>
              <td>{s.started_at ? new Date(s.started_at).toISOString() : '—'}</td>
              <td>
                {s.is_active ? (
                  <button
                    type="button"
                    className="btn btn--danger"
                    disabled={!canMutate || stopMutation.isPending}
                    aria-disabled={!canMutate}
                    title={canMutate ? 'Stop this scenario' : 'Requires Operator or Admin role'}
                    onClick={() => void onStop(s.id)}
                  >
                    Stop
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn--primary"
                    disabled={!canMutate || active !== null || startMutation.isPending}
                    aria-disabled={!canMutate}
                    title={
                      !canMutate
                        ? 'Requires Operator or Admin role'
                        : active !== null
                          ? `Another scenario is active (${active.name})`
                          : 'Start this scenario'
                    }
                    onClick={() => void onStart(s.id)}
                  >
                    Start
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {actionError !== null && lastAction?.startsWith('start') && (
        <ErrorPanel error={actionError} hint={hintFor(actionError)} />
      )}
      {actionError !== null && lastAction?.startsWith('stop') && (
        <ErrorPanel error={actionError} hint={hintFor(actionError)} />
      )}

      <form className="nv-generate" onSubmit={onGenerate} aria-labelledby="generate-heading">
        <h2 id="generate-heading">Generate telemetry ticks</h2>
        <p className="nv-muted">
          Bounded batch: 1–10 ticks. With no mode selected the active scenario drives the
          values (baseline when none is active).
        </p>
        <div className="nv-filters">
          <label htmlFor="gen-ticks">Ticks</label>
          <input
            id="gen-ticks"
            type="number"
            min={1}
            max={10}
            value={ticks}
            onChange={(e) => setTicks(Math.min(10, Math.max(1, Number(e.target.value) || 1)))}
            required
          />
          <label htmlFor="gen-mode">Mode override</label>
          <select id="gen-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="">active scenario</option>
            {MODES.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!canMutate || generateMutation.isPending}
            aria-disabled={!canMutate}
            title={canMutate ? 'Run the generator' : 'Requires Operator or Admin role'}
          >
            {generateMutation.isPending ? 'Generating…' : 'Generate'}
          </button>
        </div>

        {actionError !== null && lastAction === 'generate' && (
          <ErrorPanel error={actionError} hint={hintFor(actionError)} />
        )}

        {lastResult && (
          <div className="nv-generate__result" role="status">
            <strong>Generated {lastResult.rows_written} rows</strong>
            <ul>
              <li>
                mode: {lastResult.mode} · ticks: {lastResult.ticks} · scenario:{' '}
                {lastResult.scenario_id ?? 'none'}
              </li>
              <li>
                devices: {lastResult.devices_sampled} · interfaces:{' '}
                {lastResult.interfaces_sampled}
              </li>
              <li>
                {new Date(lastResult.recorded_from).toISOString()} →{' '}
                {new Date(lastResult.recorded_to).toISOString()} · source:{' '}
                {lastResult.source}
              </li>
            </ul>
          </div>
        )}
      </form>
    </section>
  )
}
