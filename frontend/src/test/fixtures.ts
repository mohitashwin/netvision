/** Shared API fixtures for frontend tests. */
import type {
  AlertEvent,
  AlertRule,
  AnalyticsOverview,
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

// --- alerts (Phase 7) --------------------------------------------------------

export function makeAlertRule(overrides: Partial<AlertRule> = {}): AlertRule {
  return {
    id: 1,
    name: 'high cpu',
    metric: 'cpu_pct',
    scope_type: 'DEVICE',
    scope_ref: '1',
    comparator: 'GT',
    warning_threshold: 80,
    critical_threshold: 95,
    evaluation_window_seconds: 300,
    persistence_samples: 3,
    recovery_window_seconds: 600,
    enabled: true,
    created_by: 2,
    created_at: '2026-12-18T00:00:00Z',
    updated_at: '2026-12-18T00:00:00Z',
    ...overrides,
  }
}

export function makeAlertEvent(overrides: Partial<AlertEvent> = {}): AlertEvent {
  return {
    id: 10,
    rule_id: 1,
    rule_name: 'high cpu',
    scope_key: 'device:1',
    fingerprint: '1:device:1',
    device_id: 1,
    interface_id: null,
    severity: 'WARNING',
    status: 'OPEN',
    opened_at: '2026-12-18T01:00:00Z',
    last_seen_at: '2026-12-18T01:10:00Z',
    acknowledged_at: null,
    acknowledged_by: null,
    recovered_at: null,
    resolved_at: null,
    resolved_by: null,
    occurrence_count: 4,
    value_at_open: 81.2,
    value_peak: 96.4,
    last_value: 96.4,
    message: 'cpu_pct 96.4 > 80 on device:1',
    comment: null,
    ...overrides,
  }
}

// --- analytics (Phase 7) -----------------------------------------------------

export const fixtureOverview: AnalyticsOverview = {
  window_from: '2026-12-18T00:00:00Z',
  window_to: '2026-12-18T02:00:00Z',
  interval_seconds: 600,
  availability: {
    basis: '100 * interface_up=True samples / interface samples; NULL without evidence',
    bucket_seconds: 600,
    items: [
      {
        device_id: 1,
        hostname: 'core-sw1',
        availability_pct: null, // no evidence — must render as missing, never 0%
        coverage_pct: 20,
        buckets_covered: 12,
        buckets_total: 60,
        interface_samples: 0,
      },
      {
        device_id: 2,
        hostname: 'agg-sw2',
        availability_pct: 100,
        coverage_pct: 40,
        buckets_covered: 24,
        buckets_total: 60,
        interface_samples: 6,
      },
    ],
  },
  trends: {
    basis: 'AVG over device-level samples per bucket',
    bucket_seconds: 600,
    items: [
      {
        bucket_start: '2026-12-18T00:00:00Z',
        avg_latency_ms: 5.2,
        avg_packet_loss_pct: 0.1,
        samples: 3,
      },
      {
        bucket_start: '2026-12-18T00:10:00Z',
        avg_latency_ms: null,
        avg_packet_loss_pct: null,
        samples: 0,
      },
    ],
  },
  top_interfaces: {
    basis: 'AVG(bandwidth_util_pct) over window, top 10 desc',
    items: [
      {
        interface_id: 5,
        name: 'eth0',
        device_id: 1,
        hostname: 'core-sw1',
        avg_util_pct: 78.5,
        max_util_pct: 92,
        samples: 6,
      },
    ],
  },
  flapping: {
    basis: 'Alert events opened per device in window',
    items: [{ device_id: 3, hostname: 'edge-r1', events: 7, critical: 2, warning: 5 }],
  },
  mttr: {
    basis: 'AVG(COALESCE(resolved_at, recovered_at) - opened_at) in seconds',
    sample_size: 0,
    mttr_seconds: null,
    note: 'No completed incidents in this window.',
  },
  source: 'synthetic',
}
