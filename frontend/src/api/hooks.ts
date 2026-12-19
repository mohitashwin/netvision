/** TanStack Query hooks for the existing Phase 3–5 REST APIs (read + Phase 5 mutations). */
import { useMutation, useQuery, useQueryClient, type UseQueryOptions } from '@tanstack/react-query'
import { apiFetch } from './client'
import type {
  AlertEvent,
  AlertRule,
  AlertTransition,
  AnalyticsOverview,
  Device,
  GenerateRequest,
  GenerateResult,
  Link,
  Location,
  NetworkInterface,
  Page,
  Sample,
  Scenario,
  Subnet,
  TelemetryMode,
  TopologyResponse,
  Vlan,
} from './types'

export type QueryKey = readonly unknown[]

export const qk = {
  devices: (params: Record<string, unknown>) => ['devices', params] as const,
  device: (id: number) => ['devices', 'byId', id] as const,
  interfaces: (params: Record<string, unknown>) => ['interfaces', params] as const,
  vlans: (params: Record<string, unknown>) => ['vlans', params] as const,
  subnets: (params: Record<string, unknown>) => ['subnets', params] as const,
  links: (params: Record<string, unknown>) => ['links', params] as const,
  locations: (params: Record<string, unknown>) => ['locations', params] as const,
  topology: (locationId: number | null) => ['topology', locationId] as const,
  latest: (params: Record<string, unknown>) => ['telemetry', 'latest', params] as const,
  deviceSeries: (id: number, params: Record<string, unknown>) =>
    ['telemetry', 'devices', id, params] as const,
  interfaceSeries: (id: number, params: Record<string, unknown>) =>
    ['telemetry', 'interfaces', id, params] as const,
  scenarios: (params: Record<string, unknown>) => ['simulation', 'scenarios', params] as const,
  alertRules: (params: Record<string, unknown>) => ['alerts', 'rules', params] as const,
  alertEvents: (params: Record<string, unknown>) => ['alerts', 'events', params] as const,
  analyticsOverview: (params: Record<string, unknown>) =>
    ['analytics', 'overview', params] as const,
} as const

function qs(params: Record<string, unknown>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const s = search.toString()
  return s ? `?${s}` : ''
}

// --- inventory ----------------------------------------------------------------

export function useDevices(
  params: Record<string, unknown> = {},
  options?: Partial<UseQueryOptions<Page<Device>>>,
) {
  return useQuery({
    queryKey: qk.devices(params),
    queryFn: () => apiFetch<Page<Device>>(`/api/v1/devices${qs(params)}`),
    ...options,
  })
}

export function useInterfaces(
  params: Record<string, unknown> = {},
  options?: Partial<UseQueryOptions<Page<NetworkInterface>>>,
) {
  return useQuery({
    queryKey: qk.interfaces(params),
    queryFn: () => apiFetch<Page<NetworkInterface>>(`/api/v1/interfaces${qs(params)}`),
    ...options,
  })
}

export function useVlans(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: qk.vlans(params),
    queryFn: () => apiFetch<Page<Vlan>>(`/api/v1/vlans${qs(params)}`),
  })
}

export function useSubnets(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: qk.subnets(params),
    queryFn: () => apiFetch<Page<Subnet>>(`/api/v1/subnets${qs(params)}`),
  })
}

export function useLinks(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: qk.links(params),
    queryFn: () => apiFetch<Page<Link>>(`/api/v1/links${qs(params)}`),
  })
}

export function useLocations(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: qk.locations(params),
    queryFn: () => apiFetch<Page<Location>>(`/api/v1/locations${qs(params)}`),
  })
}

// --- topology -----------------------------------------------------------------

export function useTopology(locationId: number | null) {
  return useQuery({
    queryKey: qk.topology(locationId),
    queryFn: () =>
      apiFetch<TopologyResponse>(`/api/v1/topology${qs({ location_id: locationId })}`),
  })
}

// --- telemetry -----------------------------------------------------------------

export function useLatestSamples(
  params: Record<string, unknown> = {},
  options?: Partial<UseQueryOptions<Page<Sample>>>,
) {
  return useQuery({
    queryKey: qk.latest(params),
    queryFn: () => apiFetch<Page<Sample>>(`/api/v1/telemetry/latest${qs(params)}`),
    ...options,
  })
}

// `type` (not `interface`) so it satisfies `Record<string, unknown>` params.
export type SeriesParams = {
  from?: string
  to?: string
  limit?: number
  interval?: number
}

export function useDeviceSeries(
  deviceId: number | null,
  params: SeriesParams = {},
  options?: Partial<UseQueryOptions<{ items: Sample[] }>>,
) {
  return useQuery({
    queryKey: qk.deviceSeries(deviceId ?? 0, params),
    queryFn: () =>
      apiFetch<{ items: Sample[] }>(
        `/api/v1/telemetry/devices/${deviceId}${qs(params)}`,
      ),
    enabled: deviceId !== null,
    ...options,
  })
}

export function useInterfaceSeries(
  interfaceId: number | null,
  params: SeriesParams = {},
) {
  return useQuery({
    queryKey: qk.interfaceSeries(interfaceId ?? 0, params),
    queryFn: () =>
      apiFetch<{ items: Sample[] }>(
        `/api/v1/telemetry/interfaces/${interfaceId}${qs(params)}`,
      ),
    enabled: interfaceId !== null,
  })
}

// --- simulation -----------------------------------------------------------------

export function useScenarios(
  params: Record<string, unknown> = {},
  options?: Partial<UseQueryOptions<Page<Scenario>>>,
) {
  return useQuery({
    queryKey: qk.scenarios(params),
    queryFn: () => apiFetch<Page<Scenario>>(`/api/v1/simulation/scenarios${qs(params)}`),
    ...options,
  })
}

export function useStartScenario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Scenario>(`/api/v1/simulation/scenarios/${id}/start`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['simulation'] }),
  })
}

export function useStopScenario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Scenario>(`/api/v1/simulation/scenarios/${id}/stop`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['simulation'] }),
  })
}

export function useGenerate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: GenerateRequest) =>
      apiFetch<GenerateResult>('/api/v1/telemetry/generate', {
        method: 'POST',
        body,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['telemetry'] })
      qc.invalidateQueries({ queryKey: ['devices'] })
      qc.invalidateQueries({ queryKey: ['alerts'] })
      qc.invalidateQueries({ queryKey: ['analytics'] })
    },
  })
}

// --- single device ------------------------------------------------------------

export function useDevice(id: number | null) {
  return useQuery({
    queryKey: qk.device(id ?? 0),
    queryFn: () => apiFetch<Device>(`/api/v1/devices/${id}`),
    enabled: id !== null && Number.isFinite(id),
  })
}

// --- alerts (Phase 7) ---------------------------------------------------------

export function useAlertRules(
  params: Record<string, unknown> = {},
  options?: Partial<UseQueryOptions<Page<AlertRule>>>,
) {
  return useQuery({
    queryKey: qk.alertRules(params),
    queryFn: () => apiFetch<Page<AlertRule>>(`/api/v1/alerts/rules${qs(params)}`),
    ...options,
  })
}

export function useAlertEvents(
  params: Record<string, unknown> = {},
  options?: Partial<UseQueryOptions<Page<AlertEvent>>>,
) {
  return useQuery({
    queryKey: qk.alertEvents(params),
    queryFn: () => apiFetch<Page<AlertEvent>>(`/api/v1/alerts/events${qs(params)}`),
    ...options,
  })
}

export function usePatchAlertRule() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: Record<string, unknown> }) =>
      apiFetch<AlertRule>(`/api/v1/alerts/rules/${id}`, { method: 'PATCH', body: patch }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  })
}

function useTransition(path: 'acknowledge' | 'resolve') {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (eventId: number) =>
      apiFetch<AlertTransition>(`/api/v1/alerts/events/${eventId}/${path}`, {
        method: 'POST',
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  })
}

export function useAcknowledgeEvent() {
  return useTransition('acknowledge')
}

export function useResolveEvent() {
  return useTransition('resolve')
}

// --- analytics (Phase 7) ------------------------------------------------------

export function useAnalyticsOverview(
  params: { from?: string; to?: string },
  options?: Partial<UseQueryOptions<AnalyticsOverview>>,
) {
  return useQuery({
    queryKey: qk.analyticsOverview(params),
    queryFn: () => apiFetch<AnalyticsOverview>(`/api/v1/analytics/overview${qs(params)}`),
    ...options,
  })
}

export type { TelemetryMode }
