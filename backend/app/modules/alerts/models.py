"""Alert rules and alert events (FR-N6)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

SCOPE_TYPES = ("GLOBAL", "DEVICE_TYPE", "DEVICE", "INTERFACE")
COMPARATORS = ("GT", "LT")
SEVERITIES = ("WARNING", "CRITICAL")
ALERT_STATUS = ("OPEN", "ACKNOWLEDGED", "RESOLVED", "RECOVERED")


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint(f"scope_type IN {SCOPE_TYPES}", name="scope_type"),
        CheckConstraint(f"comparator IN {COMPARATORS}", name="comparator"),
        CheckConstraint("evaluation_window_seconds > 0", name="window_positive"),
        CheckConstraint("persistence_samples > 0", name="persistence_positive"),
        CheckConstraint("recovery_window_seconds > 0", name="recovery_positive"),
        CheckConstraint("warning_threshold <> critical_threshold", name="thresholds_differ"),
        # Direction sanity: GT rules escalate upward, LT rules escalate downward.
        CheckConstraint(
            "(comparator = 'GT' AND warning_threshold < critical_threshold)"
            " OR (comparator = 'LT' AND warning_threshold > critical_threshold)",
            name="threshold_direction",
        ),
        Index("ix_alert_rules_enabled", "enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_ref: Mapped[str | None] = mapped_column(String(64))
    comparator: Mapped[str] = mapped_column(String(4), nullable=False)
    warning_threshold: Mapped[float] = mapped_column(nullable=False)
    critical_threshold: Mapped[float] = mapped_column(nullable=False)
    evaluation_window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    persistence_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    recovery_window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_by: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT", name="fk_alert_rules_created_by_users"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        # Deduplication guarantee (Phase 7 brief): fingerprint =
        # (rule_id, target_type, target_id) — at most ONE open alert per
        # fingerprint. Repeated breaching samples update that row.
        Index(
            "uq_alert_events_open_fingerprint",
            "fingerprint",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
        Index("ix_alert_events_fingerprint", "fingerprint"),
        CheckConstraint(f"severity IN {SEVERITIES}", name="severity"),
        CheckConstraint(f"status IN {ALERT_STATUS}", name="status"),
        CheckConstraint("occurrence_count > 0", name="occurrence_positive"),
        CheckConstraint(
            "resolved_at IS NULL OR resolved_at >= opened_at", name="resolved_after_opened"
        ),
        CheckConstraint(
            "acknowledged_at IS NULL OR acknowledged_at >= opened_at",
            name="acknowledged_after_opened",
        ),
        CheckConstraint(
            "recovered_at IS NULL OR recovered_at >= opened_at",
            name="recovered_after_opened",
        ),
        Index("ix_alert_events_status_severity", "status", "severity"),
        Index("ix_alert_events_device_opened", "device_id", text("opened_at DESC")),
        Index("ix_alert_events_rule_id", "rule_id"),
        Index("ix_alert_events_interface_id", "interface_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    rule_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "alert_rules.id", ondelete="RESTRICT", name="fk_alert_events_rule_id_alert_rules"
        ),
        nullable=False,
    )
    scope_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # rule_id || ':' || scope_key — set by the engine on every insert.
    fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    device_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("devices.id", ondelete="RESTRICT", name="fk_alert_events_device_id_devices"),
    )
    interface_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "interfaces.id", ondelete="SET NULL", name="fk_alert_events_interface_id_interfaces"
        ),
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    opened_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    recovered_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    occurrence_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    value_at_open: Mapped[float | None] = mapped_column()
    value_peak: Mapped[float | None] = mapped_column()
    # Latest breaching value observed by the engine (updated on re- breach).
    last_value: Mapped[float | None] = mapped_column()
    # Generated human-readable alert text (not the operator's `comment`).
    message: Mapped[str | None] = mapped_column(Text)
    acknowledged_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", name="fk_alert_events_acknowledged_by_users"),
    )
    resolved_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", name="fk_alert_events_resolved_by_users"),
    )
    comment: Mapped[str | None] = mapped_column(Text)
