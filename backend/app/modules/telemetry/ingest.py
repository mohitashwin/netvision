"""Telemetry ingestion: retry-safe bulk insert of synthetic samples."""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.telemetry.models import TelemetrySample


async def insert_samples(session: AsyncSession, rows: list[dict[str, Any]]) -> int:
    """Insert generated rows, skipping duplicates (device, interface, ts).

    `source` is a response-layer tag, not a column — it is stripped here.
    Returns the number of rows actually written.
    """
    if not rows:
        return 0
    payload = [{k: v for k, v in row.items() if k != "source"} for row in rows]
    stmt = (
        pg_insert(TelemetrySample)
        .values(payload)
        .on_conflict_do_nothing(index_elements=["device_id", "interface_id", "recorded_at"])
        .returning(TelemetrySample.id)
    )
    result = await session.execute(stmt)
    # psycopg reports -1 for ON CONFLICT DO NOTHING without RETURNING —
    # RETURNING gives exactly the rows that were actually inserted.
    return len(result.scalars().all())


async def purge_older_than(session: AsyncSession, cutoff: datetime) -> int:
    """Delete raw samples strictly older than `cutoff`. Returns rows removed."""
    result = await session.execute(
        delete(TelemetrySample).where(TelemetrySample.recorded_at < cutoff)
    )
    return int(cast("CursorResult[Any]", result).rowcount or 0)


async def count_samples(session: AsyncSession) -> int:
    from sqlalchemy import func

    return int((await session.execute(select(func.count(TelemetrySample.id)))).scalar_one())
