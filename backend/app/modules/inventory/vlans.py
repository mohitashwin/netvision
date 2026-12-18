"""VLAN CRUD — unique per site/Layer-2 domain, IDs 1..4094 (FR-N1).

Both Bengaluru HQ and Pune branch legitimately use VLAN 10/30/50/60,
so uniqueness is (vlan_id, location) — the site is the Layer-2 domain.
VLAN segmentation is a Layer-2 concept; it does NOT by itself block
traffic between VLANs (routing + ACLs do — NETWORK_DESIGN §7).
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common
from app.modules.inventory.models import Interface, Location, Subnet, Vlan
from app.modules.inventory.schemas import VlanCreate, VlanList, VlanOut, VlanUpdate

_SORTABLE = {"vlan_id": Vlan.vlan_id, "name": Vlan.name, "id": Vlan.id}


def _out(row: Vlan) -> VlanOut:
    return VlanOut(
        id=row.id,
        vlan_id=row.vlan_id,
        name=row.name,
        location_id=row.location_id,
        purpose=row.purpose,
    )


async def _get(session: AsyncSession, vlan_pk: int) -> Vlan:
    row = (await session.execute(select(Vlan).where(Vlan.id == vlan_pk))).scalar_one_or_none()
    if row is None:
        raise APIError(404, "VLAN_NOT_FOUND", "VLAN not found.")
    return row


async def _location_exists(session: AsyncSession, location_id: int) -> None:
    found = (
        await session.execute(select(Location.id).where(Location.id == location_id))
    ).scalar_one_or_none()
    if found is None:
        raise APIError(404, "LOCATION_NOT_FOUND", "Location not found.")


async def list_vlans(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    location_id: int | None,
    sort: str,
    order: str,
) -> VlanList:
    stmt = select(Vlan)
    count_stmt = select(func.count()).select_from(Vlan)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(Vlan.name.ilike(pattern))
        count_stmt = count_stmt.where(Vlan.name.ilike(pattern))
    if location_id is not None:
        stmt = stmt.where(Vlan.location_id == location_id)
        count_stmt = count_stmt.where(Vlan.location_id == location_id)
    total = int((await session.execute(count_stmt)).scalar_one())
    stmt = stmt.order_by(_SORTABLE[sort].desc() if order == "desc" else _SORTABLE[sort].asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).scalars().all()
    return VlanList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def create_vlan(
    session: AsyncSession, request: Request, body: VlanCreate, actor: CurrentUser
) -> VlanOut:
    await _location_exists(session, body.location_id)
    existing = (
        await session.execute(
            select(Vlan.id).where(
                Vlan.vlan_id == body.vlan_id, Vlan.location_id == body.location_id
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise APIError(409, "VLAN_CONFLICT", "VLAN ID already exists in this site.")
    row = Vlan(
        vlan_id=body.vlan_id, name=body.name, location_id=body.location_id, purpose=body.purpose
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "VLAN_CONFLICT", "VLAN ID already exists in this site.") from exc
    await common.audit(
        request,
        actor=actor,
        action="vlan.create",
        resource_type="vlan",
        resource_id=row.id,
        details={
            "vlan_id": str(row.vlan_id),
            "name": row.name,
            "location_id": str(row.location_id),
        },
    )
    return _out(row)


async def update_vlan(
    session: AsyncSession, request: Request, vlan_pk: int, body: VlanUpdate, actor: CurrentUser
) -> VlanOut:
    row = await _get(session, vlan_pk)
    data = body.model_dump(exclude_unset=True)
    before = {"name": row.name, "location_id": row.location_id, "purpose": row.purpose}
    if "location_id" in data and data["location_id"] != row.location_id:
        await _location_exists(session, data["location_id"])
        clash = (
            await session.execute(
                select(Vlan.id).where(
                    Vlan.vlan_id == row.vlan_id,
                    Vlan.location_id == data["location_id"],
                    Vlan.id != row.id,
                )
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise APIError(409, "VLAN_CONFLICT", "VLAN ID already exists in that site.")
    for key, value in data.items():
        setattr(row, key, value)
    diff = common.changes(
        before, {"name": row.name, "location_id": row.location_id, "purpose": row.purpose}
    )
    await common.commit(session, code="VLAN_CONFLICT", message="VLAN conflict.")
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="vlan.update",
            resource_type="vlan",
            resource_id=row.id,
            details={"vlan_id": str(row.vlan_id), **diff},
        )
    return _out(row)


async def delete_vlan(
    session: AsyncSession, request: Request, vlan_pk: int, actor: CurrentUser
) -> None:
    row = await _get(session, vlan_pk)
    subnets = int(
        (
            await session.execute(
                select(func.count()).select_from(Subnet).where(Subnet.vlan_id == row.id)
            )
        ).scalar_one()
    )
    if subnets:
        raise APIError(409, "VLAN_IN_USE", "VLAN is referenced by subnets.")
    ifaces = int(
        (
            await session.execute(
                select(func.count()).select_from(Interface).where(Interface.vlan_id == row.id)
            )
        ).scalar_one()
    )
    if ifaces:
        raise APIError(409, "VLAN_IN_USE", "VLAN is referenced by interfaces.")
    details = {"vlan_id": str(row.vlan_id), "name": row.name}
    await session.delete(row)
    await common.commit(session, code="VLAN_IN_USE", message="VLAN is still referenced.")
    await common.audit(
        request,
        actor=actor,
        action="vlan.delete",
        resource_type="vlan",
        resource_id=vlan_pk,
        details=details,
    )
