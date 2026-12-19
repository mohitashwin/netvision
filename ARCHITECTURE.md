# NetVision — Architecture

**Phase:** 1 — Requirements, Architecture and Environment
**Status:** Draft for approval · **Date:** 2026-12-17

---

## 1. Architecture style decision

**Modular monolith** — one FastAPI application, one React SPA, one PostgreSQL database,
one Compose project. Modules are separated by directory and dependency rules, not by network
boundaries.

Why not microservices: a student portfolio project with one developer gains no reliability
or scaling benefit from service separation, but pays in operational complexity (networking,
distributed tracing, partial failures). OpsSphere used the same reasoning successfully.
If NetVision ever needs independent scaling (e.g., a heavy simulation worker), the telemetry
module boundary is where a process split would be justified — recorded as ADR-005.

## 2. High-level system architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[React SPA<br/>Vite + TS + Tailwind<br/>TanStack Query polling]
    end

    subgraph NetVision Compose project "netvision"
        NG[Nginx / vite dev server<br/>static + proxy]
        API[FastAPI backend<br/>modular monolith]
        GEN[Telemetry engine<br/>asyncio task in API process]
        DB[(PostgreSQL 17<br/>netvision_db)]
        PROM[Prometheus<br/>app metrics]
    end

    UI --> NG --> API
    API <--> DB
    GEN -->|writes samples| DB
    GEN -->|evaluates alert rules| DB
    API -->|/metrics scrape| PROM
    API -->|structured JSON logs| STDOUT
```

Everything inside the dashed project runs locally, costs ₹0, and binds only to NetVision
ports (see §9). OpsSphere (port 8088) and the host PostgreSQL (port 5432) are untouched.

## 3. Backend module boundaries

```
backend/
  app/
    main.py               # app factory, router registration, lifespan (starts telemetry task)
    core/                 # config, logging, security (JWT), errors, pagination, deps
    db/                   # engine, session, base, health probe
    modules/
      auth/               # login, refresh, logout, lockout
      users/              # user CRUD, role assignment (ADMIN only)
      inventory/          # devices, interfaces, locations
      topology/           # links, vlans, subnets, graph assembly
      telemetry/          # generator, scenarios, sample queries, retention job
      alerts/             # rules, engine, lifecycle, dedup
      analytics/          # availability, latency, loss, MTTR, rankings
      audit/              # append-only audit write + ADMIN query API
      health/             # /healthz, /readyz, /metrics
    seed/                 # idempotent demo data + network design import
  tests/
```

Dependency rules (enforced by import-linter / review):

- `modules/X` may import `core`, `db` — never another module's internals directly;
  cross-module use goes through that module's service functions or the API layer.
- `core` imports nothing from `modules`.
- Routers are thin: validate (Pydantic) → call service → serialize. Business logic lives
  in services so it is unit-testable without HTTP.
- SQLAlchemy models live in each module; Alembic migrations are generated centrally.

## 4. Frontend component structure

```
frontend/
  src/
    app/            # router, providers (QueryClient, Auth), layout shells
    features/
      auth/         # login page, token refresh interceptor
      dashboard/    # KPI cards, chart widgets
      inventory/    # device table, device detail, forms
      topology/     # React Flow canvas, node/edge components, legend
      telemetry/    # metric charts, time-range picker
      alerts/       # alert list, detail, ack/resolve dialogs, rule editor
      analytics/    # availability, MTTR, top-talkers views
      admin/        # user management, audit viewer (ADMIN only)
    shared/         # api client (fetch + TanStack Query hooks), ui components,
                    # formatters, rbac hook (mirror of backend matrix)
```

- **TanStack Query** owns all server state: cache keys `['devices', filters]`,
  `['telemetry', device, metric, range]`, refetch intervals for live views.
- RBAC hook `useCan(permission)` hides controls; every API call still re-checked server-side.

## 5. API communication

- REST/JSON over HTTP, versioned prefix `/api/v1`.
- JWT bearer tokens: access token (short, 30 min) in memory + refresh token (7 d, httpOnly
  cookie or opaque token in DB) rotated on use.
- Single origin in production (Nginx serves SPA + proxies `/api`), so CORS is minimal.
- All list endpoints share the pagination/filter convention (§6.4).

## 6. Key flows

### 6.1 Authentication flow

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI auth module
    participant D as PostgreSQL
    U->>A: POST /api/v1/auth/login {username, password}
    A->>D: fetch user, verify bcrypt hash, check lockout
    A-->>U: access token + refresh token
    U->>A: GET /api/v1/... Authorization: Bearer <access>
    A->>A: verify signature, exp, revocation, role claims
    A-->>U: 200 / 401 / 403
    U->>A: POST /auth/refresh (on 401)
    A->>D: rotate refresh token
```

### 6.2 Telemetry generation flow

```mermaid
flowchart TD
    S[Scenario scheduler<br/>seeded PRNG] --> G[Generate sample batch<br/>device + interface metrics]
    G --> W[Batch insert telemetry_samples]
    W --> E[Alert evaluation engine<br/>rule + scope + persistence window]
    E -->|breach| U[upsert open alert<br/>dedup by rule+scope]
    E -->|recovered| R[auto-resolve alert]
    W --> J[Retention job<br/>hourly: purge raw > 7d, upsert rollups]
```

- Runs as an `asyncio` background task started in FastAPI lifespan; graceful shutdown on
  SIGTERM (Compose stop).
- Deterministic: `seed = hash(global_seed, device_id, time_bucket)`; wall clock injected so
  tests can freeze time.
- Writes in batches (one INSERT per cycle per metric group) to keep I/O bounded.
- Optional alert-evaluation ticker (Phase 8): `NV_SCHEDULER_ENABLED=true` (alias
  `SIMULATION_SCHEDULER_ENABLED`) starts the same engine pass on
  `scheduler_interval_seconds` from FastAPI lifespan; **default off**, so tests and
  ad-hoc runs never race the generate path. Docker Compose enables it.

### 6.3 Alert evaluation flow

1. For each active rule, select samples in the evaluation window for its scope.
2. Breach count ≥ `persistence_samples` → open (or update) alert for (rule, scope).
3. Deduplication: partial unique index on `fingerprint = rule_id:scope_key
   WHERE status = 'OPEN'` — the database guarantees at most one OPEN row per
   rule+scope.
4. **ACKNOWLEDGED is still an active alert.** The engine updates the existing
   row in place (`occurrence_count`, `value_peak`, `last_value`, escalation)
   and never inserts a second row while one is active. The partial index only
   covers `OPEN`, so this in-place rule is what prevents an ack from letting a
   later breach open a duplicate event — acknowledgement records human
   ownership (`acknowledged_by`/`acknowledged_at`), it does not silence an
   ongoing breach.
5. Severity escalates WARNING→CRITICAL on the active row and never
   de-escalates.
6. Recovery: `recovery_window_seconds` of clean samples → status `RECOVERED`
   (applies to OPEN **and** ACKNOWLEDGED rows). `RESOLVED` and `RECOVERED`
   are terminal: a later breach legitimately opens a NEW event — the old row
   stays as history.
7. Manual ack/resolve → actor recorded, audit row written; invalid
   transitions → 409 (`ALERT_NOT_OPEN`, `ALERT_ALREADY_RESOLVED`).

### 6.4 Database interactions

- One async engine (SQLAlchemy 2.0 style, `postgresql+psycopg`), session per request.
- Reads for dashboards use aggregated queries (SQL `AVG`/`date_bin`) — not ORM row walking.
- Writes use ORM; bulk telemetry uses Core executemany.
- All migrations via Alembic; no `create_all` outside tests.

### 6.5 Pagination, filtering, sorting (convention)

```
GET /api/v1/devices?page=1&page_size=25&search=rtr&sort=hostname&order=asc
    &status=ONLINE&type=ROUTER
```

- `page` (1-based) + `page_size` (default 25, max 100) for entity lists — simple, matches
  OpsSphere-quality UX; telemetry ranges use **time-window** queries instead of paging.
- Response envelope: `{ "items": [...], "page": 1, "page_size": 25, "total": 137 }`.
- `sort` must be a whitelisted column name; invalid → 422 (no SQL injection surface).

### 6.6 Error response convention

Every non-2xx response has the same body:

```json
{
  "error": {
    "code": "DEVICE_HOSTNAME_CONFLICT",
    "message": "Hostname 'hq-sw1' already exists.",
    "details": [{"field": "hostname", "issue": "duplicate"}],
    "request_id": "8f2c1a..."
  }
}
```

| HTTP | When | Example code |
|---|---|---|
| 400 | Malformed request | `INVALID_CURSOR` |
| 401 | Missing/expired token | `TOKEN_EXPIRED` |
| 403 | Authenticated but forbidden | `INSUFFICIENT_ROLE` |
| 404 | Resource missing | `DEVICE_NOT_FOUND` |
| 409 | State conflict | `DEVICE_HOSTNAME_CONFLICT` |
| 422 | Validation failure | `VALIDATION_ERROR` (FastAPI field errors mapped in) |
| 429 | Rate/login lockout | `TOO_MANY_ATTEMPTS` |
| 500 | Unexpected | `INTERNAL_ERROR` (detail never leaks stack to client) |

`request_id` ties every response to structured log lines.

## 7. Real-time updates: polling vs SSE vs WebSocket — evaluation

| Option | Pros | Cons | Fit for v1 |
|---|---|---|---|
| **Polling** (TanStack Query `refetchInterval`) | Trivial to implement, debug and test; works through any proxy; no connection state bugs; cache invalidation already handled | Wasteful traffic; latency = interval (5–15 s acceptable for NOC dashboards) | ✅ **Chosen** |
| SSE | Server push, one-directional fits alerts | Extra connection lifecycle handling; proxy buffering issues; still needs reconnect logic | Future (ADR-004) |
| WebSocket | Bidirectional, lowest latency | Overkill (no user→server realtime commands); harder tests; reconnect/failover complexity | Rejected for v1 |

**Decision:** polling at 5 s (dashboard) / 15 s (inventory) for the initial release —
the simplest reliable approach. Alert popups poll the open-alerts endpoint; a later phase
may add SSE for instant notifications without changing the data model.

## 8. Deployment architecture

```mermaid
flowchart TB
    subgraph Host Windows 11 - dev
        subgraph compose "docker compose -p netvision"
            P[postgres:17-alpine<br/>volume netvision_pgdata]
            B[netvision-backend<br/>uvicorn, migrations on boot]
            F[netvision-frontend<br/>nginx serving built SPA<br/>or vite dev on 5174]
            M[prometheus:latest<br/>scrapes backend /metrics]
        end
        H[host Python 3.15 venv<br/>pytest, ruff, mypy] -.tests.-> B
        N[host Node 24<br/>vitest, tsc, vite build] -.build.-> F
    end
```

- Two Compose files: `docker-compose.yml` (full app) and optional
  `docker-compose.dev.yml` (Postgres only, app runs on host for fast iteration).
- Never `docker compose down -v`; data lives in named volume `netvision_pgdata`.
- Dev ports (proposed, all distinct from OpsSphere): backend **8001**, frontend **5174**,
  PostgreSQL host **5433**, Prometheus **9091**. OpsSphere keeps 8088/9090/5432.

## 9. Observability approach

- **Logs:** `structlog` JSON to stdout; fields: `timestamp`, `level`, `event`,
  `request_id`, `user_id`, `module`. No secrets (FR-N9).
- **Metrics:** `prometheus-client` — request count/latency histogram by route,
  telemetry samples written, alerts opened/resolved, generator heartbeat, DB pool stats.
- **Health:** `/healthz` always 200 when process alive; `/readyz` runs `SELECT 1`.
- **App dashboards:** NetVision's own UI (Prometheus used for scrape/ops metrics only;
  Grafana deferred — saves ~1 GB and a port).

## 10. Architecture Decision Records (ADRs)

| ADR | Decision | Rationale | Status |
|---|---|---|---|
| ADR-001 | Modular monolith (FastAPI + React + one DB) | Simplest structure that still demonstrates module boundaries; matches interview expectations | Accepted |
| ADR-002 | Python 3.15.2 (installed) with FastAPI ≥ 0.162.3, Pydantic ≥ 2.14, SQLAlchemy ≥ 2.0.52 | Only installed Python; those minimums are the releases with explicit Python 3.15 support (verified Dec 2026). Exact pins locked in Phase 2 after a compatibility spike | **Accepted, pins locked** (Phase 2: `backend/requirements.lock.txt`, 46 packages, `pip check` clean) |
| ADR-003 | In-process asyncio telemetry engine (no Celery/Redis) | Deterministic, testable, zero extra infra; volume is synthetic and small | Accepted |
| ADR-004 | Polling for live data in v1; SSE evaluated later | Simplest reliable approach (§7) | Accepted |
| ADR-005 | Telemetry module isolated behind a service interface | Leaves the door open to a separate worker process if generation ever gets heavy | Accepted |
| ADR-006 | Raw telemetry retention 7 d + rollup tables 90 d, purge job in-app | Prevents unbounded growth (NFR-8) without ops-heavy partitioning; partitioning revisit if volume grows | Accepted |
| ADR-007 | React Flow (`@xyflow/react` 13) for topology, Recharts 3 for metrics | Both verified Dec 2026 stable, React 19-compatible peers | Accepted |
| ADR-008 | PostgreSQL 17 on host (existing install) for dev; `postgres:17-alpine` image in Compose | Reuses installed service in CI-style parity; Compose uses its own volume/credentials/db name `netvision` | Accepted |
| ADR-009 | Packet Tracer kept as independent educational artifact | No genuine, demonstrated telemetry integration path; honest labelling beats a fragile claim | Accepted |
| ADR-010 | No Grafana in v1 | One less container/port; NetVision UI is the showcase | Accepted (revisit Phase 8) |
| ADR-011 | Scheduler protection: single uvicorn worker + `pg_try_advisory_lock`; DB unique constraints are the final defense | Documented in Phase 2, implemented with the generator in Phase 5. Telemetry uniqueness `(device_id, interface_id, ts) NULLS NOT DISTINCT` already enforced by PostgreSQL 17; no exactly-once claim — at-most-once per key, retry-safe via `ON CONFLICT DO NOTHING` | Accepted (implement Phase 5) |

## 11. Preliminary REST API surface (contract sketch)

| Method + path | Role | Purpose |
|---|---|---|
| `POST /api/v1/auth/login` · `refresh` · `logout` | public/authed | Session lifecycle |
| `GET /api/v1/auth/me` | any | Current user + permissions |
| `GET/POST /api/v1/devices` · `GET/PATCH/DELETE /devices/{id}` | view / op+admin | FR-N1 |
| `GET /api/v1/devices/{id}/interfaces` | view | Interfaces |
| `GET /api/v1/topology?site=` | view | Graph JSON (nodes, edges, vlans, subnets) |
| `GET/POST /api/v1/vlans` · `/subnets` · `/links` | view / op+admin | Logical model CRUD |
| `GET /api/v1/telemetry?device=&metric=&from=&to=&bucket=` | view | Time series (bucketed) |
| `GET /api/v1/alerts?status=&severity=&device=` | view | Alert list |
| `POST /api/v1/alerts/{id}/ack` · `/resolve` | op+admin | Lifecycle |
| `GET/POST/PATCH/DELETE /api/v1/alert-rules` | view / op+admin (delete: admin) | FR-N6 config |
| `GET /api/v1/analytics/availability` · `/latency` · `/loss-trend` · `/top-devices` · `/mttr` | view | FR-N7 |
| `POST /api/v1/scenarios/start` · `/stop` · `GET /scenarios` | op+admin | FR-N4 control |
| `GET/POST/PATCH/DELETE /api/v1/users` | admin | FR-N8 |
| `GET /api/v1/audit?actor=&action=&from=` | admin | FR-N9 |
| `GET /healthz` · `/readyz` · `/metrics` | public/ops | FR-N10 |

Full request/response schemas are produced from FastAPI + Pydantic (OpenAPI at `/docs`)
in Phase 2 — this table is the planning-level contract.

## 12. Version baseline (verified 2026-12-17, see report)

Backend: Python 3.15.2, FastAPI (latest stable 0.168.1; ≥0.162.3 required for 3.15),
Pydantic ≥2.14, SQLAlchemy ≥2.0.52, Alembic (latest stable at install), PostgreSQL 17.
Frontend: React 19.3.1, Vite 8.4.4, Tailwind CSS 4.3.5, TanStack Query 5.108.7,
`@xyflow/react` 13.1.0, Recharts 3.11.3, Vitest 5.x. Tooling: Node 24.18.0, npm 11.16.0,
Docker 29.10.1, Compose v5.8.1, Git 2.55.0, GH CLI 2.106.1.
Sources: package registries / official release pages queried 2026-12-17 (npm, PyPI changelog
mirrors, SQLAlchemy blog, React ecosystem tracker). Exact backend pins were locked in
Phase 2 (`backend/requirements.lock.txt`, installed and `pip check`-verified 2026-12-17;
SQLAlchemy and mypy installed from their official pure-python wheels because Smart App
Control on this host blocks the unsigned cp315 binaries). Windows dev note: run the API
with `python -m app.main` (uvicorn `loop="none"`) — uvicorn's default Windows loop
factory returns `ProactorEventLoop`, which psycopg's async mode rejects.
