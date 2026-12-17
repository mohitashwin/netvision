# NetVision — Project Status

**Last updated:** 2026-12-17 · **Author:** Mohit B (with disclosed AI assistance)

---

## 1. Current phase

**Phase 1 — Requirements, architecture and environment — COMPLETE (documentation only),
awaiting user approval to begin Phase 2.**

## 2. Completed tasks (Phase 1)

| # | Task | Evidence |
|---|---|---|
| 1 | Workspace verified: `repository root (local path redacted)` exists and is empty | `Get-Location` + directory listing 2026-12-17 |
| 2 | Read-only environment audit (OS, Python, Node, Docker, Git, PG, WSL, ports, disk, Packet Tracer) | §5 below |
| 3 | OpsSphere presence confirmed read-only; **no modification performed** | dir listing only; port 8088 not listening |
| 4 | Version compatibility research for Python 3.15 + FastAPI/Pydantic/SQLAlchemy, and frontend stack | sources dated 2026-12-17, ARCHITECTURE §12 |
| 5 | `REQUIREMENTS.md` written (FR-N1…NFR-9, RBAC matrix, safety rules) | file exists |
| 6 | `ARCHITECTURE.md` written (diagrams, flows, API conventions, ADR-001…010) | file exists |
| 7 | `DATABASE_DESIGN.md` written (ER diagram, constraints, retention, trade-offs) | file exists |
| 8 | `NETWORK_DESIGN.md` written (27-device topology, VLANs, VLSM, routing, scenarios, PT assessment) | file exists |
| 9 | `ROADMAP.md` written (10 phases with objectives/deliverables/dependencies/acceptance/tests/manual/learning) | file exists |
| 10 | This status file written | file exists |

**Not done (by design):** no application code, no venv, no package installs, no Git repo
init, no GitHub repository, no Docker containers started, no OpsSphere change.

## 3. Pending tasks

| Task | Phase | Blocked on |
|---|---|---|
| Approve stack, ports, retention defaults, RBAC matrix | 1→2 gate | **User approval (see §7)** |
| Create git repo + `.gitignore` + project skeleton | 2 | approval |
| Python venv + dependency install (list submitted first) | 2 | approval of package list |
| Alembic migration 0001 + seed import of NETWORK_DESIGN | 2 | Phase 2 |
| Auth/RBAC, inventory/topology, telemetry, alerts, analytics, frontend, Docker/CI, docs, publish | 3–10 | sequential phase approvals |

## 4. Architecture decisions (recorded)

ADR-001 modular monolith · ADR-002 Python 3.15 + version floors (pins in Phase 2) ·
ADR-003 in-process asyncio telemetry engine · ADR-004 polling for v1 (SSE later) ·
ADR-005 telemetry behind a service interface · ADR-006 7 d raw / 90 d rollup retention ·
ADR-007 React Flow 13 + Recharts 3 · ADR-008 PostgreSQL 17 (host dev / `postgres:17-alpine`
in Compose, separate volume+credentials) · ADR-009 Packet Tracer stays independent ·
ADR-010 no Grafana in v1. Full text: `ARCHITECTURE.md` §10.

## 5. Environment status (read-only audit, 2026-12-17)

| Item | Observed value |
|---|---|
| Working directory | `repository root (local path redacted)` ✅ expected, empty |
| OS | Windows 11 Home Single Language (NT 10.0.26300.0) |
| Python | **3.15.2** (`…\pythoncore-3.15-64\python.exe`, py launcher default) |
| pip | **26.2.2** (via `python -m pip`; bare `pip`/`npm` shell aliases need `npm.cmd`/`py`) |
| Node.js | **v24.18.0** (`C:\Program Files\nodejs`) |
| npm | **11.16.0** (`npm.cmd`; PowerShell `npm` resolves to `npm.ps1`) |
| Java | OpenJDK **21.0.13.1** (Temurin LTS) — OpsSphere-era, unused by NetVision |
| PostgreSQL | **17** service `postgresql-x64-17` **Running**, host port **5432**; `psql` not on PATH |
| Git | **2.55.0.windows.5** |
| GitHub CLI | **2.106.1**, authenticated as `mohitashwin` (keyring; token not displayed) |
| Docker Desktop | Engine **29.10.1**, Compose **v5.8.1** — **daemon not running** at audit time |
| WSL | Present; default distro `docker-desktop`, WSL2 |
| Disk (C:) | **233.69 GB free** / 242.07 GB used |
| Ports in use | 5432 (PostgreSQL), 8088 **not** listening (OpsSphere down), 9090 not listening; 135/139/445/5040/27036 + ephemeral |
| Docker containers | Not enumerable (daemon down); OpsSphere compose project name is `opssphere` (read from its compose file) |
| Packet Tracer | **Not installed** (Program Files + registry uninstall check negative) |
| Execution policy | All scopes `Undefined` — nothing modified |
| OpsSphere | Present at `local path (redacted)`, **untouched** |

**Reusable existing tools:** Python 3.15.2 + pip, Node 24 + npm 11, Git, GH CLI, Docker
Desktop (image cache reusable), WSL, PostgreSQL 17, pip/npm caches in default locations.

**Additional software requiring approval (none requested yet):** none for Phase 2 beyond
pip/npm project dependencies (a concrete list will be submitted for approval before any
install). Cisco Packet Tracer install (optional, Phase 4) would also need approval.

## 6. Known limitations

1. Docker daemon was not running during the audit — container-level state unverified.
2. Exact Python package pins are **not yet chosen**; only externally verified version floors
   are documented (ARCHITECTURE §12). Compatibility spike happens at Phase 2 start.
3. Packet Tracer absent; no PT integration claim is made anywhere.
4. No tests/builds are applicable in Phase 1 (documentation only) — stated explicitly per
   instructions: **no test results exist yet, and none are fabricated.**
5. Prometheus image not yet present locally; will be pulled in Phase 8 (network + approval).
6. `psql` not on PATH — DBA-style checks will use Docker exec or full path later.
7. Port plan (8001/5174/5433/9091) is proposed, not yet verified free at bind time.

## 7. Decisions requiring approval before Phase 2

1. **Stack:** Python 3.15.2 / FastAPI (≥0.162.3, pin TBD) / SQLAlchemy 2 / Alembic /
   PostgreSQL 17 / React 19.3.1 / Vite 8 / Tailwind 4 / TanStack Query 5 /
   React Flow 13 / Recharts 3 / Vitest / pytest / Docker Compose / GitHub Actions / Prometheus.
2. **Dev ports:** backend **8001**, frontend **5174**, Postgres host **5433**,
   Prometheus **9091** (all distinct from OpsSphere's 8088/9090/5432).
3. **Retention defaults:** raw 7 days, rollups 90 days.
4. **RBAC matrix** as printed in `REQUIREMENTS.md` §6.
5. **Phase 2 scope** per `ROADMAP.md` (foundation + database only).
6. Approval to create a local git repository (no remote push until Phase 10 approval).

## 8. Exact next action

> **Awaiting your review of the six Phase 1 documents and the six approval items in §7.**
> On approval, Phase 2 begins with: git init + `.gitignore` + `backend/` skeleton +
> submitted dependency install list (ask-before-install respected) + Alembic 0001.
