"""Telemetry API schemas (Phase 5)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.telemetry.generator import SYNTHETIC_SOURCE


class SampleOut(BaseModel):
    id: int | None = None
    device_id: int
    interface_id: int | None = None
    recorded_at: datetime
    cpu_pct: float | None = None
    memory_pct: float | None = None
    latency_ms: float | None = None
    packet_loss_pct: float | None = None
    bandwidth_in_mbps: float | None = None
    bandwidth_out_mbps: float | None = None
    bandwidth_util_pct: float | None = None
    interface_up: bool | None = None
    uptime_seconds: int | None = None
    scenario_id: int | None = None
    source: str = SYNTHETIC_SOURCE


class SampleLatestList(BaseModel):
    items: list[SampleOut]
    page: int
    page_size: int
    total: int


class SampleSeriesList(BaseModel):
    items: list[SampleOut]


class GenerateRequest(BaseModel):
    ticks: int = Field(default=1, ge=1, le=10)
    mode: Literal["normal", "degraded", "link_failure", "recovery"] | None = Field(
        default=None,
        description="Override the scenario mode; omit to use the active scenario "
        "(or 'normal' when none is active).",
    )


class GenerateOut(BaseModel):
    mode: str
    ticks: int
    scenario_id: int | None = None
    rows_written: int
    devices_sampled: int
    interfaces_sampled: int
    recorded_from: datetime
    recorded_to: datetime
    source: str = SYNTHETIC_SOURCE
