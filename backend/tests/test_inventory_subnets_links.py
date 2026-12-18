"""Inventory: subnet overlap/membership rules + canonical link management."""

from __future__ import annotations

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def _location_id(client, token, code: str) -> int:
    r = await client.get("/api/v1/locations", params={"search": code}, headers=H(token))
    match = [i for i in r.json()["items"] if i["code"] == code]
    assert match, f"seed location {code} missing"
    return match[0]["id"]


async def _device(client, token, hostname: str) -> dict:
    r = await client.get("/api/v1/devices", params={"search": hostname}, headers=H(token))
    match = [i for i in r.json()["items"] if i["hostname"] == hostname]
    assert match, f"seed device {hostname} missing"
    return match[0]


async def test_subnet_list_filters(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.get("/api/v1/subnets", headers=H(token))
    assert r.status_code == 200
    assert r.json()["total"] >= 16
    assert all("cidr" in i and "gateway_ip" in i for i in r.json()["items"])

    r2 = await client.get("/api/v1/subnets", params={"dhcp_enabled": True}, headers=H(token))
    assert r2.status_code == 200
    assert all(i["dhcp_enabled"] is True for i in r2.json()["items"])
    assert r2.json()["total"] >= 1

    r3 = await client.get("/api/v1/subnets", params={"sort": "description"}, headers=H(token))
    assert r3.status_code == 422


async def test_subnet_validation_and_membership(client, login, demo_users_ready):
    token = await login("operator")
    hq = await _location_id(client, token, "HQ")

    # Host bits are rejected by the strict CIDR validator.
    r1 = await client.post(
        "/api/v1/subnets",
        json={"cidr": "10.77.0.5/24", "gateway_ip": "10.77.0.1", "location_id": hq},
        headers=H(token),
    )
    assert r1.status_code == 422
    assert r1.json()["error"]["code"] == "VALIDATION_ERROR"

    # Gateway outside the CIDR -> 409.
    r2 = await client.post(
        "/api/v1/subnets",
        json={"cidr": "10.77.0.0/24", "gateway_ip": "10.78.0.1", "location_id": hq},
        headers=H(token),
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "GATEWAY_OUTSIDE_SUBNET"

    # Exact duplicate of a seeded CIDR -> 409.
    r3 = await client.post(
        "/api/v1/subnets",
        json={"cidr": "10.10.0.0/26", "gateway_ip": "10.10.0.1", "location_id": hq},
        headers=H(token),
    )
    assert r3.status_code == 409
    assert r3.json()["error"]["code"] == "SUBNET_CONFLICT"

    # Unknown location/vlan -> 404.
    r4 = await client.post(
        "/api/v1/subnets",
        json={"cidr": "10.77.1.0/24", "gateway_ip": "10.77.1.1", "location_id": 999999},
        headers=H(token),
    )
    assert r4.status_code == 404
    r5 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.77.2.0/24",
            "gateway_ip": "10.77.2.1",
            "location_id": hq,
            "vlan_id": 999999,
        },
        headers=H(token),
    )
    assert r5.status_code == 404
    assert r5.json()["error"]["code"] == "VLAN_NOT_FOUND"


async def test_subnet_overlap_rules(client, login, demo_users_ready):
    token = await login("operator")
    hq = await _location_id(client, token, "HQ")
    br = await _location_id(client, token, "BR")

    # A VLAN at BR belongs to the other site -> mismatch with an HQ subnet.
    rv = await client.get("/api/v1/vlans", params={"page_size": 100}, headers=H(token))
    br_vlan = next(v for v in rv.json()["items"] if v["location_id"] == br)
    hq_vlan = next(v for v in rv.json()["items"] if v["location_id"] == hq)
    r0 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.76.0.0/24",
            "gateway_ip": "10.76.0.1",
            "location_id": hq,
            "vlan_id": br_vlan["id"],
        },
        headers=H(token),
    )
    assert r0.status_code == 409
    assert r0.json()["error"]["code"] == "VLAN_LOCATION_MISMATCH"

    # Two VLAN-mapped subnets that nest -> 409 SUBNET_OVERLAP.
    r1 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.75.0.0/24",
            "gateway_ip": "10.75.0.1",
            "location_id": hq,
            "vlan_id": hq_vlan["id"],
        },
        headers=H(token),
    )
    assert r1.status_code == 201, r1.text
    parent = r1.json()
    r2 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.75.0.0/25",
            "gateway_ip": "10.75.0.1",
            "location_id": hq,
            "vlan_id": hq_vlan["id"],
        },
        headers=H(token),
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "SUBNET_OVERLAP"

    # An aggregate/transit block (no VLAN) may legally contain VLAN subnets.
    r3 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.75.0.0/16",
            "gateway_ip": "10.75.0.1",
            "location_id": hq,
            "vlan_id": None,
            "description": "aggregate",
        },
        headers=H(token),
    )
    assert r3.status_code == 201, r3.text
    aggregate = r3.json()

    # Reverse direction: a VLAN-mapped subnet may contain a VLAN-less block
    # (summary route into an unnumbered transit/aggregate network).
    r4 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.71.0.0/16",
            "gateway_ip": "10.71.0.1",
            "location_id": hq,
            "vlan_id": None,
        },
        headers=H(token),
    )
    assert r4.status_code == 201, r4.text
    plain = r4.json()
    r4b = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.70.0.0/15",
            "gateway_ip": "10.71.0.1",
            "location_id": hq,
            "vlan_id": hq_vlan["id"],
        },
        headers=H(token),
    )
    assert r4b.status_code == 201, r4b.text
    wider = r4b.json()

    # VLAN-mapped inside VLAN-mapped (the /17 sits in the /15) -> refused.
    r5 = await client.post(
        "/api/v1/subnets",
        json={
            "cidr": "10.71.0.0/17",
            "gateway_ip": "10.71.0.1",
            "location_id": hq,
            "vlan_id": hq_vlan["id"],
        },
        headers=H(token),
    )
    assert r5.status_code == 409
    assert r5.json()["error"]["code"] == "SUBNET_OVERLAP"

    for sub in (wider, plain, aggregate, parent):
        assert (
            await client.delete(f"/api/v1/subnets/{sub['id']}", headers=H(token))
        ).status_code == 204


async def test_subnet_delete_blocked_by_interfaces(client, login, demo_users_ready):
    token = await login("operator")
    r = await client.get("/api/v1/subnets", params={"search": "10.10.0.0/26"}, headers=H(token))
    subnet = next(i for i in r.json()["items"] if i["cidr"] == "10.10.0.0/26")
    r2 = await client.delete(f"/api/v1/subnets/{subnet['id']}", headers=H(token))
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "SUBNET_IN_USE"


async def _free_interface_pair(client, token) -> tuple[int, int]:
    """Two seeded interfaces on different devices that carry no link yet."""
    links = await client.get("/api/v1/links", params={"page_size": 100}, headers=H(token))
    linked = {
        i
        for link in links.json()["items"]
        for i in (link["a_interface_id"], link["b_interface_id"])
    }
    r = await client.get("/api/v1/interfaces", params={"page_size": 100}, headers=H(token))
    free = [i for i in r.json()["items"] if i["id"] not in linked]
    for x in free:
        for y in free:
            if x["device_id"] != y["device_id"]:
                return x["id"], y["id"]
    raise AssertionError("no free interface pair found in seed data")


async def test_link_canonicalisation_and_conflicts(client, login, demo_users_ready):
    token = await login("operator")
    links = await client.get("/api/v1/links", params={"page_size": 100}, headers=H(token))
    assert links.status_code == 200
    assert links.json()["total"] >= 26
    first = links.json()["items"][0]
    assert first["a_interface_id"] < first["b_interface_id"]  # canonical order

    # Self link (same interface twice) -> 404/409 via same-device rule.
    r1 = await client.post(
        "/api/v1/links",
        json={
            "a_interface_id": first["a_interface_id"],
            "b_interface_id": first["a_interface_id"],
            "media": "COPPER",
            "speed_mbps": 1000,
        },
        headers=H(token),
    )
    assert r1.status_code == 409
    assert r1.json()["error"]["code"] == "LINK_SAME_DEVICE"

    # Reversed duplicate of an existing link -> 409 LINK_CONFLICT.
    r2 = await client.post(
        "/api/v1/links",
        json={
            "a_interface_id": first["b_interface_id"],
            "b_interface_id": first["a_interface_id"],
            "media": "COPPER",
            "speed_mbps": 1000,
        },
        headers=H(token),
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "LINK_CONFLICT"

    # Unknown interface -> 404.
    r3 = await client.post(
        "/api/v1/links",
        json={
            "a_interface_id": 999999,
            "b_interface_id": first["b_interface_id"],
            "media": "COPPER",
            "speed_mbps": 1000,
        },
        headers=H(token),
    )
    assert r3.status_code == 404
    assert r3.json()["error"]["code"] == "INTERFACE_NOT_FOUND"

    # An interface already carrying a link cannot join a second one.
    sw1 = await _device(client, token, "HQ-SW1")
    r_sw1 = await client.get(
        "/api/v1/interfaces", params={"device_id": sw1["id"], "page_size": 100}, headers=H(token)
    )
    linked_ids = {
        i
        for link in links.json()["items"]
        for i in (link["a_interface_id"], link["b_interface_id"])
    }
    busy = next(i for i in r_sw1.json()["items"] if i["id"] in linked_ids)
    r_all = await client.get("/api/v1/interfaces", params={"page_size": 100}, headers=H(token))
    free_b = next(
        i
        for i in r_all.json()["items"]
        if i["id"] not in linked_ids and i["device_id"] != busy["device_id"]
    )
    r4 = await client.post(
        "/api/v1/links",
        json={
            "a_interface_id": busy["id"],
            "b_interface_id": free_b["id"],
            "media": "COPPER",
            "speed_mbps": 1000,
        },
        headers=H(token),
    )
    assert r4.status_code == 409
    assert r4.json()["error"]["code"] == "INTERFACE_ALREADY_LINKED"

    # Two free interfaces on different devices -> created with a < b.
    a, b = await _free_interface_pair(client, token)
    r5 = await client.post(
        "/api/v1/links",
        json={"a_interface_id": b, "b_interface_id": a, "media": "FIBRE", "speed_mbps": 10000},
        headers=H(token),
    )
    assert r5.status_code == 201, r5.text
    created = r5.json()
    assert created["a_interface_id"] == min(a, b)
    assert created["b_interface_id"] == max(a, b)
    assert created["media"] == "FIBRE"

    try:
        r6 = await client.patch(
            f"/api/v1/links/{created['id']}", json={"status": "DOWN"}, headers=H(token)
        )
        assert r6.status_code == 200
        assert r6.json()["status"] == "DOWN"
    finally:
        r7 = await client.delete(f"/api/v1/links/{created['id']}", headers=H(token))
        assert r7.status_code == 204


async def test_viewer_cannot_write_subnets_or_links(client, login, demo_users_ready):
    token = await login("viewer")
    r1 = await client.post(
        "/api/v1/subnets",
        json={"cidr": "10.73.0.0/24", "gateway_ip": "10.73.0.1", "location_id": 1},
        headers=H(token),
    )
    assert r1.status_code == 403
    r2 = await client.post(
        "/api/v1/links",
        json={"a_interface_id": 1, "b_interface_id": 2, "media": "COPPER", "speed_mbps": 1000},
        headers=H(token),
    )
    assert r2.status_code == 403
    assert r1.json()["error"]["code"] == "INSUFFICIENT_ROLE"
