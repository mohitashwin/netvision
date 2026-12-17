"""RBAC dependencies: get_current_user + require_permission (REQUIREMENTS §6).

Roles are re-read from the database on every request, so role changes and
account disabling take effect immediately — the JWT role claim is advisory
for clients only and never the enforcement point.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.security import TokenError, decode_access_token
from app.db.session import get_session
from app.modules.auth.models import Role, User

# REQUIREMENTS §6 — one canonical permission set per role. Frontends may
# mirror this for UX; this map plus the DB role are the only enforcement.
READ = frozenset(
    {
        "dashboard:read",
        "inventory:read",
        "topology:read",
        "alerts:read",
        "analytics:read",
        "data:export",
    }
)
OPERATOR = READ | {"inventory:write", "alerts:write", "scenarios:run"}
ADMIN = OPERATOR | {"users:manage", "audit:read", "settings:manage"}

PERMISSIONS_BY_ROLE: dict[str, frozenset[str]] = {
    "ADMIN": ADMIN,
    "NETWORK_OPERATOR": OPERATOR,
    "VIEWER": READ,
}

bearer = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="JWT access token from POST /api/v1/auth/login",
)


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    role: str
    is_active: bool

    @property
    def permissions(self) -> frozenset[str]:
        return PERMISSIONS_BY_ROLE[self.role]


def _unauthorized(code: str, message: str) -> APIError:
    return APIError(401, code, message, headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("TOKEN_MISSING", "Authentication required.")
    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError as exc:
        if exc.reason == "expired":
            raise _unauthorized("TOKEN_EXPIRED", "Access token has expired.") from exc
        raise _unauthorized("TOKEN_INVALID", "Access token is invalid.") from exc

    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise _unauthorized("TOKEN_INVALID", "Access token is invalid.") from exc

    row = (
        await session.execute(
            select(User, Role.name).join(Role, User.role_id == Role.id).where(User.id == user_id)
        )
    ).first()
    if row is None:
        raise _unauthorized("TOKEN_INVALID", "Access token is invalid.")
    user, role_name = row
    if not user.is_active:
        raise _unauthorized("ACCOUNT_DISABLED", "Account is disabled.")
    return CurrentUser(id=user.id, username=user.username, role=role_name, is_active=True)


def require_permission(
    *permissions: str,
) -> Callable[..., Awaitable[CurrentUser]]:
    """Dependency factory: 401 without auth, 403 when a permission is missing."""

    async def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        missing = [p for p in permissions if p not in user.permissions]
        if missing:
            raise APIError(
                403,
                "INSUFFICIENT_ROLE",
                "Insufficient permissions for this operation.",
            )
        return user

    return dependency


def check_origin(request: Request) -> None:
    """Reject cross-origin browser requests to cookie-authenticated endpoints.

    Non-browser clients send no Origin header and pass; browsers always send
    Origin on cross-site POSTs, which must match the CORS allowlist. Combined
    with SameSite=Lax cookies this is the CSRF defence (Phase 3 ADR).
    """
    origin = request.headers.get("origin")
    if origin is None:
        return
    if origin not in get_settings().cors_origins_list:
        raise APIError(403, "CSRF_ORIGIN_REJECTED", "Request origin is not allowed.")


def client_ip(request: Request) -> str | None:
    """Socket peer address only — forwarded headers are never trusted."""
    client: Any = request.client
    return client.host if client else None
