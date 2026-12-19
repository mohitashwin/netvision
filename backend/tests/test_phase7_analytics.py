"""Phase 7: analytics overview — formulas, explicit nulls, window validation.

Deterministic formula checks:
  * baseline window (2026-12-18 00:00..02:00): 12 device-level samples per
    device on 10-minute marks -> 12 covered buckets of 60 (20.0% coverage),
    no interface samples -> availability_pct NULL (never zero),
    12 trend buckets x 27 samples.
  * interface evidence: availability_pct = 100 * up / known exactly
    (0.0 / 50.0 / 100.0), NULL only when there is no evidence.
  * MTTR: AVG(completed - opened) over incidents completed in the window;
    sample_size 0 -> NULL + documented note.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest_asyncio
from sqlalchemy import delete

from app.db.session import get_sessionmaker
from app.modules.alerts.models import AlertEvent, AlertRule
from app.modules.telemetry.models import TelemetrySample

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731

BASE_FROM = "2026-12-18T00:00:00+00:00"
BASE_TO = "2026-12-18T02:00:00+00:00"


@pytest_asyncio.fixture(autouse=True)
async def _clean_alerts():
    yield
    async with get_sessionmaker()() as s:
        await s.execute(delete(AlertEvent))
        await s.execute(delete(AlertRule))
        await s.commit()


async def _overview(client, token: str, from_: str, to: str) -> dict:
    r = await client.get(
        "/api/v1/analytics/overview", params={"from": from_, "to": to}, headers=H(token)
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _item(body: dict, device_id: int) -> dict:
    for item in body["availability"]["items"]:
        if item["device_id"] == device_id:
            return item
    raise AssertionError(f"device {device_id} missing from availability items")


async def _create_rule(client, token: str, name: str) -> dict:
    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": name,
            "metric": "latency_ms",
            "scope_type": "GLOBAL",
            "comparator": "GT",
            "warning_threshold": 40.0,
            "critical_threshold": 80.0,
            "evaluation_window_seconds": 60,
            "persistence_samples": 1,
            "recovery_window_seconds": 60,
        },
        headers=H(token),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _insert(ts: datetime, **values) -> None:
    async with get_sessionmaker()() as s:
        s.add(TelemetrySample(recorded_at=ts, **values))
        await s.commit()


# ------------------------------------------------------------- auth/window


async def test_overview_auth_and_window_validation(client, login, demo_users_ready):
    viewer = await login("viewer")
    body = await _overview(client, viewer, BASE_FROM, BASE_TO)
    assert body["source"] == "synthetic"
    assert body["interval_seconds"] > 0
    assert body["mttr"]["mttr_seconds"] is None or body["mttr"]["sample_size"] > 0

    # unauthenticated -> 401
    r = await client.get("/api/v1/analytics/overview", params={"from": BASE_FROM, "to": BASE_TO})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_MISSING"

    # to < from -> 422; missing window -> 422
    r = await client.get(
        "/api/v1/analytics/overview",
        params={"from": BASE_TO, "to": BASE_FROM},
        headers=H(viewer),
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = await client.get("/api/v1/analytics/overview", headers=H(viewer))
    assert r.status_code == 422


# --------------------------------------------------------------- formulas


async def test_overview_empty_window_reports_nulls_not_zeros(client, login, demo_users_ready):
    viewer = await login("viewer")
    body = await _overview(client, viewer, "2030-01-01T00:00:00+00:00", "2030-01-01T01:00:00+00:00")

    assert body["trends"]["items"] == []
    assert body["top_interfaces"]["items"] == []
    assert body["flapping"]["items"] == []

    mttr = body["mttr"]
    assert mttr["sample_size"] == 0
    assert mttr["mttr_seconds"] is None
    assert mttr["note"] == "No recovered incidents in window."

    for item in body["availability"]["items"]:
        assert item["availability_pct"] is None  # no evidence -> NULL, never 0
        assert item["coverage_pct"] == 0.0  # gap reported explicitly
        assert item["interface_samples"] == 0
        assert item["buckets_covered"] == 0


async def test_overview_baseline_coverage_and_trends(client, login, demo_users_ready):
    viewer = await login("viewer")
    body = await _overview(client, viewer, BASE_FROM, BASE_TO)

    # 2h window -> 120s buckets -> 60 total; 12 marks (00:00..01:50) land in
    # 12 distinct buckets -> 20.0% coverage for every seeded device.
    avail = body["availability"]
    assert avail["bucket_seconds"] == 120
    d1 = await _item(body, 1)
    assert d1["buckets_total"] == 60
    assert d1["buckets_covered"] == 12
    assert d1["coverage_pct"] == 20.0
    assert d1["availability_pct"] is None  # baseline has no interface samples
    assert d1["interface_samples"] == 0

    # trends: 12 buckets, 27 device-level samples each, values in normal bounds
    trends = body["trends"]
    assert trends["bucket_seconds"] == 120
    assert len(trends["items"]) == 12
    assert all(t["samples"] == 27 for t in trends["items"])
    for t in trends["items"]:
        assert t["avg_latency_ms"] is not None
        assert 2.0 <= t["avg_latency_ms"] <= 15.0
        assert t["avg_packet_loss_pct"] is not None
        assert 0.0 <= t["avg_packet_loss_pct"] <= 0.2

    # no interface-level samples and no alert events inside the baseline window
    assert body["top_interfaces"]["items"] == []
    assert body["flapping"]["items"] == []
    assert body["mttr"]["sample_size"] == 0
    assert body["mttr"]["mttr_seconds"] is None


async def test_availability_formula_with_interface_evidence(client, login, demo_users_ready):
    viewer = await login("viewer")
    # Fixed timestamps keep this window free of rows written by other tests
    # (baseline uses 12-18, test_seed uses 12-17, generates use "now").
    t_up = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    t_down = t_up - timedelta(seconds=30)

    iface1 = (
        await client.get(
            "/api/v1/interfaces", params={"device_id": 1, "page_size": 1}, headers=H(viewer)
        )
    ).json()["items"][0]
    iface2 = (
        await client.get(
            "/api/v1/interfaces", params={"device_id": 2, "page_size": 1}, headers=H(viewer)
        )
    ).json()["items"][0]

    # device 1: device-level row (coverage) + one interface row that is DOWN
    await _insert(t_up, device_id=1, interface_id=None, cpu_pct=42.0, latency_ms=5.0)
    await _insert(
        t_up, device_id=1, interface_id=iface1["id"], bandwidth_util_pct=42.0, interface_up=False
    )
    # device 2: two interface rows on one interface -> 1 up + 1 down = 50%
    await _insert(
        t_up, device_id=2, interface_id=iface2["id"], bandwidth_util_pct=80.0, interface_up=True
    )
    await _insert(
        t_down, device_id=2, interface_id=iface2["id"], bandwidth_util_pct=60.0, interface_up=False
    )

    window_from = (t_down - timedelta(seconds=1)).isoformat()
    window_to = t_up.isoformat()
    body = await _overview(client, viewer, window_from, window_to)

    d1 = await _item(body, 1)
    assert d1["availability_pct"] == 0.0  # evidence exists: 0 of 1 up
    assert d1["interface_samples"] == 1
    assert d1["coverage_pct"] == 100.0  # device-level row in the single bucket

    d2 = await _item(body, 2)
    assert d2["availability_pct"] == 50.0  # 1 up / 2 known
    assert d2["interface_samples"] == 2
    assert d2["coverage_pct"] == 0.0  # no device-level row: reported, not hidden

    # every other device: no evidence at all
    for item in body["availability"]["items"]:
        if item["device_id"] in (1, 2):
            continue
        assert item["availability_pct"] is None
        assert item["coverage_pct"] == 0.0

    # trends: only device 1 has a device-level sample -> 1 bucket, avg 5.0 ms
    assert len(body["trends"]["items"]) == 1
    assert body["trends"]["items"][0]["avg_latency_ms"] == 5.0
    assert body["trends"]["items"][0]["samples"] == 1

    # top interfaces: iface2 avg (80+60)/2 = 70 before iface1's 42
    top = body["top_interfaces"]["items"]
    assert len(top) == 2
    assert top[0]["interface_id"] == iface2["id"]
    assert top[0]["avg_util_pct"] == 70.0 and top[0]["max_util_pct"] == 80.0
    assert top[0]["samples"] == 2
    assert top[1]["interface_id"] == iface1["id"]
    assert top[1]["avg_util_pct"] == 42.0
    assert top[1]["samples"] == 1
    assert top[0]["avg_util_pct"] >= top[1]["avg_util_pct"]  # sorted desc

    # no events in this window
    assert body["flapping"]["items"] == []
    assert body["mttr"]["sample_size"] == 0


async def test_overview_after_generate(client, login, demo_users_ready):
    operator = await login("operator")
    epoch = int(datetime.now(UTC).timestamp()) // 60 * 60
    ts = datetime.fromtimestamp(epoch, tz=UTC)
    async with get_sessionmaker()() as s:
        await s.execute(delete(TelemetrySample).where(TelemetrySample.recorded_at == ts))
        await s.commit()
    r = await client.post(
        "/api/v1/telemetry/generate",
        json={"ticks": 1, "mode": "normal"},
        headers=H(operator),
    )
    assert r.status_code == 200, r.text

    body = await _overview(client, operator, ts.isoformat(), ts.isoformat())

    # normal mode: every interface reports UP -> 100% where evidence exists
    assert body["availability"]["items"]
    for item in body["availability"]["items"]:
        assert item["availability_pct"] == 100.0, item
        assert item["coverage_pct"] == 100.0, item
        assert item["interface_samples"] >= 1

    # one bucket with all 27 device-level samples
    assert len(body["trends"]["items"]) == 1
    assert body["trends"]["items"][0]["samples"] >= 27

    top = body["top_interfaces"]["items"]
    assert top, "expected interface utilisation after generate"
    utils = [t["avg_util_pct"] for t in top]
    assert utils == sorted(utils, reverse=True)
    assert all(0.0 <= u <= 100.0 for u in utils)

    assert body["mttr"]["sample_size"] == 0
    assert body["mttr"]["mttr_seconds"] is None


async def test_mttr_and_flapping_formulas(client, login, db, demo_users_ready):
    operator = await login("operator")
    rule = await _create_rule(client, operator, "p7-analytics-rule")
    t0 = datetime(2026, 12, 18, 0, 0, tzinfo=UTC)

    db.add(
        AlertEvent(
            rule_id=rule["id"],
            scope_key="device:1",
            fingerprint=f"{rule['id']}:device:1",
            device_id=1,
            severity="WARNING",
            status="RESOLVED",
            opened_at=t0,
            last_seen_at=t0,
            resolved_at=t0 + timedelta(minutes=10),
            occurrence_count=1,
            message="a",
        )
    )
    db.add(
        AlertEvent(
            rule_id=rule["id"],
            scope_key="device:2",
            fingerprint=f"{rule['id']}:device:2",
            device_id=2,
            severity="CRITICAL",
            status="RECOVERED",
            opened_at=t0,
            last_seen_at=t0,
            recovered_at=t0 + timedelta(minutes=20),
            occurrence_count=1,
            message="b",
        )
    )
    # outside the window -> must not affect the average or the counts
    db.add(
        AlertEvent(
            rule_id=rule["id"],
            scope_key="device:3",
            fingerprint=f"{rule['id']}:device:3",
            device_id=3,
            severity="WARNING",
            status="RESOLVED",
            opened_at=datetime(2026, 12, 17, 0, 0, tzinfo=UTC),
            last_seen_at=datetime(2026, 12, 17, 0, 0, tzinfo=UTC),
            resolved_at=datetime(2026, 12, 17, 0, 5, tzinfo=UTC),
            occurrence_count=1,
            message="c",
        )
    )
    await db.commit()

    body = await _overview(client, operator, BASE_FROM, "2026-12-18T00:30:00+00:00")

    mttr = body["mttr"]
    assert mttr["sample_size"] == 2
    # (600s resolved + 1200s recovered) / 2 = 900s
    assert mttr["mttr_seconds"] == 900.0
    assert mttr["note"] is None

    flapping = {f["device_id"]: f for f in body["flapping"]["items"]}
    assert set(flapping) == {1, 2}  # device 3's event opened outside the window
    assert flapping[1]["events"] == 1 and flapping[1]["warning"] == 1
    assert flapping[1]["critical"] == 0
    assert flapping[2]["events"] == 1 and flapping[2]["critical"] == 1
    assert flapping[2]["warning"] == 0
