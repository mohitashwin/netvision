"""Migration round-trip against a scratch database (Phase 2 acceptance).

Proves `alembic upgrade head` succeeds from an empty database TWICE, that a
full downgrade returns to zero application tables, and that the model/migration
pair stays in sync. The scratch DB is created with the migrator role (which
has CREATEDB) and dropped with FORCE at the end — the dev database is never
touched by this test.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
SCRATCH_DB = "netvision_roundtrip"
APP_TABLES = 15  # every model table; alembic_version tracked separately


def _migration_url(db_name: str) -> str:
    s = get_settings()
    base = s._url(s.migration_db_user, s.migration_db_password)  # noqa: SLF001
    return base.rsplit("/", 1)[0] + "/" + db_name


def _run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["NV_DB_NAME"] = SCRATCH_DB
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _public_table_count(engine: Engine, include_alembic: bool) -> int:
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT count(*) FROM pg_catalog.pg_tables "
                "WHERE schemaname = 'public'"
                + ("" if include_alembic else " AND tablename <> 'alembic_version'")
            )
        )
        return int(row.scalar_one())


@pytest.fixture(scope="module")
def scratch_admin() -> Iterator[Engine]:
    """Autocommit engine on the migration role + guaranteed scratch cleanup."""
    engine = create_engine(_migration_url("postgres"), isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {SCRATCH_DB} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {SCRATCH_DB}"))
    yield engine
    with engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {SCRATCH_DB} WITH (FORCE)"))
    engine.dispose()


def test_migration_round_trip(scratch_admin: Engine):
    # 1) upgrade from EMPTY database — first success
    first = _run_alembic("upgrade", "head")
    assert first.returncode == 0, f"upgrade #1 failed:\n{first.stdout}\n{first.stderr}"

    scratch = create_engine(_migration_url(SCRATCH_DB))
    try:
        assert _public_table_count(scratch, include_alembic=True) == APP_TABLES + 1
        assert _public_table_count(scratch, include_alembic=False) == APP_TABLES

        # 2) upgrade again while at head — must be a clean no-op
        again = _run_alembic("upgrade", "head")
        assert again.returncode == 0, f"re-upgrade failed:\n{again.stderr}"

        # 3) full downgrade returns to zero application tables
        down = _run_alembic("downgrade", "base")
        assert down.returncode == 0, f"downgrade failed:\n{down.stderr}"
        assert _public_table_count(scratch, include_alembic=False) == 0

        # 4) upgrade from empty a SECOND time — second success (acceptance)
        second = _run_alembic("upgrade", "head")
        assert second.returncode == 0, f"upgrade #2 failed:\n{second.stderr}"
        assert _public_table_count(scratch, include_alembic=False) == APP_TABLES
    finally:
        scratch.dispose()


def test_migration_matches_models(scratch_admin: Engine):
    """`alembic check` reports zero drift between migration and models."""
    up = _run_alembic("upgrade", "head")  # no-op if round-trip test already ran
    assert up.returncode == 0, f"upgrade failed:\n{up.stderr}"
    proc = _run_alembic("check")
    assert proc.returncode == 0, f"alembic check found drift:\n{proc.stdout}\n{proc.stderr}"
    assert "No new upgrade operations detected" in proc.stdout + proc.stderr
