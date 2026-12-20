# NetVision — Project Status

**Last updated:** 2026-12-20 · **Author:** Mohit B (with disclosed AI assistance)

---

## 1. Current phase

**Phase 10 — Pre-publish audit + final correction pass — COMPLETE; awaiting the
user's explicit `GO PUSH` decision for the publishing step.** The audit (2026-12-20)
re-verified everything from live sources: full reachable Git-history + working-tree
secret scans **clean** (manual pattern suite; no scanner installed — 0 credential-class
findings, `.env` never tracked), `.gitignore` coverage checked, all 11 docs verified
(5/5 relative links resolve), backend **139/139**, frontend **41/41** + typecheck +
lint green, migration head `b7c4e91a02d6`, DB counts re-queried (27/71/26/13/16/912/25/837
+ 357 refresh tokens), all 4 NetVision containers healthy on loopback 8089/8001/5433/9091,
endpoints 200 through nginx and direct, `docker compose config` valid, storage
measured (C: 252 GB free; NetVision dir 335 MB; ~567 MB safely reclaimable later),
GitHub name `mohitashwin/netvision` **available** (404; profile exists), `git remote -v`
**empty**, no tags.

The **final correction pass** (2026-12-20, same day) then: fixed stale implementation
claims (REQUIREMENTS bcrypt → argon2id ×2; ROADMAP Phase 6 deliverables now state
Tailwind was dropped; `auth/models.py` comment bcrypt → argon2id); **redacted personal
local paths** from the 2 docs that contained them (working tree now path-free;
history still carries them from `abb6058`/`d1584bd` — rewrite requires separate
approval); hardened `.gitignore` (+`*.dump`, `*.sql`, `.pgpass`; `.env.example` still
tracked); investigated the one `test_engine_dedup_escalation_recovery` flake — **not
reproduced in 11 subsequent green full-suite runs** (including heavy parallel load)
+ 25 isolated + 5 module-context runs, all candidate mechanisms eliminated
(boundary crossing empirically benign; scheduler never runs under ASGITransport;
recovery window cannot starve in normal mode), assertions untouched; created a
**verified full-history backup bundle outside the repository** (fresh-clone check:
matching HEAD and commit count, `git fsck` clean) as the precondition for any
future history sanitization (plan prepared, **not executed**). Final verification
re-ran every gate: ruff ✓ · format ✓ · `mypy app` ✓ · alembic `b7c4e91a02d6 (head)`
+ `alembic check` no drift · pytest **139 passed** (72.3 s) · frontend **41/41** +
typecheck + lint + build ✓ · `docker compose config` ✓ · endpoints 200 ×5 ·
OpsSphere untouched (4 containers + `opssphere_pgdata` on 8088/9090) · working
tree clean · no remote · no tags. Phase 9 (documentation) was completed and
approved earlier this session: `README.md`, `docs/RUNBOOK.md`, `docs/ADRS.md`,
`docs/INTERVIEW_PREP.md`, `ARCHITECTURE.md` alignment, commits `c6753dd`…`4b50680`.

## 2. Completed tasks (Phase 1)

| # | Task | Evidence |
|---|---|---|
| 1 | Workspace verified: repository root (local path redacted) exists and is empty | `Get-Location` + directory listing 2026-12-17 |
| 2 | Read-only environment audit (OS, Python, Node, Docker, Git, PG, WSL, ports, disk, Packet Tracer) | §10 below |
| 3 | OpsSphere presence confirmed read-only; **no modification performed** | dir listing only; port 8088 not listening |
| 4 | Version compatibility research for Python 3.15 + FastAPI/Pydantic/SQLAlchemy, and frontend stack | sources dated 2026-12-17, ARCHITECTURE §12 |
| 5–10 | Six planning documents written (`REQUIREMENTS`, `ARCHITECTURE`, `DATABASE_DESIGN`, `NETWORK_DESIGN`, `ROADMAP`, `PROJECT_STATUS`) | files exist; commit `abb6058` |

## 3. Completed tasks (Phase 2, 2026-12-17)

| # | Task | Evidence |
|---|---|---|
| 1 | Git repo with `.gitignore`; local-only identity; **no remote** | `git log` (see §14) |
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
| 7 | Quality gates: ruff check ✓ · ruff format ✓ (65 files) · pytest **96 passed** ✓ · alembic check ✓ · pip check ✓ · eslint ✓; **mypy ✓ (49 files) earlier on the same final code**, then late in the session Smart App Control began blocking mypy's `librt` DLL and rolldown's `.node` (frontend build) — host-policy issue, never worked around (see §14.1–2) | run 2026-12-18 |
| 8 | `NETWORK_DESIGN.md` rewritten: Mermaid topology + location hierarchy, device/interface/access-port/link tables (71/26), VLAN/subnet tables matching DB row-for-row, **conceptual-vs-implemented** boundary table, PT 9.0.1 research | commit `299a57d` |
| 9 | Packet Tracer research (read-only, §9 of brief): PT **9.0.1** (25 Jul 2026), free via NetAcad account, Win 11/macOS 12/Ubuntu 22.04–24.04, 4 GB RAM + 1.4 GB disk; local machine meets requirements (Win 11 build 26300, 239 GB free) but **not installed** (no Program Files / uninstall entries); **no official stable telemetry-export API** — PT Extensions API is in-app scripting, community bridges unverified, IOS XE MDT docs apply to real devices only | NETWORK_DESIGN §14; **install awaits explicit approval** |
| 10 | Live smoke on `127.0.0.1:8001` (`python -m app.main`): `/healthz` 200 `{"status":"ok"}`; admin login 200 (token 248 chars); `devices total=27`; `interfaces=71 links=26 vlans=13 subnets=16 locations=10`; topology `nodes=27 edges=26`, `node0=d:1`, `edge0=l:1`; viewer `POST /devices` → **403 `INSUFFICIENT_ROLE`**; admin invalid CIDR `10.71.0.0/15` → **422 `VALIDATION_ERROR`** | captured responses 2026-12-18 |
| 11 | Six Phase 4 commits + status commit; **local only, no remote**; working tree clean | `git log` (§15) |

**Not done in Phase 4 (by design):** no telemetry/alerts/analytics engine
(Phase 5), no frontend UI changes, no Packet Tracer install, no GitHub push,
no OpsSphere change, no global packages, ₹0 spent.

## 6. Completed tasks (Phase 5, 2026-12-18)

| # | Task | Evidence |
|---|---|---|
| 1 | Migration `f0e1d2c3b4a5` (single head): `simulation_scenarios` — 6 legacy seed rows deleted, `scenario_type→mode` (CHECK `normal\|degraded\|link_failure\|recovery`), `params→parameters`, `status→is_active` (boolean via `USING`), `stopped_at→ended_at`, partial unique index `ux_simulation_scenarios_one_active`; `telemetry_samples` — `ts→recorded_at`, `cpu/memory/packet_loss→*_pct`, `interface_oper_status→interface_up` (boolean), `scenario_tag` dropped → `scenario_id` FK `ON DELETE SET NULL` + index, new `bandwidth_util_pct` 0–100 check, `interface_up requires interface` check; composite time-series indexes follow the renames; downgrade restores Phase 2 column shapes (legacy rows regenerated by seed) | `alembic upgrade/downgrade/upgrade` roundtrip; `alembic check` → `No new upgrade operations detected`; `alembic heads` → single `f0e1d2c3b4a5` |
| 2 | Models aligned to migration (renamed columns, new checks/indexes incl. partial unique active-scenario index); hourly-rollup docstring corrected | `app/modules/telemetry/models.py`; 0 drift |
| 3 | Deterministic generator `telemetry/generator.py`: 4 modes with fixed bounds (normal cpu 8–45/lat 2–15/loss ≤0.2; degraded 75–95/45–90/0.5–2; link_failure affected → `interface_up=false`, loss 6–12, lat 250–600, bw/util 0; recovery ≈ normal elevated); per-sample RNG keyed `seed\|mode\|device\|iface\|epoch` (order/count independent); device-level vs interface-level row shapes enforced by DB checks; `source:"synthetic"` on every row | unit tests `test_generator_*` (3) |
| 4 | REST APIs (hand-written, existing `{"error":…}` envelope): `GET /simulation/scenarios` (`inventory:read`, mode/is_active filters + pagination), `POST /simulation/scenarios/{id}/start` & `/{id}/stop` (`scenarios:run`), `POST /telemetry/generate` (ticks 1–10, optional mode override, active-scenario driven when omitted, epoch floored to fixed interval), `GET /telemetry/latest` (DISTINCT ON latest device-level row per device, page/device filter), `GET /telemetry/devices/{id}` & `/interfaces/{id}` (from/to/limit/interval grid); error codes `SCENARIO_NOT_FOUND` 404, `SCENARIO_ALREADY_ACTIVE` 409, `ACTIVE_SCENARIO_EXISTS` 409, `SCENARIO_NOT_ACTIVE` 409, `DEVICE_NOT_FOUND`/`INTERFACE_NOT_FOUND` 404, `to<from`/`ticks>10` 422 `VALIDATION_ERROR`; **no permission expansion** | routers wired in `main.py`, app version 0.5.0; live smoke §6 row 12 |
| 5 | Audit for mutating actions: `simulation.scenario_started`, `simulation.scenario_stopped`, `telemetry.generated` via the separate-session writer | dev DB rows (actor `operator`, outcome `SUCCESS`) |
| 6 | Config: `NV_TELEMETRY_INTERVAL_SECONDS` (default 60) and `NV_TELEMETRY_RETENTION_DAYS` (default 7), both ≥1 validated | `app/core/config.py` |
| 7 | Retention & rollup: `rollup_and_purge` aggregates raw samples older than the cutoff **hour** into hourly `telemetry_rollups` (7 metrics, `ON CONFLICT DO UPDATE`) then deletes them; never commits (caller-owned transaction) | `test_retention_rollup_and_purge` (purged=3, rollups count>0, min≤avg≤max, baseline survives) |
| 8 | Retry-safe ingest: bulk `INSERT … ON CONFLICT DO NOTHING` on `(device_id, interface_id, recorded_at)` NULLS NOT DISTINCT with `RETURNING` (psycopg reports −1 rowcount without it); `source` stripped before insert | `ingest.py`; exact-batch tests |
| 9 | Seed: 4 default scenarios (`S1 normal`…`S4 recovery`, seeds 2001–2004, `EXPECTED_COUNTS=4`) + deterministic baseline of **324 device-level rows** (27 devices × 12 marks at 2026-12-18T00:00Z+10 min) written only when `telemetry_samples` is empty; reported via `created`/`existing` (validations list unchanged); migration deleted the 6 legacy seed rows first | run 1: `created {simulation_scenarios:4, telemetry_samples:324}`; run 2: `created {}`, `existing telemetry_samples 324`, `all inventory invariants OK` |
| 10 | Tests: **111 total green** (96 Phase 4 + 15 new: generator determinism/bounds/link-failure transitions, exact batch + dedup, degraded values, active-scenario generation, RBAC matrix, start/stop + audit entries, latest pagination/filter, window/limit/interval, 404/422 envelope, retention rollup+purge) | `pytest -q` → `111 passed` 2026-12-18 |
| 11 | Quality gates: ruff check ✓ · ruff format ✓ (76 files) · **mypy ✓ (59 files)** · pytest 111 ✓ · `alembic heads` single ✓ · `alembic check` 0 drift ✓ · pip check ✓ (SAC did not block mypy this session) | run 2026-12-18, all exit 0 |
| 12 | Live smoke on `127.0.0.1:8001` (`python -m app.main`, responses captured): `/healthz` 200; scenarios (viewer) 200 `total=4`; start `#7` → 200 `is_active=true`; re-start → **409 `SCENARIO_ALREADY_ACTIVE`**; start `#8` while active → **409 `ACTIVE_SCENARIO_EXISTS`**; viewer start → **403 `INSUFFICIENT_ROLE`**; generate (active s1) → 200 `rows_written=98` (27+71) `scenario_id=7` `source=synthetic`; latest (viewer) → device rows with cpu/lat/loss + `source`; device series 00:00–00:50 → 6 baseline rows, `interval=3600` → only 00:00 & 01:00; `to<from` → **422**; unknown device → **404 `DEVICE_NOT_FOUND`**; link_failure `#9` + generate → `mode=link_failure`, interface series `interface_up=false` `loss=11.57` `latency=378.61` `bw=0`; stop → 200 `ended_at` set; re-stop → **409 `SCENARIO_NOT_ACTIVE`**; `ticks=11` → **422**; audit rows confirmed in DB | captured responses 2026-12-18 |
| 13 | Four Phase 5 code commits + status commit; **local only, no remote**; working tree clean | `git log` (§15) |

**Not done in Phase 5 (by design):** no alert evaluation engine/dedup/ack/
resolve/MTTR analytics (Phase 7), no frontend UI (Phase 6), no
scheduler-driven retention job (function is on-demand; scheduling Phase 7),
no Packet Tracer install, no GitHub push, no OpsSphere change, synthetic
telemetry only — zero real device connections.

## 7. Completed tasks (Phase 6, 2026-12-19)

| # | Task | Evidence |
|---|---|---|
| 1 | Dependency install (local npm, ₹0): `react-router-dom` 7.18, `@tanstack/react-query` 5.108, `recharts` 3.11, `@xyflow/react` 13.1, `vitest` 5.1 + Testing Library + jsdom. **SAC investigation (never disabled):** the `.node` native bindings of **both rolldown (vite 8) and rollup** are blocked — "An Application Control policy has blocked this file"; rolldown's WASM fallback is broken on this host (trivial files also fail `UNRESOLVED_ENTRY`); resolution: **vite downgraded 8 → 7.3.8** (esbuild pipeline, works) + `@vitejs/plugin-react` 6 → 5.2.0 (vite 7 peer) + **`@rollup/wasm-node@4.71.1` saved as devDependency** so vitest/build run without touching host policy | captured block errors; `npm run build` EXIT=0 |
| 2 | Typed API client `apiFetch`: success payloads typed; non-2xx parsed from `{"error":{code,message,details?,request_id?}}` → `ApiError(status, code, …)`; bearer token held in memory only; 401 dispatches `nv:unauthorized` for session clear | `src/api/client.ts`; `client.test.ts` (6) |
| 3 | Auth & shell: `AuthProvider` boots from the HttpOnly refresh cookie (`POST /auth/refresh`), login/logout, `ProtectedRoute`/`PublicOnlyRoute` with return-to redirect, sticky header with role chip, **role-aware nav (Simulation hidden for VIEWER)**; UI gating is UX only — server 403/409 surfaced via shared `ErrorPanel` | `auth.test.tsx` (6) |
| 4 | Dashboard `/dashboard`: KPI cards (total, online/offline/degraded, active scenario, latest sample time), prominent **Synthetic Simulation** badge, TanStack Query polling at 12 s (`refetchIntervalInBackground: false` → paused when tab hidden) + manual Refresh, four Recharts trend panels (latency, loss, CPU/memory, utilisation) with `aria-label` + visible first/last/min/max text summaries | `DashboardPage.test.tsx` (3) |
| 5 | Topology `/topology`: React Flow canvas over `d:`/`l:` nodes/edges, deterministic per-location grid layout (no layout lib), location-subtree filter via `?location_id=`, node-click drawer (status, IP, vendor/model, interface count, latest telemetry), status shown as **glyph + word + colour** (●/■/▲), edges labelled UP/DOWN/DEGRADED with dash patterns | `TopologyPage.test.tsx` (4) |
| 6 | Inventory `/inventory`: tabbed paginated + searchable + filterable tables for devices, interfaces, VLANs, subnets, links (server-side query params). Device detail `/devices/:id`: metadata card, `from`/`to`/`interval` window applied to `GET /telemetry/devices/{id}` (4 charts), per-interface series toggle via `GET /telemetry/interfaces/{id}`; device resolved from the list endpoint (no `GET /devices/{id}` exists — documented) | tsc/eslint/vitest + live smoke |
| 7 | Simulation `/simulation` (operator/admin only): scenario table with start/stop, single-active UX guard (Start disabled while another scenario runs), bounded generate form (ticks 1–10, optional mode override), inline feedback for **409 `SCENARIO_ALREADY_ACTIVE` / `ACTIVE_SCENARIO_EXISTS`** and 403; viewer sees disabled controls with role hint | `auth.test.tsx` |
| 8 | Testing & a11y: **25 frontend tests green** (envelope mapping 401/403/409/422, auth gating + role-aware UI, dashboard KPIs + badge, topology render/drawer, series transforms); focus-visible outlines, contrast-checked dark palette, non-colour-only status labels, aria roles on charts/tables/tabs/drawer | `npx vitest run` → `25 passed` |
| 9 | Quality gates: `tsc --noEmit` both projects ✓ · `eslint .` ✓ · `vitest run` **25/25** ✓ · `npm run build` **EXIT=0** (734 modules; 1 014 kB JS gzip 312 kB — >500 kB chunk warning noted) · backend regression `pytest -q` → **111 passed** (backend untouched this phase) | run 2026-12-19, all exit 0 |
| 10 | Live smoke (backend `:8001` + `vite` `:5174`): index 200; proxy `/healthz` 200; operator login via proxy 200 `NETWORK_OPERATOR`; scenarios `total=4`; topology `nodes=27 edges=26 locations=10`; viewer login + `POST scenarios/7/start` → **403 `INSUFFICIENT_ROLE`** envelope. Phase 6 added **0** telemetry samples (read-only + one denied write) — DB stays **520** = 324 Phase 5 baseline + 196 Phase 5 smoke | captured responses 2026-12-19 |
| 11 | Five Phase 6 code commits + status commit; **local only, no remote**; working tree clean | `git log` (§15) |

**Not done in Phase 6 (by design):** no backend/RBAC/API-contract changes
(zero backend edits), no alert/ack/MTTR UI (Phase 7), no Docker Compose
polish/Prometheus/GitHub Actions (Phase 8), no Tailwind (ROADMAP mentioned
it; the approved brief scoped to React + TS — styling is hand-written CSS),
no Packet Tracer install, no GitHub push, ₹0 spent.

## 8. Completed tasks (Phase 7, 2026-12-19)

| # | Task | Evidence |
|---|---|---|
| 1 | Migration `b7c4e91a02d6` (0005): `alert_events` gains `fingerprint` (backfilled `rule_id:scope_key`, NOT NULL), `interface_id` FK (SET NULL) + index, `acknowledged_at`/`recovered_at`/`last_value`/`message`, ack/recovered-after-opened checks, and the open-event uniqueness becomes partial unique `uq_alert_events_open_fingerprint (fingerprint) WHERE status='OPEN'`; roundtrip downgrade→upgrade + `alembic check` 0 drift; applied to dev DB | `alembic upgrade/downgrade/check` outputs |
| 2 | Alert schemas/service/router: rule CRUD with cross-field validation (scope↔metric↔ref, critical≥warning, window bounds) → 422; `GET /rules`=`analytics:read`, `GET /events`=`alerts:read` (filters status/severity/device_id/rule_id + paging), writes/ack/resolve=`alerts:write` (VIEWER → 403 `INSUFFICIENT_ROLE`); ack = OPEN→ACKNOWLEDGED only, resolve = non-RESOLVED→RESOLVED, violations → 409 `ALERT_NOT_OPEN` / `ALERT_ALREADY_RESOLVED`; audits `alert.rule_created/rule_updated/acknowledged/resolved` with secrets redacted | `app/modules/alerts/{schemas,service,router}.py` |
| 3 | Evaluation engine hooked into `POST /telemetry/generate` in the **same transaction**: strict GT/LT thresholds, `persistence_samples` inside `evaluation_window_seconds` to open, fingerprint dedup (repeat breaches update the active event — occurrence_count counts breaching runs, value_peak worst, last_value latest), severity escalation WARNING→CRITICAL (never de-escalates), auto-recovery after `recovery_window_seconds` of clean samples, disabled rules evaluated for recovery only; per-generate `EvalSummary` counters | `app/modules/alerts/engine.py`; live smoke: 2nd generate → occurrence_count 1→2, 0 duplicate rows for open targets |
| 4 | Analytics `GET /api/v1/analytics/overview?from&to` (required, 422 if inverted): availability % + explicit `coverage_pct` (gaps/null never zero-filled), bucketed latency/loss trends, top-10 interfaces by avg utilisation, flapping devices by opened events, MTTR = `AVG(COALESCE(resolved_at,recovered_at)-opened_at)` NULL at sample_size 0; every section carries a `basis` formula string echoed to the UI; bucket_seconds = max(interval, ceil(window/3600)*60) | `app/modules/analytics/{queries,schemas,router}.py`; live: 200 with all 5 sections, inverted window → 422 |
| 5 | `GET /api/v1/devices/{id}` (200/404 `DEVICE_NOT_FOUND`) + DeviceDetailPage switched from list-scan to the single-device endpoint; app version 0.6.0; routers wired in `main.py` | `inventory/{devices,routers}.py`; live: `device/1 → 200 HQ-R1` |
| 6 | Backend tests **+17** (128 green): rule validation/409 conflicts, RBAC matrix (viewer 403 / operator 201 / admin), dedup→escalation→recovery flow with pre-inserted exact-value samples, persistence gate, ack flow + audit rows, LT/interface-scope rule, disabled-rule gate, event filters/pagination, analytics formulas (20% coverage baseline, 0/50/100% availability evidence, MTTR 900.0 s + flapping), empty-window nulls, audit/structlog secret-redaction scans | `tests/test_phase7_{alerts,analytics,hardening}.py` |
| 7 | Frontend: `api/types.ts` + hooks (rules/events/ack/resolve/patch/overview/useDevice), `/alerts` page (event filters, ack/resolve with 409 ErrorPanel hint, rule enable/disable, viewer sees read-only), `/analytics` page (window form + presets, KPI row, availability/trends/top/flapping/MTTR sections with `basis` notes, null MTTR → `—` + note), nav links, StatusLabel extended for alert vocabulary | `AlertsPage.tsx`, `AnalyticsPage.tsx` |
| 8 | Frontend tests **+9** (34 green): viewer hides all mutation controls, operator ack POST + list invalidation, 409 `ALERT_NOT_OPEN` rendered in ErrorPanel, resolve flow, null MTTR renders `—` never 0, availability `(no evidence)` never `0%`, basis strings echoed, trend text alternatives, Synthetic badge | `AlertsPage.test.tsx` (5), `AnalyticsPage.test.tsx` (4) |
| 9 | Quality gates: backend `pytest -q` **128 passed** · ruff check/format ✓ · mypy 0 errors (66 files) · `alembic check` 0 drift · `pip check` clean; frontend `tsc` both projects ✓ · `eslint` ✓ · `vitest run` **34/34** · `npm run build` EXIT=0 | run 2026-12-19, all exit 0 |
| 10 | Live smoke (`:8001`): viewer `POST /alerts/rules` → **403 INSUFFICIENT_ROLE**; operator rule create → 201; degraded generate ×2 → 25 events with dedup (occurrence 1→2, no dup rows); ack 200 → dup ack **409 ALERT_NOT_OPEN** → resolve 200 → dup resolve **409 ALERT_ALREADY_RESOLVED**; overview 200 (27 availability items, MTTR 1109.42 s n=1) · inverted window **422** · `GET /devices/1` 200 · viewer events 200 · rule disabled via PATCH 200 | captured responses 2026-12-19 |
| 11 | Phase 7 commits (backend engine/API · backend tests · frontend · status) — **local only, no remote**; working tree clean | `git log` (§15) |

**Not done in Phase 7 (by design):** no Docker Compose polish / Prometheus /
GitHub Actions (Phase 8), no Packet Tracer install, no GitHub push, ₹0 spent,
no alert-rule create UI (API + toggle only), no scheduler — evaluation runs
inline with generate (ADR-016).

## 9. Completed tasks (Phase 8, 2026-12-19)

| # | Task | Evidence |
|---|---|---|
| 1 | `config.py`: `scheduler_enabled` (default **false**), `scheduler_interval_seconds` (60), `bind_host`/`bind_port` (127.0.0.1:8001, in `_port_range`), `_as_bool()`, and a `get_settings()` alias that honours `SIMULATION_SCHEDULER_ENABLED` when `NV_SCHEDULER_ENABLED` is unset (NV_ wins; no env mutation) | `app/core/config.py`; 5 scheduler tests |
| 2 | Shared metrics module `app/core/metrics.py`: `HTTP_REQUESTS` counter + `HTTP_LATENCY` histogram (labels `method`,`route`,`status_code` — route **templates**, `unmatched` fallback, bounded cardinality documented), `TELEMETRY_SAMPLES_GENERATED`, `ALERTS_OPEN` (severity), `ACTIVE_SCENARIO`, `DB_HEALTH`, `SCHEDULER_RUNS`; internal-to-network exposure documented (no secrets/PII) | `app/core/metrics.py` |
| 3 | Middleware merged: `RequestIDMiddleware` = metrics + structured access log (`logger.info("http_request", method=, path=route template, status_code=, duration_ms=, request_id=)`) in one place; inline Counter/Histogram removed from `main.py` | `app/core/middleware.py`, `app/main.py` |
| 4 | Structured logging redaction: recursive `_redact()` over keys containing password/token/secret/cookie/authorization/api_key/credential → `"[REDACTED]"`, installed as a structlog processor in **all** environments (before renderer, after `format_exc_info`) | `app/core/logging.py`; tests assert `hunter2`/`k-123` never appear, `REDACTED` does |
| 5 | `/metrics` domain gauges refreshed per scrape in one transaction (`refresh_domain_metrics()`): open alerts by severity, active scenario (clear+set), `DB_HEALTH` 1/0 — refresh failure degrades to `DB_HEALTH 0`, never 500s the scrape; telemetry generate increments `TELEMETRY_SAMPLES_GENERATED` post-commit | `modules/health/router.py`, `modules/telemetry/router.py` |
| 6 | Env-gated scheduler (`app/core/scheduler.py`): sleeps `scheduler_interval_seconds` → own session → `alerts.engine.evaluate` → commit → `SCHEDULER_RUNS.inc()` + JSON `scheduler_evaluation` log; starts/cancels via `app.state.scheduler_task` in the FastAPI lifespan (`contextlib.suppress(CancelledError)`); generates no telemetry; **default OFF** — tests never run it (no env mutation; lifespan tests use `app.router.lifespan_context`) | `app/core/scheduler.py`, `app/main.py`; live stack: 3 evaluations observed |
| 7 | Compose stack `name: netvision`: `db` (PG17, `netvision_pgdata`), `backend` (python:3.15-slim, non-root `nvapp`, `alembic upgrade head && exec python -m app.main`, python-urllib healthcheck, `NV_ENVIRONMENT=production`, `NV_SCHEDULER_ENABLED=true`, `NV_BIND_HOST=0.0.0.0`), `frontend` (node:24-alpine build → `nginxinc/nginx-unprivileged:1.27-alpine`, healthcheck on `/healthz`), `prometheus` (`prom/prometheus:v2.55.1`, `netvision_prometheus`); `depends_on: condition: service_healthy` chains db→backend→frontend | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`; `docker compose config` OK |
| 8 | Nginx SPA proxy (`deploy/nginx/default.conf`): loopback `127.0.0.1:8089→8080`, variable `proxy_pass` via Docker DNS resolver for `/api/`, `/healthz`, `/readyz`, `/metrics` (forwards `X-Request-ID`), SPA `try_files`, immutable `/assets/` caching; Prometheus scrapes `backend:8001` every 15 s | `infra/prometheus/prometheus.yml`; live: target `health=up` |
| 9 | Port/volume isolation from OpsSphere: frontend **8089** (8088 is OpsSphere UI), backend **8001**, db **5433**, Prometheus **9091** (9090 is OpsSphere) — all loopback-bound; dev server stopped before the stack claimed 8001; old `netvision-postgres-1` container removed **without touching the volume**, renamed `netvision-db-1` (data intact: 912 samples, 25 events, readyz 200) | `docker ps`, `docker volume ls`, §12 |
| 10 | `.github/workflows/ci.yml` **local only, never pushed** (repo has no remote): backend job (PG17 service, ruff check+format, mypy, role provisioning via `01_roles.sh`, `alembic upgrade head` + `alembic check`, pytest), frontend job (typecheck/lint/test/build), docker job (`docker compose config --quiet` + build with dummy interpolation env); YAML validated with PyYAML | `.github/workflows/ci.yml` |
| 11 | Tests **+11 → 139 green**: `test_phase8_observability.py` (6: domain gauges, route templates + unmatched fallback, no secrets in metrics output, access-log fields via `structlog.testing.capture_logs`, `redact_sensitive` unit, configured-pipeline redaction) + `test_phase8_scheduler.py` (5: defaults, NV_ toggle, alias toggle, lifespan starts/cancels, lifespan skips when disabled); fixed pre-existing **test-leak flakiness** (Phase 5 generators leaked breaching rows into Phase 7's 3600 s window → `_purge_recorded_range` teardown + `_purge_epochs` horizon purge) | `pytest -q` → **139 passed** (twice) |
| 12 | Docs: ARCHITECTURE §6.2 optional-ticker bullet + §6.3 7-step flow documenting the **ACKNOWLEDGED-in-place invariant** (partial unique `uq_alert_events_open_fingerprint (fingerprint) WHERE status='OPEN'`; ack updates in place so no duplicate open row; escalation W→C never de-escalates; RESOLVED/RECOVERED terminal → new event on later breach; 409 codes); `.env.example` Phase 8 section (bind/scheduler/metrics/port) | `ARCHITECTURE.md`, `.env.example` |
| 13 | Quality gates: backend `pytest -q` **139 passed** · ruff check/format ✓ · mypy 0 errors (68 files) · `alembic check` 0 drift · `pip check` clean; frontend `tsc` ✓ · `eslint` ✓ · `vitest run` **34/34** · `npm run build` EXIT=0; `docker compose config` OK; `prometheus.yml` + `ci.yml` YAML OK | run 2026-12-19, all exit 0 |
| 14 | Live smoke (stack): backend JSON logs show `scheduler_task_started`/`scheduler_started` (interval 60) + access logs with all required fields; `/healthz` 200, `/readyz` 200, `/metrics` 200 (route labels + `netvision_db_health 1` + `netvision_alerts_open{severity="WARNING"} 24` + histogram buckets by `status_code`), Prometheus `job=netvision-backend health=up`, nginx SPA deep-link `/alerts` → 200 text/html, **login through nginx → `/me` 200**, scheduler `netvision_scheduler_runs_total 3` with JSON `scheduler_evaluation` rows, `alembic current` = `b7c4e91a02d6 (head)` in container, zero secret-shaped words in container logs | captured outputs 2026-12-19 |
| 15 | Phase 8 commits (backend observability+scheduler · stack/infra/CI · status) — **local only, no remote**; no migration changes (head unchanged) | `git log` (§15) |

**Not done in Phase 8 (by design):** no GitHub push, no Grafana (ADR-010),
no Packet Tracer, no code-splitting of the 1 MB bundle (still deferred), no
alert-rule create UI, ₹0 spent.

## 10. Completed tasks (Phase 9, 2026-12-20)

| # | Task | Evidence |
|---|---|---|
| 1 | Checkpoint commit of the Dashboard UI Audit & Polish pass (2×2 chart grid, Open-alerts KPI linked to `/alerts` with warning/critical split, epoch-sorted + date-prefixed axis labels across midnight, `%` glued in chart summaries, `No active scenario` copy, dashed warn/crit `ReferenceLine`s with text labels, All/1h/6h/24h window selector wired to `from`, `live · 12 s · updated` indicator, single navbar badge + `Layout.test`) | `c6753dd` (7 files, +390/−25) |
| 2 | `README.md` — recruiter/engineer showcase: synthetic-telemetry banner, key capabilities, mermaid architecture (React→nginx→FastAPI→PostgreSQL 17 + Prometheus), exact version table (pip/npm/`docker --version` verified), Compose quickstart (8089/8001/5433/9091) + local dev quickstart (`python -m app.main` + Vite), RBAC permission matrix (all 12 permissions × 3 roles, zero secrets), `docs/screenshots/` manual-capture checklist (9 named files, **no image files invented**), security & production/TLS gap notes, gates summary (139/41) | `README.md`; `3ce31c1` |
| 3 | `docs/RUNBOOK.md` — start/stop/status (`compose ps`, safe `stop`/`down` without `-v`), healthchecks (`/healthz` `/readyz` `/metrics` + Prometheus target query), metric interpretation (fixed histogram buckets, route-template cardinality firewall, scrape-time gauge refresh), `pg_dump`/`pg_restore` backup/restore, migration commands with applied-migration + `down -v` warnings, troubleshooting table (DB-not-ready, 409 `ACTIVE_SCENARIO_EXISTS`/`ALERT_NOT_OPEN`, 403 `INSUFFICIENT_ROLE`, Windows `ProactorEventLoop`, SAC `vite 7.3.8 + @rollup/wasm-node`, 5-fail/15-min lockout, refresh-reuse 401, port conflicts), single-worker scheduler notes, ACKNOWLEDGED-in-place lifecycle, pre-demo checklist | `docs/RUNBOOK.md`; `23a2e70` |
| 4 | `docs/ADRS.md` — canonical register ADR-001…017: summary table + one record each (context/decision/consequences) covering modular monolith, locked pins, in-process engine, **TanStack Query polling (no WebSockets)**, service interface, **7 d raw + 90 d hourly rollups**, React Flow/Recharts, PG17, **synthetic boundary (PT offline)**, no-Grafana (revisited Phase 8), scheduler protection as shipped, **argon2id + memory access token + CAS refresh/reuse detection**, append-only audit trigger, **deterministic per-sample RNG keying**, SAC-safe toolchain, **partial unique dedup + ACKNOWLEDGED-in-place + honest NULLs**, **route-template labels + recursive redaction + env-gated scheduler** | `docs/ADRS.md`; `23a2e70` |
| 5 | `docs/INTERVIEW_PREP.md` — 3-minute demo script (Dashboard 2×2/KPIs → Topology → simulation trigger → alert dedup/ack/resolve with 409s → analytics honest NULLs → Prometheus targets/`netvision_*`), **12 Q&As** (routers vs switches, VLANs/subnet, latency vs loss vs bandwidth, CAS refresh flow, append-only trigger, RNG keying, partial-index dedup, `coverage_pct` NULLs, cardinality firewall, SAC workarounds, modular monolith, polling vs SSE), v2 talking points (TLS/proxy hardening, leader-elected scheduler worker, read-only SNMP/NETCONF adapter) | `docs/INTERVIEW_PREP.md`; `23a2e70` |
| 6 | `ARCHITECTURE.md` alignment with the shipped system: header → Phase 9 status; diagram drops Tailwind/`netvision_db`/stale labels; §4 frontend tree → actual `src/{api,auth,components,pages,lib,test}`; §5 refresh-cookie/CAS wording; §6.1 bcrypt → **argon2id** + per-request role re-read; §6.2 generation is on-demand + retention in-transaction + Phase 8 ticker; §7 polling → **12 s**; §8 single Compose file, `prom/prometheus:v2.55.1`, loopback ports, non-root; §9 shipped metric names + access-log fields + redaction; §10 full ADR-001…017 summary with corrected statuses; §12 version baseline re-verified 2026-12-20 | `fc7591a` (+112/−78) |
| 7 | **Discrepancies fixed while aligning docs:** `bcrypt`→`argon2id` (§6.1); Tailwind references removed (none exists); Vite `8.4.4`→`7.3.8`; lockfile count `46`→**51** packages; polling `5 s/15 s`→**12 s**; phantom `docker-compose.dev.yml` removed; `prometheus:latest`→`v2.55.1`; `netvision_db`→volume `netvision_pgdata`; ADR-010 status → "revisited Phase 8, still no"; ADR-011 status → shipped-as-single-task; ADR-012…017 added to §10 | `fc7591a` diff |
| 8 | **All numbers re-verified 2026-12-20 before writing:** backend `pytest -q` **139 passed** (fresh run, 140.68 s) · frontend `vitest run` **41 passed** · DB: **27 devices, 71 interfaces, 26 links, 13 VLANs, 16 subnets, 10 locations, 3 roles, 3 users, 4 scenarios, 912 samples, 0 rollups, 25 alert events, 1 rule, 837 audit rows, 10 MB** · migration head `b7c4e91a02d6` · volumes `netvision_pgdata` + `netvision_prometheus` · 4 containers up (backend/db healthy) · ports 8089/8001/5433/9091 · versions via `pip list`/`npm ls`/`docker --version`/`node --version` | captured 2026-12-20 (§12) |
| 9 | Phase 9 commits (checkpoint polish · README · docs pack · architecture · status) — **local only, no remote**; no backend/migration/config changes in Phase 9 | `git log` (§15) |

**Not done in Phase 9 (by design):** no `docs/screenshots/*.png` (checklist
only — screenshots must be captured manually from real runs, never invented);
no `docs/API.md` / `docs/PROJECT_WALKTHROUGH.md` / `docs/RESUME_POINTS.md`
(these appear in `ROADMAP.md` Phase 9 but were **not** in the approved Phase 9
brief — deferred pending your call); no GitHub push; no Packet Tracer; ₹0 spent.

## 11. Pending tasks

| Task | Phase | Blocked on |
|---|---|---|
| **`GO PUSH` decision** after reviewing the Phase 10 pre-publish audit report → publishing step (create repo, remote, push, `v1.0.0` tag) | 10 gate | **User's explicit `GO PUSH`** |
| Install Packet Tracer 9.0.1 + build `.pkt` lab (optional artifact) | 4 optional | **Separate explicit user approval** (never implied) |
| Alert-rule create/edit UI (API exists; page lists + toggles only) | 7 deferred | optional backlog |
| GitHub publishing & storage cleanup | 10 | sequential phase approval |

## 12. Architecture decisions (recorded)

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
level.** **ADR-014 telemetry simulation design (Phase 5): all telemetry is
synthetic and generated in-process — deterministic per-sample RNG keyed
`seed|mode|device|interface|epoch` so values never depend on generation
order; one scenario active at a time (partial unique index) with explicit
409 `ACTIVE_SCENARIO_EXISTS` instead of silent auto-stop; raw retention +
hourly rollup runs on demand inside the caller's transaction (no scheduler
until Phase 7); `source:"synthetic"` carried in API payloads, never stored.**
**ADR-015 frontend design (Phase 6): session = HttpOnly refresh cookie +
in-memory access token (never localStorage); TanStack Query with per-resource
keys and polling that pauses when the tab is hidden; role-based UI gating is
UX only — the API stays authoritative and 403/409 envelopes render in a
shared inline ErrorPanel; topology uses a deterministic location-grid layout
(no layout engine); status indicators are glyph + word + colour (never colour
alone); SAC-safe toolchain = vite 7/esbuild + saved `@rollup/wasm-node`
fallback (native rolldown/rollup `.node` files are blocked by host policy and
were never bypassed).**
**ADR-016 alerting & analytics design (Phase 7): threshold rules are plain
rows (Phase 1 vocabulary kept — uppercase severity/status, `comparator`,
`enabled`); evaluation runs inline inside the caller's `POST /telemetry/generate`
transaction (samples + alerts atomic; no scheduler until Phase 8); open-event
uniqueness is a partial unique index on `fingerprint = rule_id:scope_key` so
repeat breaches update the active event (occurrence_count = breaching runs)
instead of inserting duplicates; severity escalates WARNING→CRITICAL but never
de-escalates; recovery requires a full clean `recovery_window_seconds`; ack is
OPEN→ACKNOWLEDGED and resolve non-RESOLVED→RESOLVED with 409 otherwise;
analytics is one read-only overview whose gaps are reported as `coverage_pct`
with NULL availability (never silent zero) and NULL MTTR at sample_size 0;
every section echoes its SQL formula in `basis`.**

## 13. Environment status (updated 2026-12-20, Phase 9)

| Item | Observed value |
|---|---|
| Python / venv | 3.15.2 in `.venv`; **51 locked packages**; `pip check` clean |
| Key versions | PyJWT 2.15.1 · argon2-cffi 25.1.0 · FastAPI 0.168.1 · SQLAlchemy 2.1.10 · psycopg 3.3.10 · pydantic 2.14.4 · alembic 1.20.1 · pytest 9.2.0 · ruff 0.17.7 · uvicorn 0.58.0 · httpx 0.29.0 |
| Frontend stack | React 19.3.1 · TypeScript 6.0.3 · react-router-dom 7.18 · @tanstack/react-query 5.108 · Recharts 3.11 · @xyflow/react 13.1 · **vite 7.3.8** (downgraded from 8 — SAC blocks rolldown) · @vitejs/plugin-react 5.2 · vitest 5.1 + Testing Library + jsdom · eslint 10 · **`@rollup/wasm-node` 4.71.1** saved (SAC blocks rollup native) |
| Migrations | `d37033012fbc` (0001) → `063e8a2ce555` (0002) → `b7e4f0a91c23` (0003) → `f0e1d2c3b4a5` (0004 telemetry/scenario) → `b7c4e91a02d6` (0005 alert event fields/fingerprint) = head; single head; `alembic check` 0 drift |
| Docker Desktop | Compose project `netvision` running: `netvision-db-1` (healthy; renamed from `netvision-postgres-1`, volume preserved), `netvision-backend-1` (healthy, `alembic current` = head), `netvision-frontend-1`, `netvision-prometheus-1`; volumes `netvision_pgdata` + `netvision_prometheus` |
| Database | `netvision` (in container): 27 devices, **71 interfaces**, 26 links, 13 VLANs, 16 subnets, 10 locations, 3 roles, 3 users, **4 simulation scenarios** (0 active), **912 telemetry samples**, **25 alert events + 1 disabled smoke rule**, audit_logs **837 rows** (append-only trigger active); DB size **10 MB** — counts re-queried 2026-12-20 |
| Test database | `netvision_test` created/dropped per pytest session by conftest; migration head + full seed per run; **139 backend tests** green against it (fresh run 2026-12-20, 140.68 s); **41 frontend tests** (vitest/jsdom, mocked fetch) green |
| Documentation | Phase 9 set (all 2026-12-20): `README.md` · `docs/RUNBOOK.md` · `docs/ADRS.md` (ADR-001…017) · `docs/INTERVIEW_PREP.md` · `ARCHITECTURE.md` aligned; **no screenshot images** (manual checklist in README); secret scan over `*.md` clean |
| Ports | Compose (all loopback): frontend **8089** (nginx SPA + API proxy), backend **8001**, db **5433**, Prometheus **9091** (9090 = OpsSphere); vite dev **5174** (`python -m app.main` still required on Windows: uvicorn's default loop breaks psycopg) |
| CI | `.github/workflows/ci.yml` — backend (PG17 service, ruff/mypy/alembic/pytest) · frontend (typecheck/lint/test/build) · docker (`compose config` + build); **local only, never pushed** (repo has no remote); YAML validated with PyYAML |
| Git | local repo only, **no remote** (see §15 for history); identity `Mohit B <196936922+mohitashwin@users.noreply.github.com>` |
| Secrets | `NV_JWT_SECRET` (64 hex) + `NV_DEMO_USER_PASSWORD` (36 hex) + `NV_SUPERUSER_PASSWORD` in gitignored `.env`; `.env.example` has CHANGE_ME placeholders only |
| OpsSphere | untouched; Packet Tracer still not installed (research only) |

## 14. Known limitations (Phase 4–9)

1. **Smart App Control enforced** (host-level, never disabled): PyJWT and
   argon2-cffi installed from official pure wheels; `psycopg-binary` DLL is
   SAC-blocked so psycopg runs pure-Python impl + host libpq via
   `NV_PG_LIB_DIR` (bare `import psycopg` fails until `app.core.config` is
   imported — by design).
2. **Native JS bundler bindings are SAC-blocked — worked around with official
   WASM/alternative toolchains, never by disabling SAC**: Phase 4 recorded
   rolldown's `.node` block; Phase 6 confirmed the same block for rollup's
   `.node` ("An Application Control policy has blocked this file") and that
   rolldown's WASM fallback cannot resolve files on this host. Fixes: **vite
   downgraded 8 → 7.3.8** (esbuild pipeline works) and **`@rollup/wasm-node`
   saved as a devDependency** (rollup auto-falls-back to it). A fresh
   `npm ci`/`npm install` on this host therefore needs no extra steps, but
   removing those two packages would re-break `vitest`/`build`.
3. **Frontend is read/write-UX only**: viewer-role gating hides or disables
   mutation controls, but every enforcement point is the API (403/409
   envelopes are surfaced verbatim); no offline mutation queue or optimistic
   writes exist.
4. **`/metrics` is not authenticated** (`NV_METRICS_PUBLIC=true` default,
   including the Compose stack for Prometheus); host ports are loopback-only
   and the metric body carries no secrets/PII, but production still requires
   `false` + reverse-proxy auth (documented in `.env.example`).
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
11. **Rollup/retention is still on-demand only** (`rollup_and_purge` runs
    inside a caller-owned transaction). The Phase 8 scheduler exists but is
    **env-gated OFF by default** (`NV_SCHEDULER_ENABLED=false`) — only the
    Compose stack sets `true`; a dev server therefore still evaluates alerts
    only inside `POST /telemetry/generate`. ADR-011's `pg_try_advisory_lock`
    is not implemented (single backend replica by design).
12. **At most one scenario may be active** (partial unique index): starting
    another returns 409 `ACTIVE_SCENARIO_EXISTS` instead of silently stopping
    the previous one — explicit operator control, by design.
13. **Scenario ids in the existing dev DB start at 7** (migration 0004
    deleted the 6 legacy seed rows without resetting the identity
    sequence); fresh databases/tests get ids 1–4. Tests use fixed ids that
    are valid on fresh databases only.
14. **Generate timestamps follow wall-clock time** floored to the fixed
    interval, so repeated generates inside the same interval deduplicate to
    0 new rows (`ON CONFLICT DO NOTHING`) — by design for retry safety;
    `rows_written` reports what was actually inserted.
15. **No Tailwind in the frontend** — `ROADMAP.md` mentioned it, but the
    approved Phase 6 brief scoped to React + TS; styling is hand-written CSS
    (`src/index.css` design system). Revisit only if a later phase asks for it.
16. **Production bundle is one 1 029 kB chunk** (gzip 315 kB) — vite's
    >500 kB warning stands; code-splitting/`manualChunks` remains deferred
    (Phase 8 delivered the nginx container, not bundle surgery).
17. **Vite dev server binds `::1` on this host** — open
    `http://localhost:5174` (not `http://127.0.0.1:5174`); the API proxy
    targets `127.0.0.1:8001` and works either way.
18. **Device detail uses `GET /devices/{id}`** (added in Phase 7; 404 renders
    in ErrorPanel). Frontend tests mock `fetch` directly (no MSW) and assert
    DOM/roles, not React Flow's SVG geometry (jsdom has no layout engine).
19. **Alert events change on generate or on a scheduler tick** — the engine
    runs inside `POST /telemetry/generate` and, when `NV_SCHEDULER_ENABLED`
    is on (Compose stack only, 60 s interval), from the background task; with
    the scheduler off there is still no clock-driven recovery between
    generates. Retries/overlaps are safe: evaluation is idempotent against
    the partial unique open-event index.
20. **The alerts UI lists rules and toggles `enabled` only** — creating or
    editing rule thresholds is API-only for now (deferred backlog item).
21. **`occurrence_count` counts breaching evaluation runs**, not distinct
    samples: one generate pass adds at most +1 per target, and a generate
    whose samples all fall outside the evaluation window opens nothing.
22. **The scheduler is a single asyncio task inside the backend container**
    (started in the FastAPI lifespan, cancelled on shutdown) — no distributed
    lock, no multi-replica support; running two backends against one database
    would double-evaluate (mitigated today by the single `backend` service).
23. **CI is a local artefact**: `.github/workflows/ci.yml` is never executed
    by GitHub (the repo has no remote) and is only YAML-validated locally;
    the `docker` job builds images but does not run the stack.
24. **`alembic upgrade head` on backend startup is non-destructive only in
    practice** — it applies forward migrations on every boot (idempotent at
    head); a breaking migration would need manual intervention, and the
    `netvision_pgdata` volume must never be dropped casually.

## 15. Git history (local only, no remote)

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
| `5a372e5` | Project status update for Phase 4 completion |
| `4fbd300` | Phase 5 schema: telemetry/scenario column alignment, single-active index, interval/retention settings (migration 0004) |
| `de08c2c` | Phase 5 telemetry: deterministic 4-mode generator, scenario lifecycle APIs, read APIs, retention/rollup, audit |
| `2fa3acc` | Phase 5 seed: four default scenarios and 324-row deterministic telemetry baseline |
| `6b82c6b` | Phase 5 tests: generator determinism/bounds, scenario RBAC and audit, windowing, retention rollup (111 green) |
| `26b8238` | Project status update for Phase 5 completion |
| `3b592e0` | Phase 6 tooling: UI/test dependencies, Vitest setup, vite 7 config with esbuild path (SAC blocks rolldown) |
| `f8d7847` | Phase 6 foundation: typed API client with error envelope, in-memory session auth, shared UI components |
| `04c3f59` | Phase 6 app: dashboard KPIs/charts, React Flow topology, inventory tables, device telemetry, simulation controls |
| `3d57f3f` | Phase 6 test helpers: jsdom setup with ResizeObserver stubs, API fixtures, fetch mock |
| `f5535e8` | Phase 6 tooling: save `@rollup/wasm-node` fallback so vitest runs on SAC-blocked hosts |
| `875a30d` | Project status update for Phase 6 completion: task evidence, SAC toolchain decisions, environment, limitations, git history and approval gates |
| `0d3f1f8` | Phase 7 backend: threshold alert engine with fingerprint dedup, ack/resolve 409 transitions, analytics overview, GET /devices/{id} (migration 0005) |
| `88d05ee` | Phase 7 tests: engine dedup/escalation/recovery, transition 409s, analytics formulas and nulls, RBAC matrix, secret redaction (128 green) |
| `175a44f` | Phase 7 frontend: /alerts and /analytics pages with viewer gating, 409 ErrorPanel, null-MTTR handling; device detail on GET /devices/{id} (34 tests) |
| Phase 7 status | Project status update for Phase 7 completion |
| `14d0138` | Phase 8 backend observability: shared Prometheus metrics (route/status_code labels, domain gauges), structured access log with request_id, secret redaction processor, env-gated scheduler with lifespan; ACKNOWLEDGED invariant documented; Phase 5/7 test leak hardening (139 green) |
| `9826279` | Phase 8 stack: Compose db/backend/frontend/prometheus with healthchecks and alembic-on-startup, non-root backend and unprivileged nginx proxy, Prometheus scrape config, local-only CI workflow (127.0.0.1 ports: 8089/8001/5433/9091) |
| `2e93fad` | Project status update for Phase 8 completion: task evidence, environment (4 containers, 139 tests), limitations, git history and approval gates |
| `c6753dd` | feat(frontend): polish dashboard KPIs, 2x2 grid, timestamps, and alert reference lines (checkpoint, start of Phase 9) |
| `3ce31c1` | docs: showcase README — synthetic banner, mermaid architecture, verified versions, Compose + dev quickstarts, RBAC matrix, screenshot checklist, security notes |
| `23a2e70` | docs: RUNBOOK (healthchecks/backup/troubleshooting/invariants) + canonical ADR register ADR-001…017 + INTERVIEW_PREP (demo script, 12 Q&As, v2 roadmap) |
| `fc7591a` | docs: align ARCHITECTURE with shipped system (argon2id, actual frontend tree, 12 s polling, single Compose file, shipped metric names, ADR-001…017 summary, verified 2026-12-20 versions) |
| Phase 9 status | Project status update for Phase 9 completion |
| `4b50680` | docs: correct permission count to 12 in Phase 9 README evidence row |
| `917741f` | Project status update for Phase 10 pre-publish audit: clean history/tree scans, verified counts, storage and GitHub readiness |
| `287eab0` | docs: correct stale implementation claims — argon2id not bcrypt (REQUIREMENTS, auth models comment), Tailwind dropped from ROADMAP Phase 6 deliverables, redact personal local paths |
| `752efe0` | chore: gitignore database dump artifacts (`*.dump`, `*.sql`) and `.pgpass` |
| Phase 10 correction status | Project status update for the final correction pass (this commit) |

## 16. Exact next action

> **Phase 10 read-only pre-publish audit is COMPLETE (2026-12-20). Awaiting
> your explicit `GO PUSH`** to perform the publishing step (create
> `mohitashwin/netvision` public repo, add remote, push `main`, tag
> `v1.0.0`). Nothing has been pushed; `git remote -v` is empty; no tags exist.
>
> **Pre-publish checklist status:**
> 1. **Secret scan — DONE (2026-12-20):** full reachable history + working
>    tree scanned for demo password, JWTs, 40+ hex, `Bearer …`, PEM headers,
>    AWS/GitHub/Slack tokens, literal password assignments — **0 credential
>    findings**; `.env` never tracked; personal local-path mentions found in
>    2 docs **redacted in the working tree** (correction pass); history still
>    carries them (`abb6058`, `d1584bd`) — rewrite requires separate approval.
> 2. **Final clean diff — DONE:** `git status` clean; caches/`dist`/
>    `node_modules`/`.env` all gitignored.
> 3. **Manual screenshots — OPEN:** capture the 9 files in the README
>    checklist into `docs/screenshots/` from real runs (never invented).
> 4. **Publishing — BLOCKED on `GO PUSH`:** exact commands prepared in the
>    Phase 10 report; prohibited until you say `GO PUSH`.
> 5. **Final green bar — DONE:** 139 backend / 41 frontend / typecheck /
>    lint / `docker compose config` all pass (2026-12-20, re-verified after
>    the correction pass).
> 6. **History sanitization + backup — PREPARED, NOT EXECUTED:** complete
>    `git bundle --all` backup outside the repository (fresh-clone verified:
>    HEAD + commit-count match, `git fsck` clean); the rewrite plan is
>    documented in the correction report — both await separate approval.
>    The working tree is already path-free either way.
>
> Deferred documentation (unchanged): `docs/API.md`,
> `docs/PROJECT_WALKTHROUGH.md`, `docs/RESUME_POINTS.md` — recorded in §10,
> not created during this audit.
>
> Scope reminders carried forward: a **Packet Tracer install decision**
> (PT 9.0.1, ~1.4 GB, NetAcad account required) is requested or declined on
> its own — PT will not be installed until you approve it separately; never
> run `docker compose down -v` / volume or system pruning (OpsSphere and
> `netvision_pgdata` must survive); no storage cleanup without separate
> approval (see audit report for the ~567 MB list); ₹0 spent throughout.