"""Liveness, readiness and Prometheus metrics endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.metrics import ACTIVE_SCENARIO, ALERTS_OPEN, DB_HEALTH
from app.db.session import check_database, get_sessionmaker
from app.modules.alerts.models import AlertEvent
from app.modules.telemetry.models import SimulationScenario

router = APIRouter(tags=["health"])
logger = get_logger("netvision.health")


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness: process is up. No dependencies checked."""
    return {
        "status": "ok",
        "service": "netvision-backend",
        "time": datetime.now(UTC).isoformat(),
    }


@router.get("/readyz")
async def readyz(response: Response) -> dict[str, str]:
    """Readiness: database reachable. 503 with a safe message otherwise."""
    if await check_database():
        return {"status": "ready", "database": "ok"}
    response.status_code = 503
    # Never include connection strings or credentials in the body.
    logger.warning("readiness_check_failed")
    return {"status": "not_ready", "database": "unreachable"}


async def refresh_domain_metrics() -> None:
    """Refresh DB-derived gauges at scrape time (Phase 8).

    One lightweight transaction per scrape: open-alert counts by severity,
    the active simulation scenario, and DB reachability. On failure only
    `netvision_db_health` drops to 0 — the rest of the registry still
    renders (scrape must never 500 because of a gauge refresh).
    """
    try:
        async with get_sessionmaker()() as session:
            rows = (
                await session.execute(
                    select(AlertEvent.severity, func.count(AlertEvent.id))
                    .where(AlertEvent.status == "OPEN")
                    .group_by(AlertEvent.severity)
                )
            ).all()
            scenario = (
                await session.execute(
                    select(SimulationScenario).where(SimulationScenario.is_active.is_(True))
                )
            ).scalar_one_or_none()
        counts = {str(severity): int(total) for severity, total in rows}
        for severity in ("WARNING", "CRITICAL"):
            ALERTS_OPEN.labels(severity).set(float(counts.get(severity, 0)))
        ACTIVE_SCENARIO.clear()
        if scenario is not None:
            ACTIVE_SCENARIO.labels(str(scenario.id), scenario.name).set(1)
        DB_HEALTH.set(1)
    except Exception:
        DB_HEALTH.set(0)
        logger.warning("metrics_domain_refresh_failed")


@router.get("/metrics")
async def metrics() -> Response:
    # Monitoring exposure: hidden in production unless NV_METRICS_PUBLIC=true.
    if not get_settings().metrics_exposed:
        raise HTTPException(status_code=404, detail="Not found.")
    await refresh_domain_metrics()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
