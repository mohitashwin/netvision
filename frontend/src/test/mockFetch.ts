import { vi } from 'vitest'

export interface RouteResult {
  status?: number
  body: unknown
}

export type FetchHandler = (url: string, init?: RequestInit) => RouteResult | undefined

/**
 * Installs a fetch stub. Unmatched URLs answer with the backend's
 * `{"error":{...}}` 404 envelope so mistakes fail loudly in tests too.
 */
export function mockFetch(handler: FetchHandler) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url
    const result = handler(url, init)
    if (!result) {
      return new Response(
        JSON.stringify({
          error: { code: 'NOT_FOUND', message: `no mock for ${url}` },
        }),
        { status: 404, headers: { 'Content-Type': 'application/json' } },
      )
    }
    return new Response(JSON.stringify(result.body), {
      status: result.status ?? 200,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}
