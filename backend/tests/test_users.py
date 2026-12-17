"""User management: CRUD, pagination, last-admin protection, audit, safeguards."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.core.security import REFRESH_COOKIE_NAME
from app.db.session import get_sessionmaker
from app.modules.audit.models import AuditLog
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import RefreshToken, Role, User
from app.modules.users import service as users_service
from app.modules.users.schemas import UserUpdate
from helpers import temp_settings
from test_auth import H, _create_user, _delete_user_rows, _user


async def _admin_count(db: AsyncSession) -> int:
    return int(
        (
            await db.execute(
                select(func.count())
                .select_from(User)
                .join(Role, User.role_id == Role.id)
                .where(Role.name == "ADMIN", User.is_active.is_(True))
            )
        ).scalar_one()
    )


async def test_admin_creates_lists_and_paginates_users(client, login, db):
    admin_token = await login("admin")
    for name in ("tuser_alpha", "tuser_beta", "tuser_gamma"):
        created = await _create_user(client, admin_token, name, f"password-{name}-1")
        assert created["username"] == name
        assert "password" not in created and "password_hash" not in created

    r = await client.get(
        "/api/v1/users",
        params={"search": "tuser", "page": 1, "page_size": 2, "sort": "username", "order": "desc"},
        headers=H(admin_token),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3
    assert body["page"] == 1 and body["page_size"] == 2
    assert len(body["items"]) == 2
    assert body["items"][0]["username"] == "tuser_gamma"
    assert "password_hash" not in body["items"][0]

    r2 = await client.get(
        "/api/v1/users",
        params={"search": "tuser", "page": 2, "page_size": 2, "sort": "username", "order": "desc"},
        headers=H(admin_token),
    )
    assert len(r2.json()["items"]) == 1
    assert r2.json()["items"][0]["username"] == "tuser_alpha"

    # cleanup
    for name in ("tuser_alpha", "tuser_beta", "tuser_gamma"):
        u = await _user(db, name)
        await _delete_user_rows(db, u.id)


async def test_duplicate_username_conflict(client, login):
    admin_token = await login("admin")
    await _create_user(client, admin_token, "tuser_dup", "duplicate-pass-1")
    r = await client.post(
        "/api/v1/users",
        json={"username": "tuser_dup", "password": "another-pass-123", "role": "VIEWER"},
        headers=H(admin_token),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "USERNAME_CONFLICT"


async def test_short_password_and_invalid_role_rejected(client, login, db):
    admin_token = await login("admin")
    r = await client.post(
        "/api/v1/users",
        json={"username": "tuser_short", "password": "short1", "role": "VIEWER"},
        headers=H(admin_token),
    )
    assert r.status_code == 422
    r2 = await client.post(
        "/api/v1/users",
        json={"username": "tuser_badrole", "password": "valid-password-1", "role": "SUPERUSER"},
        headers=H(admin_token),
    )
    assert r2.status_code == 422
    # Neither phantom user exists.
    for name in ("tuser_short", "tuser_badrole"):
        assert (
            await db.execute(select(User.id).where(User.username == name))
        ).scalar_one_or_none() is None


async def test_role_change_revokes_sessions_and_updates_access_immediately(client, login, db):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "roleuser1", "role-pass-1234")
    temp_token = await login("roleuser1", "role-pass-1234")
    temp_rt = client.cookies.get(REFRESH_COOKIE_NAME)
    admin_token = await login("admin")  # restore admin cookie/session

    # VIEWER cannot manage users.
    assert (await client.get("/api/v1/users", headers=H(temp_token))).status_code == 403

    r = await client.patch(
        f"/api/v1/users/{created['id']}", json={"role": "ADMIN"}, headers=H(admin_token)
    )
    assert r.status_code == 200
    assert r.json()["role"] == "ADMIN"

    # Access token picks up the new role on the very next request (DB-backed).
    assert (await client.get("/api/v1/users", headers=H(temp_token))).status_code == 200
    # Refresh sessions were revoked by the role change.
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE_NAME, temp_rt)
    r2 = await client.post("/api/v1/auth/refresh")
    assert r2.status_code == 401
    await _delete_user_rows(db, created["id"])


async def test_deactivation_blocks_login_and_token_reactivation_restores(client, login, db):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "tuser_deact", "deact-pass-1234")
    temp_token = await login("tuser_deact", "deact-pass-1234")

    r = await client.patch(
        f"/api/v1/users/{created['id']}", json={"is_active": False}, headers=H(admin_token)
    )
    assert r.status_code == 200

    # New logins fail generically...
    r2 = await client.post(
        "/api/v1/auth/login",
        json={"username": "tuser_deact", "password": "deact-pass-1234"},
    )
    assert r2.status_code == 401
    # ...and the existing access token dies immediately too.
    r3 = await client.get("/api/v1/auth/me", headers=H(temp_token))
    assert r3.status_code == 401
    assert r3.json()["error"]["code"] == "ACCOUNT_DISABLED"

    # Reactivation restores access without recreating the account.
    r4 = await client.patch(
        f"/api/v1/users/{created['id']}", json={"is_active": True}, headers=H(admin_token)
    )
    assert r4.status_code == 200
    r5 = await client.post(
        "/api/v1/auth/login",
        json={"username": "tuser_deact", "password": "deact-pass-1234"},
    )
    assert r5.status_code == 200
    await _delete_user_rows(db, created["id"])


async def test_cannot_demote_or_disable_last_active_admin(client, login, db):
    admin_token = await login("admin")
    me = await client.get("/api/v1/auth/me", headers=H(admin_token))
    admin_id = me.json()["user"]["id"]
    assert await _admin_count(db) == 1

    r = await client.patch(
        f"/api/v1/users/{admin_id}", json={"role": "VIEWER"}, headers=H(admin_token)
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "LAST_ACTIVE_ADMIN"

    r2 = await client.patch(
        f"/api/v1/users/{admin_id}", json={"is_active": False}, headers=H(admin_token)
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "LAST_ACTIVE_ADMIN"

    # Still an active admin afterwards.
    me2 = await client.get("/api/v1/auth/me", headers=H(admin_token))
    assert me2.status_code == 200
    assert me2.json()["user"]["role"] == "ADMIN"
    assert await _admin_count(db) == 1


async def test_concurrent_last_admin_protection(client, login, db):
    """Two simultaneous demotions of the last two admins: exactly one wins."""
    admin_token = await login("admin")
    temp = await _create_user(client, admin_token, "tempadmin2", "temp-admin-pass-1", role="ADMIN")
    admin_user = await _user(db, "admin")
    admin_id, temp_id = admin_user.id, temp["id"]
    admin_role_id = admin_user.role_id

    scope = {
        "type": "http",
        "method": "PATCH",
        "path": f"/api/v1/users/{temp_id}",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 5555),
    }
    actor = CurrentUser(id=admin_id, username="admin", role="ADMIN", is_active=True)

    async def demote(user_id: int) -> int:
        async with get_sessionmaker()() as session:
            try:
                await users_service.update_user(
                    session,
                    Request(scope),
                    user_id,
                    UserUpdate(role="VIEWER"),
                    actor,
                )
                return 200
            except APIError as exc:
                return exc.status_code

    try:
        results = await asyncio.gather(demote(admin_id), demote(temp_id))
        assert sorted(results) == [200, 409], f"unexpected outcomes: {results}"
        assert await _admin_count(db) == 1, "exactly one active admin must remain"
    finally:
        # Restore the demo admin and remove the temp admin.
        await db.execute(
            update(User).where(User.id == admin_id).values(role_id=admin_role_id, is_active=True)
        )
        await db.execute(delete(RefreshToken).where(RefreshToken.user_id == temp_id))
        await db.execute(delete(User).where(User.id == temp_id))
        await db.commit()


async def test_cannot_delete_own_account(client, login, db):
    admin_token = await login("admin")
    me = await client.get("/api/v1/auth/me", headers=H(admin_token))
    admin_id = me.json()["user"]["id"]
    r = await client.delete(f"/api/v1/users/{admin_id}", headers=H(admin_token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "SELF_DELETE"


async def test_delete_user_removes_account_and_audits(client, login, db):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "tuser_del", "delete-pass-1234")
    r = await client.delete(f"/api/v1/users/{created['id']}", headers=H(admin_token))
    assert r.status_code == 204
    assert (
        await db.execute(select(User.id).where(User.username == "tuser_del"))
    ).scalar_one_or_none() is None
    row = (
        (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.action == "user.delete", AuditLog.resource_id == "tuser_del")
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert row is not None and row.outcome == "SUCCESS"
    assert row.actor_username == "admin"


async def test_user_mutations_are_audited(client, login, db):
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "tuser_audit", "audit-pass-1234")
    await client.patch(
        f"/api/v1/users/{created['id']}",
        json={"role": "NETWORK_OPERATOR"},
        headers=H(admin_token),
    )
    rows = (
        (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.resource_id == "tuser_audit", AuditLog.outcome == "SUCCESS")
                .order_by(AuditLog.id.asc())
            )
        )
        .scalars()
        .all()
    )
    actions = [r.action for r in rows]
    assert "user.create" in actions
    assert "user.update" in actions
    update_row = next(r for r in rows if r.action == "user.update")
    assert "role" in update_row.details
    assert "VIEWER -> NETWORK_OPERATOR" in update_row.details["role"]
    assert update_row.actor_username == "admin"
    await _delete_user_rows(db, created["id"])


async def test_demo_seed_refuses_production(demo_password: str):
    from app.seed.run_seed import run_seed

    with temp_settings(NV_ENVIRONMENT="production"), pytest.raises(SystemExit):
        await run_seed(demo_users=True, demo_password=demo_password)


async def test_login_after_window_reset_never_permanent(client, login, db):
    """No permanent lockout: state always recovers without operator action."""
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "tuser_temp_lock", "temp-lock-1234")
    try:
        for _ in range(5):
            await client.post(
                "/api/v1/auth/login",
                json={"username": "tuser_temp_lock", "password": "wrong-password-x"},
            )
        user = await _user(db, "tuser_temp_lock")
        assert user.locked_until is not None
        # Just move the clock forward (cooldown 15 min) — no manual unlock needed.
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        user.last_failed_at = datetime.now(UTC) - timedelta(minutes=20)
        await db.commit()
        r = await client.post(
            "/api/v1/auth/login",
            json={"username": "tuser_temp_lock", "password": "temp-lock-1234"},
        )
        assert r.status_code == 200
    finally:
        await _delete_user_rows(db, created["id"])
