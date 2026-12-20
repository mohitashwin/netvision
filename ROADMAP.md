# NetVision — Development Roadmap

**Phase:** 1 · **Status:** Draft for approval · **Date:** 2026-12-17
**Rule:** each phase ends with a written report and explicit user approval before the next
phase begins. Phases are sequential; no skipping.

---

## Phase 1 — Requirements, architecture and environment ✅ (pending approval)

- **Objectives:** fix scope; audit environment read-only; verify tool/library versions;
  design network, database and architecture; record ADRs.
- **Deliverables:** `REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`,
  `NETWORK_DESIGN.md`, `ROADMAP.md`, `PROJECT_STATUS.md`.
- **Dependencies:** existing dev machine (OpsSphere-era tools), read access to docs/registry.
- **Acceptance criteria:** workspace verified at the repository root (local path
  redacted); all six
  docs exist; versions in docs are either locally audited or externally sourced with date;
  no application code written; no OpsSphere change; no GitHub publish.
- **Testing:** not applicable (documentation only) — explicitly out of scope this phase.
- **Manual verification:** user reads all six docs and approves stack + ports + Phase 2 scope.
- **Learning exercises:** explain the difference between requirements and architecture;
  draw the subnet table on paper from memory; identify which NFR would catch "disk full".

## Phase 2 — Project foundation and database

- **Objectives:** repo skeleton; FastAPI app boots; PostgreSQL reachable; Alembic migrates
  first schema; seed of roles/locations/inventory; ruff/mypy/pytest wired.
- **Deliverables:** `backend/` structure, `pyproject.toml` + lock file, Alembic env +
  migration 0001 (all tables), idempotent seed (roles/users/locations/devices/interfaces/
  vlans/subnets/links), `.env.example`, health endpoints, backend test suite skeleton.
- **Dependencies:** Phase 1 approval; virtualenv creation (ask before install of packages —
  packages are code dependencies, listed for approval in the phase report).
- **Acceptance criteria:** `alembic upgrade head` from empty DB succeeds twice (idempotent);
  seed re-run is safe; `/healthz` + `/readyz` pass; `pytest` green with ≥ 5 tests including
  a migration round-trip; `ruff` + `mypy` clean.
- **Testing:** unit (config, security utils), integration (DB against Compose Postgres),
  constraint tests (unique hostname rejected).
- **Manual verification:** `docker compose up postgres` → migrate → seed → `curl /readyz`.
- **Learning exercises:** explain FK/unique/CHECK with a whiteboard example; describe why
  Alembic migration files are committed; run `psql` `\d devices` and interpret it.

## Phase 3 — Authentication and authorization

- **Objectives:** JWT login/refresh/logout; lockout; RBAC dependency; permission-matrix
  tests; audit hooks for auth events.
- **Deliverables:** auth module, users module (ADMIN CRUD), `require_permission` dependency,
  refresh-token rotation table in use, audit rows for login/user changes, OpenAPI security
  scheme, frontend-independent (API tested via HTTP tests).
- **Dependencies:** Phase 2 (users/roles tables, migrations).
- **Acceptance criteria:** full role × endpoint matrix tested (403 where denied);
  expired/invalid/revoked tokens rejected; lockout after 5 failures; no plaintext secrets
  in logs (test); audit captures user create/role change.
- **Testing:** pytest HTTP tests for every matrix row; token lifecycle tests; negative tests.
- **Manual verification:** 3 seeded users login via `/docs`, each hits a forbidden route.
- **Learning exercises:** draw the JWT structure; explain why the frontend RBAC check is
  not security; compare hashing vs encryption.

## Phase 4 — Network inventory and Cisco topology

- **Objectives:** CRUD APIs for devices/interfaces/locations/vlans/subnets/links with
  search/filter/sort/pagination; topology graph endpoint; import NETWORK_DESIGN seed;
  validation (IP overlap, VLAN id range, link endpoint uniqueness).
- **Deliverables:** inventory + topology modules, pagination envelope, graph JSON API,
  seed import of all 27 devices / 9+ VLANs / subnets / links, API tests.
- **Dependencies:** Phases 2–3.
- **Acceptance criteria:** every FR-N1 filter/sort combination tested; graph returns all
  nodes/edges in one call; IP-overlap validation rejects bad seed rows with 422;
  RBAC enforced (viewer read-only).
- **Testing:** unit (validators: CIDR math, VLAN range), integration (CRUD + conflicts 409).
- **Manual verification:** curl the topology, paste JSON into a graph viewer; check counts
  match NETWORK_DESIGN (27 devices).
- **Learning exercises:** subnet a /24 into four /26 by hand; explain router-on-a-stick vs
  SVI; describe what a trunk carries.
- **Optional:** Packet Tracer lab build (only if PT installed with approval) + config excerpts.

## Phase 5 — Telemetry simulation and monitoring

- **Objectives:** seeded generator (device + interface samples), scenario engine, batch
  writes, retention/rollup job, telemetry query API with time buckets, 7-day backfill.
- **Deliverables:** telemetry module, scenarios S1–S6 (NETWORK_DESIGN §9), backfill CLI,
  `telemetry_rollups` maintenance, FR-N4/FR-N7 core query endpoints.
- **Dependencies:** Phases 2–4 (inventory must exist to generate against).
- **Acceptance criteria:** same seed + window ⇒ identical series (automated test);
  scenario switch changes distribution within one interval; retention job removes > 7 d raw
  rows in test clock; bucketed queries exclude missing data (no zero-fill) and report
  coverage %.
- **Testing:** determinism tests, retention tests with frozen clock, query math tests with
  hand-computed fixtures.
- **Manual verification:** run backfill, inspect row counts vs estimate (DATABASE_DESIGN §5),
  watch live samples arrive via API while running.
- **Learning exercises:** explain seeded PRNG; compute expected rows for 24 h at 30 s;
  describe why averages skip missing samples.

## Phase 6 — Frontend dashboard and visualization

- **Objectives:** React SPA: login, dashboard KPIs, charts, topology canvas, inventory
  tables, telemetry views, RBAC-aware UI, polling setup.
- **Deliverables:** Vite+TS app with a hand-written CSS design system (no CSS
  framework — Tailwind was dropped in Phase 6), TanStack Query client with typed API bindings,
  React Flow topology with status colors, Recharts trend panels, responsive layout,
  vitest suite for utils/key components, `.env` proxy config.
- **Dependencies:** Phases 3–5 (APIs exist).
- **Acceptance criteria:** dashboard loads seeded 7-day data < 2 s locally; keyboard
  navigation + focus states; charts have aria labels/text summaries; viewer role sees no
  write controls; `tsc --noEmit` + eslint + vitest green; production build served by nginx
  container.
- **Testing:** vitest for formatters/permission hook/chart data transform; component tests
  for KPI cards and device table; mock API layer (MSW or fetch mock).
- **Manual verification:** three-role walkthrough in browser; resize to mobile width;
  contrast check of status colors.
- **Learning exercises:** explain TanStack Query cache keys; describe why React Flow needs
  memoised node types; run Lighthouse and interpret the score.

## Phase 7 — Alerting, analytics and hardening

- **Objectives:** alert rule CRUD + evaluation engine with dedup/persistence/recovery;
  ack/resolve flows; FR-N7 analytics endpoints; security hardening pass (headers, rate
  limits, input validation, secret scan); audit coverage for all mutating actions.
- **Deliverables:** alerts + analytics modules, partial-unique dedup (DATABASE_DESIGN §6),
  analytics with unit-tested formulas, security checklist executed, error-convention
  middleware with `request_id`.
- **Dependencies:** Phases 3–6.
- **Acceptance criteria:** 1 000 breaching samples ⇒ 1 open alert with occurrence_count
  (test); auto-recovery test; MTTR/availability hand-computed fixtures pass; RBAC matrix
  re-run green; no secret-shaped strings in captured logs (test).
- **Testing:** engine tests (dedup, persistence window, recovery), analytics edge cases
  (empty window), security regression tests (403 matrix, 422 validation, 401 expiry).
- **Manual verification:** start S2 scenario, watch alert open → ack → recover in UI;
  review audit log as ADMIN.
- **Learning exercises:** explain partial unique indexes; define MTTR vs MTTD; perform a
  manual threat brainstorm (top 5 attacks on this app and the mitigation each).

## Phase 8 — Docker, observability and CI/CD

- **Objectives:** production-like Compose (backend/nginx/frontend/postgres/prometheus);
  structured logging; Prometheus metrics; GitHub Actions pipeline; backup/restore script
  for the DB volume (non-destructive).
- **Deliverables:** `docker-compose.yml` (+ dev variant), multi-stage Dockerfiles,
  pinned image tags, `/metrics` + scrape config, CI workflow (ruff, mypy, pytest, eslint,
  tsc, vitest, build, compose config validation), `docs/DEPLOYMENT.md`.
- **Dependencies:** Phases 2–7 (code to build and test).
- **Acceptance criteria:** clean-clone `docker compose up` works from `.env.example`;
  CI green on a PR; metrics endpoint exposes ≥ 5 app metrics; backend restart loses no data;
  compose files validated (`docker compose config`); no volume-destructive commands used.
- **Testing:** CI itself is the test; plus compose config test and a healthcheck smoke test
  in the pipeline.
- **Manual verification:** stop/start backend container mid-run; confirm data and alerts
  intact; open Prometheus UI on the NetVision port and see targets up.
- **Learning exercises:** explain healthcheck vs readiness; read a latency histogram
  metric; describe what `docker compose down` (without `-v`) does vs with `-v`.

## Phase 9 — Documentation and interview preparation

- **Objectives:** README with architecture diagram and quickstart; API reference export;
  interview prep pack (questions + answers + walkthrough script); screenshots of working
  app (real, taken from actual runs); resume bullet points.
- **Deliverables:** `README.md`, `docs/API.md`, `docs/INTERVIEW_PREP.md`,
  `docs/PROJECT_WALKTHROUGH.md`, `docs/RESUME_POINTS.md`, `docs/screenshots/*` (genuine),
  final requirements/architecture updates reflecting reality.
- **Dependencies:** Phases 4–8 functional.
- **Acceptance criteria:** every screenshot traceable to a running app; no fabricated
  results; walkthrough runnable by a stranger in < 15 minutes; docs mention AI assistance
  per authorship rules.
- **Testing:** documentation link check; quickstart rehearsed end-to-end on a fresh clone.
- **Manual verification:** follow quickstart exactly as written; fix anything that fails.
- **Learning exercises:** record a 5-minute self-explanation of the alert engine; answer
  the three student questions in REQUIREMENTS-style without notes.

## Phase 10 — GitHub publishing and storage cleanup

- **Objectives:** create remote repo (approval required), push clean history, final
  README polish, storage audit, safe cleanup (only with approval), archive plan.
- **Deliverables:** public/private GitHub repo decision (user), CI badge, release tag
  `v1.0.0`, storage report (repo size, Docker usage, free space), optional local cleanup
  list **presented for approval before any deletion**.
- **Dependencies:** Phases 1–9 complete; explicit user approval to push.
- **Acceptance criteria:** clone-to-run works from the remote; no secrets in history
  (secret scan clean); OpsSphere untouched; no Docker volumes deleted; cleanup never uses
  `down -v` / `volume prune` / `system prune --volumes`.
- **Testing:** final full CI run on the published repo; smoke test of documented quickstart.
- **Manual verification:** fresh-clone test in a temp directory; `git log` sanity review.
- **Learning exercises:** explain what a git tag means for releases; describe what data a
  Docker volume holds and why pruning is dangerous.

---

## Cross-phase engineering standards

- All code reviewed against REQUIREMENTS NFRs before a phase report.
- `ruff` + `mypy` (backend) and `tsc` + `eslint` (frontend) must pass before any report.
- Tests are written with the feature, never retrofitted in bulk.
- Nothing is pushed, installed beyond approved dependencies, or deleted without approval.
- Phase reports are appended to `PROJECT_STATUS.md` (completed/pending/decisions).
