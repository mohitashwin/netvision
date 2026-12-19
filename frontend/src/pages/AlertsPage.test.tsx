import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { AuthProvider } from '../auth/AuthContext'
import { AlertsPage } from './AlertsPage'
import { mockFetch, type RouteResult } from '../test/mockFetch'
import {
  makeAlertEvent,
  makeAlertRule,
  operatorUser,
  pageOf,
  viewerUser,
} from '../test/fixtures'
import type { User } from '../api/types'

function tokenBody(user: User) {
  return {
    access_token: `tok-${user.username}`,
    token_type: 'bearer',
    expires_in: 600,
    user,
  }
}

function renderAlerts() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter>
          <AlertsPage />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
}

function alertsFetch(user: User, transition?: RouteResult) {
  return mockFetch((url, init) => {
    if (url.includes('/auth/refresh')) return { body: tokenBody(user) }
    if (url.includes('/alerts/events/') && init?.method === 'POST') {
      return transition ?? { body: { event: makeAlertEvent(), transition: 'acknowledge' } }
    }
    if (url.includes('/alerts/events')) {
      return { body: pageOf([makeAlertEvent(), makeAlertEvent({ id: 11, status: 'RESOLVED' })]) }
    }
    if (url.includes('/alerts/rules')) return { body: pageOf([makeAlertRule()]) }
    return undefined
  })
}

describe('AlertsPage', () => {
  it('hides acknowledge/resolve/toggle actions from viewers (read-only)', async () => {
    alertsFetch(viewerUser)
    renderAlerts()

    expect(await screen.findByRole('heading', { name: 'Alerts' })).toBeInTheDocument()
    // Events are visible to every role…
    expect((await screen.findAllByText('high cpu')).length).toBeGreaterThanOrEqual(1)
    // …but no mutation controls.
    expect(screen.queryByRole('button', { name: 'Acknowledge' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Resolve' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Disable' })).toBeNull()
    // Rules still readable, enabled shown as plain text.
    expect(await screen.findByText('Yes')).toBeInTheDocument()
  })

  it('acknowledges an OPEN event as an operator (POST + list refresh)', async () => {
    const fetchMock = alertsFetch(operatorUser, {
      body: {
        event: makeAlertEvent({ status: 'ACKNOWLEDGED' }),
        transition: 'acknowledge',
      },
    })
    renderAlerts()

    const ackBtn = await screen.findByRole('button', { name: 'Acknowledge' })
    const row = ackBtn.closest('tr') as HTMLElement
    expect(row).toHaveTextContent('high cpu')

    await userEvent.click(ackBtn)

    const ackCalls = fetchMock.mock.calls.filter(
      ([url, init]) =>
        String(url).includes('/api/v1/alerts/events/10/acknowledge') &&
        init?.method === 'POST',
    )
    expect(ackCalls).toHaveLength(1)
    // List was refreshed after the mutation (invalidation re-fetch).
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).includes('/api/v1/alerts/events?')),
    ).toBe(true)
  })

  it('surfaces a 409 ALERT_NOT_OPEN from a stale acknowledge', async () => {
    alertsFetch(operatorUser, {
      status: 409,
      body: {
        error: {
          code: 'ALERT_NOT_OPEN',
          message: 'Only OPEN events can be acknowledged.',
        },
      },
    })
    renderAlerts()

    await userEvent.click(await screen.findByRole('button', { name: 'Acknowledge' }))

    const panel = await screen.findByRole('alert')
    expect(panel).toHaveTextContent('ALERT_NOT_OPEN')
    expect(panel).toHaveTextContent('(409)')
    expect(panel).toHaveTextContent('Only OPEN events can be acknowledged.')
    // The hint tells the operator how to recover.
    expect(panel).toHaveTextContent(/refresh the list/i)
  })

  it('resolves a non-resolved event as an operator', async () => {
    const fetchMock = alertsFetch(operatorUser, {
      body: { event: makeAlertEvent({ status: 'RESOLVED' }), transition: 'resolve' },
    })
    renderAlerts()

    // Row 2 is already RESOLVED → no Resolve button there; row 1 (OPEN) has both.
    const resolveButtons = await screen.findAllByRole('button', { name: 'Resolve' })
    expect(resolveButtons).toHaveLength(1)

    await userEvent.click(resolveButtons[0]!)

    const resolveCalls = fetchMock.mock.calls.filter(
      ([url, init]) =>
        String(url).includes('/api/v1/alerts/events/10/resolve') && init?.method === 'POST',
    )
    expect(resolveCalls).toHaveLength(1)
  })

  it('shows the Synthetic badge (alerts derive from synthetic telemetry)', async () => {
    alertsFetch(viewerUser)
    renderAlerts()
    const badges = await screen.findAllByText(/Synthetic Simulation/)
    expect(badges.length).toBeGreaterThanOrEqual(1)
  })
})
