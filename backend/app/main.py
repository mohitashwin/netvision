"""FastAPI application factory (modular monolith — ADR-001)."""

from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import Counter, Histogram

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestIDMiddleware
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

REQUESTS = Counter(
    "netvision_http_requests_total",
    "HTTP requests",
    ["method", "path", "status"],
)
LATENCY = Histogram(
    "netvision_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)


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

    @app.middleware("http")
    async def _metrics(request: Request, call_next):  # type: ignore[no-untyped-def]
        start = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        LATENCY.labels(request.method, path).observe(time.perf_counter() - start)
        return response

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
    # Dev entry point: `python -m app.main` (127.0.0.1:8001).
    # loop="none" is REQUIRED on Windows: uvicorn's default loop factory
    # returns ProactorEventLoop there, which psycopg's async mode rejects;
    # "none" defers to our selector policy set in app.core.config.
    # On Linux the default policy is already a selector loop, so this is
    # portable either way.
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001, loop="none")
