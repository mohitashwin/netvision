"""Interface CRUD — ownership, address/VLAN consistency, capacity (FR-N1).

Capacity (`speed_mbps`) is the configured link speed; measured throughput is
telemetry (Phase 5) and never stored here. Access ports are L2-only: they
carry a VLAN but no IP. An IP, when present, must sit inside the attached
subnet and may not collide with any other interface address (partial unique
index `ux_interfaces_ip_address` is the database-level backstop).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common, validate
from app.modules.inventory.models import Device, Interface, NetworkLink, Subnet, Vlan
from app.modules.inventory.schemas import (
    InterfaceCreate,
    InterfaceList,
    InterfaceOut,
    InterfaceUpdate,
)
from app.modules.telemetry.models import TelemetryRollup, TelemetrySample

_SORTABLE = {
    "name": Interface.name,
    "speed_mbps": Interface.speed_mbps,
    "admin_status": Interface.admin_status,
    "oper_status": Interface.oper_status,
    "id": Interface.id,
}


def _out(row: Interface) -> InterfaceOut:
    return InterfaceOut(
        id=row.id,
        device_id=row.device_id,
        name=row.name,
        mac=row.mac,
        speed_mbps=row.speed_mbps,
        admin_status=row.admin_status,
        oper_status=row.oper_status,
        ip_address=str(row.ip_address) if row.ip_address is not None else None,
        subnet_id=row.subnet_id,
        vlan_id=row.vlan_id,
        description=row.description,
        updated_at=row.updated_at,
    )


async def _get(session: AsyncSession, iface_pk: int) -> Interface:
    row = (
        await session.execute(select(Interface).where(Interface.id == iface_pk))
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "INTERFACE_NOT_FOUND", "Interface not found.")
    return row


async def _validate_relations(
    session: AsyncSession,
    data: dict[str, Any],
    *,
    exclude_id: int | None = None,
) -> None:
    device_id = data.get("device_id")
    if device_id is not None:
        found = (
            await session.execute(select(Device.id).where(Device.id == device_id))
        ).scalar_one_or_none()
        if found is None:
            raise APIError(404, "DEVICE_NOT_FOUND", "Device not found.")

    ip_address = data.get("ip_address")
    subnet_id = data.get("subnet_id")
    vlan_id = data.get("vlan_id")

    subnet: Subnet | None = None
    if subnet_id is not None:
        subnet = (
            await session.execute(select(Subnet).where(Subnet.id == subnet_id))
        ).scalar_one_or_none()
        if subnet is None:
            raise APIError(404, "SUBNET_NOT_FOUND", "Subnet not found.")
    if vlan_id is not None:
        found = (
            await session.execute(select(Vlan.id).where(Vlan.id == vlan_id))
        ).scalar_one_or_none()
        if found is None:
            raise APIError(404, "VLAN_NOT_FOUND", "VLAN not found.")

    if (
        ip_address is not None
        and subnet is not None
        and not validate.ip_in_subnet(ip_address, str(subnet.cidr))
    ):
        raise APIError(
            409,
            "IP_OUTSIDE_SUBNET",
            f"Address {ip_address} is not inside subnet {subnet.cidr}.",
        )
    if (
        subnet is not None
        # On an addressed subnet the interface VLAN must match the subnet's
        # VLAN (both set and equal, or both unset for transit blocks).
        and (subnet.vlan_id or None) != (vlan_id or None)
    ):
        raise APIError(
            409,
            "VLAN_SUBNET_MISMATCH",
            "Interface VLAN must match the attached subnet's VLAN.",
        )

    if ip_address is not None:
        stmt = select(Interface.id).where(Interface.ip_address == ip_address)
        if exclude_id is not None:
            stmt = stmt.where(Interface.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise APIError(409, "IP_IN_USE", "IP address already assigned to another interface.")


async def list_interfaces(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    device_id: int | None,
    vlan_id: int | None,
    subnet_id: int | None,
    admin_status: str | None,
    oper_status: str | None,
    sort: str,
    order: str,
) -> InterfaceList:
    stmt = select(Interface)
    count_stmt = select(func.count()).select_from(Interface)
    if search:
        pattern = f"%{search}%"
        cond = Interface.name.ilike(pattern) | Interface.description.ilike(pattern)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    for column, value in (
        (Interface.device_id, device_id),
        (Interface.vlan_id, vlan_id),
        (Interface.subnet_id, subnet_id),
        (Interface.admin_status, admin_status),
        (Interface.oper_status, oper_status),
    ):
        if value is not None:
            stmt = stmt.where(column == value)
            count_stmt = count_stmt.where(column == value)
    total = int((await session.execute(count_stmt)).scalar_one())
    stmt = stmt.order_by(_SORTABLE[sort].desc() if order == "desc" else _SORTABLE[sort].asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).scalars().all()
    return InterfaceList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def create_interface(
    session: AsyncSession, request: Request, body: InterfaceCreate, actor: CurrentUser
) -> InterfaceOut:
    data = body.model_dump()
    await _validate_relations(session, data)
    name = data["name"]
    device_id = data["device_id"]
    clash = (
        await session.execute(
            select(Interface.id).where(Interface.device_id == device_id, Interface.name == name)
        )
    ).scalar_one_or_none()
    if clash is not None:
        raise APIError(409, "IFACE_NAME_CONFLICT", "Interface name already exists on this device.")
    row = Interface(**data)
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "IP_IN_USE", "IP address or MAC already in use.") from exc
    await common.audit(
        request,
        actor=actor,
        action="interface.create",
        resource_type="interface",
        resource_id=row.id,
        details={
            "device_id": str(device_id),
            "name": name,
            "ip_address": data.get("ip_address") or "",
        },
    )
    return _out(row)


async def update_interface(
    session: AsyncSession,
    request: Request,
    iface_pk: int,
    body: InterfaceUpdate,
    actor: CurrentUser,
) -> InterfaceOut:
    row = await _get(session, iface_pk)
    data = body.model_dump(exclude_unset=True)
    # Merge with current values so validation sees the effective state.
    effective = {
        "device_id": row.device_id,
        "ip_address": (
            data["ip_address"]
            if "ip_address" in data
            else (str(row.ip_address) if row.ip_address is not None else None)
        ),
        "subnet_id": data.get("subnet_id", row.subnet_id),
        "vlan_id": data.get("vlan_id", row.vlan_id),
    }
    await _validate_relations(session, effective, exclude_id=row.id)
    if "name" in data and data["name"] != row.name:
        clash = (
            await session.execute(
                select(Interface.id).where(
                    Interface.device_id == row.device_id,
                    Interface.name == data["name"],
                    Interface.id != row.id,
                )
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise APIError(
                409, "IFACE_NAME_CONFLICT", "Interface name already exists on this device."
            )
    before = {
        "name": row.name,
        "speed_mbps": row.speed_mbps,
        "admin_status": row.admin_status,
        "oper_status": row.oper_status,
        "ip_address": str(row.ip_address) if row.ip_address is not None else None,
        "subnet_id": row.subnet_id,
        "vlan_id": row.vlan_id,
        "description": row.description,
        "mac": row.mac,
    }
    for key, value in data.items():
        setattr(row, key, value)
    after = {
        "name": row.name,
        "speed_mbps": row.speed_mbps,
        "admin_status": row.admin_status,
        "oper_status": row.oper_status,
        "ip_address": str(row.ip_address) if row.ip_address is not None else None,
        "subnet_id": row.subnet_id,
        "vlan_id": row.vlan_id,
        "description": row.description,
        "mac": row.mac,
    }
    diff = common.changes(before, after)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "IP_IN_USE", "IP address or MAC already in use.") from exc
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="interface.update",
            resource_type="interface",
            resource_id=row.id,
            details={"name": row.name, **diff},
        )
    # `updated_at` is server-generated (ON UPDATE) and expired by the flush.
    await session.refresh(row)
    return _out(row)


async def delete_interface(
    session: AsyncSession, request: Request, iface_pk: int, actor: CurrentUser
) -> None:
    row = await _get(session, iface_pk)
    # The FK cascades links away silently — refuse instead of destroying
    # topology relationships behind the operator's back.
    links = int(
        (
            await session.execute(
                select(func.count())
                .select_from(NetworkLink)
                .where(
                    (NetworkLink.a_interface_id == row.id) | (NetworkLink.b_interface_id == row.id)
                )
            )
        ).scalar_one()
    )
    if links:
        raise APIError(409, "INTERFACE_HAS_LINKS", "Remove the network link(s) first.")
    samples = int(
        (
            await session.execute(
                select(func.count())
                .select_from(TelemetrySample)
                .where(TelemetrySample.interface_id == row.id)
            )
        ).scalar_one()
    )
    rollups = int(
        (
            await session.execute(
                select(func.count())
                .select_from(TelemetryRollup)
                .where(TelemetryRollup.interface_id == row.id)
            )
        ).scalar_one()
    )
    if samples or rollups:
        raise APIError(409, "INTERFACE_HAS_TELEMETRY", "Interface has telemetry history.")
    details = {"device_id": str(row.device_id), "name": row.name}
    await session.delete(row)
    await common.commit(session, code="INTERFACE_IN_USE", message="Interface is still referenced.")
    await common.audit(
        request,
        actor=actor,
        action="interface.delete",
        resource_type="interface",
        resource_id=iface_pk,
        details=details,
    )
