"""Telemetry HTTP layer (Phase 5): synthetic generation + read APIs.

Reads require `analytics:read`; `POST /generate` requires `scenarios:run`.
All rows are synthetic (`source: "synthetic"`) — never real device data.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.metrics import TELEMETRY_SAMPLES_GENERATED
from app.db.session import get_session
from app.modules.alerts import engine as alerts_engine
from app.modules.auth.dependencies import CurrentUser, require_permission
from app.modules.inventory.common import audit, commit
from app.modules.inventory.models import Device, Interface
from app.modules.telemetry import generator, ingest, queries
from app.modules.telemetry.models import SimulationScenario
from app.modules.telemetry.schemas import (
    GenerateOut,
    GenerateRequest,
    SampleLatestList,
    SampleSeriesList,
)

can_read = require_permission("analytics:read")
can_run = require_permission("scenarios:run")

telemetry_router = APIRouter(prefix="/api/v1/telemetry", tags=["telemetry"])


@telemetry_router.get("/latest", response_model=SampleLatestList)
async def latest_samples(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    device_id: int | None = Query(None),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> SampleLatestList:
    return await queries.latest_per_device(
        session, page=page, page_size=page_size, device_id=device_id
    )


@telemetry_router.get("/devices/{device_id}", response_model=SampleSeriesList)
async def device_series(
    device_id: int,
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
    interval: int | None = Query(None, ge=2, description="Downsample grid in seconds"),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> SampleSeriesList:
    if from_ is not None and to is not None and to < from_:
        raise APIError(422, "VALIDATION_ERROR", "to must be >= from")
    return await queries.series_for_device(
        session,
        device_id,
        from_=from_,
        to=to,
        limit=limit,
        interval=interval,
    )


@telemetry_router.get("/interfaces/{interface_id}", response_model=SampleSeriesList)
async def interface_series(
    interface_id: int,
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
    interval: int | None = Query(None, ge=2),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> SampleSeriesList:
    if from_ is not None and to is not None and to < from_:
        raise APIError(422, "VALIDATION_ERROR", "to must be >= from")
    return await queries.series_for_interface(
        session,
        interface_id,
        from_=from_,
        to=to,
        limit=limit,
        interval=interval,
    )


@telemetry_router.post("/generate", response_model=GenerateOut)
async def generate(
    body: GenerateRequest,
    request: Request,
    actor: CurrentUser = Depends(can_run),
    session: AsyncSession = Depends(get_session),
) -> GenerateOut:
    """Generate `ticks` bounded sampling epochs of synthetic telemetry.

    Epochs are floored to the fixed sampling interval and walk backwards
    from the current interval boundary (tick 1 = most recent boundary).
    With no explicit `mode`, the active scenario drives the values; when
    nothing is active the generator runs in `normal` mode.
    """
    interval = get_settings().telemetry_interval_seconds
    now = datetime.now(UTC)
    base_epoch = int(now.timestamp()) // interval * interval

    scenario: SimulationScenario | None = None
    if body.mode is None:
        scenario = (
            await session.execute(
                select(SimulationScenario).where(SimulationScenario.is_active.is_(True))
            )
        ).scalar_one_or_none()
        mode = scenario.mode if scenario else "normal"
    else:
        mode = body.mode
    ctx = generator.GeneratorContext.build(
        mode=mode,
        seed=scenario.seed if scenario else generator.DEFAULT_SEED,
        scenario_id=scenario.id if scenario else None,
        parameters=dict(scenario.parameters) if scenario else None,
    )

    device_ids = [
        r for r in (await session.execute(select(Device.id).order_by(Device.id))).scalars()
    ]
    iface_rows = (
        await session.execute(
            select(Interface.id, Interface.device_id, Interface.speed_mbps).order_by(Interface.id)
        )
    ).all()
    devices = [(d, None) for d in device_ids]
    interfaces = [(r[0], r[1], r[2]) for r in iface_rows]

    epochs = [base_epoch - i * interval for i in range(body.ticks)][::-1]
    all_rows: list[dict] = []
    for epoch in epochs:
        ts = datetime.fromtimestamp(epoch, tz=UTC)
        all_rows.extend(generator.generate_tick(ctx, ts, devices, interfaces))

    written = await ingest.insert_samples(session, all_rows)
    # Phase 7: evaluate enabled alert rules against the rows just inserted —
    # samples and alert transitions share ONE transaction (single commit).
    await alerts_engine.evaluate(session)
    await commit(session, code="TELEMETRY_INSERT_CONFLICT", message="Telemetry insert conflicted.")
    # Phase 8: count ingested rows only after the transaction committed.
    TELEMETRY_SAMPLES_GENERATED.labels(mode).inc(written)
    out = GenerateOut(
        mode=mode,
        ticks=body.ticks,
        scenario_id=scenario.id if scenario else None,
        rows_written=written,
        devices_sampled=len(device_ids),
        interfaces_sampled=len(iface_rows),
        recorded_from=datetime.fromtimestamp(epochs[0], tz=UTC),
        recorded_to=datetime.fromtimestamp(epochs[-1], tz=UTC),
    )
    await audit(
        request,
        actor=actor,
        action="telemetry.generated",
        resource_type="telemetry_sample",
        resource_id=f"batch-{out.recorded_to.isoformat()}",
        details={
            "mode": mode,
            "ticks": body.ticks,
            "rows_written": written,
            "scenario_id": scenario.id if scenario else None,
        },
    )
    return out
