"""Telemetry read queries: latest-per-device and per-entity time windows."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select, text
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.modules.telemetry.models import TelemetrySample
from app.modules.telemetry.schemas import SampleLatestList, SampleOut, SampleSeriesList


def _out(row: Any) -> SampleOut:
    return SampleOut(
        id=row.id,
        device_id=row.device_id,
        interface_id=row.interface_id,
        recorded_at=row.recorded_at,
        cpu_pct=row.cpu_pct,
        memory_pct=row.memory_pct,
        latency_ms=row.latency_ms,
        packet_loss_pct=row.packet_loss_pct,
        bandwidth_in_mbps=row.bandwidth_in_mbps,
        bandwidth_out_mbps=row.bandwidth_out_mbps,
        bandwidth_util_pct=row.bandwidth_util_pct,
        interface_up=row.interface_up,
        uptime_seconds=row.uptime_seconds,
        scenario_id=row.scenario_id,
    )


async def _device_exists(session: AsyncSession, device_id: int) -> None:
    from app.modules.inventory.models import Device

    found = (
        await session.execute(select(Device.id).where(Device.id == device_id))
    ).scalar_one_or_none()
    if found is None:
        raise APIError(404, "DEVICE_NOT_FOUND", "Device not found.")


async def _interface_exists(session: AsyncSession, interface_id: int) -> None:
    from app.modules.inventory.models import Interface

    found = (
        await session.execute(select(Interface.id).where(Interface.id == interface_id))
    ).scalar_one_or_none()
    if found is None:
        raise APIError(404, "INTERFACE_NOT_FOUND", "Interface not found.")


async def latest_per_device(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    device_id: int | None = None,
) -> SampleLatestList:
    """Most recent device-level sample per device (interface_id IS NULL).

    Ties break on recorded_at DESC then id DESC. `total` counts devices with
    at least one device-level sample.
    """
    latest = (
        select(TelemetrySample)
        .where(TelemetrySample.interface_id.is_(None))
        .ext(distinct_on(TelemetrySample.device_id))
        .order_by(
            TelemetrySample.device_id,
            TelemetrySample.recorded_at.desc(),
            TelemetrySample.id.desc(),
        )
    )
    if device_id is not None:
        latest = latest.where(TelemetrySample.device_id == device_id)
    sub = latest.subquery()
    total_stmt = select(func.count()).select_from(sub)
    total = int((await session.execute(total_stmt)).scalar_one())
    rows = (
        await session.execute(
            select(sub)
            .order_by(sub.c.recorded_at.desc(), sub.c.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).all()
    return SampleLatestList(
        items=[_out(r) for r in rows], page=page, page_size=page_size, total=total
    )


async def series_for_device(
    session: AsyncSession,
    device_id: int,
    *,
    from_: datetime | None,
    to: datetime | None,
    limit: int,
    interval: int | None,
) -> SampleSeriesList:
    """Device-level sample window for one device, oldest first."""
    await _device_exists(session, device_id)
    stmt = select(TelemetrySample).where(
        TelemetrySample.device_id == device_id,
        TelemetrySample.interface_id.is_(None),
    )
    stmt = _apply_window(stmt, from_, to, interval)
    stmt = stmt.order_by(TelemetrySample.recorded_at.asc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return SampleSeriesList(items=[_out(r) for r in rows])


async def series_for_interface(
    session: AsyncSession,
    interface_id: int,
    *,
    from_: datetime | None,
    to: datetime | None,
    limit: int,
    interval: int | None,
) -> SampleSeriesList:
    """Interface-level sample window for one interface, oldest first."""
    await _interface_exists(session, interface_id)
    stmt = select(TelemetrySample).where(TelemetrySample.interface_id == interface_id)
    stmt = _apply_window(stmt, from_, to, interval)
    stmt = stmt.order_by(TelemetrySample.recorded_at.asc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return SampleSeriesList(items=[_out(r) for r in rows])


def _apply_window(
    stmt: Select[Any],
    from_: datetime | None,
    to: datetime | None,
    interval: int | None,
) -> Select[Any]:
    if from_ is not None:
        stmt = stmt.where(TelemetrySample.recorded_at >= from_)
    if to is not None:
        stmt = stmt.where(TelemetrySample.recorded_at <= to)
    if interval is not None and interval > 1:
        # Fixed-grid downsampling: keep samples landing on the interval grid.
        stmt = stmt.where(
            text("EXTRACT(EPOCH FROM recorded_at)::BIGINT % :ivl = 0").bindparams(ivl=interval)
        )
    return stmt
