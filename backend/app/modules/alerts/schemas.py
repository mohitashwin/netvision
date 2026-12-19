"""Alert rule / alert event API schemas (Phase 7).

The domain values are the Phase 1 CHECK-constraint vocabulary (uppercase):
severity WARNING|CRITICAL, status OPEN|ACKNOWLEDGED|RECOVERED|RESOLVED,
comparator GT|LT — the brief's `warning|critical` / `open|...` spellings
map 1:1 onto these.  Every threshold/window field documents its unit.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

# Metrics evaluated on device-level samples (interface_id IS NULL).
DEVICE_LEVEL_METRICS = ("cpu_pct", "memory_pct", "latency_ms", "packet_loss_pct")
# Metrics evaluated on interface-level samples (interface_id NOT NULL).
INTERFACE_LEVEL_METRICS = (
    "bandwidth_util_pct",
    "bandwidth_in_mbps",
    "bandwidth_out_mbps",
    "latency_ms",
    "packet_loss_pct",
)
SCOPE_TYPES = ("GLOBAL", "DEVICE_TYPE", "DEVICE", "INTERFACE")
COMPARATORS = ("GT", "LT")
SEVERITIES = ("WARNING", "CRITICAL")
EVENT_STATUSES = ("OPEN", "ACKNOWLEDGED", "RECOVERED", "RESOLVED")


class RuleCreate(BaseModel):
    """New threshold rule. `scope_ref` interpretation follows `scope_type`:

    GLOBAL -> must be null; DEVICE_TYPE -> device type name (e.g. SWITCH);
    DEVICE -> device id; INTERFACE -> interface id.
    """

    name: str = Field(min_length=1, max_length=128)
    metric: str = Field(
        description=f"One of {DEVICE_LEVEL_METRICS} for device scopes, "
        f"{INTERFACE_LEVEL_METRICS} for INTERFACE."
    )
    scope_type: str = Field(description=f"One of {SCOPE_TYPES}.")
    scope_ref: str | None = Field(
        default=None, max_length=64, description="Target reference; null for GLOBAL."
    )
    comparator: str = Field(description=f"Threshold direction: one of {COMPARATORS}.")
    warning_threshold: float = Field(description="Breach threshold for WARNING severity.")
    critical_threshold: float = Field(
        description="Breach threshold for CRITICAL severity (escalation target)."
    )
    evaluation_window_seconds: int = Field(
        ge=1, le=86_400, description="Look-back window for counting breaching samples."
    )
    persistence_samples: int = Field(
        ge=1, le=1000, description="Breaching samples required inside the window to open."
    )
    recovery_window_seconds: int = Field(
        ge=1, le=86_400, description="Clean-sample window required before auto-recovery."
    )
    enabled: bool = True


class RuleUpdate(BaseModel):
    """Partial rule update; omitted fields keep their current values."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    metric: str | None = None
    scope_type: str | None = None
    scope_ref: str | None = None
    comparator: str | None = None
    warning_threshold: float | None = None
    critical_threshold: float | None = None
    evaluation_window_seconds: int | None = Field(default=None, ge=1, le=86_400)
    persistence_samples: int | None = Field(default=None, ge=1, le=1000)
    recovery_window_seconds: int | None = Field(default=None, ge=1, le=86_400)
    enabled: bool | None = None


class RuleOut(BaseModel):
    id: int
    name: str
    metric: str
    scope_type: str
    scope_ref: str | None
    comparator: str
    warning_threshold: float
    critical_threshold: float
    evaluation_window_seconds: int
    persistence_samples: int
    recovery_window_seconds: int
    enabled: bool
    created_by: int
    created_at: datetime
    updated_at: datetime


class RuleList(BaseModel):
    items: list[RuleOut]
    page: int
    page_size: int
    total: int


class EventOut(BaseModel):
    id: int
    rule_id: int
    rule_name: str | None = Field(default=None, description="Joined rule name.")
    scope_key: str
    fingerprint: str = Field(description="(rule_id, target_type, target_id) dedup key.")
    device_id: int | None
    interface_id: int | None
    severity: str = Field(description=f"One of {SEVERITIES}.")
    status: str = Field(description=f"One of {EVENT_STATUSES}.")
    opened_at: datetime = Field(description="Trigger time (brief: triggered_at).")
    last_seen_at: datetime
    acknowledged_at: datetime | None
    acknowledged_by: int | None
    recovered_at: datetime | None
    resolved_at: datetime | None
    resolved_by: int | None
    occurrence_count: int = Field(description="Breaching evaluation runs observed.")
    value_at_open: float | None
    value_peak: float | None = Field(description="Worst value seen (max for GT, min for LT).")
    last_value: float | None = Field(description="Most recent breaching value.")
    message: str | None = Field(description="Generated alert text.")
    comment: str | None = Field(default=None, description="Operator comment.")


class EventList(BaseModel):
    items: list[EventOut]
    page: int
    page_size: int
    total: int


class TransitionOut(BaseModel):
    """Result of an acknowledge/resolve operation."""

    event: EventOut
    transition: str = Field(description="'acknowledge' or 'resolve'.")
