import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useLatestSamples, useTopology } from '../api/hooks'
import type { TopologyNodeData } from '../api/types'
import { ErrorPanel } from '../components/ErrorPanel'
import { StatusLabel } from '../components/StatusLabel'
import { SyntheticBadge } from '../components/SyntheticBadge'

type DeviceNode = Node<TopologyNodeData, 'device'>

const TYPE_GLYPH: Record<string, string> = {
  ROUTER: '⇄',
  SWITCH: '⊞',
  SERVER: '▤',
  ENDPOINT: '▢',
}

function DeviceNodeComponent({ data }: NodeProps<DeviceNode>) {
  return (
    <div className="nv-topo-node" data-testid={`topo-node-${data.hostname}`}>
      <span className="nv-topo-node__type" aria-hidden="true">
        {TYPE_GLYPH[data.device_type] ?? '▢'}
      </span>
      <div className="nv-topo-node__body">
        <strong>{data.hostname}</strong>
        <span className="nv-topo-node__meta">
          {data.device_type} · {data.mgmt_ip}
        </span>
        <StatusLabel status={data.status} />
      </div>
      <Handle type="target" position={Position.Left} />
      <Handle type="source" position={Position.Right} />
    </div>
  )
}

const nodeTypes = { device: DeviceNodeComponent }

/**
 * Deterministic layout: one cluster per location (sorted by id), devices in a
 * 2-wide grid inside each cluster. No external layout library needed.
 */
function layoutNodes(
  raw: { id: string; data: TopologyNodeData }[],
): DeviceNode[] {
  const byLocation = new Map<number, typeof raw>()
  for (const n of raw) {
    const list = byLocation.get(n.data.location_id) ?? []
    list.push(n)
    byLocation.set(n.data.location_id, list)
  }
  const locationIds = [...byLocation.keys()].sort((a, b) => a - b)

  const nodes: DeviceNode[] = []
  const CLUSTER_W = 560
  const CLUSTER_H = 340
  const COLS = 2

  locationIds.forEach((locId, clusterIndex) => {
    const col = clusterIndex % 2
    const row = Math.floor(clusterIndex / 2)
    const originX = col * CLUSTER_W
    const originY = row * CLUSTER_H
    const list = byLocation.get(locId)!
    list.forEach((n, i) => {
      const deviceCol = i % COLS
      const deviceRow = Math.floor(i / COLS)
      nodes.push({
        id: n.id,
        type: 'device',
        position: {
          x: originX + 60 + deviceCol * 260,
          y: originY + 60 + deviceRow * 130,
        },
        data: n.data,
      })
    })
  })
  return nodes
}

function edgeStyle(status: string): Pick<Edge, 'style' | 'labelStyle' | 'labelBgStyle'> {
  if (status === 'DOWN') {
    return {
      style: { stroke: '#ef5350', strokeWidth: 2, strokeDasharray: '6 4' },
      labelStyle: { fill: '#ef5350', fontSize: 11, fontWeight: 700 },
      labelBgStyle: { fill: '#101418' },
    }
  }
  if (status === 'DEGRADED') {
    return {
      style: { stroke: '#ffb300', strokeWidth: 2, strokeDasharray: '6 4' },
      labelStyle: { fill: '#ffb300', fontSize: 11, fontWeight: 700 },
      labelBgStyle: { fill: '#101418' },
    }
  }
  return {
    style: { stroke: '#8fa3b0', strokeWidth: 2 },
    labelStyle: { fill: '#c7d2da', fontSize: 11 },
    labelBgStyle: { fill: '#101418' },
  }
}

export function TopologyPage() {
  const [locationId, setLocationId] = useState<number | null>(null)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const topoQuery = useTopology(locationId)

  const nodes = useMemo(() => layoutNodes(topoQuery.data?.nodes ?? []), [topoQuery.data])
  const edges = useMemo<Edge[]>(
    () =>
      (topoQuery.data?.edges ?? []).map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        // Status word travels with the edge: meaning is never colour-only.
        label: e.data.status,
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 },
        ...edgeStyle(e.data.status),
      })),
    [topoQuery.data],
  )

  const selectedId = selectedNodeId ? Number(selectedNodeId.replace('d:', '')) : null
  const selectedNode = nodes.find((n) => n.id === selectedNodeId) ?? null
  const latestQuery = useLatestSamples(
    { device_id: selectedId, page_size: 1 },
    { enabled: selectedId !== null },
  )
  const latest = latestQuery.data?.items[0] ?? null

  return (
    <section aria-labelledby="topology-heading">
      <header className="nv-page-head">
        <h1 id="topology-heading">Network topology</h1>
        <SyntheticBadge />
        <label htmlFor="topo-location">Location subtree</label>
        <select
          id="topo-location"
          value={locationId ?? ''}
          onChange={(e) => {
            setLocationId(e.target.value === '' ? null : Number(e.target.value))
            setSelectedNodeId(null)
          }}
        >
          <option value="">All locations</option>
          {(topoQuery.data?.locations ?? []).map((loc) => (
            <option key={loc.id} value={loc.id}>
              {loc.code} — {loc.name}
            </option>
          ))}
        </select>
        {topoQuery.data && (
          <span className="nv-muted">
            {topoQuery.data.summary.nodes} devices · {topoQuery.data.summary.edges} links ·{' '}
            {topoQuery.data.summary.isolated_devices} isolated
          </span>
        )}
      </header>

      <ErrorPanel error={topoQuery.error} />

      <div className="nv-topo-legend" aria-label="Status legend">
        <StatusLabel status="ONLINE" />
        <StatusLabel status="OFFLINE" />
        <StatusLabel status="DEGRADED" />
        <span className="nv-muted">
          edges labelled UP / DOWN / DEGRADED (word + dash pattern + colour)
        </span>
      </div>

      <div className="nv-topo-canvas">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          nodesDraggable
          nodesConnectable={false}
          elementsSelectable
          onNodeClick={(_, node) => setSelectedNodeId(node.id)}
          onPaneClick={() => setSelectedNodeId(null)}
          proOptions={{ hideAttribution: true }}
          aria-label="Network graph"
        >
          <Background gap={18} color="#1c2530" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {selectedNode && (
        <aside className="nv-drawer" aria-label="Selected device">
          <header>
            <h2>{selectedNode.data.hostname}</h2>
            <button
              type="button"
              className="btn btn--ghost"
              onClick={() => setSelectedNodeId(null)}
            >
              Close
            </button>
          </header>
          <dl>
            <dt>Status</dt>
            <dd>
              <StatusLabel status={selectedNode.data.status} />
            </dd>
            <dt>Management IP</dt>
            <dd>{selectedNode.data.mgmt_ip}</dd>
            <dt>Type</dt>
            <dd>
              {selectedNode.data.device_type} ({selectedNode.data.vendor}{' '}
              {selectedNode.data.model})
            </dd>
            <dt>Location</dt>
            <dd>{selectedNode.data.location_code || '—'}</dd>
            <dt>Interfaces</dt>
            <dd>{selectedNode.data.interface_count}</dd>
          </dl>
          <h3>Latest telemetry</h3>
          <SyntheticBadge small />
          {latest ? (
            <dl>
              <dt>Recorded at</dt>
              <dd>{new Date(latest.recorded_at).toISOString()}</dd>
              <dt>CPU / memory</dt>
              <dd>
                {latest.cpu_pct ?? '—'}% / {latest.memory_pct ?? '—'}%
              </dd>
              <dt>Latency / loss</dt>
              <dd>
                {latest.latency_ms ?? '—'} ms / {latest.packet_loss_pct ?? '—'}%
              </dd>
              <dt>Bandwidth util</dt>
              <dd>{latest.bandwidth_util_pct ?? '—'}%</dd>
            </dl>
          ) : (
            <p className="nv-muted">No samples for this device yet.</p>
          )}
          <Link className="btn" to={`/devices/${selectedId}`}>
            Open full device view
          </Link>
        </aside>
      )}
    </section>
  )
}
