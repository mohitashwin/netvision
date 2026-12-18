"""Telemetry tables (raw samples, hourly rollups) and scenario runs.

All telemetry in NetVision is SYNTHETIC and generated in-process (FR-N4).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

IF_OPER = ("UP", "DOWN", "TESTING")
SCENARIO_MODES = ("normal", "degraded", "link_failure", "recovery")


class TelemetrySample(Base):
    __tablename__ = "telemetry_samples"
    __table_args__ = (
        # The interface must belong to the device on the sample (refinement D).
        # MATCH SIMPLE: when interface_id is NULL (device-level row) the check
        # is skipped; when present both columns must match the same interface.
        ForeignKeyConstraint(
            ["interface_id", "device_id"],
            ["interfaces.id", "interfaces.device_id"],
            name="fk_telemetry_samples_interface_device_interfaces",
        ),
        # Retry-safe ingestion: one row per (device, interface, recorded_at) —
        # NULL interface ids (device-level rows) are NOT treated as distinct
        # (PostgreSQL 17 NULLS NOT DISTINCT), so duplicate device-level samples
        # are rejected too. Writers use ON CONFLICT DO NOTHING.
        UniqueConstraint(
            "device_id",
            "interface_id",
            "recorded_at",
            name="device_id_interface_id_ts",
            postgresql_nulls_not_distinct=True,
        ),
        # Range guards: percentages stay within 0..100, delays/rates non-negative.
        CheckConstraint(
            "(cpu_pct IS NULL OR (cpu_pct >= 0 AND cpu_pct <= 100))",
            name="cpu_range",
        ),
        CheckConstraint(
            "(memory_pct IS NULL OR (memory_pct >= 0 AND memory_pct <= 100))",
            name="memory_range",
        ),
        CheckConstraint(
            "(packet_loss_pct IS NULL OR (packet_loss_pct >= 0 AND packet_loss_pct <= 100))",
            name="loss_range",
        ),
        CheckConstraint("(latency_ms IS NULL OR latency_ms >= 0)", name="latency_nonneg"),
        CheckConstraint(
            "(bandwidth_in_mbps IS NULL OR bandwidth_in_mbps >= 0)", name="bw_in_nonneg"
        ),
        CheckConstraint(
            "(bandwidth_out_mbps IS NULL OR bandwidth_out_mbps >= 0)", name="bw_out_nonneg"
        ),
        CheckConstraint(
            "(bandwidth_util_pct IS NULL OR "
            "(bandwidth_util_pct >= 0 AND bandwidth_util_pct <= 100))",
            name="util_range",
        ),
        CheckConstraint("(uptime_seconds IS NULL OR uptime_seconds >= 0)", name="uptime_nonneg"),
        # Device-level metrics only on device-level rows; interface metrics only
        # on interface-level rows (interface_id NOT NULL).
        CheckConstraint("(cpu_pct IS NULL OR interface_id IS NULL)", name="cpu_device_level"),
        CheckConstraint("(memory_pct IS NULL OR interface_id IS NULL)", name="memory_device_level"),
        CheckConstraint(
            "(uptime_seconds IS NULL OR interface_id IS NULL)", name="uptime_device_level"
        ),
        CheckConstraint(
            "(bandwidth_in_mbps IS NULL OR interface_id IS NOT NULL)",
            name="bw_requires_interface",
        ),
        CheckConstraint(
            "(bandwidth_out_mbps IS NULL OR interface_id IS NOT NULL)",
            name="bw_out_requires_interface",
        ),
        CheckConstraint(
            "(interface_up IS NULL OR interface_id IS NOT NULL)",
            name="interface_up_requires_interface",
        ),
        Index("ix_telemetry_samples_device_ts", "device_id", text("recorded_at DESC")),
        Index("ix_telemetry_samples_interface_ts", "interface_id", text("recorded_at DESC")),
        Index("ix_telemetry_samples_ts", "recorded_at"),
        Index("ix_telemetry_samples_scenario_id", "scenario_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    device_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "devices.id", ondelete="RESTRICT", name="fk_telemetry_samples_device_id_devices"
        ),
        nullable=False,
    )
    interface_id: Mapped[int | None] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    cpu_pct: Mapped[float | None] = mapped_column()
    memory_pct: Mapped[float | None] = mapped_column()
    latency_ms: Mapped[float | None] = mapped_column()
    packet_loss_pct: Mapped[float | None] = mapped_column()
    bandwidth_in_mbps: Mapped[float | None] = mapped_column()
    bandwidth_out_mbps: Mapped[float | None] = mapped_column()
    bandwidth_util_pct: Mapped[float | None] = mapped_column()
    interface_up: Mapped[bool | None] = mapped_column()
    uptime_seconds: Mapped[int | None] = mapped_column(BigInteger)
    # Nullable: samples generated outside any explicit scenario are untagged.
    scenario_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "simulation_scenarios.id",
            ondelete="SET NULL",
            name="fk_telemetry_samples_scenario_id_simulation_scenarios",
        ),
    )


class TelemetryRollup(Base):
    __tablename__ = "telemetry_rollups"
    __table_args__ = (
        ForeignKeyConstraint(
            ["interface_id", "device_id"],
            ["interfaces.id", "interfaces.device_id"],
            name="fk_telemetry_rollups_interface_device_interfaces",
        ),
        UniqueConstraint(
            "device_id",
            "interface_id",
            "metric",
            "bucket_start",
            name="device_id_interface_id_metric_bucket_start",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("min_value <= avg_value AND avg_value <= max_value", name="min_avg_max"),
        CheckConstraint("sample_count > 0", name="sample_count_positive"),
        Index("ix_telemetry_rollups_metric_bucket", "metric", text("bucket_start DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    device_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "devices.id", ondelete="RESTRICT", name="fk_telemetry_rollups_device_id_devices"
        ),
        nullable=False,
    )
    interface_id: Mapped[int | None] = mapped_column(Integer)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    bucket_start: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    avg_value: Mapped[float] = mapped_column(nullable=False)
    min_value: Mapped[float] = mapped_column(nullable=False)
    max_value: Mapped[float] = mapped_column(nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)


class SimulationScenario(Base):
    __tablename__ = "simulation_scenarios"
    __table_args__ = (
        CheckConstraint(f"mode IN {SCENARIO_MODES}", name="ck_simulation_scenarios_mode"),
        CheckConstraint(
            "ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at",
            name="ck_simulation_scenarios_ended_after_started",
        ),
        Index("ix_simulation_scenarios_mode", "mode"),
        # At most one scenario may be active at a time (partial unique index).
        Index(
            "ux_simulation_scenarios_one_active",
            "id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=False)
    started_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    # Nullable: seeded scenario DEFINITIONS are not started by a user (deviation #7).
    started_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "users.id", ondelete="SET NULL", name="fk_simulation_scenarios_started_by_users"
        ),
    )
