/** Response types mirroring the FastAPI schemas (Phases 3–5). */

// --- error envelope ----------------------------------------------------------

export interface ApiErrorField {
  field: string
  issue: string
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details?: ApiErrorField[]
    request_id?: string
  }
}

// --- auth --------------------------------------------------------------------

export type Role = 'VIEWER' | 'NETWORK_OPERATOR' | 'ADMIN'

export interface User {
  id: number
  username: string
  role: Role
  is_active: boolean
  created_at?: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface MeResponse {
  user: User
  permissions: string[]
}

// --- common ------------------------------------------------------------------

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

// --- inventory ---------------------------------------------------------------

export type DeviceStatus =
  | 'ONLINE'
  | 'OFFLINE'
  | 'DEGRADED'
  | 'MAINTENANCE'
  | 'DECOMMISSIONED'

export type DeviceType = 'ROUTER' | 'SWITCH' | 'SERVER' | 'ENDPOINT'

export interface Device {
  id: number
  hostname: string
  type: DeviceType
  vendor: string
  model: string
  mgmt_ip: string
  location_id: number
  status: DeviceStatus
  serial: string | null
  os_image: string | null
  metadata: Record<string, unknown>
  notes: string | null
  created_at: string
  updated_at: string
}

export interface NetworkInterface {
  id: number
  device_id: number
  name: string
  mac: string | null
  speed_mbps: number
  admin_status: 'UP' | 'DOWN'
  oper_status: 'UP' | 'DOWN' | 'TESTING'
  ip_address: string | null
  subnet_id: number | null
  vlan_id: number | null
  description: string | null
  updated_at: string
}

export interface Vlan {
  id: number
  vlan_id: number
  name: string
  location_id: number
  purpose: string | null
}

export interface Subnet {
  id: number
  cidr: string
  gateway_ip: string
  vlan_id: number | null
  location_id: number
  dhcp_enabled: boolean
  description: string | null
}

export interface Link {
  id: number
  a_interface_id: number
  b_interface_id: number
  media: 'COPPER' | 'FIBRE' | 'SERIAL' | 'WIRELESS'
  speed_mbps: number
  status: 'UP' | 'DOWN' | 'DEGRADED'
  updated_at: string
}

export interface Location {
  id: number
  code: string
  name: string
  type: string
  parent_id: number | null
}

// --- topology ----------------------------------------------------------------

// `type` (not `interface`) so it satisfies React Flow's
// `Node<T extends Record<string, unknown>>` constraint.
export type TopologyNodeData = {
  hostname: string
  device_type: string
  status: DeviceStatus
  mgmt_ip: string
  vendor: string
  model: string
  location_id: number
  location_code: string
  interface_count: number
}

export interface TopologyNode {
  id: string // "d:<id>"
  kind: 'device'
  data: TopologyNodeData
}

export interface TopologyEdgeData {
  media: string
  speed_mbps: number
  status: 'UP' | 'DOWN' | 'DEGRADED'
  a_interface_id: number
  b_interface_id: number
  a_interface_name: string
  b_interface_name: string
  a_device_id: number
  b_device_id: number
}

export interface TopologyEdge {
  id: string // "l:<id>"
  source: string
  target: string
  data: TopologyEdgeData
}

export interface TopologyLocation {
  id: number
  code: string
  name: string
  type: string
  parent_id: number | null
}

export interface TopologySummary {
  nodes: number
  edges: number
  vlans: number
  subnets: number
  isolated_devices: number
}

export interface TopologyResponse {
  nodes: TopologyNode[]
  edges: TopologyEdge[]
  vlans: Vlan[]
  subnets: Subnet[]
  locations: TopologyLocation[]
  summary: TopologySummary
}

// --- telemetry ---------------------------------------------------------------

export interface Sample {
  id: number | null
  device_id: number
  interface_id: number | null
  recorded_at: string
  cpu_pct: number | null
  memory_pct: number | null
  latency_ms: number | null
  packet_loss_pct: number | null
  bandwidth_in_mbps: number | null
  bandwidth_out_mbps: number | null
  bandwidth_util_pct: number | null
  interface_up: boolean | null
  uptime_seconds: number | null
  scenario_id: number | null
  source: string
}

export type TelemetryMode = 'normal' | 'degraded' | 'link_failure' | 'recovery'

export interface GenerateRequest {
  ticks: number
  mode?: TelemetryMode | null
}

export interface GenerateResult {
  mode: TelemetryMode
  ticks: number
  scenario_id: number | null
  rows_written: number
  devices_sampled: number
  interfaces_sampled: number
  recorded_from: string
  recorded_to: string
  source: string
}

// --- simulation --------------------------------------------------------------

export interface Scenario {
  id: number
  name: string
  mode: TelemetryMode
  parameters: Record<string, unknown>
  seed: number
  is_active: boolean
  started_at: string | null
  ended_at: string | null
  started_by: number | null
}

// --- alerts (Phase 7) -------------------------------------------------------

export type AlertSeverity = 'WARNING' | 'CRITICAL'
export type AlertStatus = 'OPEN' | 'ACKNOWLEDGED' | 'RECOVERED' | 'RESOLVED'
export type AlertScopeType = 'GLOBAL' | 'DEVICE_TYPE' | 'DEVICE' | 'INTERFACE'
export type AlertComparator = 'GT' | 'LT'

export interface AlertRule {
  id: number
  name: string
  metric: string
  scope_type: AlertScopeType
  scope_ref: string | null
  comparator: AlertComparator
  warning_threshold: number
  critical_threshold: number
  evaluation_window_seconds: number
  persistence_samples: number
  recovery_window_seconds: number
  enabled: boolean
  created_by: number
  created_at: string
  updated_at: string
}

export interface AlertEvent {
  id: number
  rule_id: number
  rule_name: string | null
  scope_key: string
  fingerprint: string
  device_id: number | null
  interface_id: number | null
  severity: AlertSeverity
  status: AlertStatus
  opened_at: string
  last_seen_at: string
  acknowledged_at: string | null
  acknowledged_by: number | null
  recovered_at: string | null
  resolved_at: string | null
  resolved_by: number | null
  occurrence_count: number
  value_at_open: number | null
  value_peak: number | null
  last_value: number | null
  message: string | null
  comment: string | null
}

export interface AlertTransition {
  event: AlertEvent
  transition: string
}

// --- analytics (Phase 7) ----------------------------------------------------

export interface AvailabilityItem {
  device_id: number
  hostname: string
  availability_pct: number | null
  coverage_pct: number
  buckets_covered: number
  buckets_total: number
  interface_samples: number
}

export interface AvailabilitySection {
  basis: string
  bucket_seconds: number
  items: AvailabilityItem[]
}

export interface TrendBucket {
  bucket_start: string
  avg_latency_ms: number | null
  avg_packet_loss_pct: number | null
  samples: number
}

export interface TrendsSection {
  basis: string
  bucket_seconds: number
  items: TrendBucket[]
}

export interface TopInterface {
  interface_id: number
  name: string
  device_id: number
  hostname: string
  avg_util_pct: number
  max_util_pct: number
  samples: number
}

export interface TopInterfacesSection {
  basis: string
  items: TopInterface[]
}

export interface FlappingDevice {
  device_id: number
  hostname: string
  events: number
  critical: number
  warning: number
}

export interface FlappingSection {
  basis: string
  items: FlappingDevice[]
}

export interface MttrSection {
  basis: string
  sample_size: number
  mttr_seconds: number | null
  note: string | null
}

export interface AnalyticsOverview {
  window_from: string
  window_to: string
  interval_seconds: number
  availability: AvailabilitySection
  trends: TrendsSection
  top_interfaces: TopInterfacesSection
  flapping: FlappingSection
  mttr: MttrSection
  source: string
}
