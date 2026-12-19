import { describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch, setAccessToken, UNAUTHORIZED_EVENT } from './client'
import { mockFetch } from '../test/mockFetch'

describe('apiFetch error envelope', () => {
  it('maps 403 INSUFFICIENT_ROLE with status and code', async () => {
    mockFetch(() => ({
      status: 403,
      body: { error: { code: 'INSUFFICIENT_ROLE', message: 'role viewer cannot do that' } },
    }))
    const err = await apiFetch('/api/v1/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    const apiErr = err as ApiError
    expect(apiErr.status).toBe(403)
    expect(apiErr.code).toBe('INSUFFICIENT_ROLE')
    expect(apiErr.message).toBe('role viewer cannot do that')
  })

  it('maps 409 scenario conflict codes verbatim', async () => {
    for (const code of ['SCENARIO_ALREADY_ACTIVE', 'ACTIVE_SCENARIO_EXISTS']) {
      mockFetch(() => ({ status: 409, body: { error: { code, message: 'conflict' } } }))
      const err = (await apiFetch('/api/v1/simulation/scenarios/1/start', { method: 'POST' }).catch(
        (e: unknown) => e,
      )) as ApiError
      expect(err).toBeInstanceOf(ApiError)
      expect(err.status).toBe(409)
      expect(err.code).toBe(code)
    }
  })

  it('maps 422 validation errors with field details', async () => {
    mockFetch(() => ({
      status: 422,
      body: {
        error: {
          code: 'VALIDATION_ERROR',
          message: 'invalid request',
          details: [{ field: 'ticks', issue: 'greater than 10' }],
          request_id: 'req-42',
        },
      },
    }))
    const err = (await apiFetch('/api/v1/telemetry/generate', { method: 'POST' }).catch(
      (e: unknown) => e,
    )) as ApiError
    expect(err.status).toBe(422)
    expect(err.code).toBe('VALIDATION_ERROR')
    expect(err.details).toEqual([{ field: 'ticks', issue: 'greater than 10' }])
    expect(err.requestId).toBe('req-42')
  })

  it('dispatches nv:unauthorized on 401 so the session can be cleared', async () => {
    mockFetch(() => ({
      status: 401,
      body: { error: { code: 'TOKEN_EXPIRED', message: 'expired' } },
    }))
    const listener = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    await apiFetch('/api/v1/telemetry/latest').catch(() => undefined)
    expect(listener).toHaveBeenCalledTimes(1)
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
  })

  it('returns the success payload and attaches the bearer token', async () => {
    setAccessToken('tok-123')
    const fetchMock = mockFetch(() => ({ body: { ok: true } }))
    const out = await apiFetch<{ ok: boolean }>('/api/v1/health')
    expect(out).toEqual({ ok: true })
    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers as HeadersInit)
    expect(headers.get('Authorization')).toBe('Bearer tok-123')
    setAccessToken(null)
  })

  it('sends JSON body and content-type for POST requests', async () => {
    const fetchMock = mockFetch(() => ({ body: { rows_written: 1 } }))
    await apiFetch('/api/v1/telemetry/generate', {
      method: 'POST',
      body: { ticks: 1 },
    })
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect(init.method).toBe('POST')
    expect(init.body).toBe('{"ticks":1}')
    const headers = new Headers(init.headers)
    expect(headers.get('Content-Type')).toBe('application/json')
  })
})
