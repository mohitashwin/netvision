# NetVision — Enterprise Network Monitoring & Analytics

> **⚠ SYNTHETIC TELEMETRY ONLY.** Every metric, alert and topology element in
> NetVision is generated in-app by a deterministic simulator. No real devices are
> contacted, no SNMP/NETCONF traffic exists, and Packet Tracer is **not**
> installed or integrated. All views are labelled accordingly.

**A portfolio-grade NOC platform:** React SPA → FastAPI modular monolith →
PostgreSQL 17, with Prometheus scraping and a four-container Docker Compose
stack. Built Phases 1–9 (requirements → auth → inventory → telemetry → UI →
alerting/analytics → observability → docs), ₹0 cost, local-only git history.

---

## Key capabilities

- **Dashboard** — 2×2 trend grid (latency, packet loss, CPU/memory, bandwidth)
  with open-alerts KPI, time-window selector (All/1h/6h/24h), dashed
  warning/critical threshold lines, and a live 12 s poll indicator.
- **Topology** — React Flow canvas of devices, links, VLANs and subnets
  assembled from ≤10 bulk SELECTs.
- **Inventory** — devices/interfaces/locations CRUD with strict validation and
  role-gated writes.
- **Simulation** — four deterministic modes (normal / degraded / link_failure /
  recovery); one active scenario at a time; per-sample RNG keyed
  `seed|mode|device|interface|epoch` so values never depend on generation order.
- **Alerting** — threshold rules with a persistence window, fingerprint dedup
  (partial unique index `WHERE status='OPEN'`), WARNING→CRITICAL escalation,
  auto-recovery, ack/resolve with audited 409 state transitions, and an
  optional env-gated evaluation ticker (enabled in Compose, default off).
- **Analytics** — availability with explicit `coverage_pct`, latency/loss
  trends, top interfaces, flapping devices, MTTR — **honest NULLs** (never
  silent zero) with the SQL formula echoed per section.
- **Observability** — `/metrics` (route-template labels, bounded cardinality),
  structured JSON logs with recursive secret redaction, `/healthz` + `/readyz`,
  Prometheus in-stack.
- **Security** — argon2id passwords, 30 min HS256 access token in memory +
  rotating opaque refresh token (HttpOnly cookie, SHA-256 at rest, reuse
  detection revokes all sessions), RBAC re-read from DB per request, append-only
  audit trigger.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[React 19 SPA<br/>Vite 7 + TanStack Query polling]
    end

    subgraph netvision["Compose project: netvision"]
        NG[Nginx unprivileged<br/>SPA + /api proxy :8089]
        API[FastAPI modular monolith<br/>:8001]
        DB[(PostgreSQL 17<br/>volume netvision_pgdata)]
        PROM[Prometheus v2.55.1<br/>scrapes backend:8001/metrics<br/>UI :9091]
    end

    UI --> NG --> API
    API <--> DB
    API -->|/metrics scrape| PROM
    API -->|structured JSON logs| STDOUT
```

Full detail: [`ARCHITECTURE.md`](ARCHITECTURE.md) · ADR register:
[`docs/ADRS.md`](docs/ADRS.md)

## Tech stack (verified versions)

| Layer | Versions |
|---|---|
| Backend | Python 3.15.2 · FastAPI 0.168.1 · uvicorn 0.58.0 · Pydantic 2.14.4 · SQLAlchemy 2.1.10 · Alembic 1.20.1 · psycopg 3.3.10 · structlog 26.1.0 · prometheus-client 0.27.0 · PyJWT 2.15.1 · argon2-cffi 25.1.0 |
| Frontend | React 19.3.1 · react-router-dom 7.18.8 · @tanstack/react-query 5.108.9 · Recharts 3.11.3 · @xyflow/react 13.1.0 · TypeScript 6.0.3 · Vite 7.3.8 · Vitest 5.1.2 · ESLint 10.17.0 · `@rollup/wasm-node` 4.71.1 |
| Data / ops | PostgreSQL 17 (`postgres:17-alpine`, volume `netvision_pgdata`) · Prometheus `v2.55.1` · nginx-unprivileged 1.27-alpine · Docker 29.10.1 · Compose v5.8.1 |
| Tooling | Node 24.18.0 · npm 11.16.0 · Git 2.55.0 · ruff 0.17.7 · mypy 2.5.0 · pytest 9.2.0 |

Pins: `backend/requirements.lock.txt` (51 packages, `pip check` clean) ·
`frontend/package-lock.json`.

## Quickstart

### A. Docker Compose (recommended)

```powershell
copy .env.example .env      # then set NV_JWT_SECRET, NV_*_PASSWORD to random values
docker compose up -d --build
docker compose ps           # all four services healthy
```

| Service | Loopback URL |
|---|---|
| Frontend (nginx SPA) | http://127.0.0.1:8089 |
| Backend API + `/docs` | http://127.0.0.1:8001 |
| PostgreSQL | 127.0.0.1:5433 |
| Prometheus | http://127.0.0.1:9091 |

Backend runs `alembic upgrade head` on every boot (non-destructive at head);
data survives restarts in `netvision_pgdata`. Health checks: `/healthz`,
`/readyz`, `/metrics` on :8001 (proxied through nginx too).

> **Never** run `docker compose down -v`, `docker volume prune`, or
> `docker system prune --volumes` — see [`docs/RUNBOOK.md`](docs/RUNBOOK.md).

### B. Local development

```powershell
# Backend (Windows: python -m app.main is REQUIRED — see RUNBOOK)
cd backend
..\.venv\Scripts\python -m alembic upgrade head   # once
..\.venv\Scripts\python -m app.main               # :8001

# Frontend (second terminal)
cd frontend
npm ci
npm run dev                                          # http://localhost:5174, proxies /api → :8001
```

Requires a PostgreSQL 17 reachable per `.env` (the Compose `db` on :5433
works fine) and the repo-root `.venv`. Vite proxies `/api` and `/healthz`.

### Gates

```powershell
cd backend ; python -m pytest -q    # 139 passed
             python -m ruff check . ; python -m ruff format --check .
             python -m mypy          ; python -m alembic check
cd ..\frontend ; npm run typecheck ; npm run lint ; npm run test   # 41 passed
                npm run build
```

## Roles & permissions (RBAC)

Enforcement is server-side: the role's permission set is re-read from the
database on **every request**; the frontend mirror only hides controls.

| Permission | VIEWER | NETWORK_OPERATOR | ADMIN |
|---|:---:|:---:|:---:|
| `dashboard:read` `inventory:read` `topology:read` `alerts:read` `analytics:read` `data:export` | ✅ | ✅ | ✅ |
| `inventory:write` (CRUD devices/links/VLANs/…) | ❌ | ✅ | ✅ |
| `alerts:write` (create rules, ack/resolve events) | ❌ | ✅ | ✅ |
| `scenarios:run` (start/stop simulation, generate) | ❌ | ✅ | ✅ |
| `users:manage` `audit:read` `settings:manage` | ❌ | ❌ | ✅ |

Violations return `403 INSUFFICIENT_ROLE`; state conflicts return machine-readable
`409` envelopes (`ALERT_NOT_OPEN`, `ACTIVE_SCENARIO_EXISTS`, …).

> Demo accounts exist only when `NV_SEED_DEMO_USERS=true` at seed time. **No
> credentials are documented in this repository** — see `.env.example` for the
> placeholder names (`NV_DEMO_USER_PASSWORD` is a placeholder you replace).

## Screenshots — capture manually into `docs/screenshots/`

This repo intentionally contains **no image files**. To produce the showcase
set, run the stack and capture (real runs only):

| File | What to capture |
|---|---|
| `01-login.png` | Login page (no credentials visible) |
| `02-dashboard.png` | Dashboard: 2×2 charts, KPI strip incl. **Open alerts**, window selector, live indicator |
| `03-topology.png` | Topology canvas with legend + location grid |
| `04-simulation.png` | Simulation page with a scenario running (badge visible) |
| `05-alerts.png` | Alerts page: event list + rule with thresholds; an ack flow mid-state |
| `06-analytics.png` | Analytics overview: `coverage_pct`, basis strings, honest NULL/`—` cells |
| `07-metrics.png` | `:8001/metrics` showing `netvision_*` series |
| `08-prometheus.png` | Prometheus Targets page: `netvision-backend` **up** |
| `09-compose.png` | Terminal: `docker compose ps` with 4 healthy services |

## Security & isolation

- **Loopback-only ports** — 8089/8001/5433/9091 bind `127.0.0.1`; nothing is
  exposed to the LAN. OpsSphere (8088/9090/5432) shares the host untouched.
- **Non-root containers** — backend runs as `nvapp`; nginx is the
  `nginx-unprivileged` image on port 8080 inside.
- **Redacted JSON logs** — structlog recursively masks password/token/secret/
  cookie/authorization/api-key values in every environment; access logs carry
  `request_id` + `duration_ms` and never bodies.
- **Append-only audit** — a PostgreSQL trigger rejects `UPDATE`/`DELETE` on
  `audit_logs`.
- **Secrets** live only in gitignored `.env`; `.env.example` carries
  placeholders; the JWT secret must be ≥32 chars and not a placeholder
  (startup fails fast otherwise).
- **What would change for production/TLS:** terminate TLS at the reverse proxy
  (or add a cert sidecar), set `NV_METRICS_PUBLIC=false` and gate `/metrics`
  behind proxy auth, serve only over a private network, rotate
  `NV_JWT_SECRET`/DB passwords via a secret manager, add
  `Secure`/`SameSite` cookie flags at the proxy, and pin images by digest.

## Repository map

| Path | Purpose |
|---|---|
| `backend/` | FastAPI app, Alembic migrations (head `b7c4e91a02d6`), tests |
| `frontend/` | React SPA, Vitest suite |
| `deploy/nginx/` | SPA + API proxy config |
| `infra/prometheus/` | Scrape config |
| `docs/RUNBOOK.md` | Operate: start/stop, backup, troubleshoot |
| `docs/ADRS.md` | Architecture decision records (ADR-001…017) |
| `docs/INTERVIEW_PREP.md` | Demo script, Q&A, v2 talking points |
| `ARCHITECTURE.md` · `PROJECT_STATUS.md` | System design · phase log |
| `.github/workflows/ci.yml` | CI pipeline (local-only; repo has no remote) |

---

*Author: Mohit B, with disclosed AI assistance. All telemetry is synthetic
simulation. Packet Tracer not installed. Cost: ₹0.*
