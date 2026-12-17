"""User CRUD for ADMIN (FR-N8).

Last-active-administrator protection: every mutation that could remove an
active admin takes a transaction-scoped advisory lock first, so concurrent
requests serialize and the count check is always against committed state.
Role changes and deactivation revoke all of the target's refresh tokens;
access tokens pick up the new role on their next request (DB-backed check).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.core.security import hash_password
from app.modules.audit.writer import write_audit
from app.modules.auth.dependencies import CurrentUser, client_ip
from app.modules.auth.models import RefreshToken, Role, User
from app.modules.auth.schemas import UserOut
from app.modules.users.schemas import UserCreate, UserList, UserUpdate

# Serializes mutations that change the set of active administrators.
_ADMIN_LOCK_KEY = 880001

_SORTABLE = {"username": User.username, "created_at": User.created_at, "id": User.id}


def _out(user: User, role_name: str) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        role=role_name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


async def _get_target(session: AsyncSession, user_id: int) -> tuple[User, str]:
    row = (
        await session.execute(
            select(User, Role.name).join(Role, User.role_id == Role.id).where(User.id == user_id)
        )
    ).first()
    if row is None:
        raise APIError(404, "USER_NOT_FOUND", "User not found.")
    return row[0], row[1]


async def _active_admin_count(session: AsyncSession) -> int:
    stmt = (
        select(func.count())
        .select_from(User)
        .join(Role, User.role_id == Role.id)
        .where(Role.name == "ADMIN", User.is_active.is_(True))
    )
    return int((await session.execute(stmt)).scalar_one())


async def _audit(
    request: Request,
    *,
    actor: CurrentUser,
    action: str,
    resource_id: str,
    outcome: str = "SUCCESS",
    details: dict[str, Any] | None = None,
) -> None:
    await write_audit(
        action=action,
        resource_type="user",
        resource_id=resource_id,
        outcome=outcome,
        actor_user_id=actor.id,
        actor_username=actor.username,
        request_id=getattr(request.state, "request_id", ""),
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        details=details or {},
    )


async def list_users(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    sort: str,
    order: str,
) -> UserList:
    stmt = select(User, Role.name).join(Role, User.role_id == Role.id)
    count_stmt = select(func.count()).select_from(User).join(Role, User.role_id == Role.id)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(User.username.ilike(pattern))
        count_stmt = count_stmt.where(User.username.ilike(pattern))
    total = int((await session.execute(count_stmt)).scalar_one())
    column = _SORTABLE[sort]
    stmt = stmt.order_by(column.desc() if order == "desc" else column.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(stmt)).all()
    return UserList(
        items=[_out(user, role_name) for user, role_name in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


async def create_user(
    session: AsyncSession, request: Request, body: UserCreate, actor: CurrentUser
) -> UserOut:
    existing = (
        await session.execute(select(User.id).where(User.username == body.username))
    ).scalar_one_or_none()
    if existing is not None:
        raise APIError(409, "USERNAME_CONFLICT", "Username already exists.")
    role_id = (await session.execute(select(Role.id).where(Role.name == body.role))).scalar_one()
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role_id=role_id,
        is_active=body.is_active,
    )
    session.add(user)
    await session.commit()
    await _audit(
        request,
        actor=actor,
        action="user.create",
        resource_id=user.username,
        details={"role": body.role, "is_active": str(body.is_active).lower()},
    )
    return _out(user, body.role)


async def update_user(
    session: AsyncSession,
    request: Request,
    user_id: int,
    body: UserUpdate,
    actor: CurrentUser,
) -> UserOut:
    target, current_role = await _get_target(session, user_id)
    new_role = body.role if body.role is not None else current_role
    new_active = target.is_active if body.is_active is None else body.is_active
    changes: dict[str, Any] = {}
    if new_role != current_role:
        changes["role"] = f"{current_role} -> {new_role}"
    if new_active != target.is_active:
        changes["is_active"] = str(new_active).lower()
    if not changes:
        return _out(target, current_role)

    # Would this remove an active administrator?
    loses_admin = (
        current_role == "ADMIN" and target.is_active and (new_role != "ADMIN" or not new_active)
    )
    if loses_admin:
        await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _ADMIN_LOCK_KEY})

    if "role" in changes:
        target.role_id = (
            await session.execute(select(Role.id).where(Role.name == new_role))
        ).scalar_one()
    if "is_active" in changes:
        target.is_active = new_active
    await session.flush()

    if loses_admin and await _active_admin_count(session) == 0:
        raise APIError(
            409,
            "LAST_ACTIVE_ADMIN",
            "Cannot demote or disable the last active administrator.",
        )

    if "role" in changes or not new_active:
        # Role change / disabling ends existing sessions immediately.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == target.id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
        )
    await session.commit()
    await _audit(
        request,
        actor=actor,
        action="user.update",
        resource_id=target.username,
        details=changes,
    )
    return _out(target, new_role)


async def delete_user(
    session: AsyncSession, request: Request, user_id: int, actor: CurrentUser
) -> None:
    if user_id == actor.id:
        raise APIError(409, "SELF_DELETE", "Cannot delete your own account.")
    target, current_role = await _get_target(session, user_id)
    loses_admin = current_role == "ADMIN" and target.is_active
    if loses_admin:
        await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _ADMIN_LOCK_KEY})
    # refresh_tokens.user_id is ON DELETE RESTRICT — remove sessions first.
    await session.execute(delete(RefreshToken).where(RefreshToken.user_id == target.id))
    await session.delete(target)
    await session.flush()
    if loses_admin and await _active_admin_count(session) == 0:
        raise APIError(
            409,
            "LAST_ACTIVE_ADMIN",
            "Cannot delete the last active administrator.",
        )
    await session.commit()
    await _audit(
        request,
        actor=actor,
        action="user.delete",
        resource_id=target.username,
        details={"role": current_role},
    )
