# NetVision — Project Status

**Last updated:** 2026-12-18 · **Author:** Mohit B (with disclosed AI assistance)

---

## 1. Current phase

**Phase 4 — Network inventory, topology and Packet Tracer research — COMPLETE
(code + DB + docs + tests + live verification), awaiting user approval to
begin Phase 5 (telemetry, alerts, analytics).** Packet Tracer remains NOT
installed; the install decision is a separate explicit approval gate.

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

## 5. Completed tasks (Phase 4, 2026-12-18)

| # | Task | Evidence |
|---|---|---|
| 1 | §2 follow-ups: login window anchored at first counted failure; CAS refresh claim (`UPDATE … WHERE id AND revoked=false` + reuse detection revokes all sessions); migration `b7e4f0a91c23` adds `users.login_window_started_at`, partial unique index on `interfaces.ip_address`, and `audit_logs` append-only trigger (only FK `actor_user_id → NULL` allowed); dedicated `netvision_test` database in conftest (superuser drop/create, owner/grants replicated from `01_roles.sh`, `alembic upgrade head` per session) | commit `e063e8a`; `alembic current` → `b7e4f0a91c23 (head)`; `alembic check` 0 drift |
| 2 | Inventory services (no generic CRUD): `locations` (hierarchy level rule blocks cycles), `vlans` (site conflict/usage guards), `subnets` (canonical CIDR, gateway-in-subnet, overlap only when both sides VLAN-mapped), `devices` (hostname/mgmt-IP/serial uniqueness), `interfaces` (name conflict, IP in subnet, unique IP, VLAN/subnet consistency), `links` (canonical `a<b`, endpoint uniqueness) — every error a machine-readable code | commit `04b53b8`; tests below |
| 3 | Topology `GET /api/v1/topology`: nodes `d:<id>`, edges `l:<id>`, exactly 6 bulk SELECTs (no N+1, asserted in test), only seeded links | commit `c72d18e`; `test_topology.py` |
| 4 | Seven API routers registered (`/devices` `/interfaces` `/locations` `/vlans` `/subnets` `/links` `/topology`), app version 0.4.0; seed expanded to **71 interfaces + 26 links** (was 50/5), invariant check passes | commit `c72d18e`; `run_seed` JSON `all inventory invariants OK` |
| 5 | RBAC unchanged: reads need `inventory:read`/`topology:read`, writes `inventory:write`; new endpoint matrix test (7 reads × all roles, 13 writes × VIEWER 403 / ADMIN+OPERATOR never 403); no permission expansion | `test_rbac.py` |
| 6 | Tests: **96 total green** (61 Phase 3 + 35 new: devices 2, interfaces 2, locations+vlans 4, subnets+links 4, topology 6, regressions 8, RBAC +9) | `pytest -q` → `96 passed` 2026-12-18 |
| 7 | Quality gates: ruff check ✓ · ruff format ✓ (65 files) · pytest **96 passed** ✓ · alembic check ✓ · pip check ✓ · eslint ✓; **mypy ✓ (49 files) earlier on the same final code**, then late in the session Smart App Control began blocking mypy's `librt` DLL and rolldown's `.node` (frontend build) — host-policy issue, never worked around (see §9.1–2) | run 2026-12-18 |
| 8 | `NETWORK_DESIGN.md` rewritten: Mermaid topology + location hierarchy, device/interface/access-port/link tables (71/26), VLAN/subnet tables matching DB row-for-row, **conceptual-vs-implemented** boundary table, PT 9.0.1 research | commit `299a57d` |
| 9 | Packet Tracer research (read-only, §9 of brief): PT **9.0.1** (25 Jul 2026), free via NetAcad account, Win 11/macOS 12/Ubuntu 22.04–24.04, 4 GB RAM + 1.4 GB disk; local machine meets requirements (Win 11 build 26300, 239 GB free) but **not installed** (no Program Files / uninstall entries); **no official stable telemetry-export API** — PT Extensions API is in-app scripting, community bridges unverified, IOS XE MDT docs apply to real devices only | NETWORK_DESIGN §14; **install awaits explicit approval** |
| 10 | Live smoke on `127.0.0.1:8001` (`python -m app.main`): `/healthz` 200 `{"status":"ok"}`; admin login 200 (token 248 chars); `devices total=27`; `interfaces=71 links=26 vlans=13 subnets=16 locations=10`; topology `nodes=27 edges=26`, `node0=d:1`, `edge0=l:1`; viewer `POST /devices` → **403 `INSUFFICIENT_ROLE`**; admin invalid CIDR `10.71.0.0/15` → **422 `VALIDATION_ERROR`** | captured responses 2026-12-18 |
| 11 | Six Phase 4 commits + status commit; **local only, no remote**; working tree clean | `git log` (§10) |

**Not done in Phase 4 (by design):** no telemetry/alerts/analytics engine
(Phase 5), no frontend UI changes, no Packet Tracer install, no GitHub push,
no OpsSphere change, no global packages, ₹0 spent.

## 6. Pending tasks

| Task | Phase | Blocked on |
|---|---|---|
| Approve Phase 4 report → start Phase 5 (telemetry/alerts/analytics) | 4→5 gate | **User approval** |
| Install Packet Tracer 9.0.1 + build `.pkt` lab (optional artifact) | 4 optional | **Separate explicit user approval** (never implied) |
| Frontend UI phases, Docker/CI, docs, publish | 5–10 | sequential phase approvals |

## 7. Architecture decisions (recorded)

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
Phase 3 report). **ADR-013 inventory design (Phase 4): hand-written
per-resource services (no framework CRUD generator); validation split into
pure `validate.py` functions + service-level referential checks; error codes
shared with Phase 3 envelope; topology assembled in memory from ≤6 bulk
SELECTs with stable `d:`/`l:` ids; audit rows written via the existing
separate-session writer and now enforced append-only at the DB trigger
level.**

## 8. Environment status (updated 2026-12-18, Phase 4)

| Item | Observed value |
|---|---|
| Python / venv | 3.15.2 in `.venv`; **51 locked packages**; `pip check` clean |
| Key versions | PyJWT 2.15.1 · argon2-cffi 25.1.0 · FastAPI 0.168.1 · SQLAlchemy 2.1.10 · psycopg 3.3.10 · pydantic 2.14.4 · alembic 1.20.1 · pytest 9.2.0 · ruff 0.17.7 · uvicorn 0.58.0 · httpx 0.29.0 |
| Migrations | `d37033012fbc` (0001) → `063e8a2ce555` (0002) → `b7e4f0a91c23` (0003 login window + audit trigger) = head; `alembic check` 0 drift |
| Docker Desktop | Engine running; `netvision-postgres-1` on `127.0.0.1:5433`, volume `netvision_pgdata` |
| Database | `netvision`: 27 devices, **71 interfaces**, 26 links, 13 VLANs, 16 subnets, 10 locations, 3 roles, 3 users; audit_logs 802 rows (append-only trigger active); DB size **9 822 kB** |
| Test database | `netvision_test` created/dropped per pytest session by conftest; migration head + full seed per run; **96 tests** green against it |
| Ports | backend **8001** (`python -m app.main` — required on Windows: uvicorn's default loop breaks psycopg), frontend **5174**, Postgres **5433**, Prom **9091** reserved |
| Git | local repo only, **no remote** (see §10 for history); identity `Mohit B <196936922+mohitashwin@users.noreply.github.com>` |
| Secrets | `NV_JWT_SECRET` (64 hex) + `NV_DEMO_USER_PASSWORD` (36 hex) + `NV_SUPERUSER_PASSWORD` in gitignored `.env`; `.env.example` has CHANGE_ME placeholders only |
| OpsSphere | untouched; Packet Tracer still not installed (research only) |

## 9. Known limitations (Phase 4)

1. **Smart App Control enforced** (host-level, never disabled): PyJWT and
   argon2-cffi installed from official pure wheels; `psycopg-binary` DLL is
   SAC-blocked so psycopg runs pure-Python impl + host libpq via
   `NV_PG_LIB_DIR` (bare `import psycopg` fails until `app.core.config` is
   imported — by design).
2. **Frontend `npm run build` currently blocked by Smart App Control**: SAC
   now rejects `@rolldown/binding-win32-x64-msvc/rolldown-binding…​.node`
   ("Application Control policy has blocked this file"). The binding file is
   unchanged since 2026-12-17 (Phase 2/3 builds succeeded); the frontend has
   **zero changes in Phase 4** and `eslint` still passes. Resolution needs a
   host-administration decision (reputation/allowlisting) — never worked around
   by disabling SAC.
3. **Frontend auth/inventory UI absent** — Phase 4 is backend-only; the SPA
   still has no login/inventory screens (Phase 6+).
4. **`/metrics` is public in dev** (`NV_METRICS_PUBLIC=true` default);
   production requires setting `false` + reverse-proxy auth (documented).
5. **Test artifacts in dev DB**: audit_logs 802 rows include rows created by
   test runs and smoke logins — harmless, append-only, <1% of DB size; a
   future maintenance task may purge revoked test tokens older than the
   refresh window.
6. **Refresh-token purge** only removes rows older than 7 days on login —
   long-idle dev databases accumulate revoked rows slowly (same as #5).
7. **CORS allowlist** is static per boot (`NV_CORS_ORIGINS`); changing it
   requires a restart (no dynamic origin store in v1).
8. **Windows server startup must use `python -m app.main`** (sets
   `loop="none"`); plain `uvicorn app.main:app` hits psycopg's
   ProactorEventLoop incompatibility on Windows — documented in code.
9. **Topology query budget** is asserted as ≤10 SELECTs in tests; the
   implementation uses 6. If the endpoint grows aggregates later, the test
   counter must be revisited.
10. TypeScript still pinned to 6.0.3; Windows selector-loop deprecation
    unchanged (see Phase 2 limitations).

## 10. Git history (local only, no remote)

| Commit | Contents |
|---|---|
| `abb6058` | Phase 1: six planning documents + `.gitignore` |
| Phase 2 (8 commits) | backend foundation · schema+migration+seed · tests · compose/db · doc corrections · frontend scaffold · status update |
| `7425104` | Auth dependencies: PyJWT + argon2-cffi, migration 0002 |
| `23757dd` | Authentication core: argon2id, HS256 JWT, rotating refresh cookies, machine-readable errors |
| `12f86f2` | User management and audit: CRUD, role-change revocation, last-admin lock, audit writer |
| `9ba6aa7` | App wiring: CORS allowlist, startup JWT validation, metrics restriction, demo accounts |
| `5005d7f` | Phase 3 tests: auth, RBAC matrix, user CRUD, login protection, seed invariants (61 green) |
| Phase 3 status (4 commits) | project status updates and corrections |
| `e063e8a` | Phase 4 §2: login window anchor, CAS refresh claim, audit append-only trigger (migration 0003), isolated test DB |
| `04b53b8` | Inventory services: locations, VLANs, subnets, devices, interfaces, links with strict validation |
| `c72d18e` | Topology endpoint + seven routers + seed expanded to 71 interfaces / 26 links |
| `09d116a` | Phase 4 tests: inventory CRUD, topology query budget, RBAC matrix, regressions (96 green) |
| `299a57d` | NETWORK_DESIGN.md rewrite: live inventory tables, conceptual-vs-implemented, PT 9.0.1 research |

## 11. Exact next action

> **Awaiting your review of the Phase 4 closeout report and approval to begin
> Phase 5** (telemetry, alerts, analytics per `ROADMAP.md`). Separately: a
> **Packet Tracer install decision** (PT 9.0.1, ~1.4 GB, NetAcad account
> required) is requested or declined on its own — Phase 5 will not start and
> PT will not be installed until you approve each.
