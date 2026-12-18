"""Topology graph — one bulk query per entity, no N+1 (FR-N3, Phase 4 §7).

Exactly six SELECTs serve the whole graph: devices, interfaces, links, VLANs,
subnets and locations. Interface names, per-device interface counts and the
location tree are assembled in memory, so response time does not scale with
the number of devices. Node ids are stable `d:<device id>` strings and edge
ids stable `l:<link id>` strings — clients may cache them safely.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.models import (
    Device,
    Interface,
    Location,
    NetworkLink,
    Subnet,
    Vlan,
)
from app.modules.inventory.schemas import (
    TopologyEdge,
    TopologyEdgeData,
    TopologyLocation,
    TopologyNode,
    TopologyNodeData,
    TopologyResponse,
    TopologySubnet,
    TopologySummary,
    TopologyVlan,
)


def _descendant_location_ids(locations: list[Location], root_id: int) -> set[int]:
    """Location filter includes the selected location and all of its children."""
    children: dict[int | None, list[int]] = {}
    for loc in locations:
        children.setdefault(loc.parent_id, []).append(loc.id)
    keep: set[int] = set()
    stack = [root_id]
    while stack:
        current = stack.pop()
        if current in keep:
            continue
        keep.add(current)
        stack.extend(children.get(current, []))
    return keep


async def build_topology(
    session: AsyncSession, *, location_id: int | None = None
) -> TopologyResponse:
    devices: list[Device] = list((await session.execute(select(Device))).scalars())
    interfaces: list[Interface] = list((await session.execute(select(Interface))).scalars())
    links: list[NetworkLink] = list((await session.execute(select(NetworkLink))).scalars())
    vlans: list[Vlan] = list((await session.execute(select(Vlan))).scalars())
    subnets: list[Subnet] = list((await session.execute(select(Subnet))).scalars())
    locations: list[Location] = list((await session.execute(select(Location))).scalars())

    if location_id is not None:
        keep = _descendant_location_ids(locations, location_id)
        devices = [d for d in devices if d.location_id in keep]
        vlans = [v for v in vlans if v.location_id in keep]
        subnets = [s for s in subnets if s.location_id in keep]

    iface_by_id = {i.id: i for i in interfaces}
    device_ids = {d.id for d in devices}
    loc_by_id = {loc.id: loc for loc in locations}

    interface_count: dict[int, int] = {}
    for iface in interfaces:
        if iface.device_id in device_ids:
            interface_count[iface.device_id] = interface_count.get(iface.device_id, 0) + 1

    nodes = [
        TopologyNode(
            id=f"d:{device.id}",
            data=TopologyNodeData(
                hostname=device.hostname,
                device_type=device.type,
                status=device.status,
                mgmt_ip=str(device.mgmt_ip),
                vendor=device.vendor,
                model=device.model,
                location_id=device.location_id,
                location_code=loc_by_id[device.location_id].code
                if device.location_id in loc_by_id
                else "",
                interface_count=interface_count.get(device.id, 0),
            ),
        )
        for device in sorted(devices, key=lambda d: d.id)
    ]

    linked_device_ids: set[int] = set()
    edges: list[TopologyEdge] = []
    for link in sorted(links, key=lambda item: item.id):
        a = iface_by_id.get(link.a_interface_id)
        b = iface_by_id.get(link.b_interface_id)
        if a is None or b is None:
            continue  # dangling FK cannot exist, but never crash the graph
        if a.device_id not in device_ids or b.device_id not in device_ids:
            continue  # edge endpoint filtered out by the location scope
        linked_device_ids.add(a.device_id)
        linked_device_ids.add(b.device_id)
        edges.append(
            TopologyEdge(
                id=f"l:{link.id}",
                source=f"d:{a.device_id}",
                target=f"d:{b.device_id}",
                data=TopologyEdgeData(
                    media=link.media,
                    speed_mbps=link.speed_mbps or a.speed_mbps,
                    status=link.status,
                    a_interface_id=a.id,
                    b_interface_id=b.id,
                    a_interface_name=a.name,
                    b_interface_name=b.name,
                    a_device_id=a.device_id,
                    b_device_id=b.device_id,
                ),
            )
        )

    isolated = sum(1 for device in devices if device.id not in linked_device_ids)

    return TopologyResponse(
        nodes=nodes,
        edges=edges,
        vlans=[
            TopologyVlan(
                id=v.id,
                vlan_id=v.vlan_id,
                name=v.name,
                location_id=v.location_id,
                purpose=v.purpose,
            )
            for v in sorted(vlans, key=lambda v: v.id)
        ],
        subnets=[
            TopologySubnet(
                id=s.id,
                cidr=str(s.cidr),
                gateway_ip=str(s.gateway_ip),
                vlan_id=s.vlan_id,
                location_id=s.location_id,
            )
            for s in sorted(subnets, key=lambda s: s.id)
        ],
        locations=[
            TopologyLocation(
                id=loc.id, code=loc.code, name=loc.name, type=loc.type, parent_id=loc.parent_id
            )
            for loc in sorted(locations, key=lambda item: item.id)
        ],
        summary=TopologySummary(
            nodes=len(nodes),
            edges=len(edges),
            vlans=len(vlans),
            subnets=len(subnets),
            isolated_devices=isolated,
        ),
    )
