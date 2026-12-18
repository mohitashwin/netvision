"""Retention & rollup for raw telemetry (Phase 5 basics).

`rollup_and_purge` aggregates raw samples strictly older than the cutoff
hour into hourly `telemetry_rollups` rows and then deletes them. The caller
owns the transaction (commit/rollback); this module never commits, so tests
can exercise it inside a rolled-back session.

Only buckets with at least one non-null value per metric are written
(`sample_count_positive` keeps count > 0, `min_avg_max` keeps min <= avg <= max).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.telemetry.models import TelemetryRollup, TelemetrySample

# raw column -> rollup metric name
_METRICS: dict[str, str] = {
    "cpu_pct": "cpu_pct",
    "memory_pct": "memory_pct",
    "latency_ms": "latency_ms",
    "packet_loss_pct": "packet_loss_pct",
    "bandwidth_in_mbps": "bandwidth_in_mbps",
    "bandwidth_out_mbps": "bandwidth_out_mbps",
    "bandwidth_util_pct": "bandwidth_util_pct",
}


async def rollup_and_purge(
    session: AsyncSession,
    *,
    retention_days: int | None = None,
    now: datetime | None = None,
) -> dict[str, int]:
    """Aggregate + purge raw samples older than the retention cutoff.

    Returns {"rolled_buckets": n, "purged_rows": n}. Does not commit.
    """
    days = retention_days if retention_days is not None else get_settings().telemetry_retention_days
    moment = now or datetime.now(UTC)
    cutoff = moment - timedelta(days=days)
    cutoff_hour = cutoff.replace(minute=0, second=0, microsecond=0)

    rolled = 0
    for column_name, metric in _METRICS.items():
        col = getattr(TelemetrySample, column_name)
        bucket = func.date_trunc("hour", TelemetrySample.recorded_at)
        agg = (
            select(
                TelemetrySample.device_id,
                TelemetrySample.interface_id,
                bucket.label("bucket_start"),
                func.avg(col).label("avg_value"),
                func.min(col).label("min_value"),
                func.max(col).label("max_value"),
                func.count(col).label("sample_count"),
            )
            .where(
                TelemetrySample.recorded_at < cutoff_hour,
                col.is_not(None),
            )
            .group_by(
                TelemetrySample.device_id,
                TelemetrySample.interface_id,
                bucket,
            )
        )
        rows = (await session.execute(agg)).all()
        for r in rows:
            stmt = (
                pg_insert(TelemetryRollup)
                .values(
                    device_id=r.device_id,
                    interface_id=r.interface_id,
                    metric=metric,
                    bucket_start=r.bucket_start,
                    avg_value=float(r.avg_value),
                    min_value=float(r.min_value),
                    max_value=float(r.max_value),
                    sample_count=int(r.sample_count),
                )
                .on_conflict_do_update(
                    index_elements=["device_id", "interface_id", "metric", "bucket_start"],
                    set_={
                        "avg_value": float(r.avg_value),
                        "min_value": float(r.min_value),
                        "max_value": float(r.max_value),
                        "sample_count": int(r.sample_count),
                    },
                )
            )
            await session.execute(stmt)
            rolled += 1

    result = await session.execute(
        delete(TelemetrySample).where(TelemetrySample.recorded_at < cutoff_hour)
    )
    purged = int(cast("CursorResult[Any]", result).rowcount or 0)
    return {"rolled_buckets": rolled, "purged_rows": purged}
