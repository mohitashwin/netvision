"""Async engine / session factory and the readiness probe."""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("netvision.db")


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False, autoflush=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


async def check_database() -> bool:
    """Return True when the database answers SELECT 1 within the pool."""
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        # psycopg error text never contains the password; host/user only.
        logger.warning(
            "database_unreachable",
            error=type(exc).__name__,
            detail=str(exc)[:300],
        )
        return False


def reset_engine_cache() -> None:
    """Test helper: drop cached engine/sessionmaker after settings changes."""
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
