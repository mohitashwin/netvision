# NetVision — Interview Preparation Pack

All flows below are real and reproducible against the local stack
(`docker compose up -d`, frontend on `127.0.0.1:8089`). **All telemetry is
synthetic simulation — say that out loud in the first 10 seconds.** No
credentials are stored in this document; use the demo accounts seeded on your
own machine.

---

## 1. Three-minute live demo script

> **0:00 — Framing.** "NetVision is a self-contained NOC platform: React +
> FastAPI + PostgreSQL + Prometheus, four containers, ₹0. Every metric is
> synthetic — deterministic simulation, no real devices, no Packet Tracer."

**0:20 — Login → Dashboard.** Log in as the seeded operator. Point at the
KPI strip: 27 devices, online/offline counts, **Open alerts** (links to
/alerts with warning/critical split), active-scenario state, and latest-sample
relative time with the full UTC stamp underneath. "Charts are a 2×2 grid so
all four metrics scan together; the window selector scopes to 1h/6h/24h; the
dashed lines are live alert thresholds from the rules API; the header shows a
12-second poll with last-updated time — polling, deliberately not WebSockets."

**0:50 — Topology.** Open /topology. "Graph assembled from ≤10 bulk SELECTs,
deterministic layout — no layout engine. Devices, links, VLANs and subnets all
come from the same inventory tables the API validates."

**1:10 — Simulation trigger.** Open /Simulation, start the **degraded** mode
(operator role required — viewers see no controls). "One active scenario at a
time, enforced by a partial unique index — a second start returns 409 instead
of silently stopping the first. Press generate."

**1:30 — Alert dedup → ack → resolve.** Open /alerts. Show a WARNING event
whose occurrence_count climbed (repeat breach updated the *same* row —
dedup via partial unique index on `fingerprint WHERE status='OPEN'`). Ack it
→ status ACKNOWLEDGED, actor + audit row recorded. Explain: "ack is
in-place; it does not silence the breach — escalation to CRITICAL can still
happen on this row." Attempt a second ack → **409 ALERT_NOT_OPEN**. Resolve →
terminal; a later breach would open a *new* event.

**2:10 — Analytics honest NULLs.** Open /analytics with a window that has
gaps: availability shows a `coverage_pct` next to it, missing buckets render
`—` (NULL), never `0%`; MTTR shows `—` when sample_size is 0. "Each section
echoes its SQL formula in `basis` — the UI refuses to invent data."

**2:40 — Prometheus.** Open `http://127.0.0.1:9091/targets` →
`netvision-backend` **up**; then `http://127.0.0.1:8001/metrics` →
`netvision_http_requests_total{method=…,route="/healthz",status_code="200"}`
and `netvision_db_health 1`. "Route *templates* keep label cardinality
bounded; structured JSON logs redact secrets recursively."

**2:55 — Close.** "139 backend + 41 frontend tests, ruff/mypy/eslint/tsc
clean, migrations checked with `alembic check`. Everything runs from a clean
clone with `docker compose up`."

---

## 2. Technical Q&A

**Q1 — Router vs switch: where does NetVision model each?**
A switch operates at Layer 2, forwards frames by MAC (VLANs, trunking,
spanning-tree concerns); a router operates at Layer 3, forwards packets
between subnets using routing tables and is the default gateway. In NetVision
`devices.type` is `ROUTER | SWITCH | SERVER | ENDPOINT`, interfaces carry
`admin_status`/`oper_status`, and links connect devices while VLANs and
subnets are first-class inventory rows — device-type-scoped alert rules
(`scope_type=DEVICE_TYPE`, e.g. `SWITCH`) key off exactly that distinction.

**Q2 — VLANs and subnets: how do they relate, and how are they stored?**
A VLAN is a Layer-2 broadcast domain (tagged 802.1Q on trunks); a subnet is a
Layer-3 IP range. One subnet typically maps to one VLAN. NetVision stores them
in separate tables (`vlans`: id/name/vlan_id; `subnets`: cidr/gateway/vlan
FK), validates referential integrity in services (not just FKs), and the
topology endpoint merges them into the graph so you can see which subnet a
device's interface lives in.

**Q3 — Latency vs packet loss vs bandwidth utilisation — different things?**
Latency is round-trip delay (ms) — congestion/queueing signal. Packet loss is
the % of dropped packets — usually the *result* of sustained congestion or a
bad link; even 1–2% destroys TCP throughput. Bandwidth utilisation is
offered-load/capacity (%) — how full the pipe is, independent of whether
packets are actually delayed or dropped. NetVision charts all three per
device/interface; the alert engine thresholds them independently
(`latency_ms`, `packet_loss_pct`, `cpu_pct` …) with persistence windows so a
single spike doesn't page anyone.

**Q4 — Explain your refresh-token flow ("CAS refresh") end to end.**
Login returns a 30-minute HS256 access token (kept in memory only) and sets
an opaque 7-day refresh token as an HttpOnly cookie; only its SHA-256 digest
is stored. On refresh, rotation is **compare-and-swap**:
`UPDATE refresh_tokens SET revoked=true … WHERE id AND revoked=false` — under
concurrent refreshes exactly one wins (CAS), the loser gets 401. Replaying an
already-revoked token is *reuse detection*: it revokes every session for that
user, writes an `auth.refresh_reuse` audit row, and forces a fresh login. The
cookie is scoped to `/api/v1/auth`, so it never rides along on API calls.

**Q5 — Why is the audit log append-only, and how is it enforced?**
Audit trails are evidence; if operators could UPDATE/DELETE them they'd be
worthless. Enforcement is in the database, not the app: a PostgreSQL trigger
on `audit_logs` rejects `UPDATE`/`DELETE` (only the FK `actor_user_id → NULL`
on user deletion is allowed). App bugs, compromised app credentials, or
someone with direct SQL access still cannot silently rewrite history — the
test suite asserts the trigger fires.

**Q6 — What does "deterministic per-sample RNG keying" mean?**
Each sample's random values come from a PRNG seeded with
`seed|mode|device_id|interface_id|epoch_bucket`. The seed doesn't depend on
when generation ran, in what order, or how many samples were in the batch —
so regenerating a window reproduces identical numbers, tests can assert exact
values, and a retry after a crash can't shift every subsequent value
(`ON CONFLICT DO NOTHING` makes retries idempotent).

**Q7 — How does alert deduplication work, and why a partial unique index?**
The open-event key is `fingerprint = rule_id:scope_key`, enforced by
`CREATE UNIQUE INDEX … WHERE status='OPEN'`. Repeat breaches update the active
row (`occurrence_count`, `value_peak`, `last_value`) instead of inserting
duplicates — and the *database* guarantees it, so even two concurrent
evaluators can't double-open. ACKNOWLEDGED stays in-place (the index only
covers OPEN, so the engine's update-in-place rule is what blocks a duplicate
open after an ack); RESOLVED/RECOVERED are terminal and a later breach opens a
new event.

**Q8 — What is `coverage_pct`, and why honest NULLs?**
Availability for a window with missing samples would be misleading either way:
0% claims data said "down" when there was *no* data; 100% hides the gap.
NetVision reports `availability = NULL` with an explicit `coverage_pct`
(samples present / expected), and renders `—` in the UI. MTTR is likewise
NULL at `sample_size` 0. Every section echoes its SQL in `basis` so the
consumer can audit the formula.

**Q9 — What is a metrics cardinality firewall, and where did you apply one?**
Cardinality = distinct label combinations; unbounded labels (raw URLs, user
ids) explode memory and scrape time. NetVision labels HTTP metrics with the
**route template** (`/api/v1/devices/{id}`), never the concrete path;
unmatched paths collapse to a single `route="unmatched"` bucket. Domain
metrics use fixed enums (severity, mode). The rule: labels only from a
bounded, known set — enforced in one shared `metrics.py` and asserted by a
test that scans `/metrics` output.

**Q10 — Smart App Control blocked your toolchain. What did you do?**
Never disabled the policy. The host blocks unsigned native `.node` binaries:
rolldown (vite 8) and rollup's native binding. Fixes were toolchain-only —
vite downgraded 8 → 7.3.8 (esbuild pipeline) and `@rollup/wasm-node` saved as
a devDependency so rollup falls back to WASM; SQLAlchemy/mypy installed from
their official pure-Python wheels of the same pinned version; psycopg runs
pure-Python against host libpq. The pins are documented and tested: removing
them re-breaks `vitest`/`build`.

**Q11 — Why a modular monolith instead of microservices?**
One developer, portfolio scope: microservices buy independent scaling and
fault isolation but cost networking, distributed tracing and partial-failure
handling. Module boundaries here are directories + import rules with a
service interface at the telemetry seam (ADR-005), so a later process split
has an obvious, tested cut line. You can name the exact module you'd extract
first.

**Q12 — Polling vs WebSockets — what did you choose and what would change your mind?**
TanStack Query polling (12 s dashboard, paused on hidden tab): trivial to
debug/test, proxy-safe, no connection state bugs; 12 s latency is fine for a
NOC wall. SSE would be the middle step if operators needed push alert
notifications — one-directional, no command channel — and it slots in without
touching the data model (ADR-004/017). WebSockets stay rejected until there's
genuine bidirectional traffic.

---

## 3. v2 roadmap talking points

- **TLS / reverse proxy hardening** — terminate TLS at nginx (or a cert
  sidecar), `Secure`/`SameSite` cookie flags end-to-end,
  `NV_METRICS_PUBLIC=false` + proxy auth on `/metrics`, secrets from a secret
  manager instead of `.env`, images pinned by digest. Today's posture:
  loopback-only ports, non-root containers, redacted logs — honest for a
  local lab, explicitly *not* production.
- **Dedicated scheduler worker + leader election** — the Phase 8 ticker is a
  single in-process asyncio task (default off; enabled in Compose). Scaling
  backend replicas needs `pg_try_advisory_lock` (ADR-011, designed but not
  wired) or a leader-elected worker so alert evaluation runs exactly once;
  retention/rollup would move to the same worker.
- **Read-only SNMP/NETCONF lab adapter** — the first *real* data source:
  poll a small device lab (or containerized network OS) read-only through the
  existing telemetry service interface (ADR-005), keep `source:"synthetic"`
  vs `source:"snmp"` explicit per sample, and extend the badge logic so the UI
  distinguishes real from synthetic instead of blanket-labelling. Packet
  Tracer remains out of scope unless a genuine export path is demonstrated —
  honesty over claim.
- Also on the list: alert-rule create/edit UI (API exists), SSE alert
  notifications, bundle code-splitting, Grafana revisit only if
  alerting-on-metrics is demanded.
