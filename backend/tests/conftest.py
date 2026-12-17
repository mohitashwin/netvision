"""Shared fixtures.

The HTTP client talks to the ASGI app in-process (no server needed). DB tests
run against the local dev database: the seed is idempotent, so tests are safe
to re-run, and every constraint test rolls its transaction back.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make tests/ importable for shared helpers (helpers.py) regardless of
# pytest import mode.
sys.path.insert(0, str(Path(__file__).parent))

import httpx
import pytest
import pytest_asyncio

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.main import create_app


@pytest_asyncio.fixture(scope="session")
async def app():
    return create_app()


@pytest_asyncio.fixture
async def client(app):
    """Function-scoped client: fresh cookie jar per test."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest_asyncio.fixture
async def db():
    async with get_sessionmaker()() as session:
        yield session
        await session.rollback()
        await session.close()


@pytest_asyncio.fixture(autouse=True)
async def _ensure_demo_only_users():
    """After every test, drop non-demo users so seed invariants always hold.

    Tests create throwaway accounts; failed runs must not leave debris that
    breaks validate_inventory's 0-or-3 user rule on the next run.
    """
    yield
    from sqlalchemy import delete, select

    from app.modules.auth.models import RefreshToken, User

    demo = ("admin", "operator", "viewer")
    async with get_sessionmaker()() as s:
        ids = (await s.execute(select(User.id).where(User.username.notin_(demo)))).scalars().all()
        if ids:
            await s.execute(delete(RefreshToken).where(RefreshToken.user_id.in_(ids)))
            await s.execute(delete(User).where(User.id.in_(ids)))
            await s.commit()


@pytest.fixture(scope="session")
def demo_password() -> str:
    pw = get_settings().demo_user_password
    assert pw, "NV_DEMO_USER_PASSWORD must be set in .env for auth tests"
    return pw


@pytest_asyncio.fixture(scope="session")
async def demo_users_ready(demo_password: str):
    """Idempotently ensure the 3 demo accounts exist with the current password.

    Uses the demo-user seeder directly (no full inventory validation) so auth
    tests never depend on unrelated seed invariants.
    """
    from sqlalchemy import select

    from app.modules.auth.models import Role
    from app.seed.run_seed import SeedResult, _seed_demo_users

    async with get_sessionmaker()() as session:
        roles = {r.name: r.id for r in (await session.execute(select(Role))).scalars()}
        assert set(roles) >= {"ADMIN", "NETWORK_OPERATOR", "VIEWER"}, "seed roles missing"
        result = SeedResult()
        await _seed_demo_users(session, result, demo_password)
        await session.commit()
        assert result.demo_users == 3


@pytest_asyncio.fixture
async def login(client: httpx.AsyncClient, demo_users_ready, demo_password: str):
    async def _login(username: str, password: str | None = None) -> str:
        r = await client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password or demo_password},
        )
        assert r.status_code == 200, r.text
        return r.json()["access_token"]

    return _login
