import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { AnalyticsPage } from './AnalyticsPage'
import { mockFetch } from '../test/mockFetch'
import { fixtureOverview } from '../test/fixtures'

function analyticsFetch(overview = fixtureOverview) {
  return mockFetch((url) => {
    if (url.includes('/analytics/overview')) return { body: overview }
    return undefined
  })
}

function renderAnalytics() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <AnalyticsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('AnalyticsPage', () => {
  it('renders a null MTTR as missing data with its note — never as zero', async () => {
    analyticsFetch()
    renderAnalytics()

    expect(await screen.findByRole('heading', { name: 'Analytics' })).toBeInTheDocument()

    // MTTR KPI shows the missing marker, not 0 (await the query result).
    const mttrCard = (await screen.findByText('MTTR')).closest('.nv-kpi') as HTMLElement
    expect(mttrCard).toHaveTextContent('—')
    expect(mttrCard).not.toHaveTextContent('0 s')
    expect(mttrCard).toHaveTextContent('No completed incidents in this window.')

    // Section note also explains why (also shown in the KPI detail).
    expect(
      screen.getAllByText('No completed incidents in this window.').length,
    ).toBeGreaterThanOrEqual(1)
    // sample_size 0 is reported honestly.
    expect(screen.getByText('completed inside the window')).toBeInTheDocument()
  })

  it('renders availability gaps as "(no evidence)", not 0%', async () => {
    analyticsFetch()
    renderAnalytics()

    const table = (
      await screen.findByRole('table', { name: /per-device availability/i })
    ) as HTMLElement
    const noEvidence = within(table).getByText('(no evidence)')
    expect(noEvidence).toBeInTheDocument()
    // The evidenced device keeps its real number.
    expect(within(table).getByText('100%')).toBeInTheDocument()
    expect(within(table).queryByText('0%')).toBeNull()
  })

  it('shows the Synthetic badge and echoes formula basis text', async () => {
    analyticsFetch()
    renderAnalytics()

    const badges = await screen.findAllByText(/Synthetic Simulation/)
    expect(badges.length).toBeGreaterThanOrEqual(1)

    // Every section documents its formula (self-describing numbers).
    expect(
      await screen.findByText('100 * interface_up=True samples / interface samples; NULL without evidence'),
    ).toBeInTheDocument()
    expect(screen.getByText('AVG(COALESCE(resolved_at, recovered_at) - opened_at) in seconds')).toBeInTheDocument()
    expect(screen.getByText('AVG over device-level samples per bucket')).toBeInTheDocument()
    expect(screen.getByText('Alert events opened per device in window')).toBeInTheDocument()
  })

  it('renders trend chart text alternatives for latency', async () => {
    analyticsFetch()
    renderAnalytics()

    expect(await screen.findByText(/avg_latency_ms: 1 samples/)).toBeInTheDocument()
    expect(screen.getByText(/avg_packet_loss_pct: 1 samples/)).toBeInTheDocument()
  })
})
