"""Subnet CRUD — VLSM addressing with overlap and membership rules (FR-N1).

Overlap policy (REQUIREMENTS / Phase 4 §6):
- exact duplicate CIDR                -> 409 SUBNET_CONFLICT (DB unique too)
- one VLAN-mapped subnet inside another VLAN-mapped subnet
                                        -> 409 SUBNET_OVERLAP (unintended)
- nesting where at least one side is a
  transit/aggregate/loopback block (vlan_id IS NULL)
                                        -> ALLOWED (legitimate summary routes)
- gateway must sit inside its own CIDR (DB CHECK `gateway_in_subnet` + app)
- VLAN, if set, must belong to the same site as the subnet
"""

from __future__ import annotations

import ipaddress

from sqlalchemy import String, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common, locations, validate
from app.modules.inventory.models import Interface, Location, Subnet, Vlan
from app.modules.inventory.schemas import SubnetCreate, SubnetList, SubnetOut, SubnetUpdate

_SORTABLE = {"cidr": Subnet.cidr, "id": Subnet.id, "dhcp_enabled": Subnet.dhcp_enabled}


def _out(row: Subnet) -> SubnetOut:
    return SubnetOut(
        id=row.id,
        cidr=str(row.cidr),
        gateway_ip=str(row.gateway_ip),
        vlan_id=row.vlan_id,
        location_id=row.location_id,
        dhcp_enabled=row.dhcp_enabled,
        description=row.description,
    )


async def _get(session: AsyncSession, subnet_pk: int) -> Subnet:
    row = (await session.execute(select(Subnet).where(Subnet.id == subnet_pk))).scalar_one_or_none()
    if row is None:
        raise APIError(404, "SUBNET_NOT_FOUND", "Subnet not found.")
    return row


async def _check_relationships(
    session: AsyncSession,
    *,
    cidr: str,
    gateway_ip: str,
    vlan_id: int | None,
    location_id: int,
    exclude_id: int | None = None,
) -> None:
    loc = (
        await session.execute(select(Location).where(Location.id == location_id))
    ).scalar_one_or_none()
    if loc is None:
        raise APIError(404, "LOCATION_NOT_FOUND", "Location not found.")

    vlan: Vlan | None = None
    if vlan_id is not None:
        vlan = (await session.execute(select(Vlan).where(Vlan.id == vlan_id))).scalar_one_or_none()
        if vlan is None:
            raise APIError(404, "VLAN_NOT_FOUND", "VLAN not found.")
        subnet_site = await locations.site_of(session, location_id)
        vlan_site = await locations.site_of(session, vlan.location_id)
        if subnet_site != vlan_site:
            raise APIError(
                409, "VLAN_LOCATION_MISMATCH", "VLAN belongs to a different site than the subnet."
            )

    network = validate.parse_cidr(cidr)
    gateway = ipaddress.ip_address(gateway_ip)
    if gateway not in network:
        raise APIError(409, "GATEWAY_OUTSIDE_SUBNET", "Gateway must be inside the subnet CIDR.")

    stmt = select(Subnet)
    if exclude_id is not None:
        stmt = stmt.where(Subnet.id != exclude_id)
    for existing in (await session.execute(stmt)).scalars():
        other = validate.parse_cidr(str(existing.cidr))
        relation = validate.subnet_relation(network, other)
        if relation == "equal":
            raise APIError(409, "SUBNET_CONFLICT", f"CIDR {cidr} already exists.")
        if (
            relation in {"a_contains_b", "b_contains_a"}
            # Nesting is only legal when a non-VLAN block (transit, aggregate
            # or loopback) is involved — two routed VLAN subnets must not
            # contain one another.
            and existing.vlan_id is not None
            and vlan_id is not None
        ):
            raise APIError(
                409,
                "SUBNET_OVERLAP",
                f"CIDR {cidr} overlaps VLAN-mapped subnet {existing.cidr}.",
            )


async def list_subnets(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    location_id: int | None,
    vlan_id: int | None,
    dhcp_enabled: bool | None,
    sort: str,
    order: str,
) -> SubnetList:
    stmt = select(Subnet)
    count_stmt = select(func.count()).select_from(Subnet)
    if search:
        pattern = f"%{search}%"
        # CIDR has no native ilike operator; search its text form.
        cond = cast(Subnet.cidr, String).ilike(pattern) | Subnet.description.ilike(pattern)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if location_id is not None:
        stmt = stmt.where(Subnet.location_id == location_id)
        count_stmt = count_stmt.where(Subnet.location_id == location_id)
    if vlan_id is not None:
        stmt = stmt.where(Subnet.vlan_id == vlan_id)
        count_stmt = count_stmt.where(Subnet.vlan_id == vlan_id)
    if dhcp_enabled is not None:
        stmt = stmt.where(Subnet.dhcp_enabled.is_(dhcp_enabled))
        count_stmt = count_stmt.where(Subnet.dhcp_enabled.is_(dhcp_enabled))
    total = int((await session.execute(count_stmt)).scalar_one())
    stmt = stmt.order_by(_SORTABLE[sort].desc() if order == "desc" else _SORTABLE[sort].asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).scalars().all()
    return SubnetList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def create_subnet(
    session: AsyncSession, request: Request, body: SubnetCreate, actor: CurrentUser
) -> SubnetOut:
    await _check_relationships(
        session,
        cidr=body.cidr,
        gateway_ip=body.gateway_ip,
        vlan_id=body.vlan_id,
        location_id=body.location_id,
    )
    row = Subnet(
        cidr=body.cidr,
        gateway_ip=body.gateway_ip,
        vlan_id=body.vlan_id,
        location_id=body.location_id,
        dhcp_enabled=body.dhcp_enabled,
        description=body.description,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "SUBNET_CONFLICT", f"CIDR {body.cidr} already exists.") from exc
    await common.audit(
        request,
        actor=actor,
        action="subnet.create",
        resource_type="subnet",
        resource_id=row.id,
        details={"cidr": str(row.cidr), "gateway_ip": str(row.gateway_ip)},
    )
    return _out(row)


async def update_subnet(
    session: AsyncSession, request: Request, subnet_pk: int, body: SubnetUpdate, actor: CurrentUser
) -> SubnetOut:
    row = await _get(session, subnet_pk)
    data = body.model_dump(exclude_unset=True)
    before = {
        "gateway_ip": str(row.gateway_ip),
        "vlan_id": row.vlan_id,
        "location_id": row.location_id,
        "dhcp_enabled": row.dhcp_enabled,
        "description": row.description,
    }
    # cidr is immutable: interface memberships depend on it.
    await _check_relationships(
        session,
        cidr=str(row.cidr),
        gateway_ip=data.get("gateway_ip", str(row.gateway_ip)),
        vlan_id=data.get("vlan_id", row.vlan_id),
        location_id=data.get("location_id", row.location_id),
        exclude_id=row.id,
    )
    for key, value in data.items():
        setattr(row, key, value)
    after = {
        "gateway_ip": str(row.gateway_ip),
        "vlan_id": row.vlan_id,
        "location_id": row.location_id,
        "dhcp_enabled": row.dhcp_enabled,
        "description": row.description,
    }
    diff = common.changes(before, after)
    await common.commit(session, code="SUBNET_CONFLICT", message="Subnet conflict.")
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="subnet.update",
            resource_type="subnet",
            resource_id=row.id,
            details={"cidr": str(row.cidr), **diff},
        )
    return _out(row)


async def delete_subnet(
    session: AsyncSession, request: Request, subnet_pk: int, actor: CurrentUser
) -> None:
    row = await _get(session, subnet_pk)
    ifaces = int(
        (
            await session.execute(
                select(func.count()).select_from(Interface).where(Interface.subnet_id == row.id)
            )
        ).scalar_one()
    )
    if ifaces:
        raise APIError(409, "SUBNET_IN_USE", "Subnet is referenced by interfaces.")
    details = {"cidr": str(row.cidr)}
    await session.delete(row)
    await common.commit(session, code="SUBNET_IN_USE", message="Subnet is still referenced.")
    await common.audit(
        request,
        actor=actor,
        action="subnet.delete",
        resource_type="subnet",
        resource_id=subnet_pk,
        details=details,
    )
