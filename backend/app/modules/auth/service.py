"""Login, refresh rotation and logout (FR-N8).

Security properties:
- Argon2id password verification; unknown usernames are verified against a
  dummy hash so timing does not reveal account existence.
- 5 failures inside a 15-minute observation window trigger a 15-minute
  temporary cooldown (configurable). Counters reset on success; lockouts are
  never permanent.
- Refresh tokens are opaque, stored only as SHA-256 digests, rotated on every
  use; replaying a revoked token revokes every session for that user.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.security import (
    DUMMY_HASH,
    REFRESH_COOKIE_NAME,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.modules.audit.writer import write_audit
from app.modules.auth.dependencies import check_origin, client_ip
from app.modules.auth.models import RefreshToken, Role, User
from app.modules.auth.schemas import LoginRequest, TokenResponse, UserOut

INVALID_CREDENTIALS = "Invalid username or password."


def _user_out(user: User, role_name: str) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        role=role_name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


async def _load_user(session: AsyncSession, username: str) -> tuple[User, str] | None:
    row = (
        await session.execute(
            select(User, Role.name)
            .join(Role, User.role_id == Role.id)
            .where(User.username == username)
        )
    ).first()
    return row if row else None


async def _audit(
    request: Request,
    *,
    action: str,
    outcome: str,
    actor_user_id: int | None,
    actor_username: str,
    resource_id: str,
    details: dict[str, str] | None = None,
) -> None:
    await write_audit(
        action=action,
        resource_type="session",
        resource_id=resource_id,
        outcome=outcome,
        actor_user_id=actor_user_id,
        actor_username=actor_username,
        request_id=getattr(request.state, "request_id", ""),
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        details=details or {},
    )


async def perform_login(
    session: AsyncSession, request: Request, body: LoginRequest
) -> tuple[TokenResponse, str]:
    """Authenticate and issue an access token + raw refresh token (cookie only)."""
    settings = get_settings()
    now = datetime.now(UTC)
    window = timedelta(minutes=settings.login_window_minutes)
    loaded = await _load_user(session, body.username)

    if loaded is None:
        # Constant-work path: identical verify cost for unknown usernames.
        verify_password(DUMMY_HASH, body.password)
        await _audit(
            request,
            action="auth.login",
            outcome="FAILURE",
            actor_user_id=None,
            actor_username=body.username[:64],
            resource_id=body.username[:64],
            details={"reason": "invalid_credentials"},
        )
        raise APIError(401, "INVALID_CREDENTIALS", INVALID_CREDENTIALS)

    user, role_name = loaded
    if user.locked_until is not None and user.locked_until > now:
        retry_after = int((user.locked_until - now).total_seconds()) + 1
        await _audit(
            request,
            action="auth.login",
            outcome="FAILURE",
            actor_user_id=user.id,
            actor_username=user.username,
            resource_id=user.username,
            details={"reason": "account_locked"},
        )
        raise APIError(
            429,
            "TOO_MANY_ATTEMPTS",
            "Too many failed attempts; try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    # Observation window: anchored at the FIRST counted failure, so gaps
    # shorter than the window can never stretch the count across windows
    # (5 failures must occur inside one 15-minute window to lock).
    if user.login_window_started_at is None or now - user.login_window_started_at >= window:
        user.login_window_started_at = now
        user.failed_attempts = 0

    if not verify_password(user.password_hash, body.password):
        user.failed_attempts += 1
        user.last_failed_at = now
        locked_now = False
        headers: dict[str, str] | None = None
        if user.failed_attempts >= settings.login_max_attempts:
            user.locked_until = now + timedelta(minutes=settings.login_cooldown_minutes)
            locked_now = True
            headers = {"Retry-After": str(settings.login_cooldown_minutes * 60)}
        await session.commit()
        await _audit(
            request,
            action="auth.login",
            outcome="FAILURE",
            actor_user_id=user.id,
            actor_username=user.username,
            resource_id=user.username,
            details={
                "reason": "invalid_credentials",
                "failed_attempts": str(user.failed_attempts),
                "locked": "true" if locked_now else "false",
            },
        )
        raise APIError(401, "INVALID_CREDENTIALS", INVALID_CREDENTIALS, headers=headers)

    if not user.is_active:
        # Capture identity before rollback (rollback expires ORM attributes).
        actor_id, actor_name = user.id, user.username
        await session.rollback()
        await _audit(
            request,
            action="auth.login",
            outcome="FAILURE",
            actor_user_id=actor_id,
            actor_username=actor_name,
            resource_id=actor_name,
            details={"reason": "account_disabled"},
        )
        # Generic message: knowing the password already implies the account.
        raise APIError(401, "INVALID_CREDENTIALS", INVALID_CREDENTIALS)

    # Success: reset lockout state and issue tokens.
    user.failed_attempts = 0
    user.last_failed_at = None
    user.login_window_started_at = None
    user.locked_until = None
    raw_refresh = generate_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
    )
    await session.commit()
    access, expires_in = create_access_token(user_id=user.id, role=role_name)
    await _audit(
        request,
        action="auth.login",
        outcome="SUCCESS",
        actor_user_id=user.id,
        actor_username=user.username,
        resource_id=user.username,
        details={"role": role_name},
    )
    return (
        TokenResponse(access_token=access, expires_in=expires_in, user=_user_out(user, role_name)),
        raw_refresh,
    )


async def _reuse_detected(session: AsyncSession, request: Request, token_row: RefreshToken) -> None:
    """Replay of a rotated-away token: revoke every session and audit it."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == token_row.user_id, RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )
    await session.commit()
    loaded = (
        await session.execute(
            select(User, Role.name)
            .join(Role, User.role_id == Role.id)
            .where(User.id == token_row.user_id)
        )
    ).first()
    actor_user_id, actor_username = token_row.user_id, "unknown"
    if loaded:
        actor_username = loaded[0].username
    await _audit(
        request,
        action="auth.refresh_reuse",
        outcome="FAILURE",
        actor_user_id=actor_user_id,
        actor_username=actor_username,
        resource_id=actor_username,
        details={"reason": "revoked_token_replayed"},
    )
    raise APIError(
        401,
        "REFRESH_TOKEN_REUSE",
        "Refresh token reuse detected; all sessions have been revoked.",
    )


async def perform_refresh(session: AsyncSession, request: Request) -> tuple[TokenResponse, str]:
    """Rotate the refresh token; replay of a revoked token kills all sessions.

    Rotation is claimed with a compare-and-swap UPDATE (id + revoked=false), so
    two concurrent refreshes with the same token produce exactly one winner;
    the loser follows the reuse path.
    """
    settings = get_settings()
    check_origin(request)
    now = datetime.now(UTC)
    raw = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw:
        raise APIError(401, "REFRESH_TOKEN_MISSING", "No refresh token supplied.")

    row = (
        await session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw))
        )
    ).scalar_one_or_none()
    if row is None:
        raise APIError(401, "REFRESH_TOKEN_INVALID", "Refresh token is invalid.")

    if row.revoked:
        # Reuse detection: a rotated-away token was replayed.
        await _reuse_detected(session, request, row)

    if row.expires_at <= now:
        raise APIError(401, "REFRESH_TOKEN_EXPIRED", "Refresh token has expired.")

    loaded = (
        await session.execute(
            select(User, Role.name)
            .join(Role, User.role_id == Role.id)
            .where(User.id == row.user_id)
        )
    ).first()
    if loaded is None or not loaded[0].is_active:
        row.revoked = True
        await session.commit()
        await _audit(
            request,
            action="auth.refresh",
            outcome="FAILURE",
            actor_user_id=row.user_id,
            actor_username=loaded[0].username if loaded else "unknown",
            resource_id=str(row.user_id),
            details={"reason": "account_disabled"},
        )
        raise APIError(401, "REFRESH_TOKEN_INVALID", "Refresh token is invalid.")

    user, role_name = loaded
    # Claim the token atomically: only one concurrent request can flip
    # revoked false -> true for this row; everyone else lost the race.
    claimed = (
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.id == row.id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
            .returning(RefreshToken.id)
        )
    ).scalar_one_or_none()
    if claimed is None:
        # A concurrent request rotated this token first — treat as replay.
        await _reuse_detected(session, request, row)

    # Rotation: the presented token is now revoked (claimed above).
    new_raw = generate_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(new_raw),
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
    )
    # Opportunistic cleanup: rows that expired or were revoked long ago.
    await session.execute(
        delete(RefreshToken).where(
            (RefreshToken.revoked.is_(True) | (RefreshToken.expires_at < now)),
            RefreshToken.created_at < now - timedelta(days=settings.refresh_token_days),
        )
    )
    await session.commit()
    access, expires_in = create_access_token(user_id=user.id, role=role_name)
    return (
        TokenResponse(access_token=access, expires_in=expires_in, user=_user_out(user, role_name)),
        new_raw,
    )
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(new_raw),
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
    )
    # Opportunistic cleanup: rows that expired or were revoked long ago.
    await session.execute(
        delete(RefreshToken).where(
            (RefreshToken.revoked.is_(True) | (RefreshToken.expires_at < now)),
            RefreshToken.created_at < now - timedelta(days=settings.refresh_token_days),
        )
    )
    await session.commit()
    access, expires_in = create_access_token(user_id=user.id, role=role_name)
    return (
        TokenResponse(access_token=access, expires_in=expires_in, user=_user_out(user, role_name)),
        new_raw,
    )


async def perform_logout(session: AsyncSession, request: Request) -> None:
    """Revoke the presented refresh token (idempotent) and audit the event."""
    check_origin(request)
    raw = request.cookies.get(REFRESH_COOKIE_NAME)
    actor_user_id: int | None = None
    actor_username = "anonymous"
    # Identify the actor from the access token when present; never required.
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        with contextlib.suppress(Exception):
            payload = decode_access_token(auth_header.split(" ", 1)[1])
            actor_user_id = int(payload["sub"])
            name = (
                await session.execute(select(User.username).where(User.id == actor_user_id))
            ).scalar_one_or_none()
            actor_username = name or "unknown"
    if raw:
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == hash_refresh_token(raw),
                RefreshToken.revoked.is_(False),
            )
            .values(revoked=True)
        )
        await session.commit()
    await _audit(
        request,
        action="auth.logout",
        outcome="SUCCESS",
        actor_user_id=actor_user_id,
        actor_username=actor_username,
        resource_id=str(actor_user_id) if actor_user_id else "anonymous",
    )


__all__ = ["perform_login", "perform_logout", "perform_refresh"]
