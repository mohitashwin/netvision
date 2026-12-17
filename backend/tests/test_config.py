"""Settings behaviour (pure unit tests — no database)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_defaults_match_design():
    s = get_settings()
    assert s.db_port == 5433
    assert s.db_user == "netvision_app"
    assert s.migration_db_user == "netvision_migrator"
    assert s.environment in {"development", "test", "production"}
    assert s.seed_demo_users is False  # demo safeguard


def test_database_url_shape():
    url = get_settings().database_url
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
