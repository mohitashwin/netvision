"""Phase 8: env-gated background scheduler toggle (default OFF)."""

from __future__ import annotations

import os

from app.core.config import get_settings
from helpers import temp_settings


def test_scheduler_settings_defaults():
    with temp_settings(NV_SCHEDULER_ENABLED="false", NV_SCHEDULER_INTERVAL_SECONDS="30"):
        settings = get_settings()
        assert settings.scheduler_enabled is False
        assert settings.scheduler_interval_seconds == 30
        assert settings.bind_host == "127.0.0.1"
        assert settings.bind_port == 8001


def test_scheduler_enabled_via_nv_env():
    with temp_settings(NV_SCHEDULER_ENABLED="true"):
        assert get_settings().scheduler_enabled is True
    # Restored: cache re-reads a clean environment.
    assert get_settings().scheduler_enabled is False


def test_scheduler_enabled_via_simulation_alias():
    with temp_settings(SIMULATION_SCHEDULER_ENABLED="true"):
        # Alias accepted without mutating os.environ; NV_ value wins if set.
        assert get_settings().scheduler_enabled is True
        assert "NV_SCHEDULER_ENABLED" not in os.environ
    with temp_settings(SIMULATION_SCHEDULER_ENABLED="true", NV_SCHEDULER_ENABLED="false"):
        assert get_settings().scheduler_enabled is False
    assert get_settings().scheduler_enabled is False


async def test_lifespan_starts_scheduler_task_when_enabled():
    from app.main import create_app

    with temp_settings(NV_SCHEDULER_ENABLED="true"):
        app = create_app()
        async with app.router.lifespan_context(app):
            task = app.state.scheduler_task
            assert task is not None
            assert not task.done()
        # Shutdown cancelled the task cleanly.
        assert task.cancelled()


async def test_lifespan_skips_scheduler_when_disabled():
    from app.main import create_app

    with temp_settings(NV_SCHEDULER_ENABLED="false"):
        app = create_app()
        async with app.router.lifespan_context(app):
            assert app.state.scheduler_task is None
