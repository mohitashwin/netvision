import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { AuthProvider } from '../auth/AuthContext'
import { Layout } from './Layout'
import { mockFetch } from '../test/mockFetch'
import { operatorUser } from '../test/fixtures'

function tokenBody(user: { id: number; username: string; role: string }) {
  return {
    access_token: `tok-${user.username}`,
    token_type: 'bearer',
    expires_in: 600,
    user: { ...user, is_active: true, created_at: '2026-01-01T00:00:00Z' },
  }
}

function renderShell() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter initialEntries={['/dashboard']}>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/dashboard" element={<p>dashboard-body</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
}

describe('Layout', () => {
  it('shows exactly one Synthetic Simulation badge, in the navbar', async () => {
    mockFetch((url) => {
      if (url.includes('/auth/refresh')) return { body: tokenBody(operatorUser) }
      return undefined
    })
    renderShell()
    expect(await screen.findByText('dashboard-body')).toBeInTheDocument()
    const badges = screen.getAllByText(/Synthetic Simulation/)
    expect(badges).toHaveLength(1)
    expect(badges[0]).toHaveAttribute(
      'title',
      expect.stringContaining('no real devices are contacted'),
    )
  })
})
