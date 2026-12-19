/** Shared API fixtures for frontend tests. */
import type {
  Device,
  Page,
  Sample,
  Scenario,
  TopologyResponse,
  User,
} from '../api/types'

export const viewerUser: User = {
  id: 1,
  username: 'viewer',
  role: 'VIEWER',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
}

export const operatorUser: User = {
  id: 2,
  username: 'operator',
  role: 'NETWORK_OPERATOR',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
}

export function pageOf<T>(items: T[], overrides: Partial<Page<T>> = {}): Page<T> {
  return {
    items,
    page: 1,
    page_size: 20,
    total: items.length,
    ...overrides,
  }
}

export function makeDevice(id: number, hostname: string, status: Device['status']): Device {
  return {
    id,
    hostname,
    type: id % 2 === 0 ? 'SWITCH' : 'ROUTER',
    vendor: 'Acme',
    model: 'X100',
    mgmt_ip: `10.0.0.${id}`,
    location_id: 1,
    status,
    serial: null,
    os_image: null,
    metadata: {},
    notes: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  }
}

export function makeSample(deviceId: number, recordedAt: string): Sample {
  return {
    id: null,
    device_id: deviceId,
    interface_id: null,
    recorded_at: recordedAt,
    cpu_pct: 20.5,
    memory_pct: 40.1,
    latency_ms: 5.2,
    packet_loss_pct: 0.1,
    bandwidth_in_mbps: 12.4,
    bandwidth_out_mbps: 8.2,
    bandwidth_util_pct: 15.3,
    interface_up: null,
    uptime_seconds: 1000,
    scenario_id: null,
    source: 'synthetic',
  }
}

export const fixtureDevices: Device[] = [
  makeDevice(1, 'core-sw1', 'ONLINE'),
  makeDevice(2, 'agg-sw2', 'ONLINE'),
  makeDevice(3, 'edge-r1', 'OFFLINE'),
]

export const fixtureScenarios: Scenario[] = [
  {
    id: 1,
    name: 'normal baseline',
    mode: 'normal',
    parameters: {},
    seed: 2001,
    is_active: true,
    started_at: '2026-12-18T00:00:00Z',
    ended_at: null,
    started_by: 2,
  },
  {
    id: 2,
    name: 'degraded CPU cluster',
    mode: 'degraded',
    parameters: {},
    seed: 2002,
    is_active: false,
    started_at: null,
    ended_at: null,
    started_by: null,
  },
]

export const fixtureTopology: TopologyResponse = {
  nodes: [
    {
      id: 'd:1',
      kind: 'device',
      data: {
        hostname: 'core-sw1',
        device_type: 'SWITCH',
        status: 'ONLINE',
        mgmt_ip: '10.0.0.1',
        vendor: 'Acme',
        model: 'X100',
        location_id: 1,
        location_code: 'DC1',
        interface_count: 4,
      },
    },
    {
      id: 'd:2',
      kind: 'device',
      data: {
        hostname: 'agg-sw2',
        device_type: 'SWITCH',
        status: 'DEGRADED',
        mgmt_ip: '10.0.0.2',
        vendor: 'Acme',
        model: 'X100',
        location_id: 1,
        location_code: 'DC1',
        interface_count: 2,
      },
    },
  ],
  edges: [
    {
      id: 'l:1',
      source: 'd:1',
      target: 'd:2',
      data: {
        media: 'FIBRE',
        speed_mbps: 10000,
        status: 'UP',
        a_interface_id: 1,
        b_interface_id: 2,
        a_interface_name: 'eth0',
        b_interface_name: 'eth1',
        a_device_id: 1,
        b_device_id: 2,
      },
    },
  ],
  vlans: [],
  subnets: [],
  locations: [{ id: 1, code: 'DC1', name: 'Datacenter 1', type: 'SITE', parent_id: null }],
  summary: { nodes: 2, edges: 1, vlans: 0, subnets: 0, isolated_devices: 0 },
}
