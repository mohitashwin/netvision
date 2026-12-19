"""Phase 7: alert rules + threshold engine — dedup, escalation, recovery,
persistence, transitions (409), RBAC, audit.

Engine tests drive the REAL generate endpoint: exact-value samples are
pre-inserted at the epochs `generate` is about to write, so the ON CONFLICT
skip keeps them and the engine evaluates deterministic values instead of
random generator output.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest_asyncio
from sqlalchemy import delete, select, update

from app.db.session import get_sessionmaker
from app.modules.alerts.models import AlertEvent, AlertRule
from app.modules.audit.models import AuditLog
from app.modules.telemetry.models import TelemetrySample

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731
INTERVAL = 60


@pytest_asyncio.fixture(autouse=True)
async def _clean_alerts():
    """Alert rules/events are never seeded — wipe them after every test."""
    yield
    async with get_sessionmaker()() as s:
        await s.execute(delete(AlertEvent))
        await s.execute(delete(AlertRule))
        await s.commit()


def _now_epoch(offset: int = 0) -> int:
    now_epoch = int(datetime.now(UTC).timestamp()) // INTERVAL * INTERVAL
    return now_epoch - offset * INTERVAL


async def _purge_epochs(ticks: int) -> None:
    epochs = [datetime.fromtimestamp(_now_epoch(i), tz=UTC) for i in range(ticks)]
    async with get_sessionmaker()() as s:
        await s.execute(delete(TelemetrySample).where(TelemetrySample.recorded_at.in_(epochs)))
        # Engine value_peak/severity/recovery assertions assume only THIS
        # test's exact samples are breaching: drop every device-level latency
        # row left inside the 1-hour evaluation horizon by earlier suites
        # (Phase 5 degraded / link_failure generates). Interface-level rows
        # and non-latency device rows (cpu etc.) are untouched. Callers purge
        # BEFORE inserting their own samples.
        await s.execute(
            delete(TelemetrySample).where(
                TelemetrySample.interface_id.is_(None),
                TelemetrySample.latency_ms.is_not(None),
                TelemetrySample.recorded_at >= datetime.now(UTC) - timedelta(seconds=3600),
            )
        )
        await s.commit()


async def _insert_sample(ts: datetime, **values) -> None:
    async with get_sessionmaker()() as s:
        s.add(TelemetrySample(recorded_at=ts, **values))
        await s.commit()


async def _create_rule(client, token: str, **overrides) -> dict:
    body = {
        "name": "p7-latency",
        "metric": "latency_ms",
        "scope_type": "DEVICE",
        "scope_ref": "1",
        "comparator": "GT",
        "warning_threshold": 40.0,
        "critical_threshold": 80.0,
        "evaluation_window_seconds": 3600,
        "persistence_samples": 1,
        "recovery_window_seconds": 60,
        "enabled": True,
    }
    body.update(overrides)
    r = await client.post("/api/v1/alerts/rules", json=body, headers=H(token))
    assert r.status_code == 201, r.text
    return r.json()


async def _generate(client, token: str, ticks: int = 1, mode: str = "normal") -> None:
    r = await client.post(
        "/api/v1/telemetry/generate", json={"ticks": ticks, "mode": mode}, headers=H(token)
    )
    assert r.status_code == 200, r.text


async def _events(client, token: str, **params) -> list[dict]:
    r = await client.get("/api/v1/alerts/events", params=params, headers=H(token))
    assert r.status_code == 200, r.text
    return r.json()["items"]


# ------------------------------------------------------------------ rules


async def test_rule_create_validation_and_conflicts(client, login, demo_users_ready):
    token = await login("operator")

    rule = await _create_rule(client, token, name="p7-ok")
    assert rule["name"] == "p7-ok" and rule["enabled"] is True
    assert rule["created_by"] is not None

    # duplicate name -> 409
    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "p7-ok",
            "metric": "cpu_pct",
            "scope_type": "GLOBAL",
            "comparator": "GT",
            "warning_threshold": 70.0,
            "critical_threshold": 90.0,
            "evaluation_window_seconds": 60,
            "persistence_samples": 1,
            "recovery_window_seconds": 60,
        },
        headers=H(token),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "RULE_NAME_CONFLICT"

    bad_cases = [
        # metric not evaluable on a device scope
        {"metric": "bandwidth_util_pct", "scope_type": "DEVICE", "scope_ref": "1"},
        # GT direction wrong
        {"comparator": "GT", "warning_threshold": 90.0, "critical_threshold": 70.0},
        # LT direction wrong
        {"comparator": "LT", "warning_threshold": 30.0, "critical_threshold": 70.0},
        # unknown device
        {"scope_type": "DEVICE", "scope_ref": "999999"},
        # GLOBAL must not carry a scope_ref
        {"scope_type": "GLOBAL", "scope_ref": "1"},
        # unknown metric entirely
        {"metric": "does_not_exist"},
    ]
    for i, patch in enumerate(bad_cases):
        body = {
            "name": f"p7-bad-{i}",
            "metric": "latency_ms",
            "scope_type": "GLOBAL",
            "comparator": "GT",
            "warning_threshold": 40.0,
            "critical_threshold": 80.0,
            "evaluation_window_seconds": 60,
            "persistence_samples": 1,
            "recovery_window_seconds": 60,
        }
        body.update(patch)
        r = await client.post("/api/v1/alerts/rules", json=body, headers=H(token))
        assert r.status_code == 422, (patch, r.text)
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"

    # INTERFACE + DEVICE_TYPE scopes validate their scope_ref
    iface = (
        await client.get("/api/v1/interfaces", params={"page_size": 1}, headers=H(token))
    ).json()["items"][0]
    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "p7-iface",
            "metric": "bandwidth_util_pct",
            "scope_type": "INTERFACE",
            "scope_ref": str(iface["id"]),
            "comparator": "GT",
            "warning_threshold": 70.0,
            "critical_threshold": 90.0,
            "evaluation_window_seconds": 60,
            "persistence_samples": 1,
            "recovery_window_seconds": 60,
        },
        headers=H(token),
    )
    assert r.status_code == 201, r.text

    device = (
        await client.get("/api/v1/devices", params={"page_size": 1}, headers=H(token))
    ).json()["items"][0]
    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "p7-type",
            "metric": "cpu_pct",
            "scope_type": "DEVICE_TYPE",
            "scope_ref": device["type"],
            "comparator": "GT",
            "warning_threshold": 70.0,
            "critical_threshold": 90.0,
            "evaluation_window_seconds": 60,
            "persistence_samples": 1,
            "recovery_window_seconds": 60,
        },
        headers=H(token),
    )
    assert r.status_code == 201, r.text


async def test_rules_rbac_and_patch(client, login, db, demo_users_ready):
    viewer = await login("viewer")
    operator = await login("operator")

    # reads: every role (analytics:read / alerts:read are in VIEWER's READ set)
    r = await client.get("/api/v1/alerts/rules", headers=H(viewer))
    assert r.status_code == 200, r.text
    r = await client.get("/api/v1/alerts/events", headers=H(viewer))
    assert r.status_code == 200

    # writes: VIEWER -> 403 INSUFFICIENT_ROLE
    body = {
        "name": "p7-viewer",
        "metric": "cpu_pct",
        "scope_type": "GLOBAL",
        "comparator": "GT",
        "warning_threshold": 70.0,
        "critical_threshold": 90.0,
        "evaluation_window_seconds": 60,
        "persistence_samples": 1,
        "recovery_window_seconds": 60,
    }
    r = await client.post("/api/v1/alerts/rules", json=body, headers=H(viewer))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    rule = await _create_rule(client, operator, name="p7-patch")
    r = await client.patch(
        f"/api/v1/alerts/rules/{rule['id']}", json={"enabled": False}, headers=H(viewer)
    )
    assert r.status_code == 403

    # operator may patch; diff lands in the audit trail
    r = await client.patch(
        f"/api/v1/alerts/rules/{rule['id']}",
        json={"enabled": False, "warning_threshold": 55.0},
        headers=H(operator),
    )
    assert r.status_code == 200, r.text
    patched = r.json()
    assert patched["enabled"] is False and patched["warning_threshold"] == 55.0

    updated = (
        (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.action == "alert.rule_updated")
                .order_by(AuditLog.id.desc())
            )
        )
        .scalars()
        .first()
    )
    assert updated is not None, "alert.rule_updated audit entry missing"
    assert updated.actor_username == "operator"
    assert "enabled" in updated.details

    # unauthenticated -> 401
    r = await client.get("/api/v1/alerts/rules")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_MISSING"

    # list filters
    r = await client.get("/api/v1/alerts/rules", params={"enabled": False}, headers=H(operator))
    assert r.status_code == 200
    assert all(i["enabled"] is False for i in r.json()["items"])
    r = await client.get("/api/v1/alerts/rules", params={"metric": "cpu_pct"}, headers=H(operator))
    assert all(i["metric"] == "cpu_pct" for i in r.json()["items"])


# ----------------------------------------------------------------- engine


async def test_engine_dedup_escalation_recovery(client, login, db, demo_users_ready):
    token = await login("operator")
    rule = await _create_rule(client, token, name="p7-lat")
    epoch = datetime.fromtimestamp(_now_epoch(), tz=UTC)

    # 1) exact breach (50 in (40, 80]) -> OPEN WARNING
    await _purge_epochs(1)
    await _insert_sample(epoch, device_id=1, interface_id=None, latency_ms=50.0)
    await _generate(client, token)

    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1, "dedup failed: repeated evaluation opened a second row"
    ev = items[0]
    assert ev["status"] == "OPEN" and ev["severity"] == "WARNING"
    assert ev["fingerprint"] == f"{rule['id']}:device:1"
    assert ev["scope_key"] == "device:1"
    assert ev["device_id"] == 1 and ev["interface_id"] is None
    assert ev["last_value"] == 50.0 and ev["value_at_open"] == 50.0
    assert ev["value_peak"] == 50.0 and ev["occurrence_count"] == 1
    assert ev["rule_name"] == "p7-lat" and ev["message"]

    # 2) repeated breach -> SAME row updated (occurrence +1), still one event
    await _generate(client, token)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1
    assert items[0]["occurrence_count"] == 2
    assert items[0]["last_value"] == 50.0

    # 3) critical value -> severity escalation on the active row
    await db.execute(
        update(TelemetrySample)
        .where(TelemetrySample.device_id == 1, TelemetrySample.recorded_at == epoch)
        .values(latency_ms=90.0)
    )
    await db.commit()
    await _generate(client, token)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1
    assert items[0]["severity"] == "CRITICAL"
    assert items[0]["occurrence_count"] == 3
    assert items[0]["last_value"] == 90.0 and items[0]["value_peak"] == 90.0

    # 4) clean sample inside the recovery window -> auto RECOVERED
    await db.execute(
        update(TelemetrySample)
        .where(TelemetrySample.device_id == 1, TelemetrySample.recorded_at == epoch)
        .values(latency_ms=10.0)
    )
    await db.commit()
    await _generate(client, token)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1
    ev = items[0]
    assert ev["status"] == "RECOVERED"
    assert ev["recovered_at"] is not None and ev["resolved_at"] is None

    # 5) transitions on a RECOVERED event: ack -> 409, resolve -> 200, again -> 409
    r = await client.post(f"/api/v1/alerts/events/{ev['id']}/acknowledge", headers=H(token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ALERT_NOT_OPEN"
    r = await client.post(f"/api/v1/alerts/events/{ev['id']}/resolve", headers=H(token))
    assert r.status_code == 200, r.text
    assert r.json()["event"]["status"] == "RESOLVED"
    assert r.json()["event"]["resolved_by"] is not None
    r = await client.post(f"/api/v1/alerts/events/{ev['id']}/resolve", headers=H(token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ALERT_ALREADY_RESOLVED"


async def test_engine_persistence_gate(client, login, demo_users_ready):
    token = await login("operator")
    rule = await _create_rule(client, token, name="p7-persist", persistence_samples=2)
    await _purge_epochs(2)
    now_epoch = _now_epoch()
    await _insert_sample(
        datetime.fromtimestamp(now_epoch, tz=UTC),
        device_id=1,
        interface_id=None,
        latency_ms=50.0,
    )

    # one breaching sample < persistence_samples -> no event yet
    await _generate(client, token, ticks=1)
    assert await _events(client, token, rule_id=rule["id"]) == []

    # second breaching sample inside the window -> opens
    await _insert_sample(
        datetime.fromtimestamp(now_epoch - INTERVAL, tz=UTC),
        device_id=1,
        interface_id=None,
        latency_ms=55.0,
    )
    await _generate(client, token, ticks=2)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1
    assert items[0]["severity"] == "WARNING"
    assert items[0]["last_value"] in (50.0, 55.0)


async def test_acknowledge_flow_keeps_ack_and_audits(client, login, db, demo_users_ready):
    token = await login("operator")
    rule = await _create_rule(client, token, name="p7-ack")
    await _purge_epochs(1)
    await _insert_sample(
        datetime.fromtimestamp(_now_epoch(), tz=UTC),
        device_id=1,
        interface_id=None,
        latency_ms=50.0,
    )
    await _generate(client, token)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1 and items[0]["status"] == "OPEN"
    event_id = items[0]["id"]

    # OPEN -> ACKNOWLEDGED
    r = await client.post(f"/api/v1/alerts/events/{event_id}/acknowledge", headers=H(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transition"] == "acknowledge"
    assert body["event"]["status"] == "ACKNOWLEDGED"
    assert body["event"]["acknowledged_by"] is not None
    assert body["event"]["acknowledged_at"] is not None

    # ack again -> 409
    r = await client.post(f"/api/v1/alerts/events/{event_id}/acknowledge", headers=H(token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ALERT_NOT_OPEN"

    # a still-breaching evaluation keeps ACKNOWLEDGED (no re-open, no dup)
    await _generate(client, token)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1
    assert items[0]["status"] == "ACKNOWLEDGED"
    assert items[0]["occurrence_count"] == 2

    # resolve -> 200, then resolve again -> 409
    r = await client.post(f"/api/v1/alerts/events/{event_id}/resolve", headers=H(token))
    assert r.status_code == 200, r.text
    assert r.json()["event"]["status"] == "RESOLVED"
    r = await client.post(f"/api/v1/alerts/events/{event_id}/resolve", headers=H(token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ALERT_ALREADY_RESOLVED"

    # audit entries for both transitions
    for action in ("alert.acknowledged", "alert.resolved"):
        row = (
            (
                await db.execute(
                    select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc())
                )
            )
            .scalars()
            .first()
        )
        assert row is not None, f"{action} audit entry missing"
        assert row.actor_username == "operator"
        assert row.outcome == "SUCCESS"


async def test_engine_lt_rule_and_interface_scope(client, login, demo_users_ready):
    token = await login("operator")
    epoch = datetime.fromtimestamp(_now_epoch(), tz=UTC)

    # LT rule: warning (50) must exceed critical (40); 35 breaches both.
    lt_rule = await _create_rule(
        client,
        token,
        name="p7-lt-cpu",
        metric="cpu_pct",
        scope_ref="2",
        comparator="LT",
        warning_threshold=50.0,
        critical_threshold=40.0,
    )
    await _purge_epochs(1)
    await _insert_sample(epoch, device_id=2, interface_id=None, cpu_pct=35.0)
    await _generate(client, token)
    items = await _events(client, token, rule_id=lt_rule["id"])
    assert len(items) == 1
    assert items[0]["severity"] == "CRITICAL"
    assert items[0]["last_value"] == 35.0

    # INTERFACE scope evaluates interface-level rows only
    iface = (
        await client.get("/api/v1/interfaces", params={"page_size": 1}, headers=H(token))
    ).json()["items"][0]
    if_rule = await _create_rule(
        client,
        token,
        name="p7-iface-util",
        metric="bandwidth_util_pct",
        scope_type="INTERFACE",
        scope_ref=str(iface["id"]),
        warning_threshold=70.0,
        critical_threshold=90.0,
    )
    await _purge_epochs(1)
    await _insert_sample(
        epoch,
        device_id=iface["device_id"],
        interface_id=iface["id"],
        bandwidth_util_pct=95.0,
        interface_up=True,
    )
    await _generate(client, token)
    items = await _events(client, token, rule_id=if_rule["id"])
    assert len(items) == 1
    assert items[0]["scope_key"] == f"interface:{iface['id']}"
    assert items[0]["interface_id"] == iface["id"]
    assert items[0]["device_id"] == iface["device_id"]
    assert items[0]["severity"] == "CRITICAL"


async def test_engine_skips_disabled_rules_until_enabled(client, login, demo_users_ready):
    token = await login("operator")
    rule = await _create_rule(client, token, name="p7-disabled", enabled=False)
    await _purge_epochs(1)
    await _insert_sample(
        datetime.fromtimestamp(_now_epoch(), tz=UTC),
        device_id=1,
        interface_id=None,
        latency_ms=95.0,
    )
    await _generate(client, token)
    assert await _events(client, token, rule_id=rule["id"]) == []

    r = await client.patch(
        f"/api/v1/alerts/rules/{rule['id']}", json={"enabled": True}, headers=H(token)
    )
    assert r.status_code == 200 and r.json()["enabled"] is True
    await _generate(client, token)
    items = await _events(client, token, rule_id=rule["id"])
    assert len(items) == 1 and items[0]["status"] == "OPEN"


async def test_events_list_filters_and_pagination(client, login, db, demo_users_ready):
    token = await login("operator")
    rule = await _create_rule(client, token, name="p7-filters")
    await _purge_epochs(1)
    await _insert_sample(
        datetime.fromtimestamp(_now_epoch(), tz=UTC),
        device_id=1,
        interface_id=None,
        latency_ms=50.0,
    )
    await _generate(client, token)

    # second event straight into the DB (terminal, other device, CRITICAL)
    db.add(
        AlertEvent(
            rule_id=rule["id"],
            scope_key="device:2",
            fingerprint=f"{rule['id']}:device:2",
            device_id=2,
            severity="CRITICAL",
            status="RESOLVED",
            opened_at=datetime.now(UTC) - timedelta(hours=2),
            last_seen_at=datetime.now(UTC) - timedelta(hours=2),
            resolved_at=datetime.now(UTC) - timedelta(hours=1),
            occurrence_count=1,
            message="seeded",
        )
    )
    await db.commit()

    r = await client.get("/api/v1/alerts/events", params={"status": "OPEN"}, headers=H(token))
    assert r.status_code == 200
    assert [i["status"] for i in r.json()["items"]] == ["OPEN"]

    r = await client.get("/api/v1/alerts/events", params={"status": "RESOLVED"}, headers=H(token))
    assert r.json()["total"] == 1

    r = await client.get("/api/v1/alerts/events", params={"severity": "CRITICAL"}, headers=H(token))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["device_id"] == 2

    r = await client.get("/api/v1/alerts/events", params={"device_id": 1}, headers=H(token))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["device_id"] == 1

    r = await client.get(
        "/api/v1/alerts/events", params={"page_size": 1, "page": 2}, headers=H(token)
    )
    assert r.status_code == 200
    assert r.json()["page"] == 2 and r.json()["page_size"] == 1
    assert len(r.json()["items"]) == 1

    r = await client.get("/api/v1/alerts/events", params={"status": "nope"}, headers=H(token))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_devices_get_endpoint(client, login, demo_users_ready):
    token = await login("viewer")
    listed = (
        await client.get("/api/v1/devices", params={"page_size": 1}, headers=H(token))
    ).json()["items"][0]
    r = await client.get(f"/api/v1/devices/{listed['id']}", headers=H(token))
    assert r.status_code == 200, r.text
    assert r.json() == listed

    r = await client.get("/api/v1/devices/999999", headers=H(token))
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "DEVICE_NOT_FOUND"

    r = await client.get(f"/api/v1/devices/{listed['id']}")
    assert r.status_code == 401
