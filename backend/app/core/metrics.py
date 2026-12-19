"""Prometheus metrics shared across the application (Phase 8).

Cardinality rules: HTTP metrics label by ROUTE TEMPLATE (never raw paths,
never query strings) and fall back to the fixed `unmatched` label for
unknown paths, so scanners cannot explode the series count. Label values
are only low-cardinality enumerations (method, route, status code, mode,
severity, scenario) — no hostnames, usernames, tokens or other PII/secrets.

Exposure: the registry is served only from `GET /metrics`, which is hidden
in production unless `NV_METRICS_PUBLIC=true` — treat it as internal-to-
network data (same trust level as the API itself), never publish it
directly to the internet.
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "netvision_http_requests_total",
    "HTTP requests served",
    ["method", "route", "status_code"],
)
HTTP_LATENCY = Histogram(
    "netvision_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route", "status_code"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)

TELEMETRY_SAMPLES_GENERATED = Counter(
    "netvision_telemetry_samples_generated_total",
    "Synthetic telemetry rows ingested",
    ["mode"],
)

ALERTS_OPEN = Gauge(
    "netvision_alerts_open",
    "Alert events currently in OPEN state, by severity",
    ["severity"],
)

ACTIVE_SCENARIO = Gauge(
    "netvision_simulation_active_scenario",
    "Active simulation scenario (set to 1 when one is active; series absent otherwise)",
    ["scenario_id", "scenario_name"],
)

DB_HEALTH = Gauge(
    "netvision_db_health",
    "Database reachability at last metrics scrape (1 ok, 0 unreachable)",
)

SCHEDULER_RUNS = Counter(
    "netvision_scheduler_runs_total",
    "Background scheduler alert-evaluation cycles completed",
)
