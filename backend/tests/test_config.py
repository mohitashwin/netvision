"""Settings behaviour (pure unit tests — no database)."""

from __future__ import annotations

import os

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _clear_nv_env(monkeypatch: pytest.MonkeyPatch, *keys: str) -> None:
    """Drop NV_* overrides so Settings field defaults apply.

    monkeypatch restores the environment after each test. With no keys,
    every NV_* variable is cleared (pure class defaults); with keys, only
    those are cleared (e.g. keep NV_DB_PASSWORD from .env).
    """
    targets = keys or tuple(k for k in os.environ if k.startswith("NV_"))
    for key in targets:
        monkeypatch.delenv(key, raising=False)


def test_defaults_match_design(monkeypatch: pytest.MonkeyPatch):
    """Design defaults from Settings fields — independent of env overrides."""
    _clear_nv_env(monkeypatch)
    s = Settings()
    assert s.db_host == "127.0.0.1"
    assert s.db_port == 5433
    assert s.db_name == "netvision"
    assert s.db_user == "netvision_app"
    assert s.migration_db_user == "netvision_migrator"
    assert s.environment in {"development", "test", "production"}
    assert s.seed_demo_users is False  # demo safeguard


def test_database_url_shape(monkeypatch: pytest.MonkeyPatch):
    """URL shape uses design-default identity; credentials from .env only."""
    # Identity must not inherit conftest's netvision_test or ambient NV_DB_PORT.
    _clear_nv_env(monkeypatch, "NV_DB_HOST", "NV_DB_PORT", "NV_DB_NAME", "NV_DB_USER")
    # NV_DB_PASSWORD remains from load_dotenv(.env) for the credential check.
    url = Settings().database_url
    assert url.startswith("postgresql+psycopg://")
    assert "@127.0.0.1:5433/netvision" in url
    # credentials must come from .env, never hard-coded
    assert "replace-with" not in url


def test_invalid_port_rejected():
    with pytest.raises(ValidationError):
        Settings(db_port=0)
    with pytest.raises(ValidationError):
        Settings(db_port=70000)


def test_invalid_db_identifier_rejected():
    with pytest.raises(ValidationError):
        Settings(db_name="netvision;drop")
