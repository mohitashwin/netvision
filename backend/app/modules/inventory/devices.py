"""Device CRUD — hostname/mgmt-IP uniqueness, safe deletion (FR-N1).

`status` is the SIMULATED operational/administrative state shown by NetVision;
it is never read from real hardware. Deletion is refused while interfaces,
telemetry or alerts still reference the device — decommission via
`PATCH {"status": "DECOMMISSIONED"}` instead.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import String, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.alerts.models import AlertEvent
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common
from app.modules.inventory.models import Device, Interface, Location
from app.modules.inventory.schemas import DeviceCreate, DeviceList, DeviceOut, DeviceUpdate
from app.modules.telemetry.models import TelemetryRollup, TelemetrySample

_SORTABLE = {
    "hostname": Device.hostname,
    "type": Device.type,
    "status": Device.status,
    "created_at": Device.created_at,
    "id": Device.id,
}


def _out(row: Device) -> DeviceOut:
    return DeviceOut(
        id=row.id,
        hostname=row.hostname,
        type=row.type,
        vendor=row.vendor,
        model=row.model,
        mgmt_ip=str(row.mgmt_ip),
        location_id=row.location_id,
        status=row.status,
        serial=row.serial,
        os_image=row.os_image,
        metadata=dict(row.device_metadata or {}),
        notes=row.notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _get(session: AsyncSession, device_pk: int) -> Device:
    row = (await session.execute(select(Device).where(Device.id == device_pk))).scalar_one_or_none()
    if row is None:
        raise APIError(404, "DEVICE_NOT_FOUND", "Device not found.")
    return row


async def _location_exists(session: AsyncSession, location_id: int) -> None:
    found = (
        await session.execute(select(Location.id).where(Location.id == location_id))
    ).scalar_one_or_none()
    if found is None:
        raise APIError(404, "LOCATION_NOT_FOUND", "Location not found.")


async def _check_unique(
    session: AsyncSession,
    *,
    hostname: str,
    mgmt_ip: str,
    serial: str | None,
    exclude_id: int | None = None,
) -> None:
    stmt = select(Device.id).where(Device.hostname == hostname)
    if exclude_id is not None:
        stmt = stmt.where(Device.id != exclude_id)
    if (await session.execute(stmt)).scalar_one_or_none() is not None:
        raise APIError(409, "HOSTNAME_CONFLICT", "Hostname already exists.")
    stmt = select(Device.id).where(Device.mgmt_ip == mgmt_ip)
    if exclude_id is not None:
        stmt = stmt.where(Device.id != exclude_id)
    if (await session.execute(stmt)).scalar_one_or_none() is not None:
        raise APIError(409, "MGMT_IP_CONFLICT", "Management IP already in use.")
    if serial:
        stmt = select(Device.id).where(Device.serial == serial)
        if exclude_id is not None:
            stmt = stmt.where(Device.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise APIError(409, "SERIAL_CONFLICT", "Serial number already exists.")


async def list_devices(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    type_filter: str | None,
    status: str | None,
    location_id: int | None,
    vendor: str | None,
    sort: str,
    order: str,
) -> DeviceList:
    stmt = select(Device)
    count_stmt = select(func.count()).select_from(Device)
    if search:
        pattern = f"%{search}%"
        cond = (
            Device.hostname.ilike(pattern)
            | Device.mgmt_ip.cast(String).ilike(pattern)
            | Device.vendor.ilike(pattern)
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if type_filter:
        stmt = stmt.where(Device.type == type_filter)
        count_stmt = count_stmt.where(Device.type == type_filter)
    if status:
        stmt = stmt.where(Device.status == status)
        count_stmt = count_stmt.where(Device.status == status)
    if location_id is not None:
        stmt = stmt.where(Device.location_id == location_id)
        count_stmt = count_stmt.where(Device.location_id == location_id)
    if vendor:
        stmt = stmt.where(Device.vendor.ilike(vendor))
        count_stmt = count_stmt.where(Device.vendor.ilike(vendor))
    total = int((await session.execute(count_stmt)).scalar_one())
    stmt = stmt.order_by(_SORTABLE[sort].desc() if order == "desc" else _SORTABLE[sort].asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).scalars().all()
    return DeviceList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def get_device(session: AsyncSession, device_pk: int) -> DeviceOut:
    """Single device (Phase 7: `/devices/{id}` — the detail page's lookup)."""
    return _out(await _get(session, device_pk))


async def create_device(
    session: AsyncSession, request: Request, body: DeviceCreate, actor: CurrentUser
) -> DeviceOut:
    await _location_exists(session, body.location_id)
    await _check_unique(
        session, hostname=body.hostname, mgmt_ip=str(body.mgmt_ip), serial=body.serial
    )
    row = Device(
        hostname=body.hostname,
        type=body.type,
        vendor=body.vendor,
        model=body.model,
        mgmt_ip=body.mgmt_ip,
        location_id=body.location_id,
        status=body.status,
        serial=body.serial,
        os_image=body.os_image,
        device_metadata=body.metadata,
        notes=body.notes,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(
            409, "HOSTNAME_CONFLICT", "Hostname or management IP already exists."
        ) from exc
    await common.audit(
        request,
        actor=actor,
        action="device.create",
        resource_type="device",
        resource_id=row.id,
        details={"hostname": row.hostname, "type": row.type, "mgmt_ip": str(row.mgmt_ip)},
    )
    return _out(row)


async def update_device(
    session: AsyncSession, request: Request, device_pk: int, body: DeviceUpdate, actor: CurrentUser
) -> DeviceOut:
    row = await _get(session, device_pk)
    data = body.model_dump(exclude_unset=True)
    if "location_id" in data and data["location_id"] != row.location_id:
        await _location_exists(session, data["location_id"])
    await _check_unique(
        session,
        hostname=data.get("hostname", row.hostname),
        mgmt_ip=data.get("mgmt_ip", str(row.mgmt_ip)),
        serial=data.get("serial", row.serial),
        exclude_id=row.id,
    )
    before = {
        "hostname": row.hostname,
        "type": row.type,
        "status": row.status,
        "mgmt_ip": str(row.mgmt_ip),
        "location_id": row.location_id,
        "vendor": row.vendor,
        "model": row.model,
        "serial": row.serial,
        "os_image": row.os_image,
        "notes": row.notes,
    }
    if "metadata" in data:
        data["device_metadata"] = data.pop("metadata")
    for key, value in data.items():
        setattr(row, key, value)
    after = {
        "hostname": row.hostname,
        "type": row.type,
        "status": row.status,
        "mgmt_ip": str(row.mgmt_ip),
        "location_id": row.location_id,
        "vendor": row.vendor,
        "model": row.model,
        "serial": row.serial,
        "os_image": row.os_image,
        "notes": row.notes,
    }
    diff = common.changes(before, after)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(
            409, "HOSTNAME_CONFLICT", "Hostname or management IP already exists."
        ) from exc
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="device.update",
            resource_type="device",
            resource_id=row.id,
            details={"hostname": row.hostname, **diff},
        )
    # `updated_at` is server-generated (ON UPDATE) and marked expired by the
    # flush; refresh it before building the response.
    await session.refresh(row)
    return _out(row)


async def delete_device(
    session: AsyncSession, request: Request, device_pk: int, actor: CurrentUser
) -> None:
    row = await _get(session, device_pk)

    async def count(model: type, **filters: Any) -> int:
        stmt = (
            select(func.count())
            .select_from(model)
            .where(*[getattr(model, k) == v for k, v in filters.items()])
        )
        return int((await session.execute(stmt)).scalar_one())

    if await count(Interface, device_id=row.id):
        raise APIError(409, "DEVICE_HAS_INTERFACES", "Remove the device's interfaces first.")
    if await count(TelemetrySample, device_id=row.id) or await count(
        TelemetryRollup, device_id=row.id
    ):
        raise APIError(409, "DEVICE_HAS_TELEMETRY", "Device has telemetry history.")
    if await count(AlertEvent, device_id=row.id):
        raise APIError(409, "DEVICE_HAS_ALERTS", "Device has alert history.")
    details = {"hostname": row.hostname, "type": row.type}
    await session.delete(row)
    await common.commit(session, code="DEVICE_IN_USE", message="Device is still referenced.")
    await common.audit(
        request,
        actor=actor,
        action="device.delete",
        resource_type="device",
        resource_id=device_pk,
        details=details,
    )
