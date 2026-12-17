"""Liveness, readiness and Prometheus metrics endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import check_database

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


@router.get("/metrics")
async def metrics() -> Response:
    # Monitoring exposure: hidden in production unless NV_METRICS_PUBLIC=true.
    if not get_settings().metrics_exposed:
        raise HTTPException(status_code=404, detail="Not found.")
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
