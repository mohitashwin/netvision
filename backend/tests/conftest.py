"""Shared fixtures.

The HTTP client talks to the ASGI app in-process (no server needed). DB tests
run against the local dev database: the seed is idempotent, so tests are safe
to re-run, and every constraint test rolls its transaction back.
"""

from __future__ import annotations

import httpx
import pytest_asyncio

from app.db.session import get_sessionmaker
from app.main import create_app


@pytest_asyncio.fixture(scope="session")
async def client():
    app = create_app()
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
