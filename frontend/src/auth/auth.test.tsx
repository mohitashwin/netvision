import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { AuthProvider } from './AuthContext'
import { ProtectedRoute } from './ProtectedRoute'
import { Layout } from '../components/Layout'
import { LoginPage } from '../pages/LoginPage'
import { SimulationPage } from '../pages/SimulationPage'
import { mockFetch } from '../test/mockFetch'
import { fixtureScenarios, operatorUser, pageOf, viewerUser } from '../test/fixtures'

function tokenBody(user: { id: number; username: string; role: string }) {
  return {
    access_token: `tok-${user.username}`,
    token_type: 'bearer',
    expires_in: 600,
    user: { ...user, is_active: true, created_at: '2026-01-01T00:00:00Z' },
  }
}

function renderApp(initialPath: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialPath]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<ProtectedRoute />}>
              <Route element={<Layout />}>
                <Route path="/dashboard" element={<p>dashboard-body</p>} />
                <Route path="/simulation" element={<SimulationPage />} />
              </Route>
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
}

describe('auth gating', () => {
  it('redirects anonymous users to /login after the refresh cookie fails', async () => {
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) {
        return { status: 401, body: { error: { code: 'NO_SESSION', message: 'no cookie' } } }
      }
      return undefined
    })
    renderApp('/dashboard')
    expect(await screen.findByLabelText('Username')).toBeInTheDocument()
    expect(screen.queryByText('dashboard-body')).not.toBeInTheDocument()
  })

  it('keeps authenticated users on the app shell', async () => {
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(operatorUser) }
      return undefined
    })
    renderApp('/dashboard')
    expect(await screen.findByText('dashboard-body')).toBeInTheDocument()
    expect(screen.queryByLabelText('Username')).not.toBeInTheDocument()
  })

  it('hides the Simulation nav entry for VIEWER and shows it for operators', async () => {
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(viewerUser) }
      if (url.includes('/simulation/scenarios')) return { body: pageOf([]) }
      return undefined
    })
    const { unmount } = renderApp('/dashboard')
    await screen.findByText('dashboard-body')
    expect(screen.queryByRole('link', { name: 'Simulation' })).not.toBeInTheDocument()
    unmount()

    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(operatorUser) }
      if (url.includes('/simulation/scenarios')) return { body: pageOf([]) }
      return undefined
    })
    renderApp('/dashboard')
    expect(await screen.findByRole('link', { name: 'Simulation' })).toBeInTheDocument()
  })

  it('disables mutation controls for VIEWER (server still enforces 403)', async () => {
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(viewerUser) }
      if (url.includes('/simulation/scenarios')) return { body: pageOf(fixtureScenarios) }
      return undefined
    })
    renderApp('/simulation')

    const startButtons = await screen.findAllByRole('button', { name: 'Start' })
    expect(startButtons).toHaveLength(1)
    expect(startButtons[0]).toBeDisabled()
    expect(startButtons[0]).toHaveAttribute('title', 'Requires Operator or Admin role')

    const generate = screen.getByRole('button', { name: 'Generate' })
    expect(generate).toBeDisabled()

    // Stop button for the active scenario is also disabled for viewers.
    const stop = screen.getByRole('button', { name: 'Stop' })
    expect(stop).toBeDisabled()
  })

  it('enables controls for NETWORK_OPERATOR', async () => {
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(operatorUser) }
      if (url.includes('/simulation/scenarios')) return { body: pageOf(fixtureScenarios) }
      return undefined
    })
    renderApp('/simulation')

    const startButtons = await screen.findAllByRole('button', { name: 'Start' })
    // Scenario 1 is active → its row shows an enabled Stop; Start for other
    // scenarios is disabled by the single-active-scenario UX guard.
    expect(startButtons[0]).toBeDisabled()
    expect(startButtons[0]).toHaveAttribute(
      'title',
      'Another scenario is active (normal baseline)',
    )
    const stop = screen.getByRole('button', { name: 'Stop' })
    expect(stop).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Generate' })).toBeEnabled()
  })

  it('surfaces 409 conflicts from start with inline feedback', async () => {
    // Stale list: UI shows no active scenario (Start enabled) but the server
    // still rejects the race with 409 — the exact conflict the UI must surface.
    const idleScenarios = fixtureScenarios.map((s) => ({ ...s, is_active: false }))
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(operatorUser) }
      if (url.includes('/simulation/scenarios') && !url.includes('/start')) {
        return { body: pageOf(idleScenarios) }
      }
      if (url.includes('/start')) {
        return {
          status: 409,
          body: {
            error: {
              code: 'SCENARIO_ALREADY_ACTIVE',
              message: 'another scenario is already active',
            },
          },
        }
      }
      return undefined
    })
    renderApp('/simulation')
    const startButtons = await screen.findAllByRole('button', { name: 'Start' })
    expect(startButtons[0]).toBeEnabled()
    await userEvent.click(startButtons[0]!)

    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('SCENARIO_ALREADY_ACTIVE')).toBeInTheDocument()
    expect(within(alert).getByText(/Stop the current scenario first/)).toBeInTheDocument()
  })
})
