# NetVision

[![CI](https://github.com/mohitashwin/netvision/actions/workflows/ci.yml/badge.svg)](https://github.com/mohitashwin/netvision/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.15-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-v2.55-E6522C?logo=prometheus&logoColor=white)

**NetVision** is a portfolio-grade network monitoring and analytics platform: a React SPA served through nginx, a FastAPI modular monolith, PostgreSQL 17, and Prometheus scraping — all in a four-container Docker Compose stack. It ships a full NOC workflow (dashboard, topology, inventory, alerting, analytics, simulation controls) with server-side RBAC, audited mutations, and honest telemetry gaps.

![NetVision dashboard](docs/screenshots/dashboard.png)

---

## Business problem

Network teams need a single place to see device health, link state, open incidents
and availability — without a six-figure NMS licence. NetVision solves that as a
**synthetic telemetry lab**: every metric, alert and topology element is
generated in-app by a deterministic simulator. No real devices are contacted,
there is **no SNMP/NETCONF integration**, and **Packet Tracer is not installed**
or integrated. All views carry a `SYNTHETIC SIMULATION` badge.

This is a local portfolio project (₹0 cost), not a production NMS.

## Features

- **Dashboard** — 2×2 trend grid (latency, packet loss, CPU/memory, bandwidth), open-alerts KPI, time-window selector (All/1h/6h/24h), dashed threshold lines, and a live 12 s poll indicator.
- **Topology** — React Flow canvas of devices, links, VLANs and subnets assembled from ≤10 bulk SELECTs; edges labelled UP / DOWN / DEGRADED (word + dash pattern + colour).
- **Inventory** — devices, interfaces, VLANs, subnets and links with search/filter, strict validation, and role-gated writes.
- **Alerting** — threshold rules with a persistence window, fingerprint dedup (partial unique index `WHERE status='OPEN'`), WARNING→CRITICAL escalation, auto-recovery, and ack/resolve with audited 409 state transitions.
- **Analytics** — availability with explicit `coverage_pct`, latency/loss trends, top interfaces, flapping devices, MTTR — **honest NULLs** (never a silent zero) with the SQL formula echoed per section.
- **Simulation** — four deterministic modes (`normal` / `degraded` / `link_failure` / `recovery`); one active scenario at a time; per-sample RNG keyed `seed|mode|device|interface|epoch` so values never depend on generation order.
- **Observability** — `/metrics` with route-template labels (bounded cardinality), structured JSON logs with recursive secret redaction, `/healthz` + `/readyz`, Prometheus in-stack.
- **Security** — argon2id passwords, 30 min HS256 access token in memory + rotating opaque refresh token (HttpOnly cookie, SHA-256 at rest, reuse detection revokes all sessions), RBAC re-read from the DB on every request, append-only audit trigger.

## Screenshots

Captured from a live local stack (fresh browser profile, admin session, no personal data).

| | |
|:---:|:---:|
| ![Login](docs/screenshots/login.png) | ![Dashboard](docs/screenshots/dashboard.png) |
| **Login** — signed-out console; no credentials visible | **Dashboard** — KPI strip, trend charts, live poll |
| ![Topology](docs/screenshots/network-topology.png) | ![Inventory](docs/screenshots/device-inventory.png) |
| **Topology** — 27 devices · 26 links, status legend | **Inventory** — devices / interfaces / VLANs / subnets / links |
| ![Alerts](docs/screenshots/alerts.png) | ![Analytics](docs/screenshots/analytics.png) |
| **Alerts** — severity, scope, hits, peak, ack/resolve | **Analytics** — coverage-first availability (empty window shown as `—`, never `0`) |
| ![Simulation](docs/screenshots/simulation.png) | ![Prometheus](docs/screenshots/prometheus.png) |
| **Simulation** — scenarios + bounded tick generator | **Prometheus** — `netvision-backend` target **UP** |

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

Full detail: [`ARCHITECTURE.md`](ARCHITECTURE.md) · ADR register: [`docs/ADRS.md`](docs/ADRS.md)

## Tech stack

| Layer | Versions |
|---|---|
| Backend | Python 3.15.2 · FastAPI 0.168.1 · uvicorn 0.58.0 · Pydantic 2.14.4 · SQLAlchemy 2.1.10 · Alembic 1.20.1 · psycopg 3.3.10 · structlog 26.1.0 · prometheus-client 0.27.0 · PyJWT 2.15.1 · argon2-cffi 25.1.0 |
| Frontend | React 19.3.1 · react-router-dom 7.18.8 · @tanstack/react-query 5.108.9 · Recharts 3.11.3 · @xyflow/react 13.1.0 · TypeScript 6.0.3 · Vite 7.3.8 · Vitest 5.1.2 · ESLint 10.17.0 |
| Data / ops | PostgreSQL 17 (`postgres:17-alpine`, volume `netvision_pgdata`) · Prometheus `v2.55.1` · nginx-unprivileged 1.27-alpine · Docker Compose |
| Tooling | Node 24 · npm 11 · ruff · mypy · pytest |

Pins: `backend/requirements.lock.txt` (51 packages, `pip check` clean) · `frontend/package-lock.json`.

## Repository layout

| Path | Purpose |
|---|---|
| `backend/` | FastAPI app, Alembic migrations (head `b7c4e91a02d6`), tests |
| `frontend/` | React SPA, Vitest suite |
| `deploy/nginx/` | SPA + API proxy config |
| `infra/prometheus/` | Scrape config |
| `docs/screenshots/` | README showcase images (live captures) |
| `docs/RUNBOOK.md` | Operate: start/stop, backup, troubleshoot |
| `docs/ADRS.md` | Architecture decision records (ADR-001…017) |
| `docs/INTERVIEW_PREP.md` | Demo script, Q&A, v2 talking points |
| `ARCHITECTURE.md` · `PROJECT_STATUS.md` | System design · phase log |
| `.github/workflows/ci.yml` | CI pipeline (backend + frontend on push/PR) |

## Quick start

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

## API documentation

Interactive OpenAPI docs are served by FastAPI at **http://127.0.0.1:8001/docs**
(Swagger UI) and `/redoc`. Auth is bearer JWT (access token) plus the refresh
cookie for session rotation; see `backend/app/` route modules for the full
surface (auth, users, inventory, telemetry, alerts, analytics, simulation,
audit, metrics).

## Testing & CI

```powershell
cd backend ; python -m pytest -q    # 139 passed
             python -m ruff check . ; python -m ruff format --check .
             python -m mypy          ; python -m alembic check
cd ..\frontend ; npm run typecheck ; npm run lint ; npm run test   # 41 passed
                npm run build
```

CI (`.github/workflows/ci.yml`) runs backend and frontend gates on every push
and pull request to `main`. Badge above reflects the latest run on the default
branch.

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

Demo accounts exist only when `NV_SEED_DEMO_USERS=true` at seed time. **No
credentials are documented in this repository** — see `.env.example` for the
placeholder names (`NV_DEMO_USER_PASSWORD` is a placeholder you replace).

## Security notes

- **Loopback-only ports** — 8089/8001/5433/9091 bind `127.0.0.1`; nothing is exposed to the LAN.
- **Non-root containers** — backend runs as `nvapp`; nginx is the `nginx-unprivileged` image on port 8080 inside.
- **Redacted JSON logs** — structlog recursively masks password/token/secret/cookie/authorization/api-key values; access logs carry `request_id` + `duration_ms` and never bodies.
- **Append-only audit** — a PostgreSQL trigger rejects `UPDATE`/`DELETE` on `audit_logs`.
- **Secrets** live only in gitignored `.env`; `.env.example` carries placeholders; the JWT secret must be ≥32 chars and not a placeholder (startup fails fast otherwise).
- **Production gap (not implemented):** terminate TLS at the reverse proxy, gate `/metrics` behind proxy auth, rotate secrets via a secret manager, add `Secure`/`SameSite` cookie flags at the proxy, and pin images by digest.

## Known limitations

- **Synthetic telemetry only** — no SNMP, no NETCONF, no Packet Tracer, no real device contact.
- **Single-host Compose lab** — not hardened for multi-node or internet exposure.
- **No long-term TSDB retention policy** beyond Prometheus defaults; NetVision does not export metrics remotely.
- **Availability/coverage** can be empty for a chosen window when no samples exist (shown as `—` / `0%` coverage, never fabricated).
- **Local portfolio project** — cost ₹0; no SSO, no HA database, no mobile app.

## Credits

Author: **Mohit B** — design, implementation, tests, docs, and screenshots.
Built with disclosed AI assistance for scaffolding and iteration.

Stack credits: [FastAPI](https://fastapi.tiangolo.com/), [React](https://react.dev/),
[PostgreSQL](https://www.postgresql.org/), [Prometheus](https://prometheus.io/),
[React Flow](https://reactflow.dev/), [Recharts](https://recharts.org/).

## License

No license file is published in this repository. All rights reserved by the
author unless a LICENSE is added later.
