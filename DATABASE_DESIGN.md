# NetVision — Database Design

**Phase:** 1 · **Status:** Draft for approval · **Date:** 2026-12-17
**Engine:** PostgreSQL 17 · **Access:** SQLAlchemy 2.0 (async) · **Migrations:** Alembic

---

## 1. Design principles

1. **Constraints live in the database**, not only in Pydantic: NOT NULL, UNIQUE, FK, CHECK.
2. **UTC everywhere**: every timestamp column is `TIMESTAMPTZ`, server default `now()`.
3. **Soft-delete users and devices** so audit and telemetry history stay attributable.
4. **Telemetry is append-only and bounded**: retention + rollups prevent unbounded growth.
5. **Every table earns its place** — necessity evaluated in §6.

## 2. ER diagram

```mermaid
erDiagram
    roles ||--o{ users : "assigned to"
    locations ||--o{ devices : "contains"
    locations ||--o{ subnets : "scoped to"
    vlans ||--o{ subnets : "realised by"
    vlans ||--o{ interfaces : "tagged on"
    devices ||--|{ interfaces : "has"
    devices ||--o{ telemetry_samples : "device-level rows"
    interfaces ||--o{ telemetry_samples : "interface-level rows"
    interfaces ||--o{ network_links : "endpoint A"
    interfaces ||--o{ network_links : "endpoint B"
    devices ||--o{ alert_events : "affected"
    alert_rules ||--o{ alert_events : "generates"
    users ||--o{ alert_events : "acknowledges/resolves"
    users ||--o{ simulation_scenarios : "starts"
    users ||--o{ alert_rules : "creates"
    users ||--o{ audit_logs : "performs action"

    roles {
        int id PK
        string name UK "ADMIN|NETWORK_OPERATOR|VIEWER"
        string description
    }
    users {
        int id PK
        string username UK
        string password_hash
        int role_id FK
        bool is_active
        int failed_attempts
        timestamptz locked_until
        timestamptz created_at
    }
    locations {
        int id PK
        int parent_id FK "self, nullable"
        string name
        string type "SITE|BUILDING|FLOOR|RACK"
        string code UK
    }
    devices {
        int id PK
        string hostname UK
        string type "ROUTER|SWITCH|SERVER|ENDPOINT"
        string vendor
        string model
        inet mgmt_ip UK
        int location_id FK
        string status "ONLINE|OFFLINE|DEGRADED|MAINTENANCE|DECOMMISSIONED"
        string serial UK "nullable"
        string os_image
        jsonb metadata
        timestamptz created_at
        timestamptz updated_at
    }
    interfaces {
        int id PK
        int device_id FK
        string name
        string mac "nullable UK"
        bigint speed_mbps
        string admin_status "UP|DOWN"
        string oper_status "UP|DOWN|TESTING"
        inet ip_address "nullable"
        int subnet_id FK "nullable"
        int vlan_id FK "nullable"
        string description
        timestamptz updated_at
    }
    vlans {
        int id PK
        int vlan_id UK "802.1Q id 1-4094"
        string name
        int location_id FK
        string purpose
    }
    subnets {
        int id PK
        cidr cidr UK "e.g. 10.10.0.128/26"
        inet gateway_ip
        int vlan_id FK "nullable"
        int location_id FK
        bool dhcp_enabled
        string description
    }
    network_links {
        int id PK
        int a_interface_id FK
        int b_interface_id FK
        string media "COPPER|FIBRE|SERIAL|WIRELESS"
        bigint speed_mbps
        string status "UP|DOWN|DEGRADED"
        timestamptz updated_at
    }
    telemetry_samples {
        bigint id PK
        int device_id FK
        int interface_id FK "nullable = device-level row"
        timestamptz ts
        numeric cpu_percent "nullable"
        numeric memory_percent "nullable"
        numeric latency_ms "nullable"
        numeric packet_loss_percent "nullable"
        numeric bandwidth_in_mbps "nullable"
        numeric bandwidth_out_mbps "nullable"
        bigint uptime_seconds "nullable"
        string interface_oper_status "nullable"
        string scenario_tag "nullable"
    }
    telemetry_rollups {
        bigint id PK
        int device_id FK
        int interface_id FK "nullable"
        string metric
        timestamptz bucket_start "5-minute date_bin"
        numeric avg_value
        numeric min_value
        numeric max_value
        int sample_count
    }
    alert_rules {
        int id PK
        string name UK
        string metric
        string scope_type "GLOBAL|DEVICE_TYPE|DEVICE|INTERFACE"
        string scope_ref "nullable"
        string comparator "GT|LT"
        numeric warning_threshold
        numeric critical_threshold
        int evaluation_window_seconds
        int persistence_samples
        int recovery_window_seconds
        bool enabled
        int created_by FK
        timestamptz created_at
        timestamptz updated_at
    }
    alert_events {
        bigint id PK
        int rule_id FK
        string scope_key "stable key for dedup"
        int device_id FK "nullable"
        string severity "WARNING|CRITICAL"
        string status "OPEN|ACKNOWLEDGED|RESOLVED|RECOVERED"
        timestamptz opened_at
        timestamptz last_seen_at
        timestamptz resolved_at
        bigint occurrence_count
        numeric value_at_open
        numeric value_peak
        int acknowledged_by FK "nullable"
        int resolved_by FK "nullable"
        string comment "nullable"
    }
    simulation_scenarios {
        int id PK
        string name
        string scenario_type "NORMAL|DEGRADED_CPU|LATENCY_SPIKE|PACKET_LOSS|LINK_FAILURE|RECOVERY"
        jsonb params
        bigint seed
        string status "RUNNING|STOPPED"
        timestamptz started_at
        timestamptz stopped_at
        int started_by FK
    }
    audit_logs {
        bigint id PK
        timestamptz ts
        int actor_user_id FK "nullable for system"
        string actor_username
        string action
        string resource_type
        string resource_id
        string outcome "SUCCESS|FAILURE"
        string request_id
        inet ip
        string user_agent
        jsonb details "redacted diff"
    }
    refresh_tokens {
        bigint id PK
        int user_id FK
        string token_hash UK
        timestamptz expires_at
        bool revoked
        timestamptz created_at
    }
```

## 3. Table-by-table specification

| Table | PK | Key constraints | Important indexes | Deletion rule |
|---|---|---|---|---|
| `roles` | `id` | `name` UNIQUE | — | No delete (seeded 3 rows) |
| `users` | `id` | `username` UNIQUE; `role_id` → `roles` | `role_id` | Soft delete (`is_active=false`) — audit/telemetry FKs need history |
| `locations` | `id` | `code` UNIQUE; `parent_id` self-FK | `parent_id` | RESTRICT if devices/subnets reference it |
| `devices` | `id` | `hostname` UNIQUE, `mgmt_ip` UNIQUE, `serial` UNIQUE (when present); `location_id` FK | `(status)`, `(type)`, `(location_id)`, trigram on `hostname` for search | **Soft delete** (`DECOMMISSIONED`); physical delete blocked (`RESTRICT`) while telemetry exists |
| `interfaces` | `id` | `UNIQUE(device_id, name)`; `mac` UNIQUE (when present); FKs to device/subnet/vlan | `(device_id)`, `(vlan_id)` | RESTRICT while links/samples reference; interfaces are removed only with decommission flows |
| `vlans` | `id` | `vlan_id` UNIQUE (802.1Q) | — | RESTRICT while subnets/interfaces reference |
| `subnets` | `id` | `cidr` UNIQUE; `vlan_id`, `location_id` FK | GIST on `cidr` optional | RESTRICT while referenced |
| `network_links` | `id` | `UNIQUE(a_interface_id, b_interface_id)`; CHECK `a_interface_id < b_interface_id` (prevents duplicate/reversed pairs) | both FK columns | CASCADE if an interface row is ever deleted |
| `telemetry_samples` | `id` (bigserial) | FKs RESTRICT to device (history preserved) | `(device_id, ts DESC)`, `(interface_id, ts DESC)`, `(ts)` for purge, `(scenario_tag)` | Purged by retention job (§5) |
| `telemetry_rollups` | `id` (bigserial) | `UNIQUE(device_id, interface_id, metric, bucket_start)` | `(metric, bucket_start)` | Purged after rollup retention (90 d) |
| `alert_rules` | `id` | `name` UNIQUE; thresholds CHECK `warning <> critical` direction sanity | `(enabled)` | Soft disable; RESTRICT if events reference |
| `alert_events` | `id` (bigserial) | **Partial UNIQUE `(rule_id, scope_key) WHERE status='OPEN'`** = dedup guarantee | `(status, severity)`, `(device_id, opened_at)`, `(rule_id)` | Never deleted in v1 (history); optional archive later |
| `simulation_scenarios` | `id` | — | `(status)` | Rows kept (bounded by manual use) |
| `audit_logs` | `id` (bigserial) | append-only: app exposes no update/delete | `(ts DESC)`, `(actor_user_id, ts)` | **Never deleted**; optional export-then-archive in a later phase |
| `refresh_tokens` | `id` | `token_hash` UNIQUE; FK user | `(expires_at)` | Purge expired/revoked opportunistically |
| `telemetry_rollups` / `refresh_tokens` | supporting | — | — | — |

### 3.1 Necessity evaluation (each table justified)

| Table | Necessary? | Reason |
|---|---|---|
| roles | ✅ | Explicit role records keep the permission matrix data-driven and interview-explainable; 3 rows, near-zero cost |
| users | ✅ | Auth, audit attribution, lockout state |
| locations | ✅ | FR-N1 requires location; hierarchy (site→floor→rack) supports realistic inventory without extra tables |
| devices | ✅ | Core entity of FR-N1 |
| interfaces | ✅ | FR-N1/FR-N2 require interfaces; bandwidth metrics hang off them |
| vlans | ✅ | FR-N2/FR-N3 logical overlay |
| subnets | ✅ | FR-N2/FR-N3 addressing model |
| network_links | ✅ | FR-N2 topology edges |
| telemetry_samples | ✅ | FR-N4/FR-N5 core time series |
| telemetry_rollups | ✅ | NFR-8: fast long-range charts without scanning raw rows |
| alert_rules | ✅ | FR-N6 configurability |
| alert_events | ✅ | FR-N6 history/dedup/lifecycle |
| simulation_scenarios | ✅ | FR-N4 scenario control + reproducibility record (seed, params) |
| audit_logs | ✅ | FR-N9 |
| refresh_tokens | ✅ (supporting) | Required for secure refresh rotation (FR-N8); trivial size |

Deliberately **not** created: `permissions` table (matrix is code + tests, ADR-001),
`metric_definitions` table (metrics are a fixed enum — avoids EAV anti-pattern),
`tenancy` tables (single tenant, §8.3 of REQUIREMENTS).

## 4. Timestamp, ID and type conventions

- IDs: `BIGSERIAL` for high-volume tables (samples, rollups, alerts, audit), `SERIAL` for
  entities. UUIDs rejected: no cross-system identity need, and bigint indexes are smaller.
- All timestamps `TIMESTAMPTZ` (UTC); the UI formats to the browser timezone.
- Metric values `NUMERIC(8,3)` — avoids float drift in threshold comparisons.
- Enums implemented as `TEXT + CHECK` (not PG `ENUM`) so adding a status value is an
  `ALTER ... ADD CONSTRAINT` that Alembic handles cleanly without enum-type churn.
- `inet`/`cidr` types for IPs and subnets: Postgres validates format and supports
  containment operators (useful for "which subnet owns 10.10.0.33" queries).

## 5. Telemetry retention and aggregation (NFR-8)

**Policy (defaults, configurable via settings):**

| Data | Retention | Mechanism |
|---|---|---|
| Raw `telemetry_samples` | **7 days** | Hourly purge job, batched `DELETE ... WHERE ts < now() - interval '7 days' LIMIT 10000` in a loop (avoids long locks) |
| 5-minute `telemetry_rollups` | **90 days** | Same job, `date_bin('5 minutes', ts)` upsert before raw rows covering that bucket are deleted |
| `alert_events` | Indefinite (project lifetime) | Small volume |
| `audit_logs` | Indefinite | Small volume, legally/architecturally append-only |

**Rollup metrics per bucket:** `avg`, `min`, `max`, `sample_count` for each metric —
sufficient for all FR-N7 charts. Missing buckets simply have no row (charts show gaps,
never fabricated zeros).

**Volume estimate — MEASURED against the actual Phase 2 schema (2026-12-17):** row sizes
were taken with `pg_column_size` on one inserted device-level row and one interface-level
row (insert → measure → `ROLLBACK`, dev DB left untouched): device row **88 B**, interface
row **91 B**. Counts are the seeded inventory (27 devices, 50 interfaces).

| Stream | Rows/day | Heap 7-day raw | Notes |
|---|---|---|---|
| Device samples: 27 × 2 880 (30 s) | 77 760 | ~46 MB | 544 320 rows / 7 d |
| Interface samples: 50 × 1 440 (60 s) | 72 000 | ~44 MB | 504 000 rows / 7 d |
| **Total raw** | **149 760** | **~90 MB heap; ≈ 130–140 MB with indexes (~1.5×)** | |
| Rollups (5-min × 90 d, ~25 series) | ~650/day | < 10 MB | aggregates only |

Target: whole database **< 500 MB** after a 7-day seeded run (NFR-8 acceptance) — the
measured estimate leaves ~3× headroom. Phase 5 re-checks the real number after backfill.

## 6. Alert deduplication mechanics (FR-N6)

```sql
CREATE UNIQUE INDEX uq_alert_open
    ON alert_events (rule_id, scope_key)
    WHERE status = 'OPEN';
```

- The engine always `INSERT ... ON CONFLICT` upserts against this index: an open alert for
  the same rule+scope can never duplicate; instead `occurrence_count` and `last_seen_at`
  are bumped. 1 000 breaching samples ⇒ 1 open alert (REQUIREMENTS FR-N6 acceptance).
- `scope_key` = `GLOBAL` | `TYPE:ROUTER` | `DEV:{device_id}` | `IF:{interface_id}` —
  stable string so the partial index works regardless of scope shape.

**Telemetry ingestion dedup (implemented Phase 2, enforced by the database):**
`UNIQUE (device_id, interface_id, ts) NULLS NOT DISTINCT` (PostgreSQL 17) rejects
duplicates of *both* interface-level and device-level (`interface_id IS NULL`) samples —
writers use `ON CONFLICT DO NOTHING` for retry-safe batch ingestion.

**Scheduler / single-writer protection (documented Phase 2, implemented Phase 5 —
ADR-011):** the telemetry generator runs in a single uvicorn worker and takes a
`pg_try_advisory_lock` before generating; the unique constraints above remain the final
defense if two writers ever race. No exactly-once delivery is claimed — the guarantee is
*at-most-once per (device, interface, ts)*, enforced by the database.

## 7. Design trade-offs (important ones)

1. **Wide telemetry row vs. long (metric, value) row** → chose **wide**: dashboards read
   one row per sample instead of pivoting 8 rows; metric set is fixed so null columns are
   acceptable. Cost: adding a metric = new column (Alembic migration) — acceptable.
2. **`devices.mgmt_ip` denormalised from the management interface** → keeps FR-N1 search
   simple and indexed; invariant enforced in the device service (single writer). Trade-off
   accepted for query ergonomics.
3. **No physical device deletion** → history (samples, alerts, audit) stays referentially
   valid; `DECOMMISSIONED` status gives the operational semantic instead.
4. **Retention by DELETE job, not native partitioning** → partitioning would be the
   textbook answer at scale, but adds Alembic/attach complexity for a single-dev project.
   ADR-006 records the revisit condition (> 1 GB or > 30-day raw retention desired).
5. **Soft user delete** → preserves audit attribution forever (who acknowledged what).
6. **CHECK-text "enums"** → slightly more verbose app code, far simpler migrations.
7. **Rollups computed in-app** (SQL `date_bin`) instead of external TSDB → one database,
   honest scope; Prometheus still exists for *application* metrics only (ARCHITECTURE §9).

## 8. Seed data strategy

- One idempotent seed (re-runnable): roles, users (`admin`, `operator`, `viewer` —
  passwords from env, never committed), locations, the full NETWORK_DESIGN inventory,
  VLANs, subnets, links, default alert rules, and a **7-day seeded telemetry backfill**
  for charts. Backfill uses the same generator code path as live sampling → tests can
  assert live/backfill equivalence.
