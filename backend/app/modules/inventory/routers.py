"""Inventory & topology HTTP layer — RBAC-guarded endpoints (FR-N1/N3).

Reads require `inventory:read` (`topology:read` for the graph); every write
requires `inventory:write`. Sorting uses per-resource whitelists so an
arbitrary column can never be passed to ORDER BY.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.modules.auth.dependencies import CurrentUser, require_permission
from app.modules.inventory import devices, interfaces, links, locations, subnets, topology, vlans
from app.modules.inventory.schemas import (
    DeviceCreate,
    DeviceList,
    DeviceOut,
    DeviceUpdate,
    InterfaceCreate,
    InterfaceList,
    InterfaceOut,
    InterfaceUpdate,
    LinkCreate,
    LinkList,
    LinkOut,
    LinkUpdate,
    LocationCreate,
    LocationList,
    LocationOut,
    LocationUpdate,
    SubnetCreate,
    SubnetList,
    SubnetOut,
    SubnetUpdate,
    TopologyResponse,
    VlanCreate,
    VlanList,
    VlanOut,
    VlanUpdate,
)

can_read = require_permission("inventory:read")
can_write = require_permission("inventory:write")
can_read_topology = require_permission("topology:read")

devices_router = APIRouter(prefix="/api/v1/devices", tags=["devices"])
interfaces_router = APIRouter(prefix="/api/v1/interfaces", tags=["interfaces"])
locations_router = APIRouter(prefix="/api/v1/locations", tags=["locations"])
vlans_router = APIRouter(prefix="/api/v1/vlans", tags=["vlans"])
subnets_router = APIRouter(prefix="/api/v1/subnets", tags=["subnets"])
links_router = APIRouter(prefix="/api/v1/links", tags=["links"])
topology_router = APIRouter(prefix="/api/v1/topology", tags=["topology"])

# ---------------------------------------------------------------- devices


@devices_router.get("", response_model=DeviceList)
async def list_devices(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=64),
    type: str | None = Query(None, max_length=32),
    status: str | None = Query(None, max_length=32),
    location_id: int | None = Query(None),
    vendor: str | None = Query(None, max_length=64),
    sort: Literal["hostname", "type", "status", "created_at", "id"] = Query("hostname"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> DeviceList:
    return await devices.list_devices(
        session,
        page=page,
        page_size=page_size,
        search=search,
        type_filter=type,
        status=status,
        location_id=location_id,
        vendor=vendor,
        sort=sort,
        order=order,
    )


@devices_router.get("/{device_id}", response_model=DeviceOut)
async def get_device(
    device_id: int,
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> DeviceOut:
    return await devices.get_device(session, device_id)


@devices_router.post("", response_model=DeviceOut, status_code=201)
async def create_device(
    body: DeviceCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> DeviceOut:
    return await devices.create_device(session, request, body, actor)


@devices_router.patch("/{device_id}", response_model=DeviceOut)
async def update_device(
    device_id: int,
    body: DeviceUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> DeviceOut:
    return await devices.update_device(session, request, device_id, body, actor)


@devices_router.delete("/{device_id}", status_code=204)
async def delete_device(
    device_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> None:
    await devices.delete_device(session, request, device_id, actor)


# ------------------------------------------------------------- interfaces


@interfaces_router.get("", response_model=InterfaceList)
async def list_interfaces(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=64),
    device_id: int | None = Query(None),
    vlan_id: int | None = Query(None),
    subnet_id: int | None = Query(None),
    admin_status: str | None = Query(None, max_length=16),
    oper_status: str | None = Query(None, max_length=16),
    sort: Literal["name", "speed_mbps", "admin_status", "oper_status", "id"] = Query("name"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> InterfaceList:
    return await interfaces.list_interfaces(
        session,
        page=page,
        page_size=page_size,
        search=search,
        device_id=device_id,
        vlan_id=vlan_id,
        subnet_id=subnet_id,
        admin_status=admin_status,
        oper_status=oper_status,
        sort=sort,
        order=order,
    )


@interfaces_router.post("", response_model=InterfaceOut, status_code=201)
async def create_interface(
    body: InterfaceCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> InterfaceOut:
    return await interfaces.create_interface(session, request, body, actor)


@interfaces_router.patch("/{interface_id}", response_model=InterfaceOut)
async def update_interface(
    interface_id: int,
    body: InterfaceUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> InterfaceOut:
    return await interfaces.update_interface(session, request, interface_id, body, actor)


@interfaces_router.delete("/{interface_id}", status_code=204)
async def delete_interface(
    interface_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> None:
    await interfaces.delete_interface(session, request, interface_id, actor)


# -------------------------------------------------------------- locations


@locations_router.get("", response_model=LocationList)
async def list_locations(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: str | None = Query(None, max_length=64),
    type: str | None = Query(None, max_length=32),
    parent_id: int | None = Query(None),
    sort: Literal["code", "name", "type", "id"] = Query("code"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> LocationList:
    return await locations.list_locations(
        session,
        page=page,
        page_size=page_size,
        search=search,
        type_filter=type,
        parent_id=parent_id,
        sort=sort,
        order=order,
    )


@locations_router.post("", response_model=LocationOut, status_code=201)
async def create_location(
    body: LocationCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> LocationOut:
    return await locations.create_location(session, request, body, actor)


@locations_router.patch("/{location_id}", response_model=LocationOut)
async def update_location(
    location_id: int,
    body: LocationUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> LocationOut:
    return await locations.update_location(session, request, location_id, body, actor)


@locations_router.delete("/{location_id}", status_code=204)
async def delete_location(
    location_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> None:
    await locations.delete_location(session, request, location_id, actor)


# ------------------------------------------------------------------ vlans


@vlans_router.get("", response_model=VlanList)
async def list_vlans(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: str | None = Query(None, max_length=64),
    location_id: int | None = Query(None),
    sort: Literal["vlan_id", "name", "id"] = Query("vlan_id"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> VlanList:
    return await vlans.list_vlans(
        session,
        page=page,
        page_size=page_size,
        search=search,
        location_id=location_id,
        sort=sort,
        order=order,
    )


@vlans_router.post("", response_model=VlanOut, status_code=201)
async def create_vlan(
    body: VlanCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> VlanOut:
    return await vlans.create_vlan(session, request, body, actor)


@vlans_router.patch("/{vlan_id}", response_model=VlanOut)
async def update_vlan(
    vlan_id: int,
    body: VlanUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> VlanOut:
    return await vlans.update_vlan(session, request, vlan_id, body, actor)


@vlans_router.delete("/{vlan_id}", status_code=204)
async def delete_vlan(
    vlan_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> None:
    await vlans.delete_vlan(session, request, vlan_id, actor)


# ---------------------------------------------------------------- subnets


@subnets_router.get("", response_model=SubnetList)
async def list_subnets(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: str | None = Query(None, max_length=64),
    location_id: int | None = Query(None),
    vlan_id: int | None = Query(None),
    dhcp_enabled: bool | None = Query(None),
    sort: Literal["cidr", "id", "dhcp_enabled"] = Query("cidr"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> SubnetList:
    return await subnets.list_subnets(
        session,
        page=page,
        page_size=page_size,
        search=search,
        location_id=location_id,
        vlan_id=vlan_id,
        dhcp_enabled=dhcp_enabled,
        sort=sort,
        order=order,
    )


@subnets_router.post("", response_model=SubnetOut, status_code=201)
async def create_subnet(
    body: SubnetCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> SubnetOut:
    return await subnets.create_subnet(session, request, body, actor)


@subnets_router.patch("/{subnet_id}", response_model=SubnetOut)
async def update_subnet(
    subnet_id: int,
    body: SubnetUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> SubnetOut:
    return await subnets.update_subnet(session, request, subnet_id, body, actor)


@subnets_router.delete("/{subnet_id}", status_code=204)
async def delete_subnet(
    subnet_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> None:
    await subnets.delete_subnet(session, request, subnet_id, actor)


# ------------------------------------------------------------------ links


@links_router.get("", response_model=LinkList)
async def list_links(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    media: str | None = Query(None, max_length=16),
    sort: Literal["id", "media", "speed_mbps", "status"] = Query("id"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> LinkList:
    return await links.list_links(
        session, page=page, page_size=page_size, media=media, sort=sort, order=order
    )


@links_router.post("", response_model=LinkOut, status_code=201)
async def create_link(
    body: LinkCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> LinkOut:
    return await links.create_link(session, request, body, actor)


@links_router.patch("/{link_id}", response_model=LinkOut)
async def update_link(
    link_id: int,
    body: LinkUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> LinkOut:
    return await links.update_link(session, request, link_id, body, actor)


@links_router.delete("/{link_id}", status_code=204)
async def delete_link(
    link_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> None:
    await links.delete_link(session, request, link_id, actor)


# --------------------------------------------------------------- topology


@topology_router.get("", response_model=TopologyResponse)
async def get_topology(
    location_id: int | None = Query(None),
    _: CurrentUser = Depends(can_read_topology),
    session: AsyncSession = Depends(get_session),
) -> TopologyResponse:
    return await topology.build_topology(session, location_id=location_id)
