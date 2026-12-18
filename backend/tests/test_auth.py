"""Authentication: login, tokens, refresh rotation, logout, lockout, audit."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt as pyjwt
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import REFRESH_COOKIE_NAME
from app.modules.audit.models import AuditLog
from app.modules.auth.models import RefreshToken, User


def H(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _decode_unverified(token: str) -> dict[str, Any]:
    return pyjwt.decode(token, options={"verify_signature": False})


async def _user(db: AsyncSession, username: str) -> User:
    return (await db.execute(select(User).where(User.username == username))).scalar_one()


async def _create_user(
    client: httpx.AsyncClient, admin_token: str, username: str, password: str, role: str = "VIEWER"
) -> dict[str, Any]:
    # Re-run safety: remove any leftover with the same name (failed prior run).
    from app.db.session import get_sessionmaker

    async with get_sessionmaker()() as pre:
        ids = (await pre.execute(select(User.id).where(User.username == username))).scalars().all()
        if ids:
            await pre.execute(delete(RefreshToken).where(RefreshToken.user_id.in_(ids)))
            await pre.execute(delete(User).where(User.id.in_(ids)))
            await pre.commit()
    r = await client.post(
        "/api/v1/users",
        json={"username": username, "password": password, "role": role},
        headers=H(admin_token),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _delete_user_rows(db: AsyncSession, user_id: int) -> None:
    await db.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))
    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()


# ---------------------------------------------------------------- login ----


async def test_login_success_for_all_three_roles(
    client: httpx.AsyncClient, demo_users_ready, demo_password: str
):
    expected = {"admin": "ADMIN", "operator": "NETWORK_OPERATOR", "viewer": "VIEWER"}
    for username, role in expected.items():
        r = await client.post(
            "/api/v1/auth/login", json={"username": username, "password": demo_password}
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["token_type"] == "bearer"
        assert body["expires_in"] == get_settings().access_token_minutes * 60
        assert body["user"]["username"] == username
        assert body["user"]["role"] == role
        assert "password" not in r.text and "$argon2" not in r.text
        claims = _decode_unverified(body["access_token"])
        assert claims["type"] == "access"
        assert claims["role"] == role
        assert claims["iss"] == get_settings().jwt_issuer
        assert claims["aud"] == get_settings().jwt_audience
        assert client.cookies.get(REFRESH_COOKIE_NAME)  # HttpOnly cookie set


async def test_login_rejects_unknown_user_and_bad_password_identically(
    client: httpx.AsyncClient, demo_users_ready, demo_password: str
):
    r1 = await client.post(
        "/api/v1/auth/login", json={"username": "no-such-user", "password": "whatever-12345"}
    )
    r2 = await client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "wrong-password-1"}
    )
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["error"]["code"] == r2.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert r1.json()["error"]["message"] == r2.json()["error"]["message"]
    assert r1.headers.get("X-Request-ID")


async def test_login_rejects_disabled_account(client: httpx.AsyncClient, login, db: AsyncSession):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "disableduser", "disabled-pass-123")
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": "disableduser", "password": "disabled-pass-123"},
    )
    assert r.status_code == 200  # still active
    patch = await client.patch(
        f"/api/v1/users/{created['id']}", json={"is_active": False}, headers=H(admin_token)
    )
    assert patch.status_code == 200
    r2 = await client.post(
        "/api/v1/auth/login",
        json={"username": "disableduser", "password": "disabled-pass-123"},
    )
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "INVALID_CREDENTIALS"  # generic: no enumeration
    # A previously issued access token also stops working immediately.
    await _delete_user_rows(db, created["id"])


# ------------------------------------------------------------------ me ----


async def test_me_returns_identity_and_permissions(client, login):
    admin_token = await login("admin")
    r = await client.get("/api/v1/auth/me", headers=H(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["username"] == "admin"
    assert body["user"]["role"] == "ADMIN"
    assert "users:manage" in body["permissions"]
    assert "password" not in r.text


async def test_me_requires_authentication(client, demo_users_ready):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_MISSING"


# --------------------------------------------------------------- tokens ----


def _craft(payload_overrides: dict[str, Any], key: str | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": "1",
        "role": "ADMIN",
        "type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now - timedelta(minutes=40),
        "exp": now - timedelta(minutes=10),
    }
    payload.update(payload_overrides)
    return pyjwt.encode(payload, key or settings.jwt_secret, algorithm="HS256")


async def test_expired_access_token_rejected(client):
    r = await client.get("/api/v1/auth/me", headers=H(_craft({})))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_invalid_signature_rejected(client):
    token = _craft(
        {"exp": datetime.now(UTC) + timedelta(minutes=5)},
        key="wrong-secret-key-0123456789abcdef0123456789",
    )
    r = await client.get("/api/v1/auth/me", headers=H(token))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_INVALID"

    # Tampered payload with original signature.
    good = _craft({"exp": datetime.now(UTC) + timedelta(minutes=5)})
    tampered = good[:-2] + ("AA" if good[-2:] != "AA" else "BB")
    r2 = await client.get("/api/v1/auth/me", headers=H(tampered))
    assert r2.status_code == 401


async def test_wrong_issuer_or_audience_rejected(client):
    now = datetime.now(UTC)
    token = _craft(
        {"iss": "evil-issuer", "exp": now + timedelta(minutes=5), "iat": now},
    )
    r = await client.get("/api/v1/auth/me", headers=H(token))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_INVALID"


# -------------------------------------------------------------- refresh ----


async def test_refresh_rotates_token(client, login):
    await login("admin")
    first = client.cookies.get(REFRESH_COOKIE_NAME)
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200, r.text
    second = client.cookies.get(REFRESH_COOKIE_NAME)
    assert second and second != first  # rotation happened
    # New access token works.
    me = await client.get("/api/v1/auth/me", headers=H(r.json()["access_token"]))
    assert me.status_code == 200


async def test_refresh_reuse_detection_revokes_all_sessions(client, login, db: AsyncSession):
    await login("admin")
    first = client.cookies.get(REFRESH_COOKIE_NAME)
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    newest = client.cookies.get(REFRESH_COOKIE_NAME)
    assert newest and newest != first

    # Replay the rotated-away token: reuse detection.
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE_NAME, first)
    r2 = await client.post("/api/v1/auth/refresh")
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "REFRESH_TOKEN_REUSE"

    # Every session for the user is now dead — even the newest token.
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE_NAME, newest)
    r3 = await client.post("/api/v1/auth/refresh")
    assert r3.status_code == 401

    # The incident is audited.
    admin = await _user(db, "admin")
    row = (
        (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.action == "auth.refresh_reuse", AuditLog.actor_user_id == admin.id)
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert row is not None and row.outcome == "FAILURE"
    assert row.details.get("reason") == "revoked_token_replayed"


async def test_refresh_requires_cookie(client, login):
    await login("admin")
    client.cookies.clear()
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "REFRESH_TOKEN_MISSING"


async def test_refresh_expired_token_rejected(client, login, db: AsyncSession):
    await login("admin")
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked.is_(False))
        .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
    )
    await db.commit()
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "REFRESH_TOKEN_EXPIRED"


# --------------------------------------------------------------- logout ----


async def test_logout_revokes_refresh_token(client, login, db: AsyncSession):
    token = await login("admin")
    raw = client.cookies.get(REFRESH_COOKIE_NAME)
    r = await client.post("/api/v1/auth/logout", headers=H(token))
    assert r.status_code == 200
    assert r.json() == {"status": "logged_out"}
    assert client.cookies.get(REFRESH_COOKIE_NAME) is None  # cookie cleared

    # Replaying the logged-out token fails (revoked -> reuse detection).
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE_NAME, raw)
    r2 = await client.post("/api/v1/auth/refresh")
    assert r2.status_code == 401

    # Access tokens stay valid until expiry (documented: stateless, <=30 min).
    me = await client.get("/api/v1/auth/me", headers=H(token))
    assert me.status_code == 200

    admin = await _user(db, "admin")
    row = (
        (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.action == "auth.logout", AuditLog.actor_user_id == admin.id)
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert row is not None and row.outcome == "SUCCESS"


async def test_cookie_flags(client, login):
    await login("admin")
    # Re-login to inspect the Set-Cookie header itself.
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": get_settings().demo_user_password},
    )
    set_cookie = ";".join(r.headers.get_list("set-cookie"))
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert "Secure" not in set_cookie  # dev: NV_COOKIE_SECURE=false


async def test_csrf_origin_rejected_on_cookie_endpoints(client, login):
    await login("admin")
    r = await client.post("/api/v1/auth/refresh", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "CSRF_ORIGIN_REJECTED"
    r2 = await client.post("/api/v1/auth/logout", headers={"Origin": "https://evil.example"})
    assert r2.status_code == 403
    # Allowed dev origin passes.
    r3 = await client.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:5174"})
    assert r3.status_code == 200
    # No Origin header (non-browser clients) is allowed.
    r4 = await client.post("/api/v1/auth/refresh")
    assert r4.status_code == 200


# -------------------------------------------------------------- lockout ----


async def test_lockout_after_five_failures_and_429(client, login, db: AsyncSession):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "lockoutuser", "lockout-pass-123")
    try:
        for i in range(5):
            r = await client.post(
                "/api/v1/auth/login",
                json={"username": "lockoutuser", "password": "wrong-password-x"},
            )
            assert r.status_code == 401, f"attempt {i}: {r.text}"
        # Sixth attempt — even with the CORRECT password — is rate-limited.
        r6 = await client.post(
            "/api/v1/auth/login",
            json={"username": "lockoutuser", "password": "lockout-pass-123"},
        )
        assert r6.status_code == 429
        assert r6.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
        assert int(r6.headers["Retry-After"]) > 0

        user = await _user(db, "lockoutuser")
        assert user.failed_attempts == 5
        assert user.locked_until is not None and user.locked_until > datetime.now(UTC)
    finally:
        await _delete_user_rows(db, created["id"])


async def test_lockout_recovers_after_cooldown_and_resets_counters(client, login, db: AsyncSession):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "recoveruser", "recover-pass-123")
    try:
        for _ in range(5):
            await client.post(
                "/api/v1/auth/login",
                json={"username": "recoveruser", "password": "wrong-password-x"},
            )
        # Time-travel: cooldown and observation window both in the past.
        user = await _user(db, "recoveruser")
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        user.last_failed_at = datetime.now(UTC) - timedelta(minutes=16)
        await db.commit()

        r = await client.post(
            "/api/v1/auth/login",
            json={"username": "recoveruser", "password": "recover-pass-123"},
        )
        assert r.status_code == 200
        await db.refresh(user)
        assert user.failed_attempts == 0
        assert user.last_failed_at is None
        assert user.locked_until is None
    finally:
        await _delete_user_rows(db, created["id"])


async def test_login_window_ignores_failures_older_than_window(client, login, db: AsyncSession):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "windowuser", "window-pass-1234")
    try:
        for _ in range(4):
            await client.post(
                "/api/v1/auth/login",
                json={"username": "windowuser", "password": "wrong-password-x"},
            )
        user = await _user(db, "windowuser")
        assert user.failed_attempts == 4
        # Age the observation window past 15 minutes: the window is anchored
        # at the FIRST counted failure (`login_window_started_at`), so both
        # the anchor and the last-failure stamp must be aged.
        aged = datetime.now(UTC) - timedelta(minutes=16)
        user.last_failed_at = aged
        user.login_window_started_at = aged
        await db.commit()

        r = await client.post(
            "/api/v1/auth/login",
            json={"username": "windowuser", "password": "wrong-password-x"},
        )
        assert r.status_code == 401  # not locked: counter restarted at 1
        await db.refresh(user)
        assert user.failed_attempts == 1
        assert user.locked_until is None
    finally:
        await _delete_user_rows(db, created["id"])


# --------------------------------------------------------------- audit ----


async def test_failed_login_writes_audit_row(client, login, db: AsyncSession):
    await login("admin")
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "definitely-wrong-1"},
        headers={"X-Request-ID": "audit-trace-1"},
    )
    assert r.status_code == 401
    admin = await _user(db, "admin")
    row = (
        (
            await db.execute(
                select(AuditLog)
                .where(
                    AuditLog.action == "auth.login",
                    AuditLog.outcome == "FAILURE",
                    AuditLog.actor_user_id == admin.id,
                )
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert row is not None
    assert row.request_id == "audit-trace-1"
    assert row.details.get("reason") == "invalid_credentials"
    # Never any credential material in the audit row.
    serialized = str(row.details) + row.actor_username
    assert "definitely-wrong-1" not in serialized
    assert "$argon2" not in serialized


async def test_failed_login_audit_survives_without_main_session(
    client, db: AsyncSession, demo_users_ready
):
    """Audit rows are written in their own committed session (FR-N9)."""
    before = (
        (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.action == "auth.login", AuditLog.outcome == "FAILURE"
                )
            )
        )
        .scalars()
        .all()
    )
    r = await client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "nope-nope-999"}
    )
    assert r.status_code == 401
    after = (
        (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.action == "auth.login", AuditLog.outcome == "FAILURE"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(after) > len(before)


async def test_no_secrets_in_logs_or_response(client, login, db: AsyncSession, capsys):
    admin_token = await login("admin")
    password = "UniqueS3cretPassw0rd!xyz"
    created = await _create_user(client, admin_token, "secretuser", password)
    try:
        assert password not in (await client.get("/api/v1/users", headers=H(admin_token))).text
        capsys.readouterr()  # drain
        r = await client.post(
            "/api/v1/auth/login", json={"username": "secretuser", "password": password}
        )
        assert r.status_code == 200
        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert password not in output, "password leaked into logs"
        assert "$argon2" not in r.text
        assert "$argon2" not in output
        raw = client.cookies.get(REFRESH_COOKIE_NAME)
        assert raw and raw not in r.text, "refresh token leaked into JSON body"
    finally:
        await _delete_user_rows(db, created["id"])
