"""Shared helpers for inventory services: audit, pagination, conflicts."""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.audit.writer import write_audit
from app.modules.auth.dependencies import CurrentUser, client_ip


async def audit(
    request: Request,
    *,
    actor: CurrentUser,
    action: str,
    resource_type: str,
    resource_id: int | str,
    details: dict[str, Any] | None = None,
    outcome: str = "SUCCESS",
) -> None:
    await write_audit(
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        outcome=outcome,
        actor_user_id=actor.id,
        actor_username=actor.username,
        request_id=getattr(request.state, "request_id", ""),
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        details=details or {},
    )


async def commit(session: AsyncSession, *, code: str, message: str) -> None:
    """Commit, translating constraint races (concurrent duplicates) into 409."""
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, code, message) from exc


def changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, str]:
    """Diff summary for audit details — values are display strings only."""
    diff = {key: f"{before[key]} -> {after[key]}" for key in after if before.get(key) != after[key]}
    return diff
