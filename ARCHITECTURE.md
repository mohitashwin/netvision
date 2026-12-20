# NetVision — Architecture

**Phase:** 9 — documentation wrap-up · **Status:** reflects the shipped system
(Phases 1–8 complete) · **Updated:** 2026-12-20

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
        UI[React SPA<br/>Vite + TS + hand-written CSS<br/>TanStack Query polling]
    end

    subgraph NetVision Compose project "netvision"
        NG[Nginx unprivileged :8089<br/>static SPA + API proxy]
        API[FastAPI backend<br/>modular monolith :8001]
        GEN[Telemetry engine<br/>inline with generate; optional<br/>alert-evaluation ticker in lifespan]
        DB[(PostgreSQL 17<br/>volume netvision_pgdata)]
        PROM[Prometheus v2.55.1<br/>scrapes /metrics, UI :9091]
    end

    UI --> NG --> API
    API <--> DB
    GEN -->|writes samples| DB
    GEN -->|evaluates alert rules| DB
    API -->|/metrics scrape| PROM
    API -->|structured JSON logs| STDOUT
```

Everything inside the dashed project runs locally, costs ₹0, and binds only to
loopback ports frontend **8089**, backend **8001**, PostgreSQL **5433**,
Prometheus **9091** (§8). OpsSphere (8088/9090) and the host PostgreSQL (5432)
are untouched.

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
    api/            # typed fetch client (error envelope), TanStack Query hooks, types
    auth/           # AuthProvider, login, refresh interceptor, ProtectedRoute
    components/     # Layout (navbar), TrendChart, StatusLabel, SyntheticBadge, ErrorPanel…
    pages/          # Dashboard, Topology, Inventory, DeviceDetail, Alerts, Analytics,
                    # Simulation, Login (one file per route)
    lib/            # pure transforms (telemetry series, formatters)
    test/           # mockFetch, fixtures, setup (jsdom, ResizeObserver stubs)
  index.css         # hand-written design system (no Tailwind)
```

- **TanStack Query** owns all server state: cache keys `['devices', filters]`,
  `['telemetry', 'devices', id, params]`, `refetchInterval` 12 s on the
  dashboard (paused while the tab is hidden).
- RBAC hook mirrors the backend permission matrix for UX only; every API call
  is re-checked server-side.

## 5. API communication

- REST/JSON over HTTP, versioned prefix `/api/v1`.
- JWT bearer tokens: access token (30 min HS256) held in memory only + refresh
  token (7 d, opaque, HttpOnly cookie `nv_rt`, stored as SHA-256 digest)
  rotated on every use with CAS + reuse detection (ADR-012).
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
    A->>D: fetch user, verify argon2id hash, check lockout (5/15 min window)
    A-->>U: access token (HS256, 30 min, in memory) + refresh cookie (HttpOnly)
    U->>A: GET /api/v1/... Authorization: Bearer <access>
    A->>D: re-read role from DB (JWT claim is advisory only)
    A->>A: verify signature, exp, type, issuer/audience
    A-->>U: 200 / 401 / 403
    U->>A: POST /auth/refresh (on 401)
    A->>D: CAS-rotate refresh token (revoked=false → true); replay revokes all sessions
```

### 6.2 Telemetry generation flow

```mermaid
flowchart TD
    G[POST /telemetry/generate<br/>ticks + optional mode] --> I[Build batch: per-sample RNG keyed<br/>seed|mode|device|interface|epoch]
    I --> W[Batch insert telemetry_samples<br/>ON CONFLICT DO NOTHING]
    W --> E[Alert evaluation engine<br/>rule + scope + persistence window]
    E -->|breach| U[update OPEN row in place<br/>dedup via partial unique index]
    E -->|recovered| R[auto-recover alert]
    W --> J[Retention in same transaction<br/>purge raw > 7d, upsert hourly rollups]
```

- Generation is on-demand (API call), deterministic, and retried safely
  (at-most-once per `(device_id, interface_id, ts)` key).
- Writes in batches (executemany) to keep I/O bounded; alert evaluation is
  atomic with the sample insert (same transaction).
- Optional alert-evaluation ticker (Phase 8): `NV_SCHEDULER_ENABLED=true`
  (alias `SIMULATION_SCHEDULER_ENABLED`) starts the same engine pass every
  `scheduler_interval_seconds` from FastAPI lifespan; **default off**, so tests
  and ad-hoc runs never race the generate path. Docker Compose enables it —
  single in-process task, single worker (ADR-017).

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

**Decision:** polling at **12 s** on the dashboard (with a visible live
indicator + last-updated time) — the simplest reliable approach. Alert and
inventory views poll their own endpoints; a later phase may add SSE for
instant notifications without changing the data model.

## 8. Deployment architecture

```mermaid
flowchart TB
    subgraph Host Windows 11 - dev
        subgraph compose "docker compose -p netvision"
            P[postgres:17-alpine<br/>volume netvision_pgdata]
            B[netvision-backend<br/>python -m app.main, alembic upgrade head on boot]
            F[netvision-frontend<br/>nginx-unprivileged serving built SPA :8089]
            M[prom/prometheus:v2.55.1<br/>scrapes backend:8001/metrics, UI :9091]
        end
        H[host Python 3.15 venv<br/>pytest, ruff, mypy] -.tests.-> B
        N[host Node 24<br/>vitest, tsc, vite build] -.build.-> F
    end
```

- Single Compose file `docker-compose.yml` (db → backend → frontend, healthcheck
  chains, `prometheus` alongside); host dev runs `python -m app.main` + Vite on
  5174 against the same `db` container.
- Never `docker compose down -v`; data lives in named volumes `netvision_pgdata`
  (+ `netvision_prometheus` for scrape history).
- Loopback ports: frontend **8089**, backend **8001**, PostgreSQL **5433**,
  Prometheus **9091**. OpsSphere keeps 8088/9090; host PostgreSQL keeps 5432.
- Containers are non-root (`nvapp`, `nginx-unprivileged`); backend runs
  `alembic upgrade head` before serving (forward-only, non-destructive at head).

## 9. Observability approach

- **Logs:** `structlog` JSON to stdout in every environment; access log per
  request with `timestamp`, `level`, `event`, `request_id`, `method`, `path`
  (route template), `status_code`, `duration_ms`. A recursive redaction
  processor masks keys containing password/token/secret/cookie/authorization/
  api-key/credential → `[REDACTED]` before rendering (FR-N9).
- **Metrics:** `prometheus-client` (shared `app/core/metrics.py`):
  `netvision_http_requests_total` + `netvision_http_request_duration_seconds`
  histogram labelled `method`/`route` (route **templates** — the cardinality
  firewall; unknown paths → `route="unmatched"`)/`status_code`;
  `netvision_telemetry_samples_generated_total`, `netvision_alerts_open`
  (severity), `netvision_simulation_active_scenario`, `netvision_db_health`,
  `netvision_scheduler_runs_total`. Domain gauges refresh on each scrape in one
  transaction; a refresh failure only sets `netvision_db_health 0` (scrape never
  500s). Exposure is internal-to-network: loopback ports, `NV_METRICS_PUBLIC`
  defaults true in dev / false in production.
- **Health:** `/healthz` always 200 when process alive; `/readyz` runs `SELECT 1`.
- **App dashboards:** NetVision's own UI (Prometheus used for scrape/ops metrics only;
  Grafana deferred — saves ~1 GB and a port; ADR-010 revisited in Phase 8, still off).

## 10. Architecture Decision Records (ADRs)

Full text of every record (ADR-001…017, with context/consequences) lives in
[`docs/ADRS.md`](docs/ADRS.md) — that file is the canonical register. Summary:

| ADR | Decision | Rationale | Status |
|---|---|---|---|
| ADR-001 | Modular monolith (FastAPI + React + one DB) | Simplest structure that still demonstrates module boundaries; matches interview expectations | Accepted |
| ADR-002 | Python 3.15.2 (installed) with FastAPI ≥ 0.162.3, Pydantic ≥ 2.14, SQLAlchemy ≥ 2.0.52 | Only installed Python; those minimums are the releases with explicit Python 3.15 support (verified Dec 2026). Exact pins locked in Phase 2 after a compatibility spike | **Accepted, pins locked** (Phase 2: `backend/requirements.lock.txt`, 51 packages, `pip check` clean) |
| ADR-003 | In-process asyncio telemetry engine (no Celery/Redis) | Deterministic, testable, zero extra infra; volume is synthetic and small | Accepted |
| ADR-004 | Polling for live data in v1; SSE evaluated later | Simplest reliable approach (§7); dashboard polls at 12 s | Accepted |
| ADR-005 | Telemetry module isolated behind a service interface | Leaves the door open to a separate worker process if generation ever gets heavy | Accepted |
| ADR-006 | Raw telemetry retention 7 d + rollup tables 90 d, purge job in-app | Prevents unbounded growth (NFR-8) without ops-heavy partitioning; partitioning revisit if volume grows | Accepted |
| ADR-007 | React Flow (`@xyflow/react` 13) for topology, Recharts 3 for metrics | Both verified Dec 2026 stable, React 19-compatible peers | Accepted |
| ADR-008 | PostgreSQL 17 on host (existing install) for dev; `postgres:17-alpine` image in Compose | Reuses installed service in CI-style parity; Compose uses its own volume/credentials/db name `netvision` | Accepted |
| ADR-009 | Packet Tracer kept as independent educational artifact | No genuine, demonstrated telemetry integration path; honest labelling beats a fragile claim | Accepted |
| ADR-010 | No Grafana in v1 | One less container/port; NetVision UI is the showcase | Revisited Phase 8 — still accepted |
| ADR-011 | Scheduler protection: single uvicorn worker + DB unique constraints as final defense | Telemetry uniqueness `(device_id, interface_id, ts) NULLS NOT DISTINCT` + `ON CONFLICT DO NOTHING` = at-most-once per key, retry-safe; `pg_try_advisory_lock` not wired (Phase 8 ticker is single-task by design) | Accepted (as shipped) |
| ADR-012 | Auth: argon2id + 30 min HS256 access (memory) + rotating opaque refresh (HttpOnly, SHA-256 at rest, CAS rotation + reuse detection) | Roles re-read from DB per request; last-admin advisory lock; 5-fail/15-min lockout | Accepted (Phase 3) |
| ADR-013 | Inventory: hand-written services, pure validation, ≤6-SELECT topology, append-only audit trigger | Predictable SQL + tamper-evident audit trail | Accepted (Phase 4) |
| ADR-014 | Synthetic telemetry: per-sample RNG keyed `seed\|mode\|device\|interface\|epoch`, single active scenario (409 on conflict) | Reproducible demos/tests; retries idempotent; no hidden background writers | Accepted (Phase 5) |
| ADR-015 | Frontend session (HttpOnly + memory token) and SAC-safe toolchain (vite 7.3.8 + `@rollup/wasm-node`) | Role gating is UX-only; host policy never bypassed | Accepted (Phase 6) |
| ADR-016 | Alerting/analytics: partial unique dedup `WHERE status='OPEN'`, ACKNOWLEDGED-in-place, honest NULLs + `coverage_pct` + `basis` formulas | DB-enforced dedup; UI never invents data | Accepted (Phase 7) |
| ADR-017 | Observability: route-template metric labels, recursive JSON log redaction, env-gated single-task scheduler (default off) | Cardinality firewall; log-safe-by-default; tests never race the ticker | Accepted (Phase 8) |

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

## 12. Version baseline (verified 2026-12-20, Phase 9)

Backend: Python 3.15.2, FastAPI 0.168.1, Pydantic 2.14.4, SQLAlchemy 2.1.10,
Alembic 1.20.1, psycopg 3.3.10, structlog 26.1.0, prometheus-client 0.27.0,
PyJWT 2.15.1, argon2-cffi 25.1.0, uvicorn 0.58.0, PostgreSQL 17
(`postgres:17-alpine`), Prometheus `v2.55.1`. Frontend: React 19.3.1,
react-router-dom 7.18.8, TanStack Query 5.108.9, Recharts 3.11.3,
`@xyflow/react` 13.1.0, **Vite 7.3.8** (vite 8 rejected — SAC blocks
rolldown; **no Tailwind** — hand-written CSS design system), TypeScript 6.0.3,
Vitest 5.1.2, ESLint 10.17.0, `@rollup/wasm-node` 4.71.1. Tooling: Node
24.18.0, npm 11.16.0, Docker 29.10.1, Compose v5.8.1, Git 2.55.0, ruff
0.17.7, mypy 2.5.0, pytest 9.2.0.

Sources: installed toolchains and package manifests re-verified 2026-12-20
(`pip list`, `npm ls`, `docker --version`). Exact backend pins live in
`backend/requirements.lock.txt` (51 packages, `pip check`-verified; SQLAlchemy
and mypy installed from their official pure-python wheels because Smart App
Control on this host blocks the unsigned cp315 binaries). Windows dev note:
run the API with `python -m app.main` (uvicorn `loop="none"`) — uvicorn's
default Windows loop factory returns `ProactorEventLoop`, which psycopg's async
mode rejects.
