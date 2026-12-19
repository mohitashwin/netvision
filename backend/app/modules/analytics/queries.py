"""Read-only analytics over synthetic telemetry + alert events (Phase 7).

Formulas (also echoed in each section's `basis` string and in the schema
descriptions so the API is self-describing):

availability
    buckets_total  = ceil(window / bucket_seconds), bucket_seconds =
                     max(60, ceil(window/3600) * 60) -> about 60 buckets.
    coverage_pct   = 100 * buckets_with_a_device_sample / buckets_total
                     (data presence; 0 means "nothing recorded", which is
                     reported explicitly — gaps are never dropped silently).
    availability_pct = 100 * interface_up=True / known interface samples;
                     NULL when a device has no interface-level samples in
                     the window (no evidence, never zero-filled).

trends            AVG(latency_ms), AVG(packet_loss_pct) per time bucket
                  over device-level samples (SQL AVG ignores NULLs; the
                  bucket is omitted when no row matches).

top_interfaces    AVG(bandwidth_util_pct) per interface, top 10 DESC.

flapping          Alert events OPENED in the window, grouped per device
                  (counts by severity), top 10 by total.

mttr              AVG(EXTRACT(EPOCH FROM COALESCE(resolved_at, recovered_at)
                  - opened_at)) over incidents COMPLETED in the window;
                  sample_size 0 -> mttr_seconds NULL (never a fake 0).

Every query is read-only; all inputs are synthetic.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import BigInteger, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import APIError
from app.modules.alerts.models import AlertEvent
from app.modules.analytics.schemas import (
    AvailabilityItem,
    AvailabilitySection,
    FlappingDevice,
    FlappingSection,
    MttrSection,
    OverviewOut,
    TopInterface,
    TopInterfacesSection,
    TrendBucket,
    TrendsSection,
)
from app.modules.inventory.models import Device, Interface
from app.modules.telemetry.models import TelemetrySample as Sample


def _bucket_seconds(window_seconds: int) -> int:
    """Bucket width targeting ~60 buckets, never finer than the sample grid."""
    interval = get_settings().telemetry_interval_seconds
    return max(interval, ((window_seconds + 3599) // 3600) * 60)


def _round(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(float(value), digits)


async def overview(session: AsyncSession, *, from_: datetime, to: datetime) -> OverviewOut:
    if to < from_:  # guarded in the router too; belt and braces
        raise APIError(422, "VALIDATION_ERROR", "to must be >= from")
    window_seconds = max(1, int((to - from_).total_seconds()))
    bucket = _bucket_seconds(window_seconds)
    interval = get_settings().telemetry_interval_seconds
    buckets_total = max(1, -(-window_seconds // bucket))  # ceil
    bucket_expr = func.floor(func.extract("epoch", Sample.recorded_at) / bucket).cast(BigInteger)

    # ---------------------------------------------------------- availability
    coverage_rows = (
        await session.execute(
            select(
                Sample.device_id,
                func.count(func.distinct(bucket_expr)).label("covered"),
            )
            .where(
                Sample.interface_id.is_(None),
                Sample.recorded_at >= from_,
                Sample.recorded_at <= to,
            )
            .group_by(Sample.device_id)
        )
    ).all()
    coverage = {r.device_id: int(r.covered) for r in coverage_rows}

    updown_rows = (
        await session.execute(
            select(
                Sample.device_id,
                func.count(Sample.interface_up).label("known"),
                func.sum(case((Sample.interface_up.is_(True), 1), else_=0)).label("up"),
            )
            .where(
                Sample.interface_id.is_not(None),
                Sample.interface_up.is_not(None),
                Sample.recorded_at >= from_,
                Sample.recorded_at <= to,
            )
            .group_by(Sample.device_id)
        )
    ).all()
    updown = {r.device_id: (int(r.known), int(r.up or 0)) for r in updown_rows}

    devices = (await session.execute(select(Device.id, Device.hostname).order_by(Device.id))).all()
    availability_items = []
    for device in devices:
        covered = coverage.get(device.id, 0)
        known, up = updown.get(device.id, (0, 0))
        availability_items.append(
            AvailabilityItem(
                device_id=device.id,
                hostname=device.hostname,
                availability_pct=_round(100.0 * up / known) if known else None,
                coverage_pct=round(100.0 * covered / buckets_total, 2),
                buckets_covered=covered,
                buckets_total=buckets_total,
                interface_samples=known,
            )
        )

    # ---------------------------------------------------------------- trends
    trend_rows = (
        await session.execute(
            select(
                bucket_expr.label("bucket"),
                func.avg(Sample.latency_ms).label("avg_latency"),
                func.avg(Sample.packet_loss_pct).label("avg_loss"),
                func.count().label("samples"),
            )
            .where(
                Sample.interface_id.is_(None),
                Sample.recorded_at >= from_,
                Sample.recorded_at <= to,
                or_(Sample.latency_ms.is_not(None), Sample.packet_loss_pct.is_not(None)),
            )
            .group_by(bucket_expr)
            .order_by(bucket_expr)
        )
    ).all()
    trend_items = [
        TrendBucket(
            bucket_start=datetime.fromtimestamp(int(r.bucket) * bucket, tz=UTC),
            avg_latency_ms=_round(r.avg_latency),
            avg_packet_loss_pct=_round(r.avg_loss),
            samples=int(r.samples),
        )
        for r in trend_rows
    ]

    # -------------------------------------------------------- top interfaces
    top_rows = (
        await session.execute(
            select(
                Sample.interface_id,
                Sample.device_id,
                func.avg(Sample.bandwidth_util_pct).label("avg_util"),
                func.max(Sample.bandwidth_util_pct).label("max_util"),
                func.count().label("samples"),
            )
            .where(
                Sample.bandwidth_util_pct.is_not(None),
                Sample.recorded_at >= from_,
                Sample.recorded_at <= to,
            )
            .group_by(Sample.interface_id, Sample.device_id)
            .order_by(func.avg(Sample.bandwidth_util_pct).desc())
            .limit(10)
        )
    ).all()
    iface_ids = [r.interface_id for r in top_rows if r.interface_id is not None]
    iface_meta: dict[int, tuple[str, str]] = {}
    if iface_ids:
        meta_rows = (
            await session.execute(
                select(Interface.id, Interface.name, Device.hostname)
                .join(Device, Device.id == Interface.device_id)
                .where(Interface.id.in_(iface_ids))
            )
        ).all()
        iface_meta = {r.id: (r.name, r.hostname) for r in meta_rows}
    top_items = []
    for r in top_rows:
        if r.interface_id is None:
            continue
        name, hostname = iface_meta.get(r.interface_id, ("?", "?"))
        top_items.append(
            TopInterface(
                interface_id=r.interface_id,
                name=name,
                device_id=r.device_id,
                hostname=hostname,
                avg_util_pct=_round(r.avg_util) or 0.0,
                max_util_pct=_round(r.max_util) or 0.0,
                samples=int(r.samples),
            )
        )

    # -------------------------------------------------------------- flapping
    flap_rows = (
        await session.execute(
            select(
                AlertEvent.device_id,
                func.count().label("events"),
                func.sum(case((AlertEvent.severity == "CRITICAL", 1), else_=0)).label("critical"),
                func.sum(case((AlertEvent.severity == "WARNING", 1), else_=0)).label("warning"),
                Device.hostname,
            )
            .join(Device, Device.id == AlertEvent.device_id)
            .where(
                AlertEvent.device_id.is_not(None),
                AlertEvent.opened_at >= from_,
                AlertEvent.opened_at <= to,
            )
            .group_by(AlertEvent.device_id, Device.hostname)
            .order_by(func.count().desc(), AlertEvent.device_id)
            .limit(10)
        )
    ).all()
    flapping_items = [
        FlappingDevice(
            device_id=r.device_id,
            hostname=r.hostname,
            events=int(r.events),
            critical=int(r.critical or 0),
            warning=int(r.warning or 0),
        )
        for r in flap_rows
        if r.device_id is not None
    ]

    # ------------------------------------------------------------------ mttr
    completed = case(
        (AlertEvent.resolved_at.is_not(None), AlertEvent.resolved_at),
        else_=AlertEvent.recovered_at,
    )
    mttr_row = (
        await session.execute(
            select(
                func.count().label("sample_size"),
                func.avg(func.extract("epoch", completed - AlertEvent.opened_at)).label("mttr"),
            ).where(
                completed.is_not(None),
                completed >= from_,
                completed <= to,
            )
        )
    ).one()
    sample_size = int(mttr_row.sample_size)
    mttr_seconds = _round(mttr_row.mttr) if sample_size else None

    return OverviewOut(
        window_from=from_,
        window_to=to,
        interval_seconds=interval,
        availability=AvailabilitySection(
            basis=(
                "availability_pct = 100 * interface_up=true / known interface samples "
                "(NULL without evidence); coverage_pct = device-sampled buckets / "
                "total buckets (explicit data presence, never silent)."
            ),
            bucket_seconds=bucket,
            items=availability_items,
        ),
        trends=TrendsSection(
            basis=(
                "AVG(latency_ms) and AVG(packet_loss_pct) per time bucket over "
                "device-level samples; buckets without samples are omitted."
            ),
            bucket_seconds=bucket,
            items=trend_items,
        ),
        top_interfaces=TopInterfacesSection(
            basis="Top 10 interfaces by AVG(bandwidth_util_pct) in the window.",
            items=top_items,
        ),
        flapping=FlappingSection(
            basis="Alert events opened in the window, grouped per device.",
            items=flapping_items,
        ),
        mttr=MttrSection(
            basis=(
                "AVG(COALESCE(resolved_at, recovered_at) - opened_at) over incidents "
                "completed in the window."
            ),
            sample_size=sample_size,
            mttr_seconds=mttr_seconds,
            note=(None if sample_size else "No recovered incidents in window."),
        ),
    )


# Re-exported name kept explicit for the router import.
__all__ = ["overview"]
