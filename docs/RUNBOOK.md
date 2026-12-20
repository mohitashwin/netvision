# NetVision — Operational Runbook

Synthetic-simulation platform. All procedures below are safe for the local
Compose project `netvision`. **OpsSphere (8088/9090/5432) is never touched.**

---

## 1. Start / stop / status

```powershell
# Start (build only when images/Dockerfiles changed)
docker compose up -d --build

# Status — expect 4 containers, backend + db "healthy"
docker compose ps

# Follow structured JSON logs (access lines: method/path/status_code/duration_ms/request_id)
docker compose logs -f backend

# Stop WITHOUT deleting data (safe; volume netvision_pgdata persists)
docker compose stop        # or: docker compose start to resume
docker compose down        # removes containers/network — STILL safe, no -v
```

> ### ⚠ NEVER run these
> - `docker compose down -v` / `--volumes` — deletes `netvision_pgdata`
>   (all inventory, telemetry, alerts, audit) and `netvision_prometheus`.
> - `docker volume prune` · `docker system prune --volumes` — same risk,
>   plus OpsSphere volumes could be swept up by a broad prune.
>
> If a volume is ever lost, only the synthetic seed can be regenerated —
> real audit history cannot.

### Ports (loopback-only)

| Service | Host port |
|---|---|
| Frontend (nginx) | 127.0.0.1:8089 |
| Backend API | 127.0.0.1:8001 |
| PostgreSQL | 127.0.0.1:5433 |
| Prometheus | 127.0.0.1:9091 |

Port 8001 must be free before `up` — stop the host dev server first
(`python -m app.main`).

## 2. Health checks

```powershell
curl.exe http://127.0.0.1:8001/healthz     # 200 — process alive
curl.exe http://127.0.0.1:8001/readyz      # 200 — database reachable (SELECT 1)
curl.exe http://127.0.0.1:8001/metrics     # 200 — netvision_* + python_* series
curl.exe http://127.0.0.1:8089/healthz     # same via nginx proxy
```

**Prometheus target check** (must show `netvision-backend` = **up**):

```powershell
(Invoke-RestMethod http://127.0.0.1:9091/api/v1/targets).data.activeTargets `
  | Where-Object labels.job -eq 'netvision-backend' `
  | Select-Object health, scrapeUrl, lastError
```

Healthy end-to-end signal: `netvision_db_health 1`, `netvision_scheduler_runs_total`
incrementing (stack runs `NV_SCHEDULER_ENABLED=true`, 60 s tick), and
`netvision_http_requests_total` growing while you browse.

**Interpreting metrics:**

- Latency histogram buckets are fixed (`0.01 … 2.5 s`, `+Inf`) — read
  `netvision_http_request_duration_seconds_bucket{le=…}` and sum ratios; do
  not expect per-route custom buckets in v1.
- Labels are **route templates** (`/api/v1/devices/{id}`), never raw paths —
  this is the cardinality firewall: user ids in URLs can't explode the series
  set. Unknown paths collapse to `route="unmatched"`.
- Domain gauges (`netvision_alerts_open` by severity,
  `netvision_simulation_active_scenario`, `netvision_telemetry_samples_generated_total`,
  `netvision_db_health`, `netvision_scheduler_runs_total`) refresh on each
  `/metrics` scrape in one transaction; a refresh failure only drops
  `netvision_db_health` to `0` — the scrape itself never 500s.
- Metrics are internal-to-network: no secrets/PII, but also **unauthenticated**
  (`NV_METRICS_PUBLIC`). Never expose 8001/9091 beyond loopback.

## 3. Backup / restore

```powershell
# Backup (logical dump of the netvision database — safe at any time)
docker exec netvision-db-1 pg_dump -U netvision_superuser -d netvision -Fc -f /tmp/netvision.dump
docker cp netvision-db-1:/tmp/netvision.dump .\netvision-YYYYMMDD.dump

# Restore into the SAME stack (stop writes first: docker compose stop backend)
docker cp .\netvision-YYYYMMDD.dump netvision-db-1:/tmp/restore.dump
docker exec netvision-db-1 pg_restore -U netvision_superuser -d netvision --clean --if-exists /tmp/restore.dump
docker compose start backend
```

- `netvision_pgdata` (Docker volume) **is** the database — a volume-level copy
  is the cold-backup alternative, but prefer `pg_dump` (consistent, portable).
- `netvision_prometheus` holds scrape history only; safe to lose, never a
  reason to prune.

### Migrations

```powershell
cd backend
..\.venv\Scripts\python -m alembic current     # expect: b7c4e91a02d6 (head)
..\.venv\Scripts\python -m alembic check      # expect: no new upgrade steps
..\.venv\Scripts\python -m alembic upgrade head   # what the container runs on boot
```

Warnings:

- **Never edit an applied migration** (0001–0005 are live); create a new
  revision instead.
- `upgrade head` on boot is forward-only and non-destructive at head; a
  breaking migration would need manual intervention — take a `pg_dump` first.
- Downgrade paths are exercised in tests, not in operations.

## 4. Troubleshooting

| Symptom | Cause & fix |
|---|---|
| Backend exits; log shows connection refused to db | **DB not ready yet.** Compose `depends_on: condition: service_healthy` normally prevents this; if you started pieces manually, `docker compose up -d db` → wait healthy → `docker compose up -d backend`. Check `docker compose ps` health. |
| `409 ACTIVE_SCENARIO_EXISTS` | Only one scenario may be active (partial unique index). Stop the running one first (Simulation page or `POST /simulation/scenarios/{id}/stop`) — explicit control by design, no silent auto-stop. |
| `409 ALERT_NOT_OPEN` / `ALERT_ALREADY_RESOLVED` | Invalid ack/resolve transition: the event already moved (ack only from OPEN; resolve only from non-RESOLVED). Refresh the list — the scheduler or a generate may have recovered it first. |
| `403 INSUFFICIENT_ROLE` | Role lacks the permission (see README RBAC table). VIEWER cannot write; role changes take effect on the **next request** (roles re-read from DB per request — no logout needed). |
| Windows: psycopg / event-loop error, or hangs on startup | **ProactorEventLoop**: plain `uvicorn app.main:app` picks uvicorn's default Windows loop factory, which psycopg async mode rejects. Always `python -m app.main` (sets `loop="none"`). Same reason CI/scripts must use the module form. |
| `npm run dev`/`build` fails with blocked `.node` binary | **Smart App Control** on this host blocks unsigned native bindings (rolldown, rollup). Do NOT disable SAC. The repo is pinned to `vite 7.3.8` (esbuild pipeline) with `@rollup/wasm-node` saved in devDependencies so rollup falls back to WASM. A fresh `npm ci` works as-is; removing those two packages re-breaks the toolchain. |
| Login rejected though password correct | Lockout: 5 failures inside a 15-minute sliding window → 15-minute cooldown (`429 TOO_MANY_ATTEMPTS`, `Retry-After` header). Wait it out; counters reset on success. |
| Frontend 401 loops | Access token (30 min, in-memory) expired and refresh failed: cookie `nv_rt` missing/expired, or **reuse detected** (replay of a rotated token revokes all sessions — by design). Log in again. |
| `8001 already in use` | Host dev server still running — stop it, or the container can't bind. |
| Metrics 403 | Production environment with `NV_METRICS_PUBLIC=false` and no proxy auth — expected; dev/Compose serve it by design (loopback only). |

## 5. Scheduler notes (Phase 8)

- `NV_SCHEDULER_ENABLED` (alias `SIMULATION_SCHEDULER_ENABLED`) starts a
  **single in-process asyncio task** in the backend container — one worker, one
  tick every `NV_SCHEDULER_INTERVAL_SECONDS` (default 60). There is **no**
  distributed lock (`pg_try_advisory_lock` from ADR-011 is not wired for it):
  running two backend replicas against one database would double-evaluate.
  Keep `backend` at one replica until a leader election exists (v2).
- **Default is OFF** — tests and ad-hoc `python -m app.main` runs never race
  the generate path; the Compose file sets `true`.
- The ticker only *evaluates alert rules*; it never generates telemetry and
  never runs retention (rollup/purge stays on-demand inside generate).

## 6. Alert lifecycle notes

- **Dedup:** partial unique index
  `uq_alert_events_open_fingerprint (fingerprint) WHERE status='OPEN'` — the DB
  guarantees one OPEN row per rule+scope; repeat breaches update it
  (`occurrence_count`, `value_peak`, `last_value`).
- **ACKNOWLEDGED-in-place:** ack records human ownership; it does not silence
  an ongoing breach. The engine keeps updating the *same* row while it is
  OPEN **or** ACKNOWLEDGED — the partial index only covers OPEN, so this
  in-place rule is what stops an ack from letting the next breach open a
  duplicate event.
- Escalation WARNING→CRITICAL never de-escalates; `RESOLVED`/`RECOVERED` are
  terminal — a later breach legitimately opens a **new** event (old row stays
  as history).

## 7. Routine verification (pre-demo checklist)

```powershell
docker compose ps                                   # 4/4, backend+db healthy
curl.exe -s -o NUL -w "%{http_code}`n" http://127.0.0.1:8089/          # 200
curl.exe -s http://127.0.0.1:8001/readyz                                    # 200
(Invoke-RestMethod http://127.0.0.1:9091/api/v1/targets).data.activeTargets[0].health  # up
cd backend  ; python -m pytest -q                    # 139 passed
cd ..\frontend ; npm run test                        # 41 passed
```
