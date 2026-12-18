"""Phase 4 follow-up regressions (§2): lockout window, refresh race,
append-only audit, dedicated test DB, and seed inventory counts."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import ProgrammingError

from app.core.security import REFRESH_COOKIE_NAME
from app.modules.audit.models import AuditLog
from app.modules.auth.models import RefreshToken
from app.seed.data import EXPECTED_COUNTS
from test_auth import _create_user, _delete_user_rows, _user

# ------------------------------------------------------- login window ----


async def test_login_window_is_anchored_at_first_failure(client, login, db):
    """Old bug: aging only `last_failed_at` reset the counter, letting an
    attacker stretch 5 failures across many windows. The window is now
    anchored at the FIRST counted failure (`login_window_started_at`)."""
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "anchoruser", "anchor-pass-1234")
    try:
        for _ in range(2):
            r = await client.post(
                "/api/v1/auth/login",
                json={"username": "anchoruser", "password": "wrong-password-x"},
            )
            assert r.status_code == 401
        user = await _user(db, "anchoruser")
        assert user.failed_attempts == 2
        assert user.login_window_started_at is not None

        # Age ONLY the last-failure stamp; the window anchor stays fresh.
        user.last_failed_at = datetime.now(UTC) - timedelta(minutes=16)
        await db.commit()

        r2 = await client.post(
            "/api/v1/auth/login",
            json={"username": "anchoruser", "password": "wrong-password-x"},
        )
        assert r2.status_code == 401
        await db.refresh(user)
        # Counted inside the same window: 2 -> 3, NOT reset to 1.
        assert user.failed_attempts == 3
        assert user.locked_until is None
    finally:
        await _delete_user_rows(db, created["id"])


async def test_login_window_expires_when_anchor_is_old(client, login, db):
    """When the anchor itself ages past the window the counter restarts."""
    admin_token = await login("admin")
    created = await _create_user(client, admin_token, "expireuser", "expire-pass-1234")
    try:
        for _ in range(4):
            await client.post(
                "/api/v1/auth/login",
                json={"username": "expireuser", "password": "wrong-password-x"},
            )
        user = await _user(db, "expireuser")
        assert user.failed_attempts == 4

        aged = datetime.now(UTC) - timedelta(minutes=16)
        user.last_failed_at = aged
        user.login_window_started_at = aged
        await db.commit()

        r = await client.post(
            "/api/v1/auth/login",
            json={"username": "expireuser", "password": "wrong-password-x"},
        )
        assert r.status_code == 401
        await db.refresh(user)
        assert user.failed_attempts == 1  # window restarted
        assert user.locked_until is None
    finally:
        await _delete_user_rows(db, created["id"])


# --------------------------------------------------- refresh rotation ----


async def test_concurrent_refresh_rotation_single_winner(
    client: httpx.AsyncClient, login, app, demo_users_ready
):
    """Two simultaneous refreshes with the same token: exactly one 200,
    the loser takes the reuse path (401), never two live rotations."""
    await login("admin")
    original = client.cookies.get(REFRESH_COOKIE_NAME)
    assert original

    async def _fresh_client() -> httpx.AsyncClient:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        c.cookies.set(REFRESH_COOKIE_NAME, original)
        return c

    c1, c2 = await asyncio.gather(_fresh_client(), _fresh_client())
    try:
        r1, r2 = await asyncio.gather(
            c1.post("/api/v1/auth/refresh"),
            c2.post("/api/v1/auth/refresh"),
        )
        statuses = sorted([r1.status_code, r2.status_code])
        assert statuses == [200, 401], [r1.text, r2.text]
        loser = r1 if r1.status_code == 401 else r2
        assert loser.json()["error"]["code"] == "REFRESH_TOKEN_REUSE"
    finally:
        await c1.aclose()
        await c2.aclose()

    # The ORIGINAL token can never be replayed afterwards.
    client.cookies.set(REFRESH_COOKIE_NAME, original)
    r3 = await client.post("/api/v1/auth/refresh")
    assert r3.status_code == 401
    assert r3.json()["error"]["code"] == "REFRESH_TOKEN_REUSE"


# ----------------------------------------------------- audit immutability ----


async def test_audit_logs_are_append_only_in_the_database(db):
    """The DB trigger (migration b7e4f0a91c23) is the final backstop:
    application bugs or compromised credentials still cannot rewrite
    audit history."""
    row = (
        (await db.execute(select(AuditLog).where(AuditLog.action == "auth.login").limit(1)))
        .scalars()
        .first()
    )
    assert row is not None, "seed/login history should contain an audit row"
    # Capture before any failed statement: each error + rollback expires the
    # instance, and lazy attribute reloads are not allowed in async tests.
    row_id = row.id
    original_action = row.action

    with pytest.raises(ProgrammingError):
        await db.execute(update(AuditLog).where(AuditLog.id == row_id).values(action="tampered"))
    await db.rollback()

    with pytest.raises(ProgrammingError):
        await db.execute(delete(AuditLog).where(AuditLog.id == row_id))
    await db.rollback()

    with pytest.raises(ProgrammingError):
        await db.execute(text("TRUNCATE audit_logs"))
    await db.rollback()

    # Row still intact.
    await db.refresh(row)
    assert row.action == original_action


async def test_audit_actor_can_be_nulled_but_never_edited(db):
    """FK cleanup (user deletion -> SET NULL) is the one allowed transition."""
    row = (
        (await db.execute(select(AuditLog).where(AuditLog.actor_user_id.is_not(None)).limit(1)))
        .scalars()
        .first()
    )
    assert row is not None
    with pytest.raises(ProgrammingError):
        await db.execute(
            update(AuditLog)
            .where(AuditLog.id == row.id)
            .values(actor_user_id=None, action="tampered")
        )
    await db.rollback()


# ------------------------------------------------------ seed inventory ----


async def test_seed_inventory_counts_match_phase4_baseline(db):
    """Phase 4 completion: 21 access ports + 21 endpoint links added."""
    from sqlalchemy import func

    from app.modules.inventory.models import Device, Interface, Location, NetworkLink, Subnet, Vlan

    for model, key in (
        (Device, "devices"),
        (Interface, "interfaces"),
        (Location, "locations"),
        (NetworkLink, "network_links"),
        (Vlan, "vlans"),
        (Subnet, "subnets"),
    ):
        count = int((await db.execute(select(func.count()).select_from(model))).scalar_one())
        assert count == EXPECTED_COUNTS[key], f"{key}: {count} != {EXPECTED_COUNTS[key]}"
    assert EXPECTED_COUNTS["interfaces"] == 71
    assert EXPECTED_COUNTS["network_links"] == 26


async def test_refresh_reuse_revokes_every_session(client, login, db, demo_users_ready):
    """Explicit follow-up: reuse detection kills ALL of a user's sessions."""
    await login("admin")
    original = client.cookies.get(REFRESH_COOKIE_NAME)
    assert original
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    newest = client.cookies.get(REFRESH_COOKIE_NAME)
    assert newest and newest != original

    client.cookies.set(REFRESH_COOKIE_NAME, original)  # replay
    r2 = await client.post("/api/v1/auth/refresh")
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "REFRESH_TOKEN_REUSE"

    client.cookies.set(REFRESH_COOKIE_NAME, newest)  # even the fresh one dies
    r3 = await client.post("/api/v1/auth/refresh")
    assert r3.status_code == 401

    admin = await _user(db, "admin")
    from sqlalchemy import func

    live = (
        await db.execute(
            select(func.count())
            .select_from(RefreshToken)
            .where(RefreshToken.user_id == admin.id, RefreshToken.revoked.is_(False))
        )
    ).scalar_one()
    assert live == 0


# --------------------------------------------------------- test DB ----


async def test_suite_runs_against_dedicated_test_database(db):
    """The suite must never touch the dev database (Phase 4 §2)."""
    name = (await db.execute(text("SELECT current_database()"))).scalar_one()
    assert name == "netvision_test"
