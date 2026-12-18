"""Inventory: device CRUD, filters, uniqueness, safe deletion, audit (FR-N1)."""

from __future__ import annotations

import httpx
from sqlalchemy import select

from app.modules.audit.models import AuditLog

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def _location_id(client: httpx.AsyncClient, token: str, code: str) -> int:
    r = await client.get("/api/v1/locations", params={"search": code}, headers=H(token))
    assert r.status_code == 200, r.text
    match = [i for i in r.json()["items"] if i["code"] == code]
    assert match, f"seed location {code} missing"
    return match[0]["id"]


async def test_device_list_filters_sort_and_pagination(client, login, demo_users_ready):
    token = await login("viewer")  # read is enough for listing
    r = await client.get("/api/v1/devices", headers=H(token))
    assert r.status_code == 200
    body = r.json()
    assert body["page"] == 1 and body["page_size"] == 25
    assert body["total"] >= 27  # seed baseline; other tests may add rows
    assert len(body["items"]) <= 25
    assert all("hostname" in i and "mgmt_ip" in i for i in body["items"])

    r2 = await client.get("/api/v1/devices", params={"type": "ROUTER"}, headers=H(token))
    assert r2.status_code == 200
    routers = r2.json()["items"]
    assert routers and all(i["type"] == "ROUTER" for i in routers)
    assert r2.json()["total"] >= 2  # HQ-R1 + BR-R1

    r3 = await client.get("/api/v1/devices", params={"search": "HQ-R1"}, headers=H(token))
    assert r3.status_code == 200
    assert r3.json()["total"] == 1
    assert r3.json()["items"][0]["hostname"] == "HQ-R1"

    r4 = await client.get(
        "/api/v1/devices",
        params={"sort": "hostname", "order": "desc", "page_size": 5},
        headers=H(token),
    )
    assert r4.status_code == 200
    page = r4.json()
    assert len(page["items"]) == 5
    names = [i["hostname"] for i in page["items"]]
    assert names == sorted(names, reverse=True)

    # Whitelisted sort only: arbitrary columns are rejected with 422.
    r5 = await client.get("/api/v1/devices", params={"sort": "password_hash"}, headers=H(token))
    assert r5.status_code == 422
    assert r5.json()["error"]["code"] == "VALIDATION_ERROR"
    r6 = await client.get("/api/v1/devices", params={"page_size": 500}, headers=H(token))
    assert r6.status_code == 422


async def test_device_create_update_delete_and_audit(client, login, db, demo_users_ready):
    token = await login("operator")  # inventory:write
    loc = await _location_id(client, token, "HQ-FL2")
    payload = {
        "hostname": "test-sw-99",
        "type": "SWITCH",
        "vendor": "Cisco",
        "model": "Catalyst 9200",
        "mgmt_ip": "10.99.0.10",
        "location_id": loc,
        "status": "ONLINE",
        "notes": "phase-4 test device",
    }
    r = await client.post("/api/v1/devices", json=payload, headers=H(token))
    assert r.status_code == 201, r.text
    device = r.json()
    assert device["hostname"] == "test-sw-99"
    assert device["mgmt_ip"] == "10.99.0.10"
    device_id = device["id"]

    try:
        r2 = await client.patch(
            f"/api/v1/devices/{device_id}",
            json={"status": "MAINTENANCE", "notes": "under maintenance"},
            headers=H(token),
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["status"] == "MAINTENANCE"
        assert r2.json()["notes"] == "under maintenance"

        rows = (
            (
                await db.execute(
                    select(AuditLog)
                    .where(
                        AuditLog.resource_type == "device",
                        AuditLog.resource_id == str(device_id),
                        AuditLog.outcome == "SUCCESS",
                    )
                    .order_by(AuditLog.id.asc())
                )
            )
            .scalars()
            .all()
        )
        actions = [row.action for row in rows]
        assert "device.create" in actions
        assert "device.update" in actions
        update_row = next(row for row in rows if row.action == "device.update")
        assert "status" in update_row.details
        assert "ONLINE -> MAINTENANCE" in update_row.details["status"]
        assert update_row.actor_username == "operator"

        r3 = await client.delete(f"/api/v1/devices/{device_id}", headers=H(token))
        assert r3.status_code == 204, r3.status_code
        r4 = await client.get("/api/v1/devices", params={"search": "test-sw-99"}, headers=H(token))
        assert r4.json()["total"] == 0
    finally:
        await client.delete(f"/api/v1/devices/{device_id}", headers=H(token))


async def test_device_duplicate_hostname_and_mgmt_ip(client, login, demo_users_ready):
    token = await login("operator")
    loc = await _location_id(client, token, "HQ-IDF1")
    base = {
        "type": "SERVER",
        "vendor": "Dell",
        "model": "PowerEdge",
        "location_id": loc,
    }
    r1 = await client.post(
        "/api/v1/devices",
        json={**base, "hostname": "dup-host-1", "mgmt_ip": "10.99.0.21"},
        headers=H(token),
    )
    assert r1.status_code == 201, r1.text
    created = r1.json()
    try:
        r2 = await client.post(
            "/api/v1/devices",
            json={**base, "hostname": "dup-host-1", "mgmt_ip": "10.99.0.22"},
            headers=H(token),
        )
        assert r2.status_code == 409
        assert r2.json()["error"]["code"] == "HOSTNAME_CONFLICT"

        r3 = await client.post(
            "/api/v1/devices",
            json={**base, "hostname": "dup-host-2", "mgmt_ip": "10.99.0.21"},
            headers=H(token),
        )
        assert r3.status_code == 409
        assert r3.json()["error"]["code"] == "MGMT_IP_CONFLICT"

        # Patch onto an existing hostname collides too.
        r4 = await client.patch(
            f"/api/v1/devices/{created['id']}",
            json={"hostname": "HQ-R1"},
            headers=H(token),
        )
        assert r4.status_code == 409
        assert r4.json()["error"]["code"] == "HOSTNAME_CONFLICT"
    finally:
        await client.delete(f"/api/v1/devices/{created['id']}", headers=H(token))


async def test_device_validation_and_404(client, login, demo_users_ready):
    token = await login("operator")
    loc = await _location_id(client, token, "HQ-FL2")

    bad_type = await client.post(
        "/api/v1/devices",
        json={
            "hostname": "bad-type-1",
            "type": "LOADBALANCER",
            "vendor": "x",
            "model": "x",
            "mgmt_ip": "10.99.0.30",
            "location_id": loc,
        },
        headers=H(token),
    )
    assert bad_type.status_code == 422
    assert bad_type.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_ip = await client.post(
        "/api/v1/devices",
        json={
            "hostname": "bad-ip-1",
            "type": "SERVER",
            "vendor": "x",
            "model": "x",
            "mgmt_ip": "not-an-ip",
            "location_id": loc,
        },
        headers=H(token),
    )
    assert bad_ip.status_code == 422

    extra_field = await client.post(
        "/api/v1/devices",
        json={
            "hostname": "extra-1",
            "type": "SERVER",
            "vendor": "x",
            "model": "x",
            "mgmt_ip": "10.99.0.31",
            "location_id": loc,
            "superuser": True,
        },
        headers=H(token),
    )
    assert extra_field.status_code == 422  # extra=forbid

    unknown_loc = await client.post(
        "/api/v1/devices",
        json={
            "hostname": "no-loc-1",
            "type": "SERVER",
            "vendor": "x",
            "model": "x",
            "mgmt_ip": "10.99.0.32",
            "location_id": 999999,
        },
        headers=H(token),
    )
    assert unknown_loc.status_code == 404
    assert unknown_loc.json()["error"]["code"] == "LOCATION_NOT_FOUND"

    missing = await client.patch(
        "/api/v1/devices/999999", json={"status": "OFFLINE"}, headers=H(token)
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "DEVICE_NOT_FOUND"


async def test_device_delete_blocked_while_interfaces_exist(client, login, demo_users_ready):
    token = await login("operator")
    r = await client.get("/api/v1/devices", params={"search": "HQ-SW1"}, headers=H(token))
    device = r.json()["items"][0]
    r2 = await client.delete(f"/api/v1/devices/{device['id']}", headers=H(token))
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "DEVICE_HAS_INTERFACES"


async def test_viewer_can_read_but_not_write_devices(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.get("/api/v1/devices", headers=H(token))
    assert r.status_code == 200
    r2 = await client.post(
        "/api/v1/devices",
        json={
            "hostname": "viewer-nope",
            "type": "SERVER",
            "vendor": "x",
            "model": "x",
            "mgmt_ip": "10.99.0.40",
            "location_id": 1,
        },
        headers=H(token),
    )
    assert r2.status_code == 403
    assert r2.json()["error"]["code"] == "INSUFFICIENT_ROLE"
