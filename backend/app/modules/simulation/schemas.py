"""Scenario definitions, lifecycle (start/stop) and audit trail (Phase 5)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ScenarioOut(BaseModel):
    id: int
    name: str
    mode: str
    parameters: dict[str, Any]
    seed: int
    is_active: bool
    started_at: datetime | None = None
    ended_at: datetime | None = None
    started_by: int | None = None


class ScenarioList(BaseModel):
    items: list[ScenarioOut]
    page: int
    page_size: int
    total: int
