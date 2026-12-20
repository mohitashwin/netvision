# NetVision — Architecture Decision Records

Canonical register for the shipped system (Phases 1–8). Summary table first,
then one compact record per ADR. Related narrative lives in
[`ARCHITECTURE.md`](../ARCHITECTURE.md) §10 and `PROJECT_STATUS.md` §11.

| ADR | Decision | Status |
|---|---|---|
| 001 | Modular monolith (FastAPI + React + one DB) | Accepted |
| 002 | Python 3.15.2, pins locked in `requirements.lock.txt` | Accepted |
| 003 | In-process asyncio telemetry engine (no Celery/Redis) | Accepted |
| 004 | TanStack Query polling for live data (no WebSockets) | Accepted |
| 005 | Telemetry behind a service interface (future worker split) | Accepted |
| 006 | 7 d raw retention + 90 d hourly rollups, purge in-app | Accepted |
| 007 | React Flow 13 + Recharts 3 | Accepted |
| 008 | PostgreSQL 17 (host dev / `postgres:17-alpine` in Compose) | Accepted |
| 009 | Packet Tracer stays independent — synthetic boundary | Accepted |
| 010 | No Grafana in v1 | Revisited Phase 8 — still no |
| 011 | Scheduler protection: single worker + DB constraints as defense | Accepted (partial) |
| 012 | Auth: argon2id + HS256 access (memory) + rotating opaque refresh (HttpOnly, reuse detection) | Accepted |
| 013 | Inventory: hand-written services + append-only audit trigger | Accepted |
| 014 | Synthetic telemetry: deterministic per-sample RNG, single active scenario | Accepted |
| 015 | Frontend session & SAC-safe toolchain | Accepted |
| 016 | Alerting & analytics: partial unique dedup, in-place ack, honest NULLs | Accepted |
| 017 | Observability: route-template metrics labels, recursive log redaction, env-gated scheduler | Accepted |

---

## ADR-001 — Modular monolith

**Context:** one developer, portfolio scope; microservices add networking and
partial-failure cost with no scaling need. **Decision:** one FastAPI app
(modules separated by directory + import rules), one React SPA, one PostgreSQL
database, one Compose project. **Consequences:** module boundaries are
conventions enforced by review (not network hops); a future process split is
pre-scoped at the telemetry boundary (ADR-005).

## ADR-002 — Python 3.15 with locked pins

**Context:** Python 3.15.2 is the only installed interpreter; early-3.15
compatibility required recent framework releases. **Decision:** FastAPI
0.168.1 / Pydantic 2.14.4 / SQLAlchemy 2.1.10 / Alembic 1.20.1 / psycopg 3.3.10
etc. locked in `backend/requirements.lock.txt` (51 packages, `pip check` clean).
**Consequences:** Smart App Control blocks some unsigned cp315 binaries —
SQLAlchemy and mypy are installed from their official *pure-Python* wheels of
the same version; psycopg runs its pure-Python impl against host libpq on
Windows. Never "fix" a SAC block by disabling the policy.

## ADR-003 — In-process asyncio telemetry engine

**Context:** synthetic volume is small and deterministic; Celery/Redis would
double the infra. **Decision:** generation runs inside the API process (batch
inserts, wall clock injected for testability). **Consequences:** generation
scales with the API; ADR-005 keeps the service interface clean for a later
worker split.

## ADR-004 — Polling, not WebSockets

**Context:** NOC-style views tolerate 5–15 s latency; SSE/WebSocket add
connection lifecycle, proxy and test complexity with no user→server realtime
command in v1. **Decision:** TanStack Query `refetchInterval` (dashboard 12 s,
paused when the tab is hidden), cache keys per resource, explicit invalidation
after mutations. **Consequences:** simple, debuggable, proxy-safe; SSE remains
a v2 option without data-model changes.

## ADR-005 — Telemetry behind a service interface

**Decision:** the telemetry module is consumed through service functions, not
raw table access. **Consequences:** a dedicated generator worker (or queue)
can replace the in-process implementation without touching callers.

## ADR-006 — Retention: 7 d raw + 90 d hourly rollups

**Context:** NFR bounds storage without ops-heavy partitioning.
**Decision:** `rollup_and_purge` runs inside the caller's transaction on
demand (generate path): purge raw samples older than 7 d, upsert hourly
`telemetry_rollups` kept 90 d. **Consequences:** no background retention
scheduler in v1 (documented); revisit partitioning only if volume grows.

## ADR-007 — React Flow 13 + Recharts 3

**Decision:** `@xyflow/react` for the topology canvas, Recharts for trend
charts — both verified React-19-compatible (Dec 2026). **Consequences:** jsdom
tests assert DOM/roles, not SVG geometry (no layout engine in tests).

## ADR-008 — PostgreSQL 17

**Decision:** existing host PostgreSQL 17 for dev; `postgres:17-alpine` with
named volume `netvision_pgdata` in Compose (own credentials/db, loopback
5433). **Consequences:** version parity dev/prod; never share OpsSphere's
5432 instance.

## ADR-009 — Packet Tracer stays independent

**Context:** no genuine, demonstrable telemetry integration path exists;
claiming one would be dishonest. **Decision:** Packet Tracer is NOT installed,
NOT integrated; all telemetry is synthetic and labelled as such in UI and
docs. **Consequences:** the "Synthetic Simulation" badge and `source:"synthetic"`
carried in API payloads are product features, not caveats.

## ADR-010 — No Grafana in v1

**Context:** one less container/port; NetVision's own UI is the showcase;
Prometheus suffices for scrape/ops metrics. **Decision:** no Grafana.
**Status:** revisited in Phase 8 (observability landed) — **still no Grafana**;
re-evaluate only if alerting-on-metrics becomes a requirement.

## ADR-011 — Scheduler protection (partial)

**Context:** exactly-once telemetry generation across restarts.
**Decision (as shipped):** uniqueness `(device_id, interface_id, ts) NULLS NOT
DISTINCT` + `ON CONFLICT DO NOTHING` gives at-most-once per key, retry-safe;
single uvicorn worker is the operational posture. `pg_try_advisory_lock` for a
multi-worker scheduler is **not wired** — see ADR-017/011 note: the Phase 8
ticker is explicitly single-task. **Consequences:** no exactly-once claim is
made; DB constraints are the final defense.

## ADR-012 — Auth design

**Decision:** argon2id (argon2-cffi) over bcrypt/SHA-256; short-lived **HS256
access token (30 min) held in memory only** (never localStorage) + rotating
**opaque refresh token** (48 bytes entropy, stored as SHA-256 digest, HttpOnly
cookie `nv_rt` scoped to `/api/v1/auth`, 7 d); refresh **reuse detection**
revokes every session for that user and audits `auth.refresh_reuse`.
Roles are re-read from the DB on every request — the JWT role claim is
advisory for clients, never the enforcement point; last-admin protection uses a
transaction-scoped advisory lock; login lockout = 5 failures / 15-min sliding
window → 15-min cooldown with generic errors. **Consequences:** stolen access
tokens die in ≤30 min; cookie theft requires XSS *and* still dies on rotation
reuse; role changes apply on the next request.

## ADR-013 — Inventory design

**Decision:** hand-written per-resource services (no framework CRUD
generator); validation split into pure `validate.py` functions + service-level
referential checks; shared error-envelope codes with auth; topology assembled
in memory from ≤6 bulk SELECTs with stable `d:`/`l:` ids (budget asserted ≤10
in tests); audit rows written via a separate session and **enforced append-only
by a PostgreSQL trigger** (`UPDATE`/`DELETE` on `audit_logs` rejected).
**Consequences:** predictable SQL (query-budget test), tamper-evident audit
trail.

## ADR-014 — Synthetic telemetry design

**Decision:** all telemetry generated in-process; **deterministic per-sample
RNG keyed `seed|mode|device|interface|epoch`** so values never depend on
generation order or batch size; exactly one active scenario (partial unique
index) with explicit `409 ACTIVE_SCENARIO_EXISTS` instead of silent auto-stop;
retention/rollup on demand inside the caller's transaction; `source:"synthetic"`
in API payloads. **Consequences:** reproducible demos and tests; two operators
cannot fight over the active scenario; no hidden background writers.

## ADR-015 — Frontend session & SAC-safe toolchain

**Decision:** session = HttpOnly refresh cookie + in-memory access token;
role-based UI gating is UX only (API authoritative, 403/409 rendered in a
shared inline ErrorPanel); status indicators are glyph + word + colour (never
colour alone); topology uses a deterministic location-grid layout (no layout
engine). **Smart App Control toolchain:** vite 7.3.8 (esbuild pipeline) and a
saved `@rollup/wasm-node` devDependency because native rolldown/rollup `.node`
files are blocked by host policy — **never bypassed**. **Consequences:** fresh
`npm ci` works on this host; deleting those two pins re-breaks `vitest`/`build`.

## ADR-016 — Alerting & analytics design

**Decision:** threshold rules are plain rows (uppercase severity/status,
`comparator`, `enabled`); evaluation runs inside the caller's
`POST /telemetry/generate` transaction (samples + alerts atomic) and from the
Phase 8 ticker when enabled; open-event uniqueness is the **partial unique
index `fingerprint = rule_id:scope_key WHERE status='OPEN'`** so repeat
breaches update the active event instead of duplicating it;
**ACKNOWLEDGED-in-place** — ack records ownership, the engine keeps updating
the same row (the index covers OPEN only, so the in-place rule is what blocks
duplicate opens after an ack); severity escalates WARNING→CRITICAL, never
de-escalates; recovery requires a full clean `recovery_window_seconds`;
`RESOLVED`/`RECOVERED` are terminal (later breach → new event); ack/resolve
enforce 409 transitions; analytics is one read-only overview reporting gaps as
`coverage_pct` with **NULL availability (never silent zero)** and NULL MTTR at
sample_size 0, every section echoing its SQL formula in `basis`.
**Consequences:** dedup is enforced by the database, not app discipline;
dashboards never manufacture data they don't have.

## ADR-017 — Observability & scheduler wiring (Phase 8)

**Decision:**
- **Metrics:** shared `app/core/metrics.py`; HTTP counter + latency histogram
  labelled `method` / **route template** / `status_code` — raw paths (and their
  ids) never become labels: the **cardinality firewall**; unknown paths collapse
  to `route="unmatched"`. Domain series: `netvision_alerts_open` (severity),
  `netvision_simulation_active_scenario`, `netvision_telemetry_samples_generated_total`,
  `netvision_db_health`, `netvision_scheduler_runs_total`. Exposure is
  internal-to-network (loopback ports; `NV_METRICS_PUBLIC=false` required for
  production).
- **Logs:** structlog JSON in every environment with a **recursive redaction
  processor** over keys containing password/token/secret/cookie/authorization/
  api-key/credential → `[REDACTED]`; access log per request
  (`request_id`, `method`, `path`, `status_code`, `duration_ms`).
- **Scheduler:** env-gated (`NV_SCHEDULER_ENABLED`, alias
  `SIMULATION_SCHEDULER_ENABLED`), **default OFF**, one asyncio task in the
  FastAPI lifespan (single worker — no distributed lock), 60 s tick, own DB
  session, idempotent against ADR-016's partial index; Compose enables it.
- **Stack:** four services, healthcheck chains, `alembic upgrade head` on
  backend boot, non-root containers, loopback ports 8089/8001/5433/9091.

**Consequences:** Prometheus scrapes one bounded target; logs are safe to ship
anywhere; tests never race the ticker; scaling to >1 backend replica requires
leader election first (v2).
