"""Location CRUD — site/building/floor/rack hierarchy (FR-N1).

Hierarchy rule: a parent must be at a STRICTLY higher level
(SITE > BUILDING > FLOOR > RACK). Sibling codes are unique. Deletion is
refused while any child, device, VLAN or subnet still references the row.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common
from app.modules.inventory.models import Device, Location, Subnet, Vlan
from app.modules.inventory.schemas import (
    LOCATION_LEVEL,
    LocationCreate,
    LocationList,
    LocationOut,
    LocationUpdate,
)

_SORTABLE = {"code": Location.code, "name": Location.name, "type": Location.type, "id": Location.id}


def _out(row: Location) -> LocationOut:
    return LocationOut(
        id=row.id, code=row.code, name=row.name, type=row.type, parent_id=row.parent_id
    )


async def _get(session: AsyncSession, location_id: int) -> Location:
    row = (
        await session.execute(select(Location).where(Location.id == location_id))
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "LOCATION_NOT_FOUND", "Location not found.")
    return row


def _require_parent(parent: Location, child_type: str) -> None:
    if LOCATION_LEVEL[parent.type] >= LOCATION_LEVEL[child_type]:
        raise APIError(
            422,
            "INVALID_LOCATION_HIERARCHY",
            f"A {child_type} cannot be a child of a {parent.type}.",
        )


async def list_locations(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    type_filter: str | None,
    parent_id: int | None,
    sort: str,
    order: str,
) -> LocationList:
    stmt = select(Location)
    count_stmt = select(func.count()).select_from(Location)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(Location.code.ilike(pattern) | Location.name.ilike(pattern))
        count_stmt = count_stmt.where(Location.code.ilike(pattern) | Location.name.ilike(pattern))
    if type_filter:
        stmt = stmt.where(Location.type == type_filter)
        count_stmt = count_stmt.where(Location.type == type_filter)
    if parent_id is not None:
        stmt = stmt.where(Location.parent_id == parent_id)
        count_stmt = count_stmt.where(Location.parent_id == parent_id)
    total = int((await session.execute(count_stmt)).scalar_one())
    stmt = stmt.order_by(_SORTABLE[sort].desc() if order == "desc" else _SORTABLE[sort].asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).scalars().all()
    return LocationList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def create_location(
    session: AsyncSession, request: Request, body: LocationCreate, actor: CurrentUser
) -> LocationOut:
    parent: Location | None = None
    if body.parent_id is not None:
        parent = await _get(session, body.parent_id)
        _require_parent(parent, body.type)
    existing = (
        await session.execute(select(Location.id).where(Location.code == body.code))
    ).scalar_one_or_none()
    if existing is not None:
        raise APIError(409, "CODE_CONFLICT", "Location code already exists.")
    row = Location(code=body.code, name=body.name, type=body.type, parent_id=body.parent_id)
    session.add(row)
    await common.commit(session, code="CODE_CONFLICT", message="Location code already exists.")
    await common.audit(
        request,
        actor=actor,
        action="location.create",
        resource_type="location",
        resource_id=row.id,
        details={"code": row.code, "type": row.type},
    )
    return _out(row)


async def update_location(
    session: AsyncSession,
    request: Request,
    location_id: int,
    body: LocationUpdate,
    actor: CurrentUser,
) -> LocationOut:
    row = await _get(session, location_id)
    data = body.model_dump(exclude_unset=True)
    before = {"name": row.name, "parent_id": row.parent_id}
    if "parent_id" in data:
        new_parent_id = data["parent_id"]
        if new_parent_id == row.id:
            raise APIError(
                422, "INVALID_LOCATION_HIERARCHY", "A location cannot be its own parent."
            )
        if new_parent_id is not None:
            parent = await _get(session, new_parent_id)
            _require_parent(parent, row.type)
    for key, value in data.items():
        setattr(row, key, value)
    diff = common.changes(before, {"name": row.name, "parent_id": row.parent_id})
    await common.commit(session, code="CODE_CONFLICT", message="Location code already exists.")
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="location.update",
            resource_type="location",
            resource_id=row.id,
            details={"code": row.code, **diff},
        )
    return _out(row)


async def delete_location(
    session: AsyncSession, request: Request, location_id: int, actor: CurrentUser
) -> None:
    row = await _get(session, location_id)

    async def count(model: type, **filters: Any) -> int:
        stmt = (
            select(func.count())
            .select_from(model)
            .where(*[getattr(model, k) == v for k, v in filters.items()])
        )
        return int((await session.execute(stmt)).scalar_one())

    if await count(Location, parent_id=row.id):
        raise APIError(409, "LOCATION_HAS_CHILDREN", "Location has child locations.")
    if await count(Device, location_id=row.id):
        raise APIError(409, "LOCATION_IN_USE", "Location is referenced by devices.")
    if await count(Vlan, location_id=row.id):
        raise APIError(409, "LOCATION_IN_USE", "Location is referenced by VLANs.")
    if await count(Subnet, location_id=row.id):
        raise APIError(409, "LOCATION_IN_USE", "Location is referenced by subnets.")
    await session.delete(row)
    await common.commit(session, code="LOCATION_IN_USE", message="Location is still referenced.")
    await common.audit(
        request,
        actor=actor,
        action="location.delete",
        resource_type="location",
        resource_id=location_id,
        details={"code": row.code},
    )


async def site_of(session: AsyncSession, location_id: int) -> int:
    """Walk parent links to the SITE root (used for VLAN/subnet site checks)."""
    rows = (await session.execute(select(Location))).scalars().all()
    by_id = {r.id: r for r in rows}
    current = by_id.get(location_id)
    if current is None:
        raise APIError(404, "LOCATION_NOT_FOUND", "Location not found.")
    while current.type != "SITE":
        if current.parent_id is None:
            break
        current = by_id[current.parent_id]
    return current.id
