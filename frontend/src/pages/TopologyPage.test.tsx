import { fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { TopologyPage } from './TopologyPage'
import { mockFetch } from '../test/mockFetch'
import { fixtureTopology, makeSample, pageOf } from '../test/fixtures'

function renderTopology() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TopologyPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function topologyFetch() {
  return mockFetch((url) => {
    if (url.includes('/api/v1/topology')) return { body: fixtureTopology }
    if (url.includes('/telemetry/latest')) {
      return { body: pageOf([makeSample(1, '2026-12-18T01:50:00Z')]) }
    }
    return undefined
  })
}

describe('TopologyPage', () => {
  it('renders device nodes from the topology payload', async () => {
    topologyFetch()
    renderTopology()

    expect(await screen.findByTestId('topo-node-core-sw1')).toBeInTheDocument()
    expect(screen.getByTestId('topo-node-agg-sw2')).toBeInTheDocument()
    expect(screen.getByText(/2 devices · 1 links · 0 isolated/)).toBeInTheDocument()
  })

  it('opens the detail drawer on node click with status, IP and latest telemetry', async () => {
    topologyFetch()
    renderTopology()

    const node = await screen.findByTestId('topo-node-core-sw1')
    fireEvent.click(node)

    const drawer = await screen.findByRole('complementary', { name: 'Selected device' })
    expect(within(drawer).getByRole('heading', { name: 'core-sw1' })).toBeInTheDocument()
    expect(within(drawer).getByText('10.0.0.1')).toBeInTheDocument()
    expect(within(drawer).getByText('ONLINE')).toBeInTheDocument()
    expect(within(drawer).getByText('Latest telemetry')).toBeInTheDocument()
    expect(await within(drawer).findByText(/cpu_pct|CPU/)).toBeInTheDocument()

    // Status is glyph + word, never colour alone.
    const status = within(drawer).getByText('ONLINE').closest('.nv-status') as HTMLElement
    expect(within(status).getByText('●')).toBeInTheDocument()

    fireEvent.click(within(drawer).getByRole('button', { name: 'Close' }))
    expect(
      screen.queryByRole('complementary', { name: 'Selected device' }),
    ).not.toBeInTheDocument()
  })

  it('shows the location-subtree filter from the payload', async () => {
    topologyFetch()
    renderTopology()
    const select = await screen.findByRole('option', { name: 'DC1 — Datacenter 1' })
    expect(select).toBeInTheDocument()
    const allOption = screen.getByRole('option', { name: 'All locations' })
    expect(allOption).toBeInTheDocument()
  })

  it('keeps the Synthetic Simulation badge on the view', async () => {
    topologyFetch()
    renderTopology()
    expect(await screen.findAllByText(/Synthetic Simulation/)).not.toHaveLength(0)
  })
})
