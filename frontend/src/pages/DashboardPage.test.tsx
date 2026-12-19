import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { DashboardPage } from './DashboardPage'
import { mockFetch } from '../test/mockFetch'
import { fixtureDevices, fixtureScenarios, makeSample, pageOf } from '../test/fixtures'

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

  it('shows the Synthetic Simulation badge prominently', async () => {
    dashboardFetch()
    renderDashboard()
    const badges = await screen.findAllByText(/Synthetic Simulation/)
    expect(badges.length).toBeGreaterThanOrEqual(1)
    expect(badges[0]).toHaveAttribute(
      'title',
      expect.stringContaining('no real devices are contacted'),
    )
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
