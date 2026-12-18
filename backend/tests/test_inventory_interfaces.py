"""Inventory: interface CRUD, address consistency, capacity, deletion rules."""

from __future__ import annotations

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def _find_device(client, token, hostname: str) -> dict:
    r = await client.get("/api/v1/devices", params={"search": hostname}, headers=H(token))
    match = [i for i in r.json()["items"] if i["hostname"] == hostname]
    assert match, f"seed device {hostname} missing"
    return match[0]


async def _find_subnet(client, token, cidr: str) -> dict:
    r = await client.get("/api/v1/subnets", params={"search": cidr}, headers=H(token))
    match = [i for i in r.json()["items"] if i["cidr"] == cidr]
    assert match, f"seed subnet {cidr} missing"
    return match[0]


async def test_interface_list_filters_sort(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.get("/api/v1/interfaces", headers=H(token))
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 71  # seed baseline (50 wired + 21 access ports)
    assert all("device_id" in i and "name" in i for i in body["items"])

    sw1 = await _find_device(client, token, "HQ-SW1")
    r2 = await client.get(
        "/api/v1/interfaces", params={"device_id": sw1["id"], "page_size": 100}, headers=H(token)
    )
    assert r2.status_code == 200
    items = r2.json()["items"]
    assert items and all(i["device_id"] == sw1["id"] for i in items)

    r3 = await client.get(
        "/api/v1/interfaces", params={"sort": "speed_mbps", "order": "desc"}, headers=H(token)
    )
    speeds = [i["speed_mbps"] for i in r3.json()["items"]]
    assert speeds == sorted(speeds, reverse=True)

    r4 = await client.get("/api/v1/interfaces", params={"sort": "device_id"}, headers=H(token))
    assert r4.status_code == 422


async def test_interface_create_addressed_and_cleanup(client, login, demo_users_ready):
    token = await login("operator")
    sw1 = await _find_device(client, token, "HQ-SW1")

    # Dedicated test subnet so no seeded address can collide.
    rs = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.99.0.0/24",
            "gateway_ip": "10.99.0.1",
            "vlan_id": None,
            "location_id": (await _find_device(client, token, "HQ-R1"))["location_id"],
            "dhcp_enabled": False,
            "description": "phase-4 interface test subnet",
        },
        headers=H(token),
    )
    assert rs.status_code == 201, rs.text
    subnet = rs.json()

    r = await client.post(
        "/api/v1/interfaces",
        json={
            "device_id": sw1["id"],
            "name": "Gi1/0/90",
            "speed_mbps": 1000,
            "admin_status": "UP",
            "oper_status": "UP",
            "ip_address": "10.99.0.50",
            "subnet_id": subnet["id"],
            "vlan_id": None,
            "description": "phase-4 addressed test port",
        },
        headers=H(token),
    )
    assert r.status_code == 201, r.text
    iface = r.json()
    assert iface["ip_address"] == "10.99.0.50"

    try:
        # Duplicate address on another interface -> 409.
        sw2 = await _find_device(client, token, "HQ-SW2")
        r2 = await client.post(
            "/api/v1/interfaces",
            json={
                "device_id": sw2["id"],
                "name": "Gi0/90",
                "speed_mbps": 1000,
                "ip_address": "10.99.0.50",
                "subnet_id": subnet["id"],
            },
            headers=H(token),
        )
        assert r2.status_code == 409
        assert r2.json()["error"]["code"] == "IP_IN_USE"

        # Address outside the attached subnet -> 409.
        r3 = await client.post(
            "/api/v1/interfaces",
            json={
                "device_id": sw2["id"],
                "name": "Gi0/91",
                "speed_mbps": 1000,
                "ip_address": "10.98.0.5",
                "subnet_id": subnet["id"],
            },
            headers=H(token),
        )
        assert r3.status_code == 409
        assert r3.json()["error"]["code"] == "IP_OUTSIDE_SUBNET"

        # Name already used on the same device -> 409.
        r4 = await client.post(
            "/api/v1/interfaces",
            json={"device_id": sw1["id"], "name": "Gi1/0/1", "speed_mbps": 1000},
            headers=H(token),
        )
        assert r4.status_code == 409
        assert r4.json()["error"]["code"] == "IFACE_NAME_CONFLICT"

        # Same name on a DIFFERENT device is fine.
        r5 = await client.post(
            "/api/v1/interfaces",
            json={"device_id": sw2["id"], "name": "Gi1/0/1", "speed_mbps": 1000},
            headers=H(token),
        )
        assert r5.status_code == 201, r5.text
        extra = r5.json()

        # Unknown device / subnet / vlan -> 404.
        r6 = await client.post(
            "/api/v1/interfaces",
            json={"device_id": 999999, "name": "x1", "speed_mbps": 1000},
            headers=H(token),
        )
        assert r6.status_code == 404
        assert r6.json()["error"]["code"] == "DEVICE_NOT_FOUND"

        # Capacity must be positive; non-UP literals rejected.
        r7 = await client.post(
            "/api/v1/interfaces",
            json={"device_id": sw1["id"], "name": "Gi1/0/92", "speed_mbps": 0},
            headers=H(token),
        )
        assert r7.status_code == 422
        r8 = await client.post(
            "/api/v1/interfaces",
            json={
                "device_id": sw1["id"],
                "name": "Gi1/0/93",
                "speed_mbps": 1000,
                "admin_status": "MAYBE",
            },
            headers=H(token),
        )
        assert r8.status_code == 422

        # Move the addressed interface's IP onto another -> 409 IP_IN_USE.
        r9 = await client.patch(
            f"/api/v1/interfaces/{extra['id']}",
            json={"ip_address": "10.99.0.50", "subnet_id": subnet["id"]},
            headers=H(token),
        )
        assert r9.status_code == 409
        assert r9.json()["error"]["code"] == "IP_IN_USE"

        # Update the addressed interface: works and is reflected.
        r10 = await client.patch(
            f"/api/v1/interfaces/{iface['id']}",
            json={"admin_status": "DOWN", "description": "disabled for test"},
            headers=H(token),
        )
        assert r10.status_code == 200
        assert r10.json()["admin_status"] == "DOWN"
        assert r10.json()["description"] == "disabled for test"

        # Safe deletion of the unlinked test interfaces.
        assert (
            await client.delete(f"/api/v1/interfaces/{extra['id']}", headers=H(token))
        ).status_code == 204
    finally:
        await client.delete(f"/api/v1/interfaces/{iface['id']}", headers=H(token))
        await client.delete(f"/api/v1/subnets/{subnet['id']}", headers=H(token))


async def test_interface_vlan_subnet_consistency(client, login, demo_users_ready):
    token = await login("operator")
    subnet = await _find_subnet(client, token, "10.10.0.0/26")  # HQ mgmt, vlan-bound
    assert subnet["vlan_id"] is not None
    sw1 = await _find_device(client, token, "HQ-SW1")

    # Fetch a VLAN row that is NOT the subnet's own (compare DB ids).
    rv = await client.get("/api/v1/vlans", params={"page_size": 100}, headers=H(token))
    other_vlan = next(v for v in rv.json()["items"] if v["id"] != subnet["vlan_id"])

    r = await client.post(
        "/api/v1/interfaces",
        json={
            "device_id": sw1["id"],
            "name": "Gi1/0/94",
            "speed_mbps": 1000,
            "subnet_id": subnet["id"],
            "vlan_id": other_vlan["id"],
        },
        headers=H(token),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "VLAN_SUBNET_MISMATCH"

    # Matching the subnet's VLAN succeeds.
    r2 = await client.post(
        "/api/v1/interfaces",
        json={
            "device_id": sw1["id"],
            "name": "Gi1/0/95",
            "speed_mbps": 1000,
            "subnet_id": subnet["id"],
            "vlan_id": subnet["vlan_id"],
        },
        headers=H(token),
    )
    assert r2.status_code == 201, r2.text
    created = r2.json()
    try:
        # Unknown vlan id -> 404.
        r3 = await client.patch(
            f"/api/v1/interfaces/{created['id']}", json={"vlan_id": 999999}, headers=H(token)
        )
        assert r3.status_code == 404
        assert r3.json()["error"]["code"] == "VLAN_NOT_FOUND"
    finally:
        await client.delete(f"/api/v1/interfaces/{created['id']}", headers=H(token))


async def test_interface_delete_blocked_by_links(client, login, demo_users_ready):
    token = await login("operator")
    sw1 = await _find_device(client, token, "HQ-SW1")
    r = await client.get(
        "/api/v1/interfaces", params={"device_id": sw1["id"], "page_size": 100}, headers=H(token)
    )
    linked = await client.get("/api/v1/links", params={"page_size": 100}, headers=H(token))
    linked_ids = {
        i
        for link in linked.json()["items"]
        for i in (link["a_interface_id"], link["b_interface_id"])
    }
    target = next(i for i in r.json()["items"] if i["id"] in linked_ids)
    r2 = await client.delete(f"/api/v1/interfaces/{target['id']}", headers=H(token))
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "INTERFACE_HAS_LINKS"


async def test_viewer_cannot_write_interfaces(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.post(
        "/api/v1/interfaces",
        json={"device_id": 1, "name": "nope0", "speed_mbps": 1000},
        headers=H(token),
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "INSUFFICIENT_ROLE"
