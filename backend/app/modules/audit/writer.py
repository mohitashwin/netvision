"""Audit writer (FR-N9).

Every event is written in its OWN session with its own commit, so audit rows
for failed authentication survive any rollback on the main request session.
Callers must never pass passwords, raw JWTs or refresh tokens in `details`.
"""

from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.db.session import get_sessionmaker
from app.modules.audit.models import AuditLog

logger = get_logger("netvision.audit")


async def write_audit(
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str,
    actor_user_id: int | None = None,
    actor_username: str = "anonymous",
    request_id: str = "",
    ip: str | None = None,
    user_agent: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append one audit row. Never raises — audit loss is logged, not fatal."""
    try:
        async with get_sessionmaker()() as session:
            session.add(
                AuditLog(
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    outcome=outcome,
                    request_id=request_id,
                    ip=ip,
                    user_agent=(user_agent or "")[:256] or None,
                    details=details or {},
                )
            )
            await session.commit()
    except Exception:
        logger.exception("audit_write_failed", action=action, resource_type=resource_type)
