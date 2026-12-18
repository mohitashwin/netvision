"""Network link CRUD — canonical topology edges (FR-N1, Phase 4 §6).

Every physical/logical connection between two interfaces is stored exactly
once: the two interface IDs are canonicalised as `a_interface_id <
b_interface_id`, so (X→Y) and (Y→X) are the same edge. A link may not join
two interfaces of the same device, and each interface may belong to at most
one link — both rules also exist as DB CHECK constraints, and the app
returns clear 409s before the constraint fires. Endpoints are immutable
after creation; only media/speed/status can change.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common
from app.modules.inventory.models import Interface, NetworkLink
from app.modules.inventory.schemas import LinkCreate, LinkList, LinkOut, LinkUpdate

_SORTABLE = {
    "id": NetworkLink.id,
    "media": NetworkLink.media,
    "speed_mbps": NetworkLink.speed_mbps,
    "status": NetworkLink.status,
}


def _out(row: NetworkLink) -> LinkOut:
    return LinkOut(
        id=row.id,
        a_interface_id=row.a_interface_id,
        b_interface_id=row.b_interface_id,
        media=row.media,
        speed_mbps=row.speed_mbps,
        status=row.status,
        updated_at=row.updated_at,
    )


async def _get(session: AsyncSession, link_pk: int) -> NetworkLink:
    row = (
        await session.execute(select(NetworkLink).where(NetworkLink.id == link_pk))
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "LINK_NOT_FOUND", "Network link not found.")
    return row


async def _load_interface(session: AsyncSession, interface_id: int) -> Interface:
    row = (
        await session.execute(select(Interface).where(Interface.id == interface_id))
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "INTERFACE_NOT_FOUND", "Interface not found.")
    return row


async def _check_pair(
    session: AsyncSession, a_id: int, b_id: int, *, exclude_id: int | None = None
) -> tuple[int, int]:
    a = await _load_interface(session, a_id)
    b = await _load_interface(session, b_id)
    if a.device_id == b.device_id:
        raise APIError(
            409, "LINK_SAME_DEVICE", "A link cannot connect two interfaces of the same device."
        )
    first, second = sorted((a.id, b.id))
    stmt = select(NetworkLink.id).where(
        ((NetworkLink.a_interface_id == first) & (NetworkLink.b_interface_id == second))
        | ((NetworkLink.a_interface_id == second) & (NetworkLink.b_interface_id == first))
    )
    if exclude_id is not None:
        stmt = stmt.where(NetworkLink.id != exclude_id)
    if (await session.execute(stmt)).scalar_one_or_none() is not None:
        raise APIError(409, "LINK_CONFLICT", "These two interfaces are already linked.")
    for iface in (a, b):
        stmt = select(NetworkLink.id).where(
            (NetworkLink.a_interface_id == iface.id) | (NetworkLink.b_interface_id == iface.id)
        )
        if exclude_id is not None:
            stmt = stmt.where(NetworkLink.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise APIError(
                409, "INTERFACE_ALREADY_LINKED", f"Interface {iface.id} already belongs to a link."
            )
    return first, second


async def list_links(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    media: str | None,
    sort: str,
    order: str,
) -> LinkList:
    stmt = select(NetworkLink)
    count_stmt = select(func.count()).select_from(NetworkLink)
    if media:
        stmt = stmt.where(NetworkLink.media == media)
        count_stmt = count_stmt.where(NetworkLink.media == media)
    total = int((await session.execute(count_stmt)).scalar_one())
    stmt = stmt.order_by(_SORTABLE[sort].desc() if order == "desc" else _SORTABLE[sort].asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).scalars().all()
    return LinkList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def create_link(
    session: AsyncSession, request: Request, body: LinkCreate, actor: CurrentUser
) -> LinkOut:
    first, second = await _check_pair(session, body.a_interface_id, body.b_interface_id)
    row = NetworkLink(
        a_interface_id=first,
        b_interface_id=second,
        media=body.media,
        speed_mbps=body.speed_mbps,
        status=body.status,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(
            409, "LINK_CONFLICT", "Link already exists or an interface is in use."
        ) from exc
    await common.audit(
        request,
        actor=actor,
        action="link.create",
        resource_type="network_link",
        resource_id=row.id,
        details={
            "a_interface_id": str(first),
            "b_interface_id": str(second),
            "media": row.media,
        },
    )
    return _out(row)


async def update_link(
    session: AsyncSession, request: Request, link_pk: int, body: LinkUpdate, actor: CurrentUser
) -> LinkOut:
    row = await _get(session, link_pk)
    data = body.model_dump(exclude_unset=True)
    before = {"media": row.media, "speed_mbps": row.speed_mbps, "status": row.status}
    for key, value in data.items():
        setattr(row, key, value)
    after = {"media": row.media, "speed_mbps": row.speed_mbps, "status": row.status}
    diff = common.changes(before, after)
    await common.commit(session, code="LINK_CONFLICT", message="Link conflict.")
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="link.update",
            resource_type="network_link",
            resource_id=row.id,
            details=diff,
        )
    # `updated_at` is server-generated (ON UPDATE) and expired by the flush.
    await session.refresh(row)
    return _out(row)


async def delete_link(
    session: AsyncSession, request: Request, link_pk: int, actor: CurrentUser
) -> None:
    row = await _get(session, link_pk)
    details = {
        "a_interface_id": str(row.a_interface_id),
        "b_interface_id": str(row.b_interface_id),
    }
    await session.delete(row)
    await common.commit(session, code="LINK_NOT_FOUND", message="Network link not found.")
    await common.audit(
        request,
        actor=actor,
        action="link.delete",
        resource_type="network_link",
        resource_id=link_pk,
        details=details,
    )
