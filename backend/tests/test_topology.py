"""Topology graph: stable ids, bulk loading (no N+1), location scoping."""

from __future__ import annotations

from sqlalchemy import event

from app.db.session import get_engine

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def test_topology_shape_and_stable_ids(client, login, demo_users_ready):
    token = await login("viewer")  # topology:read is a read permission
    r = await client.get("/api/v1/topology", headers=H(token))
    assert r.status_code == 200, r.text
    body = r.json()

    node_ids = [n["id"] for n in body["nodes"]]
    assert node_ids and all(nid.startswith("d:") for nid in node_ids)
    assert len(node_ids) == len(set(node_ids))
    node_id_set = set(node_ids)

    edge_ids = [e["id"] for e in body["edges"]]
    assert edge_ids and all(eid.startswith("l:") for eid in edge_ids)
    assert len(edge_ids) == len(set(edge_ids))

    # Every edge joins two declared nodes; interface payloads are present.
    for edge in body["edges"]:
        assert edge["source"] in node_id_set, edge
        assert edge["target"] in node_id_set, edge
        data = edge["data"]
        assert data["a_device_id"] != data["b_device_id"]
        assert data["a_interface_name"] and data["b_interface_name"]
        assert data["speed_mbps"] > 0

    summary = body["summary"]
    assert summary["nodes"] == len(body["nodes"])
    assert summary["edges"] == len(body["edges"])
    assert summary["vlans"] == len(body["vlans"])
    assert summary["subnets"] == len(body["subnets"])
    # Isolated = nodes that appear in no edge.
    endpoints = {nid for e in body["edges"] for nid in (e["source"], e["target"])}
    assert summary["isolated_devices"] == len(node_id_set - endpoints)
    assert summary["isolated_devices"] >= 0

    # Seed reality (Phase 4 §7): the five infrastructure links are present
    # and the access-port completion added endpoint links.
    assert summary["edges"] >= 26
    assert summary["nodes"] >= 27
    assert summary["vlans"] >= 13
    assert summary["subnets"] >= 16

    # Deterministic ordering: repeat request returns identical ids in order.
    r2 = await client.get("/api/v1/topology", headers=H(token))
    assert r2.status_code == 200
    assert [n["id"] for n in r2.json()["nodes"]] == node_ids
    assert [e["id"] for e in r2.json()["edges"]] == edge_ids


async def test_topology_location_filter_scopes_subtree(client, login, db, demo_users_ready):
    from sqlalchemy import select

    from app.modules.inventory.models import Location

    token = await login("viewer")
    r = await client.get("/api/v1/locations", params={"search": "HQ"}, headers=H(token))
    hq = next(i for i in r.json()["items"] if i["code"] == "HQ")

    rows = (await db.execute(select(Location))).scalars().all()
    by_id = {loc.id: loc for loc in rows}
    keep: set[int] = set()
    stack = [hq["id"]]
    while stack:
        current = stack.pop()
        if current in keep:
            continue
        keep.add(current)
        stack.extend(loc.id for loc in rows if loc.parent_id == current)

    r2 = await client.get("/api/v1/topology", params={"location_id": hq["id"]}, headers=H(token))
    assert r2.status_code == 200
    body = r2.json()
    allowed = {by_id[k].code for k in keep if k in by_id}
    for node in body["nodes"]:
        assert node["data"]["location_code"] in allowed, node
        loc_id = node["data"]["location_id"]
        assert loc_id in keep
    # HQ subtree contains most of the estate but not the branch.
    assert body["summary"]["nodes"] >= 20
    assert body["summary"]["nodes"] < 27

    # An unknown location id yields an empty graph (no nodes match).
    r3 = await client.get("/api/v1/topology", params={"location_id": 999999}, headers=H(token))
    assert r3.status_code == 200
    assert r3.json()["nodes"] == []


async def test_topology_uses_bulk_queries_not_n_plus_one(client, login, demo_users_ready):
    """The whole graph must be served with a handful of SELECTs (Phase 4 §7)."""
    token = await login("viewer")
    engine = get_engine()
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        statements.append(statement.strip())

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    try:
        r = await client.get("/api/v1/topology", headers=H(token))
        assert r.status_code == 200
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _record)

    selects = [s for s in statements if s.lower().startswith("select")]
    # 6 bulk inventory SELECTs + at most a couple of auth/session lookups.
    assert len(selects) <= 10, f"N+1 suspected: {len(selects)} SELECTs: {selects}"
    assert len(selects) >= 6, f"expected bulk loads, saw {selects}"


async def test_topology_requires_authentication(client, demo_users_ready):
    r = await client.get("/api/v1/topology")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_MISSING"
