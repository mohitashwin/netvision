/**
 * Typed fetch client for the NetVision API.
 *
 * Backend error contract: non-2xx responses are `{"error":{code,message,details?,request_id?}}`.
 * Everything else is parsed as the success payload. A 401 dispatches a window
 * event so AuthContext can clear the session (client-side UX only — the server
 * remains the authority for every permission decision).
 */
import type { ApiErrorBody, ApiErrorField } from './types'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: ApiErrorField[] | null
  readonly requestId: string | null

  constructor(
    status: number,
    code: string,
    message: string,
    details: ApiErrorField[] | null = null,
    requestId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
  }
}

export const UNAUTHORIZED_EVENT = 'nv:unauthorized'

let accessToken: string | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function getAccessToken(): string | null {
  return accessToken
}

export interface ApiFetchInit extends Omit<RequestInit, 'body'> {
  body?: unknown
}

export async function apiFetch<T>(path: string, init: ApiFetchInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body !== undefined) headers.set('Content-Type', 'application/json')
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)

  const res = await fetch(path, {
    ...init,
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
  })

  if (res.ok) {
    if (res.status === 204) return undefined as T
    return (await res.json()) as T
  }

  let code = 'UNKNOWN'
  let message = `Request failed with status ${res.status}`
  let details: ApiErrorField[] | null = null
  let requestId: string | null = null
  try {
    const body = (await res.json()) as Partial<ApiErrorBody>
    if (body.error) {
      code = body.error.code
      message = body.error.message
      details = body.error.details ?? null
      requestId = body.error.request_id ?? null
    }
  } catch {
    // Non-JSON error body: keep the generic message above.
  }

  if (res.status === 401) {
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT, { detail: { code } }))
  }
  throw new ApiError(res.status, code, message, details, requestId)
}
