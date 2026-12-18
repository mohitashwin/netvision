"""RBAC: permission matrix, 401/403 semantics, monitoring exposure, OpenAPI."""

from __future__ import annotations

import httpx

from app.modules.auth.dependencies import ADMIN, OPERATOR, PERMISSIONS_BY_ROLE, READ

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731

# REQUIREMENTS §6 written out independently — the test must not simply echo
# the implementation's own sets without an external reference.
EXPECTED_ADMIN = {
    "dashboard:read",
    "inventory:read",
    "inventory:write",
    "topology:read",
    "alerts:read",
    "alerts:write",
    "analytics:read",
    "scenarios:run",
    "users:manage",
    "audit:read",
    "settings:manage",
    "data:export",
}
EXPECTED_OPERATOR = EXPECTED_ADMIN - {"users:manage", "audit:read", "settings:manage"}
EXPECTED_VIEWER = EXPECTED_OPERATOR - {"inventory:write", "alerts:write", "scenarios:run"}


def test_permission_sets_match_requirements_matrix():
    assert PERMISSIONS_BY_ROLE["ADMIN"] == EXPECTED_ADMIN
    assert PERMISSIONS_BY_ROLE["NETWORK_OPERATOR"] == EXPECTED_OPERATOR
    assert PERMISSIONS_BY_ROLE["VIEWER"] == EXPECTED_VIEWER
    # Nobody can ever delete audit data (append-only, REQUIREMENTS §6).
    for perms in PERMISSIONS_BY_ROLE.values():
        assert "audit:delete" not in perms
        assert "audit:write" not in perms
    # Sanity on the helper constants too.
    assert ADMIN == EXPECTED_ADMIN and OPERATOR == EXPECTED_OPERATOR and READ == EXPECTED_VIEWER


async def test_role_endpoint_matrix(client: httpx.AsyncClient, login, demo_users_ready):
    """Every (role, endpoint) pair: allowed roles never see 403; denied do."""
    tokens = {
        "ADMIN": await login("admin"),
        "NETWORK_OPERATOR": await login("operator"),
        "VIEWER": await login("viewer"),
    }
    # (method, path, body) — bodies chosen so an authorized call cannot mutate
    # real data (validation error / missing target) while still proving 403.
    endpoints = [
        ("GET", "/api/v1/users", None),  # admin-only
        ("POST", "/api/v1/users", {}),  # admin-only (422 body is fine: not 403)
        ("PATCH", "/api/v1/users/999999", {}),  # admin-only (404 target fine)
        ("DELETE", "/api/v1/users/999999", None),  # admin-only
    ]
    for role, token in tokens.items():
        for method, path, body in endpoints:
            r = await client.request(method, path, json=body, headers=H(token))
            if role == "ADMIN":
                assert r.status_code != 403, f"ADMIN unexpectedly forbidden: {method} {path}"
            else:
                assert r.status_code == 403, (
                    f"{role} should be forbidden: {method} {path} -> {r.status_code}"
                )
                assert r.json()["error"]["code"] == "INSUFFICIENT_ROLE"
        # /me is open to every authenticated role.
        me = await client.get("/api/v1/auth/me", headers=H(token))
        assert me.status_code == 200
        assert me.json()["user"]["role"] == role


async def test_inventory_endpoint_matrix(client: httpx.AsyncClient, login, demo_users_ready):
    """Phase 4 endpoints: reads for every role, writes for operator+admin."""
    tokens = {
        "ADMIN": await login("admin"),
        "NETWORK_OPERATOR": await login("operator"),
        "VIEWER": await login("viewer"),
    }
    read_endpoints = [
        ("GET", "/api/v1/devices", None),
        ("GET", "/api/v1/interfaces", None),
        ("GET", "/api/v1/locations", None),
        ("GET", "/api/v1/vlans", None),
        ("GET", "/api/v1/subnets", None),
        ("GET", "/api/v1/links", None),
        ("GET", "/api/v1/topology", None),
    ]
    write_endpoints = [
        ("POST", "/api/v1/devices", {}),
        ("PATCH", "/api/v1/devices/999999", {}),
        ("DELETE", "/api/v1/devices/999999", None),
        ("POST", "/api/v1/interfaces", {}),
        ("DELETE", "/api/v1/interfaces/999999", None),
        ("POST", "/api/v1/locations", {}),
        ("DELETE", "/api/v1/locations/999999", None),
        ("POST", "/api/v1/vlans", {}),
        ("DELETE", "/api/v1/vlans/999999", None),
        ("POST", "/api/v1/subnets", {}),
        ("DELETE", "/api/v1/subnets/999999", None),
        ("POST", "/api/v1/links", {}),
        ("DELETE", "/api/v1/links/999999", None),
    ]
    for role, token in tokens.items():
        for method, path, body in read_endpoints:
            r = await client.request(method, path, json=body, headers=H(token))
            assert r.status_code != 403, f"{role} forbidden on read: {method} {path}"
            assert r.status_code in (200, 401), f"{role}: {method} {path} -> {r.status_code}"
        for method, path, body in write_endpoints:
            r = await client.request(method, path, json=body, headers=H(token))
            if role == "VIEWER":
                assert r.status_code == 403, (
                    f"VIEWER should be forbidden: {method} {path} -> {r.status_code}"
                )
                assert r.json()["error"]["code"] == "INSUFFICIENT_ROLE"
            else:
                # ADMIN and NETWORK_OPERATOR hold inventory:write — never 403.
                # (422/404 bodies prove the request passed the permission gate.)
                assert r.status_code != 403, (
                    f"{role} unexpectedly forbidden: {method} {path} -> {r.status_code}"
                )


async def test_unauthenticated_requests_get_401(client: httpx.AsyncClient, demo_users_ready):
    for method, path in [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/users"),
        ("POST", "/api/v1/users"),
        ("PATCH", "/api/v1/users/1"),
        ("DELETE", "/api/v1/users/1"),
        ("GET", "/api/v1/devices"),
        ("POST", "/api/v1/devices"),
        ("GET", "/api/v1/topology"),
        ("POST", "/api/v1/links"),
    ]:
        r = await client.request(method, path, json={})
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
        assert r.json()["error"]["code"] == "TOKEN_MISSING"


async def test_viewer_and_operator_cannot_manage_users(client, login):
    for username in ("viewer", "operator"):
        token = await login(username)
        r = await client.get("/api/v1/users", headers=H(token))
        assert r.status_code == 403
        r2 = await client.post(
            "/api/v1/users",
            json={"username": "sneaky-user", "password": "sneaky-password-1", "role": "VIEWER"},
            headers=H(token),
        )
        assert r2.status_code == 403


async def test_openapi_documents_bearer_scheme(client: httpx.AsyncClient, demo_users_ready):
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    schemes = r.json()["components"]["securitySchemes"]
    assert "BearerAuth" in schemes
    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"


async def test_metrics_hidden_in_production_unless_explicitly_public(
    client: httpx.AsyncClient, demo_users_ready
):
    from helpers import temp_settings

    with temp_settings(NV_ENVIRONMENT="production", NV_METRICS_PUBLIC="false"):
        r = await client.get("/metrics")
        assert r.status_code == 404
    # Restored: development exposes metrics again.
    r2 = await client.get("/metrics")
    assert r2.status_code == 200


async def test_auth_errors_carry_request_id(client: httpx.AsyncClient, demo_users_ready):
    r = await client.get("/api/v1/auth/me", headers={"X-Request-ID": "rbac-trace-9"})
    assert r.status_code == 401
    assert r.headers["X-Request-ID"] == "rbac-trace-9"
    assert r.json()["error"]["request_id"] == "rbac-trace-9"
