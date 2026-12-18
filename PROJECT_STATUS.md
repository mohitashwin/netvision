# NetVision — Project Status

**Last updated:** 2026-12-18 · **Author:** Mohit B (with disclosed AI assistance)

---

## 1. Current phase

**Phase 3 — Authentication, authorization, sessions and RBAC — COMPLETE
(code + DB + tests + live verification), awaiting user approval to begin
Phase 4 (inventory and topology).**

## 2. Completed tasks (Phase 1)

| # | Task | Evidence |
|---|---|---|
| 1 | Workspace verified: `repository root (local path redacted)` exists and is empty | `Get-Location` + directory listing 2026-12-17 |
| 2 | Read-only environment audit (OS, Python, Node, Docker, Git, PG, WSL, ports, disk, Packet Tracer) | §7 below |
| 3 | OpsSphere presence confirmed read-only; **no modification performed** | dir listing only; port 8088 not listening |
| 4 | Version compatibility research for Python 3.15 + FastAPI/Pydantic/SQLAlchemy, and frontend stack | sources dated 2026-12-17, ARCHITECTURE §12 |
| 5–10 | Six planning documents written (`REQUIREMENTS`, `ARCHITECTURE`, `DATABASE_DESIGN`, `NETWORK_DESIGN`, `ROADMAP`, `PROJECT_STATUS`) | files exist; commit `abb6058` |

## 3. Completed tasks (Phase 2, 2026-12-17)

| # | Task | Evidence |
|---|---|---|
| 1 | Git repo with `.gitignore`; local-only identity; **no remote** | `git log` (see §9) |
| 2 | `.venv` (Python 3.15.2) + approved dependency install; `pip check` clean | `No broken requirements found` |
| 3 | `backend/requirements.lock.txt` — exact pins + SAC pure-wheel notes | file exists |
| 4 | FastAPI app factory: config, structured logging, error envelope, request-id middleware, `/healthz` `/readyz` `/metrics` | live evidence (Phase 2 report) |
| 5 | 15-table schema in SQLAlchemy models with all approved constraints | `backend/app/modules/*/models.py` |
| 6 | Docker Compose: `postgres:17-alpine` on `127.0.0.1:5433`, project `netvision`, volume `netvision_pgdata`, dual DB roles | `docker compose ps` healthy |
| 7 | Alembic migration `d37033012fbc_initial_schema` | `alembic current` → head; `alembic check` 0 drift |
| 8 | Migration round-trip test: empty DB → upgrade → downgrade → upgrade | `tests/test_migration.py` |
| 9 | Idempotent seed: 3 roles, 10 locations, 13 VLANs, 16 subnets, 27 devices, 50 interfaces, 5 links, 6 scenarios; demo users opt-in only | `python -m app.seed.run_seed` JSON; re-run = 0 created |
| 10 | Test suite Phase 2: **21 tests green** | `pytest -q` → `21 passed` (2026-12-17) |
| 11 | Quality gates: ruff ✓ · format ✓ · mypy ✓ · pip check ✓ · `docker compose config` ✓ | run 2026-12-17, exit 0 |
| 12 | Live server smoke: `/healthz` 200, `/readyz` 200, `/metrics` 200, `X-Request-ID` | 127.0.0.1:8001 |
| 13 | Minimal frontend scaffold: Vite 8 + React 19.3.1 + TS, port 5174, API proxy | `npm run build` ✓ `eslint` ✓ |
| 14 | Doc corrections: VLAN≠ACL, throughput-vs-bandwidth, ADR-011, measured storage | diffs in those files |
| 15 | Storage measured on real schema: DB 9 118 kB; telemetry rows 88 B / 91 B | `pg_database_size`, `pg_column_size` |

**Not done in Phase 2 (by design):** auth code, alert rules, telemetry
backfill, retention job, GitHub push, OpsSphere change, Packet Tracer.

## 4. Completed tasks (Phase 3, 2026-12-18)

| # | Task | Evidence |
|---|---|---|
| 1 | Dependency plan approved before install (PyJWT + argon2-cffi + migration 0002); throwaway-venv verification under SAC first | question-tool approval; `%TEMP%` venv checks |
| 2 | `PyJWT==2.15.1`, `argon2-cffi==25.1.0` installed from official wheels; lock regenerated → **51 pins**; `pip check` clean | `requirements.lock.txt` |
| 3 | Migration `063e8a2ce555` adds nullable `users.last_failed_at`; scratch-DB tested round-trip, applied, `alembic check` 0 drift | `alembic current` → `063e8a2ce555 (head)` |
| 4 | `Settings.validate_security()` at startup: JWT secret ≥32 chars, no placeholder; all new security settings in config | `app/core/config.py` |
| 5 | `app/core/security.py`: argon2id hash/verify (+ dummy-hash timing equalization), HS256 JWT (iss `netvision-backend`, aud `netvision-api`, type=access, 30 min), opaque refresh `token_urlsafe(48)` stored as SHA-256, cookie `nv_rt` HttpOnly/`SameSite=lax`/`Path=/api/v1/auth`/7 d | tests `test_auth.py` (21) |
| 6 | Auth endpoints: `POST /api/v1/auth/login`, `/refresh` (rotation + reuse detection → revoke all sessions), `/logout`, `GET /me` | live smoke + tests |
| 7 | RBAC: `require_permission` dependency, role→permission map (ADMIN 12, NETWORK_OPERATOR 9, VIEWER 6 incl. `data:export`); roles re-read from DB per request; 401 `TOKEN_*`/`ACCOUNT_DISABLED`, 403 `INSUFFICIENT_ROLE` | `auth/dependencies.py`, `test_rbac.py` (7) |
| 8 | Login protection: 5 failures / 15 min sliding window → 15 min cooldown (`Retry-After`), generic 401, window resets on success, never permanent; socket-derived `client_ip` only | `test_auth.py` lockout tests |
| 9 | Users module: `GET/POST /api/v1/users`, `PATCH/DELETE /:id` — pagination, search, sort, 409 conflict, 422 validation, no password/hash leakage; role change/disable revokes refresh tokens; self-delete 409; last-admin guarded by `pg_advisory_xact_lock(880001)` (incl. concurrent test `[200,409]`) | `test_users.py` (12) |
| 10 | Audit logging: `auth.login` (success + failure reasons), `auth.refresh`, `auth.logout`, `user.create/update/delete` in `audit_logs`; failed-logins written via separate committed session (FR-N9) | `audit/writer.py`; live DB rows |
| 11 | Demo seed: 3 real accounts `admin`/`operator`/`viewer` with argon2id hashes of `NV_DEMO_USER_PASSWORD`; refuses `NV_ENVIRONMENT=production`; idempotent (re-seed refreshes hash/role) | `run_seed.py`, `test_seed.py` (10) |
| 12 | CORS allowlist middleware (env `NV_CORS_ORIGINS`), `/metrics` → 404 when `NV_METRICS_PUBLIC=false`, security settings validated at startup | `main.py`, `health/router.py` |
| 13 | Tests: **61 total green** (auth 21, users 12, seed 10, health 5, rbac 7, config 4, migration 2) | `pytest -q` → `61 passed` 2026-12-18 |
| 14 | Gates: pip check ✓ · ruff check ✓ · ruff format ✓ (48 files) · mypy ✓ (38 files) · alembic check ✓ · frontend `npm run build` ✓ + `eslint` ✓ | run 2026-12-18, all exit 0 |
| 15 | Live API verification on 127.0.0.1:8001: 3 demo logins with correct roles, `/me` per role, admin `GET /users` 200 `total=3`, operator+viewer 403 `INSUFFICIENT_ROLE`, HttpOnly cookie set/cleared, `/healthz` `/readyz` `/metrics` 200 — **18/18 checks green** | httpx script against running server |
| 16 | Five Phase 3 commits + status commits; **local only, no remote**; working tree clean | `git log`, `git remote -v` empty |

**Not done in Phase 3 (by design):** no Phase 4 inventory/topology CRUD,
no telemetry/alerts/analytics, no GitHub push, no OpsSphere/Packet Tracer
changes, no frontend auth UI (backend-only phase per ROADMAP).

## 5. Pending tasks

| Task | Phase | Blocked on |
|---|---|---|
| Approve Phase 3 report → start Phase 4 (inventory/topology CRUD) | 3→4 gate | **User approval** |
| Telemetry, alerts, analytics, frontend auth UI, Docker/CI, docs, publish | 5–10 | sequential phase approvals |

## 6. Architecture decisions (recorded)

ADR-001 modular monolith · ADR-002 Python 3.15 + pins locked · ADR-003 in-process
asyncio telemetry engine · ADR-004 polling for v1 · ADR-005 telemetry behind a
service interface · ADR-006 7 d raw / 90 d rollup retention · ADR-007 React Flow
13 + Recharts 3 · ADR-008 PostgreSQL 17 · ADR-009 Packet Tracer stays independent ·
ADR-010 no Grafana in v1 · ADR-011 scheduler protection (single worker +
`pg_try_advisory_lock`) · **ADR-012 auth design (Phase 3): argon2id via
argon2-cffi over bcrypt/SHA-256; short-lived HS256 JWT access token + rotating
opaque refresh token (SHA-256 at rest, HttpOnly cookie, reuse detection revokes
all sessions); RBAC roles re-read from DB per request; last-admin protected by
transaction-scoped advisory lock; login lockout 5/15 min sliding window with
generic errors.** Full text: `ARCHITECTURE.md` §10 (ADR-012 documented in
Phase 3 report).

## 7. Environment status (updated 2026-12-18, Phase 3)

| Item | Observed value |
|---|---|
| Python / venv | 3.15.2 in `.venv`; **51 locked packages**; `pip check` clean |
| Key versions | PyJWT 2.15.1 · argon2-cffi 25.1.0 · FastAPI 0.168.1 · SQLAlchemy 2.1.10 · psycopg 3.3.10 · pydantic 2.14.4 · alembic 1.20.1 · pytest 9.2.0 · ruff 0.17.7 · uvicorn 0.58.0 · httpx 0.29.0 |
| Migrations | `d37033012fbc` (0001 schema) → `063e8a2ce555` (0002 `users.last_failed_at`) = head; `alembic check` 0 drift |
| Docker Desktop | Engine running; `netvision-postgres-1` on `127.0.0.1:5433`, volume `netvision_pgdata` |
| Database | `netvision`: 27 devices, 50 interfaces, 13 VLANs, 16 subnets, 5 links, 3 roles, **3 users (admin/operator/viewer)**; DB size **9 726 kB** (Phase 2: 9 118 kB; growth = users + audit + refresh-token rows) |
| Ports | backend **8001** (`python -m app.main`), frontend **5174**, Postgres **5433**, Prom **9091** reserved |
| Git | local repo only, **no remote** (see §9 for history); identity `Mohit B <196936922+mohitashwin@users.noreply.github.com>` |
| Secrets | `NV_JWT_SECRET` (64 hex) + `NV_DEMO_USER_PASSWORD` (36 hex) in gitignored `.env`; `.env.example` has CHANGE_ME placeholders only |
| OpsSphere | untouched; Packet Tracer still not installed |

## 8. Known limitations (Phase 3)

1. **Smart App Control enforced** (host-level, never disabled): PyJWT and
   argon2-cffi installed from official pure wheels; `psycopg-binary` DLL is
   SAC-blocked so psycopg runs pure-Python impl + host libpq via
   `NV_PG_LIB_DIR` (bare `import psycopg` fails until `app.core.config` is
   imported — by design).
2. **Frontend auth UI absent** — Phase 3 is backend-only; the SPA still has
   no login screen (Phase 6+).
3. **`/metrics` is public in dev** (`NV_METRICS_PUBLIC=true` default);
   production requires setting `false` + reverse-proxy auth (documented).
4. **Test artifacts in dev DB**: audit_logs 699 rows and refresh_tokens 291
   rows (44 active / 247 revoked) include rows created by the test suite —
   harmless, append-only, <1% of DB size; a future maintenance task may
   purge revoked test tokens older than the refresh window.
5. **Refresh-token purge** only removes rows older than 7 days on login —
   long-idle dev databases accumulate revoked rows slowly (same as #4).
6. **CORS allowlist** is static per boot (`NV_CORS_ORIGINS`); changing it
   requires a restart (no dynamic origin store in v1).
7. TypeScript still pinned to 6.0.3; Windows selector-loop deprecation
   unchanged (see Phase 2 limitations).

## 9. Git history (local only, no remote)

| Commit | Contents |
|---|---|
| `abb6058` | Phase 1: six planning documents + `.gitignore` |
| Phase 2 (8 commits) | backend foundation · schema+migration+seed · tests · compose/db · doc corrections · frontend scaffold · status update |
| `7425104` | Auth dependencies: PyJWT + argon2-cffi, migration 0002 |
| `23757dd` | Authentication core: argon2id, HS256 JWT, rotating refresh cookies, machine-readable errors |
| `12f86f2` | User management and audit: CRUD, role-change revocation, last-admin lock, audit writer |
| `9ba6aa7` | App wiring: CORS allowlist, startup JWT validation, metrics restriction, demo accounts |
| `5005d7f` | Phase 3 tests: auth, RBAC matrix, user CRUD, login protection, seed invariants (61 green) |

## 10. Exact next action

> **Awaiting your review of the Phase 3 closeout report and approval to begin
> Phase 4** (inventory and topology CRUD per `ROADMAP.md`). Phase 4 will not
> start until you approve.
