"""Phase 5: synthetic telemetry — determinism, bounds, windowing, RBAC, audit.

Determinism/bounds are unit-tested against the generator; API tests use a
purge-then-generate helper so exact row counts never depend on wall-clock
minute boundaries (the generator dedups on (device, interface, recorded_at)).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest_asyncio
from sqlalchemy import delete, select, update

from app.db.session import get_sessionmaker
from app.modules.audit.models import AuditLog
from app.modules.inventory.models import Interface
from app.modules.telemetry import generator
from app.modules.telemetry.models import SimulationScenario, TelemetryRollup, TelemetrySample
from app.modules.telemetry.retention import rollup_and_purge

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731

UTC = UTC
BASE = datetime(2026, 12, 18, 0, 0, tzinfo=UTC)


@pytest_asyncio.fixture(autouse=True)
async def _deactivate_scenarios():
    """Never leak an active scenario into the next test."""
    yield
    async with get_sessionmaker()() as s:
        await s.execute(
            update(SimulationScenario)
            .where(SimulationScenario.is_active.is_(True))
            .values(is_active=False, ended_at=None)
        )
        await s.commit()


async def _purge_generate_epochs(ticks: int) -> list[datetime]:
    """Delete rows at the epochs `generate` is about to write (committed)."""
    interval = 60
    now_epoch = int(datetime.now(UTC).timestamp()) // interval * interval
    epochs = [datetime.fromtimestamp(now_epoch - i * interval, tz=UTC) for i in range(ticks)]
    async with get_sessionmaker()() as s:
        await s.execute(delete(TelemetrySample).where(TelemetrySample.recorded_at.in_(epochs)))
        await s.commit()
    return epochs


async def _purge_recorded_range(start_iso: str, end_iso: str) -> None:
    """Teardown: delete exactly the rows one generate call wrote.

    Breaching rows (degraded 45-90 ms, link_failure 250-600 ms) would
    otherwise linger inside later suites' alert evaluation windows and
    skew value_peak / severity assertions (Phase 7 engine tests).
    """
    start = datetime.fromisoformat(start_iso)
    end = datetime.fromisoformat(end_iso)
    async with get_sessionmaker()() as s:
        await s.execute(
            delete(TelemetrySample).where(
                TelemetrySample.recorded_at >= start,
                TelemetrySample.recorded_at <= end,
            )
        )
        await s.commit()


def _ctx(mode: str, **kw) -> generator.GeneratorContext:
    return generator.GeneratorContext(mode=mode, **kw)


# ------------------------------------------------------------- generator --


def test_generator_is_deterministic():
    ts = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    ctx = _ctx("normal", seed=42)
    a = generator.device_row(ctx, 7, ts)
    b = generator.device_row(ctx, 7, ts)
    assert a == b
    # Different device -> different stream (not a constant payload)
    c = generator.device_row(ctx, 8, ts)
    assert c["cpu_pct"] != a["cpu_pct"] or c["memory_pct"] != a["memory_pct"]
    # Interface rows are deterministic too
    ia = generator.interface_row(ctx, 3, 7, 1000, ts)
    ib = generator.interface_row(ctx, 3, 7, 1000, ts)
    assert ia == ib
    assert a["source"] == ib["source"] == "synthetic"


def test_generator_bounds_by_mode():
    ts = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    cases = {
        # mode: (cpu, memory, latency, loss)
        "normal": ((8.0, 45.0), (30.0, 60.0), (2.0, 15.0), (0.0, 0.2)),
        "degraded": ((75.0, 95.0), (70.0, 92.0), (45.0, 90.0), (0.5, 2.0)),
        "recovery": ((20.0, 55.0), (40.0, 70.0), (8.0, 25.0), (0.0, 0.5)),
    }
    for mode, (cpu_b, mem_b, lat_b, loss_b) in cases.items():
        row = generator.device_row(_ctx(mode), 1, ts)
        assert cpu_b[0] <= row["cpu_pct"] <= cpu_b[1], (mode, row)
        assert mem_b[0] <= row["memory_pct"] <= mem_b[1], (mode, row)
        assert lat_b[0] <= row["latency_ms"] <= lat_b[1], (mode, row)
        assert loss_b[0] <= row["packet_loss_pct"] <= loss_b[1], (mode, row)
        assert row["interface_id"] is None and row["interface_up"] is None
        assert row["uptime_seconds"] is not None

    iface = generator.interface_row(_ctx("normal"), 5, 1, 1000, ts)
    assert iface["interface_up"] is True
    assert 0.0 <= iface["bandwidth_util_pct"] <= 40.0
    assert iface["bandwidth_in_mbps"] >= 0 and iface["bandwidth_out_mbps"] >= 0
    assert iface["cpu_pct"] is None and iface["uptime_seconds"] is None


def test_generator_link_failure_state_transitions():
    ts = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    # affect_all: every interface goes down with loss/latency spikes
    ctx = _ctx("link_failure", affect_all=True)
    dev = generator.device_row(ctx, 1, ts)
    assert 6.0 <= dev["packet_loss_pct"] <= 12.0
    assert 250.0 <= dev["latency_ms"] <= 600.0
    iface = generator.interface_row(ctx, 9, 1, 1000, ts)
    assert iface["interface_up"] is False
    assert iface["bandwidth_in_mbps"] == 0.0 and iface["bandwidth_util_pct"] == 0.0
    assert 6.0 <= iface["packet_loss_pct"] <= 12.0

    # targeted: only the affected interface fails, the other stays healthy
    ctx2 = _ctx("link_failure", affected_interface_ids=frozenset({9}))
    down = generator.interface_row(ctx2, 9, 1, 1000, ts)
    up = generator.interface_row(ctx2, 10, 1, 1000, ts)
    assert down["interface_up"] is False
    assert up["interface_up"] is True
    assert up["packet_loss_pct"] <= 0.3


# ------------------------------------------------------------------ list --


async def test_scenario_list_all_modes(client, login, demo_users_ready):
    token = await login("viewer")  # inventory:read
    r = await client.get("/api/v1/simulation/scenarios", headers=H(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 4
    assert {i["mode"] for i in body["items"]} == {
        "normal",
        "degraded",
        "link_failure",
        "recovery",
    }
    assert all(i["is_active"] is False for i in body["items"])
    assert all("parameters" in i and "seed" in i for i in body["items"])

    r2 = await client.get(
        "/api/v1/simulation/scenarios", params={"mode": "degraded"}, headers=H(token)
    )
    assert r2.status_code == 200 and r2.json()["total"] == 1


# ------------------------------------------------------------ lifecycle ---


async def test_scenario_start_stop_and_audit(client, login, db, demo_users_ready):
    token = await login("operator")
    r = await client.post("/api/v1/simulation/scenarios/1/start", headers=H(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_active"] is True
    assert body["started_at"] is not None and body["ended_at"] is None
    assert body["started_by"] is not None

    started = (
        (
            await db.execute(
                select(AuditLog)
                .where(
                    AuditLog.action == "simulation.scenario_started",
                    AuditLog.resource_id == "1",
                    AuditLog.outcome == "SUCCESS",
                )
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert started is not None, "scenario_started audit entry missing"
    assert started.actor_username == "operator"

    # double start -> 409; another scenario while active -> 409
    r2 = await client.post("/api/v1/simulation/scenarios/1/start", headers=H(token))
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "SCENARIO_ALREADY_ACTIVE"
    r3 = await client.post("/api/v1/simulation/scenarios/2/start", headers=H(token))
    assert r3.status_code == 409
    assert r3.json()["error"]["code"] == "ACTIVE_SCENARIO_EXISTS"

    # unknown scenario -> 404
    r4 = await client.post("/api/v1/simulation/scenarios/999999/start", headers=H(token))
    assert r4.status_code == 404
    assert r4.json()["error"]["code"] == "SCENARIO_NOT_FOUND"

    r5 = await client.post("/api/v1/simulation/scenarios/1/stop", headers=H(token))
    assert r5.status_code == 200, r5.text
    stopped_body = r5.json()
    assert stopped_body["is_active"] is False
    assert stopped_body["ended_at"] is not None

    stopped = (
        (
            await db.execute(
                select(AuditLog)
                .where(
                    AuditLog.action == "simulation.scenario_stopped",
                    AuditLog.resource_id == "1",
                    AuditLog.outcome == "SUCCESS",
                )
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert stopped is not None, "scenario_stopped audit entry missing"

    r6 = await client.post("/api/v1/simulation/scenarios/1/stop", headers=H(token))
    assert r6.status_code == 409
    assert r6.json()["error"]["code"] == "SCENARIO_NOT_ACTIVE"


async def test_scenario_rbac_viewer_cannot_run(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.post("/api/v1/simulation/scenarios/1/start", headers=H(token))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "INSUFFICIENT_ROLE"
    r2 = await client.post("/api/v1/simulation/scenarios/1/stop", headers=H(token))
    assert r2.status_code == 403


# -------------------------------------------------------------- generate --


async def test_generate_exact_batch_and_determinism(client, login, demo_users_ready):
    token = await login("operator")
    await _purge_generate_epochs(ticks=1)

    r = await client.post(
        "/api/v1/telemetry/generate", json={"ticks": 1, "mode": "normal"}, headers=H(token)
    )
    assert r.status_code == 200, r.text
    body = r.json()
    factor = body["devices_sampled"] + body["interfaces_sampled"]
    assert body["devices_sampled"] >= 27 and body["interfaces_sampled"] >= 71
    assert body["rows_written"] == factor, body
    assert body["mode"] == "normal" and body["scenario_id"] is None
    assert body["source"] == "synthetic"
    assert body["recorded_from"] == body["recorded_to"]

    # Same window twice -> identical rows (deterministic ingestion)
    params = {"from": body["recorded_from"], "to": body["recorded_to"]}
    h1 = await client.get("/api/v1/telemetry/devices/1", params=params, headers=H(token))
    h2 = await client.get("/api/v1/telemetry/devices/1", params=params, headers=H(token))
    assert h1.status_code == 200 and h2.status_code == 200
    assert h1.json() == h2.json()
    items = h1.json()["items"]
    assert len(items) == 1
    row = items[0]
    assert row["source"] == "synthetic"
    assert 8.0 <= row["cpu_pct"] <= 45.0
    assert 2.0 <= row["latency_ms"] <= 15.0


async def test_generate_degraded_mode_values(client, login, demo_users_ready):
    token = await login("operator")
    await _purge_generate_epochs(ticks=1)
    r = await client.post(
        "/api/v1/telemetry/generate", json={"ticks": 1, "mode": "degraded"}, headers=H(token)
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "degraded"
    assert body["rows_written"] == body["devices_sampled"] + body["interfaces_sampled"]

    params = {"from": body["recorded_from"], "to": body["recorded_to"]}
    series = await client.get("/api/v1/telemetry/devices/1", params=params, headers=H(token))
    row = series.json()["items"][0]
    assert 75.0 <= row["cpu_pct"] <= 95.0
    assert 45.0 <= row["latency_ms"] <= 90.0
    assert 0.5 <= row["packet_loss_pct"] <= 2.0

    # Leak-free teardown: these rows would otherwise breach later alert rules.
    await _purge_recorded_range(body["recorded_from"], body["recorded_to"])


async def test_generate_rejects_out_of_range(client, login, demo_users_ready):
    token = await login("operator")
    r = await client.post("/api/v1/telemetry/generate", json={"ticks": 11}, headers=H(token))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    r2 = await client.post(
        "/api/v1/telemetry/generate", json={"mode": "meltdown"}, headers=H(token)
    )
    assert r2.status_code == 422


async def test_generate_rbac(client, login, demo_users_ready):
    viewer = await login("viewer")
    r = await client.post("/api/v1/telemetry/generate", json={}, headers=H(viewer))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "INSUFFICIENT_ROLE"
    admin = await login("admin")
    await _purge_generate_epochs(ticks=1)
    r2 = await client.post("/api/v1/telemetry/generate", json={}, headers=H(admin))
    assert r2.status_code == 200, r2.text


async def test_generate_uses_active_scenario(client, login, db, demo_users_ready):
    token = await login("operator")
    # scenario 3 = link_failure with affect_all
    start = await client.post("/api/v1/simulation/scenarios/3/start", headers=H(token))
    assert start.status_code == 200, start.text

    await _purge_generate_epochs(ticks=1)
    r = await client.post("/api/v1/telemetry/generate", json={"ticks": 1}, headers=H(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "link_failure"
    assert body["scenario_id"] == 3
    assert body["rows_written"] == body["devices_sampled"] + body["interfaces_sampled"]

    # state transition proof: affected interface rows are DOWN with high loss
    ifaces = (
        (await db.execute(select(Interface.id).order_by(Interface.id).limit(1))).scalars().all()
    )
    iface_id = ifaces[0]
    params = {"from": body["recorded_from"], "to": body["recorded_to"]}
    series = await client.get(
        f"/api/v1/telemetry/interfaces/{iface_id}", params=params, headers=H(token)
    )
    assert series.status_code == 200, series.text
    items = series.json()["items"]
    assert len(items) == 1
    row = items[0]
    assert row["interface_up"] is False
    assert 6.0 <= row["packet_loss_pct"] <= 12.0
    assert 250.0 <= row["latency_ms"] <= 600.0
    assert row["bandwidth_util_pct"] == 0.0

    stop = await client.post("/api/v1/simulation/scenarios/3/stop", headers=H(token))
    assert stop.status_code == 200

    # Leak-free teardown: link_failure rows (250-600 ms latency) would
    # otherwise sit inside later suites' alert evaluation windows.
    await _purge_recorded_range(body["recorded_from"], body["recorded_to"])


# ---------------------------------------------------------- read APIs -----


async def test_latest_per_device_pagination_and_filter(client, login, demo_users_ready):
    token = await login("viewer")  # analytics:read
    r = await client.get("/api/v1/telemetry/latest", params={"page_size": 10}, headers=H(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["page"] == 1 and body["page_size"] == 10
    assert body["total"] >= 27  # seeded baseline; later tests may add devices
    assert len(body["items"]) <= 10
    assert all(i["interface_id"] is None for i in body["items"])
    assert all(i["cpu_pct"] is not None for i in body["items"])
    # one row per device
    ids = [i["device_id"] for i in body["items"]]
    assert len(ids) == len(set(ids))

    r1 = (await client.get("/api/v1/devices", params={"search": "HQ-R1"}, headers=H(token))).json()
    r1_id = r1["items"][0]["id"]
    r2 = await client.get("/api/v1/telemetry/latest", params={"device_id": r1_id}, headers=H(token))
    assert r2.status_code == 200
    assert r2.json()["total"] == 1
    assert r2.json()["items"][0]["device_id"] == r1_id


async def test_device_series_window_limit_interval(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.get("/api/v1/devices", params={"search": "HQ-R1"}, headers=H(token))
    device_id = r.json()["items"][0]["id"]

    # baseline: 12 samples at 10-minute marks 00:00..01:50 on 2026-12-18
    full = await client.get(
        f"/api/v1/telemetry/devices/{device_id}",
        params={"from": "2026-12-18T00:00:00+00:00", "to": "2026-12-18T01:50:00+00:00"},
        headers=H(token),
    )
    assert full.status_code == 200, full.text
    assert len(full.json()["items"]) == 12
    times = [i["recorded_at"] for i in full.json()["items"]]
    assert times == sorted(times)  # oldest first

    window = await client.get(
        f"/api/v1/telemetry/devices/{device_id}",
        params={"from": "2026-12-18T00:00:00+00:00", "to": "2026-12-18T00:50:00+00:00"},
        headers=H(token),
    )
    assert len(window.json()["items"]) == 6

    limited = await client.get(
        f"/api/v1/telemetry/devices/{device_id}",
        params={"from": "2026-12-18T00:00:00+00:00", "limit": 3},
        headers=H(token),
    )
    assert len(limited.json()["items"]) == 3

    # hourly grid: only 00:00 and 01:00 survive interval=3600
    hourly = await client.get(
        f"/api/v1/telemetry/devices/{device_id}",
        params={
            "from": "2026-12-18T00:00:00+00:00",
            "to": "2026-12-18T01:50:00+00:00",
            "interval": 3600,
        },
        headers=H(token),
    )
    assert len(hourly.json()["items"]) == 2
    assert {i["recorded_at"][:13] for i in hourly.json()["items"]} == {
        "2026-12-18T00",
        "2026-12-18T01",
    }

    # invalid range -> 422; unknown device -> 404
    bad = await client.get(
        f"/api/v1/telemetry/devices/{device_id}",
        params={"from": "2026-12-18T02:00:00+00:00", "to": "2026-12-18T01:00:00+00:00"},
        headers=H(token),
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
    missing = await client.get("/api/v1/telemetry/devices/999999", headers=H(token))
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "DEVICE_NOT_FOUND"


async def test_interface_series_and_404(client, login, demo_users_ready):
    token = await login("operator")
    iface_id = (
        (await client.get("/api/v1/interfaces", params={"page_size": 1}, headers=H(token))).json()
    )["items"][0]["id"]

    await _purge_generate_epochs(ticks=1)
    g = await client.post("/api/v1/telemetry/generate", json={"ticks": 1}, headers=H(token))
    assert g.status_code == 200
    body = g.json()

    r = await client.get(
        f"/api/v1/telemetry/interfaces/{iface_id}",
        params={"from": body["recorded_from"], "to": body["recorded_to"]},
        headers=H(token),
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["interface_id"] == iface_id
    assert items[0]["interface_up"] is True
    assert items[0]["bandwidth_util_pct"] is not None

    missing = await client.get("/api/v1/telemetry/interfaces/999999", headers=H(token))
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "INTERFACE_NOT_FOUND"


# ------------------------------------------------------------- retention --


async def test_retention_rollup_and_purge(db):
    old = datetime(2026, 11, 1, 3, 10, tzinfo=UTC)
    db.add(
        TelemetrySample(
            device_id=1, interface_id=None, recorded_at=old, cpu_pct=40.0, memory_pct=50.0
        )
    )
    db.add(
        TelemetrySample(
            device_id=1, interface_id=None, recorded_at=old + timedelta(minutes=10), cpu_pct=60.0
        )
    )
    iface = (
        (
            await db.execute(
                select(Interface.id).where(Interface.device_id == 1).order_by(Interface.id).limit(1)
            )
        )
        .scalars()
        .first()
    )
    assert iface is not None
    db.add(
        TelemetrySample(
            device_id=1,
            interface_id=iface,
            recorded_at=old,
            bandwidth_in_mbps=100.0,
            bandwidth_out_mbps=40.0,
            bandwidth_util_pct=10.0,
            interface_up=True,
        )
    )
    await db.flush()

    result = await rollup_and_purge(
        db, retention_days=7, now=datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    )
    assert result["purged_rows"] == 3
    assert result["rolled_buckets"] >= 2

    purged = (
        (await db.execute(select(TelemetrySample).where(TelemetrySample.recorded_at < old)))
        .scalars()
        .all()
    )
    assert purged == []
    # baseline rows (2026-12-18) survive the 7-day cutoff
    baseline = (
        (
            await db.execute(
                select(TelemetrySample).where(
                    TelemetrySample.recorded_at >= datetime(2026, 12, 18, tzinfo=UTC),
                    TelemetrySample.interface_id.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(baseline) >= 12

    cpu_rollups = (
        (
            await db.execute(
                select(TelemetryRollup).where(
                    TelemetryRollup.device_id == 1, TelemetryRollup.metric == "cpu_pct"
                )
            )
        )
        .scalars()
        .all()
    )
    assert cpu_rollups, "cpu rollup rows missing"
    for row in cpu_rollups:
        assert row.sample_count > 0
        assert row.min_value <= row.avg_value <= row.max_value

    if_rollups = (
        (
            await db.execute(
                select(TelemetryRollup).where(
                    TelemetryRollup.device_id == 1,
                    TelemetryRollup.interface_id == iface,
                    TelemetryRollup.metric == "bandwidth_in_mbps",
                )
            )
        )
        .scalars()
        .all()
    )
    assert if_rollups and if_rollups[0].sample_count == 1

    # fixture rolls the transaction back — nothing above is persisted
