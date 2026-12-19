"""Per-request correlation id, metrics and access log middleware (Phase 8)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.metrics import HTTP_LATENCY, HTTP_REQUESTS

HEADER = "X-Request-ID"

logger = structlog.get_logger("netvision.access")

# Fallback route label when no route matched (404s): a fixed value keeps
# cardinality bounded — raw unknown paths are NEVER used as label values.
UNMATCHED_ROUTE = "unmatched"


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Bind request_id, count/observe HTTP metrics, emit one access log line.

    Runs innermost of the user middlewares so CORS/exception responses are
    still observed. Metrics label by route template (`scope["route"].path`),
    falling back to the fixed `unmatched` label for unknown paths.
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get(HEADER) or uuid.uuid4().hex
        request.state.request_id = rid
        structlog.contextvars.bind_contextvars(request_id=rid)
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            route_obj = request.scope.get("route")
            route = getattr(route_obj, "path", None) or UNMATCHED_ROUTE
            status = str(status_code)
            HTTP_REQUESTS.labels(request.method, route, status).inc()
            HTTP_LATENCY.labels(request.method, route, status).observe(time.perf_counter() - start)
            # One structured access-log event per request: method, path
            # (route template), status_code, duration_ms, request_id.
            logger.info(
                "http_request",
                method=request.method,
                path=route,
                status_code=status_code,
                duration_ms=duration_ms,
                request_id=rid,
            )
            structlog.contextvars.clear_contextvars()
        response.headers[HEADER] = rid
        return response
