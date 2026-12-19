import { ApiError } from '../api/client'

/**
 * Inline error feedback for the `{"error":{code,message,details?}}` envelope.
 * Used for 403 RBAC refusals and 409 scenario conflicts.
 */
export function ErrorPanel({ error, hint }: { error: unknown; hint?: string }) {
  if (!error) return null

  if (error instanceof ApiError) {
    return (
      <div className="nv-error" role="alert">
        <strong>
          {error.code} <span className="nv-error__status">({error.status})</span>
        </strong>
        <p>{error.message}</p>
        {error.details && error.details.length > 0 && (
          <ul className="nv-error__details">
            {error.details.map((d) => (
              <li key={d.field}>
                <code>{d.field}</code>: {d.issue}
              </li>
            ))}
          </ul>
        )}
        {hint && <p className="nv-error__hint">{hint}</p>}
      </div>
    )
  }
  const message = error instanceof Error ? error.message : String(error)
  return (
    <div className="nv-error" role="alert">
      <strong>Request failed</strong>
      <p>{message}</p>
      {hint && <p className="nv-error__hint">{hint}</p>}
    </div>
  )
}
