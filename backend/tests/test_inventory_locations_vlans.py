"""Inventory: location hierarchy + VLAN uniqueness (FR-N1, Phase 4 §6)."""

from __future__ import annotations

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def _location(client, token, code: str) -> dict:
    r = await client.get("/api/v1/locations", params={"search": code}, headers=H(token))
    match = [i for i in r.json()["items"] if i["code"] == code]
    assert match, f"seed location {code} missing"
    return match[0]


async def test_location_list_and_filters(client, login, demo_users_ready):
    token = await login("viewer")
    r = await client.get("/api/v1/locations", headers=H(token))
    assert r.status_code == 200
    assert r.json()["total"] >= 10
    assert all({"id", "code", "name", "type"} <= set(i) for i in r.json()["items"])

    r2 = await client.get("/api/v1/locations", params={"type": "SITE"}, headers=H(token))
    sites = r2.json()["items"]
    assert len(sites) >= 2  # HQ + BR
    assert all(i["type"] == "SITE" for i in sites)

    hq = await _location(client, token, "HQ")
    r3 = await client.get("/api/v1/locations", params={"parent_id": hq["id"]}, headers=H(token))
    assert r3.status_code == 200
    assert all(i["parent_id"] == hq["id"] for i in r3.json()["items"])

    r4 = await client.get("/api/v1/locations", params={"sort": "bogus"}, headers=H(token))
    assert r4.status_code == 422


async def test_location_hierarchy_rules(client, login, demo_users_ready):
    token = await login("operator")
    hq = await _location(client, token, "HQ")

    # Valid: SITE -> BUILDING -> RACK chain.
    r1 = await client.post(
        "/api/v1/locations",
        json={"code": "T-BLD", "name": "Test Building", "type": "BUILDING", "parent_id": hq["id"]},
        headers=H(token),
    )
    assert r1.status_code == 201, r1.text
    building = r1.json()

    r2 = await client.post(
        "/api/v1/locations",
        json={"code": "T-RCK", "name": "Test Rack", "type": "RACK", "parent_id": building["id"]},
        headers=H(token),
    )
    assert r2.status_code == 201, r2.text
    rack = r2.json()

    try:
        # Invalid: SITE cannot be a child of a BUILDING (level 0 < 1).
        r3 = await client.post(
            "/api/v1/locations",
            json={
                "code": "T-SITE",
                "name": "Bad Site",
                "type": "SITE",
                "parent_id": building["id"],
            },
            headers=H(token),
        )
        assert r3.status_code == 422
        assert r3.json()["error"]["code"] == "INVALID_LOCATION_HIERARCHY"

        # Invalid: FLOOR cannot sit under a RACK.
        r4 = await client.post(
            "/api/v1/locations",
            json={"code": "T-FLR", "name": "Bad Floor", "type": "FLOOR", "parent_id": rack["id"]},
            headers=H(token),
        )
        assert r4.status_code == 422

        # Self-parenting is rejected.
        r5 = await client.patch(
            f"/api/v1/locations/{building['id']}",
            json={"parent_id": building["id"]},
            headers=H(token),
        )
        assert r5.status_code == 422
        assert r5.json()["error"]["code"] == "INVALID_LOCATION_HIERARCHY"

        # Unknown parent -> 404; duplicate code -> 409.
        r6 = await client.post(
            "/api/v1/locations",
            json={"code": "T-ORPH", "name": "Orphan", "type": "RACK", "parent_id": 999999},
            headers=H(token),
        )
        assert r6.status_code == 404
        r7 = await client.post(
            "/api/v1/locations",
            json={"code": "HQ", "name": "Duplicate HQ", "type": "SITE"},
            headers=H(token),
        )
        assert r7.status_code == 409
        assert r7.json()["error"]["code"] == "CODE_CONFLICT"

        # Rename works.
        r8 = await client.patch(
            f"/api/v1/locations/{rack['id']}", json={"name": "Test Rack B"}, headers=H(token)
        )
        assert r8.status_code == 200
        assert r8.json()["name"] == "Test Rack B"
    finally:
        # Clean up leaf first (rack has no children/devices).
        await client.delete(f"/api/v1/locations/{rack['id']}", headers=H(token))
        await client.delete(f"/api/v1/locations/{building['id']}", headers=H(token))


async def test_location_delete_blockers(client, login, demo_users_ready):
    token = await login("operator")
    hq = await _location(client, token, "HQ")
    r = await client.delete(f"/api/v1/locations/{hq['id']}", headers=H(token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "LOCATION_HAS_CHILDREN"

    idf1 = await _location(client, token, "HQ-IDF1")  # hosts HQ-R1
    r2 = await client.delete(f"/api/v1/locations/{idf1['id']}", headers=H(token))
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "LOCATION_IN_USE"


async def test_vlan_crud_uniqueness_and_blockers(client, login, demo_users_ready):
    token = await login("operator")
    hq = await _location(client, token, "HQ")

    # Seed already defines VLAN 10 at HQ -> duplicate rejected.
    r1 = await client.post(
        "/api/v1/vlans",
        json={"vlan_id": 10, "name": "dup-mgmt", "location_id": hq["id"]},
        headers=H(token),
    )
    assert r1.status_code == 409
    assert r1.json()["error"]["code"] == "VLAN_CONFLICT"

    # Same numeric VLAN at the OTHER site is legitimate (separate L2 domain).
    br = await _location(client, token, "BR")
    rv = await client.get("/api/v1/vlans", params={"page_size": 100}, headers=H(token))
    br_vlan_10 = next(
        v for v in rv.json()["items"] if v["vlan_id"] == 10 and v["location_id"] == br["id"]
    )
    assert br_vlan_10  # seed proves the per-site rule

    # Out-of-range VLAN ids are rejected.
    for bad in (0, 4095):
        r2 = await client.post(
            "/api/v1/vlans",
            json={"vlan_id": bad, "name": f"bad-{bad}", "location_id": hq["id"]},
            headers=H(token),
        )
        assert r2.status_code == 422

    # Unknown location -> 404.
    r3 = await client.post(
        "/api/v1/vlans",
        json={"vlan_id": 3997, "name": "no-loc", "location_id": 999999},
        headers=H(token),
    )
    assert r3.status_code == 404
    assert r3.json()["error"]["code"] == "LOCATION_NOT_FOUND"

    # Free VLAN id: create, rename, delete.
    r4 = await client.post(
        "/api/v1/vlans",
        json={"vlan_id": 3999, "name": "phase4-test", "location_id": hq["id"], "purpose": "test"},
        headers=H(token),
    )
    assert r4.status_code == 201, r4.text
    vlan = r4.json()
    try:
        r5 = await client.patch(
            f"/api/v1/vlans/{vlan['id']}", json={"name": "phase4-renamed"}, headers=H(token)
        )
        assert r5.status_code == 200
        assert r5.json()["name"] == "phase4-renamed"
    finally:
        r6 = await client.delete(f"/api/v1/vlans/{vlan['id']}", headers=H(token))
        assert r6.status_code == 204

    # VLANs referenced by seed subnets/interfaces cannot be deleted.
    seed_vlan = next(
        v for v in rv.json()["items"] if v["vlan_id"] == 10 and v["location_id"] == hq["id"]
    )
    r7 = await client.delete(f"/api/v1/vlans/{seed_vlan['id']}", headers=H(token))
    assert r7.status_code == 409
    assert r7.json()["error"]["code"] == "VLAN_IN_USE"


async def test_viewer_cannot_write_locations_or_vlans(client, login, demo_users_ready):
    token = await login("viewer")
    r1 = await client.post(
        "/api/v1/locations", json={"code": "NOPE", "name": "x", "type": "SITE"}, headers=H(token)
    )
    assert r1.status_code == 403
    r2 = await client.post(
        "/api/v1/vlans", json={"vlan_id": 3998, "name": "x", "location_id": 1}, headers=H(token)
    )
    assert r2.status_code == 403
    assert r1.json()["error"]["code"] == "INSUFFICIENT_ROLE"
