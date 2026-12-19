"""FastAPI application factory (modular monolith — ADR-001)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestIDMiddleware
from app.core.scheduler import scheduler_loop
from app.modules.alerts.router import alerts_router
from app.modules.analytics.router import analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.health.router import router as health_router
from app.modules.inventory.routers import (
    devices_router,
    interfaces_router,
    links_router,
    locations_router,
    subnets_router,
    topology_router,
    vlans_router,
)
from app.modules.simulation.router import simulation_router
from app.modules.telemetry.router import telemetry_router
from app.modules.users.router import router as users_router

logger = get_logger("netvision.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the background scheduler when `scheduler_enabled` (Phase 8).

    Default is off, so tests (ASGI transport) and ad-hoc runs never start
    it; enabled, it ticks on `scheduler_interval_seconds` and is cancelled
    cleanly on shutdown.
    """
    settings = get_settings()
    task: asyncio.Task[None] | None = None
    if settings.scheduler_enabled:
        task = asyncio.create_task(scheduler_loop())
        app.state.scheduler_task = task
        logger.info("scheduler_task_started", interval_seconds=settings.scheduler_interval_seconds)
    else:
        app.state.scheduler_task = None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            app.state.scheduler_task = None


def create_app() -> FastAPI:
    settings = get_settings()
    # Fail fast when the signing secret is missing/weak — never start insecure.
    settings.validate_security()
    configure_logging(settings.log_level, settings.environment)

    app = FastAPI(
        title="NetVision API",
        version="0.6.0",
        description=(
            "Enterprise network monitoring and analytics platform. "
            "All network telemetry in this application is SYNTHETIC."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(RequestIDMiddleware)
    # CORS: explicit allowlist; credentials (cookies) only from these origins.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )
    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(devices_router)
    app.include_router(interfaces_router)
    app.include_router(locations_router)
    app.include_router(vlans_router)
    app.include_router(subnets_router)
    app.include_router(links_router)
    app.include_router(topology_router)
    app.include_router(simulation_router)
    app.include_router(telemetry_router)
    app.include_router(alerts_router)
    app.include_router(analytics_router)
    return app


app = create_app()


if __name__ == "__main__":
    # Dev entry point: `python -m app.main` (bind_host:bind_port from env).
    # loop="none" is REQUIRED on Windows: uvicorn's default loop factory
    # returns ProactorEventLoop there, which psycopg's async mode rejects;
    # "none" defers to our selector policy set in app.core.config.
    # On Linux the default policy is already a selector loop, so this is
    # portable either way.
    import uvicorn

    settings = get_settings()
    uvicorn.run(app, host=settings.bind_host, port=settings.bind_port, loop="none")
