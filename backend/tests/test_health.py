"""Health endpoints, error envelope and request-id middleware."""

from __future__ import annotations

import httpx


async def test_healthz(client: httpx.AsyncClient):
    r = await client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["service"] == "netvision-backend"


async def test_readyz_reports_database_ok(client: httpx.AsyncClient):
    r = await client.get("/readyz")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "database": "ok"}


async def test_request_id_generated_and_echoed(client: httpx.AsyncClient):
    r = await client.get("/healthz")
    generated = r.headers.get("X-Request-ID")
    assert generated  # middleware always sets it

    r2 = await client.get("/healthz", headers={"X-Request-ID": "trace-42"})
    assert r2.headers.get("X-Request-ID") == "trace-42"


async def test_metrics_exposes_http_counters(client: httpx.AsyncClient):
    await client.get("/healthz")
    r = await client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    text = r.text
    assert "netvision_http_requests_total" in text
    # Phase 8: labels are route templates, never raw paths.
    assert 'route="/healthz"' in text
    assert "path=" not in text


async def test_404_uses_uniform_error_envelope(client: httpx.AsyncClient):
    r = await client.get("/definitely-not-a-route")
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "NOT_FOUND"
    assert err["request_id"]
    assert "Traceback" not in err["message"]
