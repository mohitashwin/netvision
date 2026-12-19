"""Analytics API schemas (Phase 7) — every formula/null rule is documented.

availability_pct is NULL when the window contains no interface-level
samples for a device (no evidence — never zero-filled).  coverage_pct is
always present and explicitly reports data presence, so a gap can never
be mistaken for a measurement.  mttr_seconds is NULL when no incident in
the window reached a terminal state.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AvailabilityItem(BaseModel):
    device_id: int
    hostname: str
    availability_pct: float | None = Field(
        default=None,
        description="100 * interface_up=True samples / interface samples in window. "
        "NULL when the device has no interface-level samples (no evidence) — "
        "never silently zero.",
    )
    coverage_pct: float = Field(
        description="100 * buckets containing a device-level sample / buckets_total. "
        "Data presence, always computed (0 when nothing was recorded)."
    )
    buckets_covered: int
    buckets_total: int
    interface_samples: int = Field(
        description="Interface-level samples with a known up/down state."
    )


class AvailabilitySection(BaseModel):
    basis: str = Field(
        description="Formula note echoed to the UI so the number is self-describing."
    )
    bucket_seconds: int
    items: list[AvailabilityItem]


class TrendBucket(BaseModel):
    bucket_start: datetime
    avg_latency_ms: float | None = Field(
        default=None, description="AVG(latency_ms) over device-level samples; NULL if none."
    )
    avg_packet_loss_pct: float | None = Field(
        default=None, description="AVG(packet_loss_pct) over device-level samples; NULL if none."
    )
    samples: int


class TrendsSection(BaseModel):
    basis: str
    bucket_seconds: int
    items: list[TrendBucket]


class TopInterface(BaseModel):
    interface_id: int
    name: str
    device_id: int
    hostname: str
    avg_util_pct: float
    max_util_pct: float
    samples: int


class TopInterfacesSection(BaseModel):
    basis: str
    items: list[TopInterface]


class FlappingDevice(BaseModel):
    device_id: int
    hostname: str
    events: int
    critical: int
    warning: int


class FlappingSection(BaseModel):
    basis: str
    items: list[FlappingDevice]


class MttrSection(BaseModel):
    basis: str
    sample_size: int = Field(description="Incidents completed inside the window.")
    mttr_seconds: float | None = Field(
        default=None,
        description="AVG(COALESCE(resolved_at, recovered_at) - opened_at) in seconds; "
        "NULL when sample_size is 0.",
    )
    note: str | None = Field(
        default=None, description="Human note shown when mttr_seconds is NULL."
    )


class OverviewOut(BaseModel):
    window_from: datetime
    window_to: datetime
    interval_seconds: int = Field(description="Telemetry sampling grid (seconds).")
    availability: AvailabilitySection
    trends: TrendsSection
    top_interfaces: TopInterfacesSection
    flapping: FlappingSection
    mttr: MttrSection
    source: str = Field(
        default="synthetic",
        description="All inputs are in-app synthetic telemetry / alert events.",
    )
