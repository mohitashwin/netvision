"""Phase 8: metrics labels, access-log fields and secret redaction."""

from __future__ import annotations

import httpx
import pytest
import structlog
from structlog.testing import capture_logs

from app.core.logging import REDACTED, configure_logging, redact_sensitive


async def test_metrics_exposes_domain_gauges(client: httpx.AsyncClient):
    await client.get("/readyz")
    r = await client.get("/metrics")
    assert r.status_code == 200
    text = r.text
    # DB-derived gauges refreshed at scrape time (Phase 8).
    assert "netvision_db_health 1" in text
    assert 'netvision_alerts_open{severity="WARNING"}' in text
    assert 'netvision_alerts_open{severity="CRITICAL"}' in text
    assert "# TYPE netvision_db_health gauge" in text


async def test_metrics_labels_are_route_templates(client: httpx.AsyncClient):
    await client.get("/healthz")
    r = await client.get("/metrics")
    text = r.text
    # Renamed labels: method/route/status_code — raw path label is gone.
    assert 'method="GET"' in text
    assert 'route="/healthz"' in text
    assert 'status_code="200"' in text
    assert "path=" not in text
    # Unmatched routes must use the fixed fallback, never the raw path.
    await client.get("/definitely-not-a-route")
    r2 = await client.get("/metrics")
    assert 'route="unmatched"' in r2.text
    assert "definitely-not-a-route" not in r2.text


async def test_metrics_expose_no_secrets_or_pii(client: httpx.AsyncClient):
    await client.get("/healthz")
    r = await client.get("/metrics")
    lowered = r.text.lower()
    for forbidden in ("password", "authorization", "cookie", "secret", "nv_jwt"):
        assert forbidden not in lowered


async def test_access_log_line_has_required_fields(client: httpx.AsyncClient):
    with capture_logs() as cap_logs:
        r = await client.get("/healthz", headers={"X-Request-ID": "obs-log-1"})
    assert r.status_code == 200
    entry = next(e for e in cap_logs if e["event"] == "http_request")
    assert entry["method"] == "GET"
    assert entry["path"] == "/healthz"
    assert entry["status_code"] == 200
    assert isinstance(entry["duration_ms"], (int, float))
    assert entry["request_id"] == "obs-log-1"


def test_redact_sensitive_scrubs_secret_shaped_keys():
    out = redact_sensitive(
        None,
        "info",
        {
            "event": "login",
            "password": "hunter2",
            "Authorization": "Bearer xyz",
            "nested": {"refresh_token": "t-123", "ok": "v"},
            "rows": [{"cookie": "c-1", "id": 1}],
        },
    )
    assert out["event"] == "login"
    assert out["password"] == REDACTED
    assert out["Authorization"] == REDACTED
    assert out["nested"]["refresh_token"] == REDACTED
    assert out["nested"]["ok"] == "v"
    assert out["rows"][0]["cookie"] == REDACTED
    assert out["rows"][0]["id"] == 1


def test_configured_pipeline_never_prints_secrets(capsys: pytest.CaptureFixture[str]):
    configure_logging("INFO", "production")
    try:
        log = structlog.get_logger("netvision.redaction-test")
        log.info("auth_attempt", password="hunter2", api_key="k-123", user="alice")
        out = capsys.readouterr().out
        assert "hunter2" not in out
        assert "k-123" not in out
        assert REDACTED in out
        assert "auth_attempt" in out
        assert "alice" in out  # non-secret fields pass through
    finally:
        configure_logging("INFO", "development")
