"""Shared test helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from app.core.config import reset_settings_cache


@contextmanager
def temp_settings(**env: str) -> Iterator[None]:
    """Temporarily set NV_* env vars; always restores the settings cache."""
    old = {k: os.environ.get(k) for k in env}
    try:
        for k, v in env.items():
            os.environ[k] = v
        reset_settings_cache()
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        reset_settings_cache()
