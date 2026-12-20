# NetVision — Requirements Specification

**Project:** NetVision — Enterprise Network Monitoring and Analytics Platform
**Phase:** 1 — Requirements, Architecture and Environment
**Author:** Mohit B (with AI assistance, disclosed)
**Status:** Draft for approval
**Date:** 2026-12-17

---

## 1. Purpose

NetVision is an enterprise-style network operations centre (NOC) application. It manages a
simulated enterprise network inventory, renders an interactive topology, generates
**reproducible synthetic telemetry**, evaluates threshold-based alerts, and computes network
analytics. It exists as a portfolio project for placement interviews in Cisco, network
automation, infrastructure, backend development, cloud support and DevOps roles.

It is the second of three portfolio projects (OpsSphere → **NetVision** → KnowledgePilot AI).

## 2. Critical data-safety statement

> **All telemetry in NetVision is synthetic and generated inside the application.**
> NetVision does not scan networks, intercept packets, collect credentials, or contact real
> network devices. Cisco Packet Tracer (if used) is an independent educational simulation;
> the application does **not** claim live Packet Tracer telemetry integration unless such an
> integration is genuinely built and demonstrated in a later phase.

## 3. Scope

### 3.1 In scope (Phase 1–10)

- Synthetic network inventory, topology, telemetry, alerting and analytics.
- Role-based authentication and authorization (backend-enforced).
- Audit logging of administrative and alert-management actions.
- Docker Compose deployment, CI/CD, automated tests, structured logging, health checks.
- A documented educational Cisco-style enterprise network design (VLANs, subnets, routing).

### 3.2 Out of scope

- Real device polling (SNMP/NETCONF/SSH to actual hardware).
- Unauthorized scanning, packet capture, credential harvesting.
- Microservices, Kubernetes, message brokers (no justified benefit at this scale).
- Mobile applications, multi-tenancy, SSO/SAML.
- Any modification of the OpsSphere project, its data, containers or Git history.

### 3.3 Reuse boundary

OpsSphere is a **quality benchmark only** (documentation depth, tests, CI, reproducibility).
No OpsSphere code, database, container, volume or configuration is copied or modified.
NetVision uses its own Docker Compose project name (`netvision`), volumes, credentials and ports.

## 4. Actors and roles

| Role | Intent |
|---|---|
| `ADMIN` | Full control: users, roles, alert rules, inventory CRUD, audit review. |
| `NETWORK_OPERATOR` | Day-to-day NOC work: inventory edits, alert ack/resolve, scenario control, dashboards. |
| `VIEWER` | Read-only dashboards, topology, inventory, alerts, analytics. |

Authentication: JWT-based login (access token + refresh token). Passwords hashed with
**argon2id** (`argon2-cffi`) — the Phase 3 final choice over bcrypt (memory-hard, zero
extra native dependencies; see `docs/ADRS.md` ADR-012).

## 5. Functional requirements

### FR-N1 — Network inventory

- CRUD for simulated devices: routers, switches, servers, endpoints (workstations, printers,
  IP phones, access points).
- Attributes: device type, hostname (unique), management IP, vendor/model, OS image,
  location (site → building → floor → rack), status (`ONLINE`, `OFFLINE`, `DEGRADED`,
  `MAINTENANCE`, `DECOMMISSIONED`), serial number, metadata (JSONB), notes.
- Interfaces are first-class records (name, MAC, speed, admin/oper status, IP, VLAN).
- Search (hostname/IP/vendor), filter (type, status, location, vendor), sorting (any column),
  pagination (cursor or offset — see ARCHITECTURE.md §6.4).
- Acceptance: CRUD + search/filter/sort/pagination covered by API tests; invalid input →
  structured 422; duplicate hostname/IP → 409.

### FR-N2 — Network topology

- Model devices, interfaces and links (source device/interface → target device/interface,
  media type, speed, link status).
- Model VLANs, subnets and their relationship to interfaces/devices (logical overlay).
- Interactive topology visualization: pan/zoom, node selection, link status colors
  (up/down/degraded), device availability badges, layout persisted per user or defaulted
  to a layered/hierarchical layout.
- Acceptance: topology API returns graph JSON (nodes + edges) in one call for a site;
  frontend renders ≥ 30 nodes without visible jank; down links visually distinct.

### FR-N3 — Cisco networking demonstration

- A documented educational enterprise network (see `NETWORK_DESIGN.md`): multiple
  departments, routers, switches, VLAN segmentation, IPv4 subnets, endpoints, servers,
  inter-VLAN routing, DHCP/DNS concepts, documented routing relationships.
- Deliverables: topology diagram, device inventory example, VLAN table, full IP addressing
  table, subnetting rationale, routing design, failure scenarios.
- Packet Tracer: feasibility assessed separately (NETWORK_DESIGN.md §9). PT is optional and
  independent; application telemetry remains labelled synthetic.
- Acceptance: addressing table is internally consistent (no overlaps, correct mask math);
  every device in inventory appears in the design document and vice versa.

### FR-N4 — Telemetry simulation

- Metrics per device and per interface: CPU %, memory %, latency (ms), packet loss (%),
  bandwidth utilization (Mbps and % of link speed), interface oper status, uptime (seconds),
  availability (derived).
- Sampling interval: default 30 s per sample cycle (configurable 10–300 s).
- Seeded PRNG (deterministic seed per device + time bucket) → reproducible runs.
- Scenario engine: `NORMAL`, `DEGRADED_CPU`, `LATENCY_SPIKE`, `PACKET_LOSS`,
  `LINK_FAILURE`, `RECOVERY` — each scenario defines metric distributions and duration.
- Realistic ranges (documented in DATABASE_DESIGN.md §7): CPU 5–95 %, latency 1–120 ms
  baseline with spikes to 800 ms, loss 0–0.5 % baseline up to 15 % in failure, bandwidth
  5–90 % of link speed.
- Acceptance: same seed + same start time + same scenario → byte-identical metric series;
  scenario switch visible in data within one sampling interval.

### FR-N5 — Monitoring dashboard

- KPI cards: total devices, online/offline/degraded counts, overall network health score,
  active alerts by severity.
- Charts: latency trend, packet loss trend, bandwidth utilization (area/line), per-device
  historical metrics with time-range selector (15 m / 1 h / 6 h / 24 h / 7 d).
- Embedded network topology panel with live status colors.
- Acceptance: dashboard loads with p95 < 2 s against a seeded 7-day dataset; empty states
  and loading states handled; all numbers traceable to an API endpoint.

### FR-N6 — Alert management

- Configurable threshold rules per metric + scope (global / device type / device / interface):
  warning and critical thresholds, evaluation window, persistence (N consecutive breaches).
- Lifecycle: `OPEN` → `ACKNOWLEDGED` → `RESOLVED`; auto-`RECOVERED` when metric returns
  below threshold for the configured recovery window.
- Deduplication: one open alert per (rule, scope) — repeated breaching samples update the
  existing alert's `last_seen_at` and `occurrence_count` instead of inserting new rows.
- Alert history retained after resolution; acknowledgement/resolution require attribution
  (user id) and optional comment.
- Acceptance: 1 000 consecutive breaching samples on one rule produce exactly **one** open
  alert with `occurrence_count = 1000`; recovery closes it; audit log records ack/resolve.

### FR-N7 — Network analytics

- Device availability % = `uptime_seconds / window_seconds × 100` (window = selected range,
  capped at device registration time).
- Average latency = arithmetic mean of samples in window; **missing samples are excluded,
  not zero-filled**; window reports sample count and coverage % alongside the average.
- Packet loss trend = time-bucketed mean (5-min buckets) with gap markers for buckets
  with zero samples.
- High-utilization interfaces = interfaces with utilization ≥ 80 % for ≥ 10 % of window.
- Frequently failing devices = ranked by (alert count + downtime events) in window.
- MTTR = mean of (`resolved_at - opened_at`) for alerts resolved in window.
- Acceptance: analytics endpoints have unit tests with hand-computed expected values,
  including missing-data edge cases (empty window, all-samples-missing).

### FR-N8 — Authentication and authorization

- JWT login/refresh/logout, token revocation list (refresh tokens), account lockout after
  repeated failures (configurable, default 5 attempts / 15 min).
- Role-permission matrix (below) enforced by backend dependencies on every protected route.
- Frontend routes/menus mirror permissions for UX only — **never** the enforcement point.
- Acceptance: permission matrix has automated tests asserting every (role, endpoint) pair —
  allowed routes return non-403, denied routes return 403.

### FR-N9 — Audit logging

- Records: login success/failure, user/role CRUD, inventory create/update/delete,
  alert rule changes, alert acknowledge/resolve, scenario start/stop, settings changes.
- Fields: timestamp, actor user id/username, action, resource type/id, outcome,
  request id, IP, user agent, diff summary (changed fields, values redacted if sensitive).
- Sensitive data never logged: passwords, tokens, secrets, connection strings.
- Append-only at the application layer (no UPDATE/DELETE endpoints).
- Acceptance: grep-level test asserting no secret-shaped strings appear in log output;
  audit query API restricted to ADMIN.

### FR-N10 — Operational quality

- `/healthz` (liveness), `/readyz` (DB connectivity), `/metrics` (Prometheus format).
- Structured JSON logging with request id correlation.
- Alembic migrations for all schema changes; migrations run in CI and on container start.
- Automated testing: backend (pytest) and frontend (vitest).
- Docker Compose deployment (app + PostgreSQL + Prometheus) with pinned image tags.
- GitHub Actions CI: lint → typecheck → test → build on every push/PR.

## 6. Role–permission matrix (backend-enforced)

| Permission / capability | ADMIN | NETWORK_OPERATOR | VIEWER |
|---|:---:|:---:|:---:|
| View dashboard, topology, inventory, alerts, analytics | ✅ | ✅ | ✅ |
| View audit logs | ✅ | ❌ | ❌ |
| Create/update/delete devices, interfaces, links, VLANs, subnets | ✅ | ✅ | ❌ |
| Create/update/delete users and assign roles | ✅ | ❌ | ❌ |
| Manage alert rules (create/update/delete) | ✅ | ✅ | ❌ |
| Acknowledge / resolve alerts | ✅ | ✅ | ❌ |
| Start/stop telemetry simulation scenarios | ✅ | ✅ | ❌ |
| Change system settings (retention, intervals) | ✅ | ❌ | ❌ |
| Export data (CSV/JSON) | ✅ | ✅ | ✅ (read-only exports) |
| Delete audit data | ❌ | ❌ | ❌ (none — append-only) |

Enforcement: FastAPI dependency `require_permission(...)` per route; role checked server-side
from the JWT. Frontend uses the same matrix only to hide/disable controls.

## 7. Non-functional requirements and acceptance criteria

| # | Category | Requirement | Measurable acceptance criterion |
|---|---|---|---|
| NFR-1 | Security | No plaintext secrets in code, logs or DB | `grep`-style CI check for secret patterns passes; passwords hashed (argon2id); JWT signed with ≥256-bit secret from env; CORS restricted to configured origins; all write routes authenticated; RBAC tests green |
| NFR-2 | Reliability | App recovers from restart without data loss | Compose restart of backend/postgres keeps all committed data; `/readyz` flips false→true correctly; no unhandled task crashes in 1-hour soak run |
| NFR-3 | Performance | Dashboard and list endpoints feel instant | p95 API latency < 300 ms for list endpoints with ≤ 50 k telemetry rows in window; dashboard interactive < 2 s; topology with 50 nodes renders < 1 s |
| NFR-4 | Maintainability | Clear module boundaries, typed code | Backend passes `ruff` + `mypy --strict` (chosen modules); frontend passes `tsc --noEmit` + eslint; no circular imports between modules; every ADR recorded |
| NFR-5 | Data integrity | Schema constraints prevent bad state | NOT NULL/UNIQUE/FK constraints enforced in DB (not only Pydantic); API returns 409 on conflicts; rollback of migrations verified; seeded data idempotent |
| NFR-6 | Reproducibility | Same seed → same telemetry; clean-machine setup | `docker compose up` from clone works with only `.env.example` → `.env`; seeded generator produces identical series for identical seed+window (test asserted); CI green on GitHub-hosted runner |
| NFR-7 | Accessibility | Usable with keyboard and screen reader basics | All interactive elements reachable by keyboard; visible focus states; charts have text summaries/`aria-label`; color is not the only status signal (icons + labels); contrast ≥ 4.5:1 for text |
| NFR-8 | Storage efficiency | Telemetry cannot grow without bound | Retention job enforced: raw samples purged after configured window (default 7 d), rollups retained longer (default 90 d); documented DB size after 7-day seeded run < 500 MB; no `docker volume prune` ever required for normal operation |
| NFR-9 | Testability | Deterministic tests without network | Telemetry generator injectable (seed + clock injection); tests run offline; backend target ≥ 70 % line coverage on `src/` modules; frontend unit tests cover pure logic + key components |

## 8. Assumptions

1. Single-organisation, single-tenant deployment on one developer machine.
2. "Users" are simulated operators seeded locally (no email delivery).
3. Synthetic telemetry volume is bounded by retention policy, not by real network traffic.
4. Zero monetary cost: only local tools, Docker images already cached or pulled from public
   registries, GitHub free tier.
5. OpsSphere may continue running on port 8088; NetVision never binds to it.

## 9. Explicit safety rules (project-wide)

- No installs/upgrades without explicit approval; no destructive Docker commands
  (`down -v`, `volume prune`, `system prune --volumes`); no OpsSphere modifications;
  no GitHub pushes without approval; no fabricated test results/screenshots/history;
  AI assistance disclosed; synthetic data only.
