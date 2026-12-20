import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { DashboardPage } from './DashboardPage'
import { mockFetch } from '../test/mockFetch'
import {
  fixtureDevices,
  fixtureScenarios,
  makeAlertEvent,
  makeSample,
  pageOf,
} from '../test/fixtures'

function renderDashboard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function dashboardFetch() {
  return mockFetch((url) => {
    if (url.includes('/api/v1/devices')) {
      return {
        body: pageOf(fixtureDevices, { total: 27 }),
      }
    }
    if (url.includes('/simulation/scenarios')) return { body: pageOf(fixtureScenarios) }
    if (url.includes('/telemetry/latest')) {
      return { body: pageOf([makeSample(1, '2026-12-18T01:50:00Z')], { total: 27 }) }
    }
    if (url.includes('/telemetry/devices/')) {
      return {
        body: {
          items: [
            makeSample(1, '2026-12-18T00:00:00Z'),
            makeSample(1, '2026-12-18T00:10:00Z'),
            makeSample(1, '2026-12-18T00:20:00Z'),
          ],
        },
      }
    }
    if (url.includes('/alerts/events')) {
      return {
        body: pageOf(
          [
            makeAlertEvent({ id: 1, severity: 'WARNING' }),
            makeAlertEvent({ id: 2, severity: 'WARNING' }),
            makeAlertEvent({ id: 3, severity: 'CRITICAL' }),
          ],
          { total: 3 },
        ),
      }
    }
    if (url.includes('/alerts/rules')) return { body: pageOf([]) }
    return undefined
  })
}

describe('DashboardPage', () => {
  it('renders KPI cards with counts, active scenario and latest sample time', async () => {
    dashboardFetch()
    renderDashboard()

    expect(await screen.findByRole('heading', { name: 'Monitoring dashboard' })).toBeInTheDocument()
    // Wait for the devices query (KPI totals come from it).
    expect(await screen.findByText('27')).toBeInTheDocument()

    const totalCard = screen.getByText('Total devices').closest('.nv-kpi') as HTMLElement
    expect(within(totalCard).getByText('27')).toBeInTheDocument()

    const onlineCard = screen.getByText('Online').closest('.nv-kpi') as HTMLElement
    expect(within(onlineCard).getByText('2')).toBeInTheDocument()

    const offlineCard = screen.getByText('Offline').closest('.nv-kpi') as HTMLElement
    expect(within(offlineCard).getByText('1')).toBeInTheDocument()

    const scenarioCard = screen.getByText('Active scenario').closest('.nv-kpi') as HTMLElement
    expect(within(scenarioCard).getByText('normal baseline')).toBeInTheDocument()
    expect(within(scenarioCard).getByText('mode: normal')).toBeInTheDocument()

    const latestCard = screen.getByText('Latest sample').closest('.nv-kpi') as HTMLElement
    expect(within(latestCard).getByText(/2026-12-18 01:50:00Z/)).toBeInTheDocument()
  })

  it('keeps the Synthetic Simulation badge out of the page heading', async () => {
    dashboardFetch()
    renderDashboard()
    expect(
      await screen.findByRole('heading', { name: 'Monitoring dashboard' }),
    ).toBeInTheDocument()
    // The single badge lives in the global navbar (Layout), not on the page.
    expect(screen.queryAllByText(/Synthetic Simulation/)).toHaveLength(0)
  })

  it('links the Open alerts KPI to /alerts with severity counts', async () => {
    dashboardFetch()
    renderDashboard()
    expect(await screen.findByText('2 warning · 1 critical')).toBeInTheDocument()
    const card = screen.getByText('Open alerts').closest('a.nv-kpi') as HTMLElement
    expect(card).toHaveAttribute('href', '/alerts')
    expect(within(card).getByText('3')).toBeInTheDocument()
  })

  it('offers a time-window selector for the trend series', async () => {
    dashboardFetch()
    renderDashboard()
    const select = await screen.findByLabelText('Window')
    for (const name of ['All', '1h', '6h', '24h']) {
      expect(within(select).getByRole('option', { name })).toBeInTheDocument()
    }
  })

  it('loads trend series and renders chart text alternatives', async () => {
    dashboardFetch()
    renderDashboard()
    // Chart aria/summary text is the non-colour alternative for the data.
    expect(
      await screen.findByText(/latency_ms: 3 samples, first 5.2 ms/),
    ).toBeInTheDocument()
    expect(screen.getByText(/cpu_pct: 3 samples/)).toBeInTheDocument()
    expect(screen.getByText(/3 sample[s]? loaded/)).toBeInTheDocument()
  })
})
