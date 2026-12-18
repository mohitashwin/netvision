"""Shared fixtures.

Tests run against a DEDICATED test database (`netvision_test`): dropped,
re-created from migrations and seeded once per session, then dropped again —
the dev database (`netvision`) is never touched by tests. The HTTP client
talks to the ASGI app in-process (no server needed).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# Make tests/ importable for shared helpers (helpers.py) regardless of
# pytest import mode.
sys.path.insert(0, str(Path(__file__).parent))

# Point the whole process at the test database BEFORE any app settings,
# engine or application module is loaded (load_dotenv never overrides
# pre-set variables, so this wins over .env as well).
os.environ["NV_DB_NAME"] = "netvision_test"

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.core.config import get_settings, reset_settings_cache  # noqa: E402
from app.db.session import (  # noqa: E402
    get_engine,
    get_sessionmaker,
    reset_engine_cache,
)

reset_settings_cache()
reset_engine_cache()

from app.main import create_app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DB = "netvision_test"


def _server_engine(user: str, password: str) -> Engine:
    """Autocommit engine on `user`, pointed at the `postgres` database."""
    s = get_settings()
    url = s._url(user, password).rsplit("/", 1)[0] + "/postgres"
    return create_engine(url, isolation_level="AUTOCOMMIT")


def _admin_engine() -> Engine:
    """DROP/CREATE engine: superuser when available, else the migration role.

    `DROP DATABASE ... WITH (FORCE)` must terminate foreign backends, which
    only a superuser (or pg_signal_backend) may do — the migration role
    alone would fail if any app connection lingers.
    """
    superuser_password = os.environ.get("NV_SUPERUSER_PASSWORD")
    if superuser_password:
        return _server_engine(
            os.environ.get("NV_SUPERUSER_USER", "netvision_superuser"), superuser_password
        )
    s = get_settings()
    return _server_engine(s.migration_db_user, s.migration_db_password)


def _grant_runtime_privileges() -> None:
    """Replicate deploy/postgres/init/01_roles.sh for the freshly created DB.

    The migration role owns the new database; default privileges make every
    table/sequence it creates later visible to the runtime (app) role.
    """
    s = get_settings()
    url = s._url(s.migration_db_user, s.migration_db_password).rsplit("/", 1)[0] + f"/{TEST_DB}"
    grant_engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with grant_engine.connect() as conn:
        conn.execute(text(f'GRANT CONNECT ON DATABASE "{TEST_DB}" TO "{s.db_user}"'))
        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{s.db_user}"'))
        conn.execute(
            text(
                f'ALTER DEFAULT PRIVILEGES FOR ROLE "{s.migration_db_user}" IN SCHEMA public '
                f'GRANT ALL ON TABLES TO "{s.db_user}"'
            )
        )
        conn.execute(
            text(
                f'ALTER DEFAULT PRIVILEGES FOR ROLE "{s.migration_db_user}" IN SCHEMA public '
                f'GRANT ALL ON SEQUENCES TO "{s.db_user}"'
            )
        )
        conn.execute(
            text(
                f'ALTER DEFAULT PRIVILEGES FOR ROLE "{s.migration_db_user}" IN SCHEMA public '
                f'GRANT USAGE ON SEQUENCES TO "{s.db_user}"'
            )
        )
    grant_engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def test_database() -> None:
    """Fresh empty test database, migrated to head; dropped after the session."""
    engine = _admin_engine()
    s = get_settings()
    with engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
        # The superuser may have created it — the migration role must own the
        # database so it owns `public` and may run DDL there.
        conn.execute(text(f'ALTER DATABASE "{TEST_DB}" OWNER TO "{s.migration_db_user}"'))
    engine.dispose()

    _grant_runtime_privileges()

    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, f"alembic upgrade failed:\n{proc.stdout}\n{proc.stderr}"

    yield

    # Dispose pooled connections first, then drop (FORCE kills stragglers).
    reset_engine_cache()
    engine = _admin_engine()
    with engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
    engine.dispose()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def test_database_seeded(test_database: None) -> None:
    """Seed the full synthetic inventory once (roles, devices, links, ...)."""
    from app.seed.run_seed import run_seed

    result = await run_seed(demo_users=False)
    assert result.validations, "seed validation produced no confirmation"
    yield
    await get_engine().dispose()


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
