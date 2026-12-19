"""Phase 7 hardening: passwords, tokens and auth headers never reach
`audit_logs` or the structured logs.

Two independent sinks are checked:
  * audit_logs.details — every row written during a full session of
    login/failure/alert operations is scanned for secret VALUES and for
    forbidden detail KEYS.
  * structured logs — stdout (structlog PrintLogger sink, captured via
    capsys) plus `structlog.testing.capture_logs()` are scanned for the
    demo password, a wrong password and the issued access token.
"""

from __future__ import annotations

import json

import pytest_asyncio
import structlog
from sqlalchemy import delete, select

from app.db.session import get_sessionmaker
from app.modules.alerts.models import AlertEvent, AlertRule
from app.modules.audit.models import AuditLog

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


@pytest_asyncio.fixture(autouse=True)
async def _clean_alerts():
    yield
    async with get_sessionmaker()() as s:
        await s.execute(delete(AlertEvent))
        await s.execute(delete(AlertRule))
        await s.commit()


FORBIDDEN_DETAIL_KEYS = {
    "password",
    "pass",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "authorization",
    "auth",
    "cookie",
}
FORBIDDEN_SUBSTRINGS = ("bearer ", "authorization")


async def _exercise_session(client, demo_password: str) -> tuple[str, str]:
    """Run a realistic session; returns (access_token, wrong_password)."""
    wrong = "definitely-not-the-password-9x7"
    # successful login
    r = await client.post(
        "/api/v1/auth/login", json={"username": "viewer", "password": demo_password}
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    # failed login (audit FAILURE path)
    r = await client.post("/api/v1/auth/login", json={"username": "viewer", "password": wrong})
    assert r.status_code in (401, 429), r.text
    # authenticated reads
    r = await client.get("/api/v1/alerts/rules", headers=H(token))
    assert r.status_code == 200, r.text
    r = await client.get(
        "/api/v1/analytics/overview",
        params={"from": "2026-12-18T00:00:00+00:00", "to": "2026-12-18T02:00:00+00:00"},
        headers=H(token),
    )
    assert r.status_code == 200, r.text
    # rule create + patch (operator) -> alert.rule_* audit details
    operator = await client.post(
        "/api/v1/auth/login", json={"username": "operator", "password": demo_password}
    )
    assert operator.status_code == 200, operator.text
    op_token = operator.json()["access_token"]
    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "p7-hardening",
            "metric": "cpu_pct",
            "scope_type": "GLOBAL",
            "comparator": "GT",
            "warning_threshold": 70.0,
            "critical_threshold": 90.0,
            "evaluation_window_seconds": 60,
            "persistence_samples": 1,
            "recovery_window_seconds": 60,
        },
        headers=H(op_token),
    )
    assert r.status_code == 201, r.text
    r = await client.patch(
        f"/api/v1/alerts/rules/{r.json()['id']}",
        json={"enabled": False},
        headers=H(op_token),
    )
    assert r.status_code == 200, r.text
    return token, wrong


async def test_audit_logs_never_contain_secrets(client, db, demo_password, demo_users_ready):
    token, wrong = await _exercise_session(client, demo_password)

    rows = (await db.execute(select(AuditLog))).scalars().all()
    assert rows, "expected audit rows from the exercised session"

    for row in rows:
        details_text = json.dumps(row.details, default=str, sort_keys=True)
        lower = details_text.lower()
        # secret VALUES must never appear
        assert demo_password not in details_text, (row.action, details_text)
        assert wrong not in details_text, (row.action, details_text)
        assert token not in details_text, (row.action, details_text)
        # forbidden KEYS must never be used
        forbidden = set(row.details) & FORBIDDEN_DETAIL_KEYS
        assert not forbidden, (row.action, forbidden)
        # no auth-header material in any detail string
        assert not any(s in lower for s in FORBIDDEN_SUBSTRINGS), (row.action, details_text)
        # actor/username fields are not a secret sink either
        assert demo_password not in (row.actor_username or "")


async def test_structured_logs_never_contain_secrets(
    client, demo_password, demo_users_ready, capsys
):
    wrong = "definitely-not-the-password-9x7"

    with structlog.testing.capture_logs() as captured:
        r = await client.post(
            "/api/v1/auth/login", json={"username": "viewer", "password": demo_password}
        )
        assert r.status_code == 200, r.text
        token = r.json()["access_token"]
        r = await client.get("/api/v1/alerts/events", headers=H(token))
        assert r.status_code == 200, r.text
        r = await client.post("/api/v1/auth/login", json={"username": "viewer", "password": wrong})
        assert r.status_code in (401, 429), r.text

    # structlog capture (loggers created after the config swap)
    captured_blob = " ".join(str(entry) for entry in captured)
    # raw stdout — the PrintLogger sink, regardless of logger caching
    stdout_blob = capsys.readouterr().out

    for blob_name, blob in (("structlog", captured_blob), ("stdout", stdout_blob)):
        assert demo_password not in blob, f"demo password leaked to {blob_name}"
        assert wrong not in blob, f"wrong password leaked to {blob_name}"
        assert token not in blob, f"access token leaked to {blob_name}"
        assert "bearer " not in blob.lower(), f"authorization header leaked to {blob_name}"
