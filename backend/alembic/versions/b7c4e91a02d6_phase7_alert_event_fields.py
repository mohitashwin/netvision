"""Phase 7: alert event fields for the threshold engine.

alert_events
    fingerprint (rule_id || ':' || scope_key) — the deduplication key
    (rule, target_type, target_id) from the Phase 7 brief.  NOT NULL with
    a backfill from the existing columns; the partial unique index for
    OPEN rows is rebuilt on fingerprint (uq_alert_events_open_fingerprint
    replaces uq_alert_events_open — logically identical, since fingerprint
    is a pure function of (rule_id, scope_key)).  Also added: interface_id
    (nullable FK, ON DELETE SET NULL), acknowledged_at, recovered_at,
    last_value, message, plus range checks pinning the new timestamps to
    opened_at.

Downgrade drops the added columns/indexes/checks and restores the
original partial unique index (rule_id, scope_key).  Existing rows keep
their data in both directions (fingerprint is derived, not independent).

Revision ID: b7c4e91a02d6
Revises: f0e1d2c3b4a5
Create Date: 2026-12-19
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b7c4e91a02d6"
down_revision = "f0e1d2c3b4a5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_events", sa.Column("interface_id", sa.Integer(), nullable=True))
    op.add_column(
        "alert_events",
        sa.Column("acknowledged_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column(
        "alert_events",
        sa.Column("recovered_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column("alert_events", sa.Column("last_value", sa.Double(), nullable=True))
    op.add_column("alert_events", sa.Column("message", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_alert_events_interface_id_interfaces",
        "alert_events",
        "interfaces",
        ["interface_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_alert_events_interface_id", "alert_events", ["interface_id"])
    op.create_check_constraint(
        "ck_alert_events_acknowledged_after_opened",
        "alert_events",
        "acknowledged_at IS NULL OR acknowledged_at >= opened_at",
    )
    op.create_check_constraint(
        "ck_alert_events_recovered_after_opened",
        "alert_events",
        "recovered_at IS NULL OR recovered_at >= opened_at",
    )

    # fingerprint = rule_id || ':' || scope_key (scope_key already encodes
    # target_type:target_id, e.g. "device:12" / "interface:34" / "global").
    op.execute("ALTER TABLE alert_events ADD COLUMN fingerprint VARCHAR(96)")
    op.execute("UPDATE alert_events SET fingerprint = rule_id || ':' || scope_key")
    op.alter_column("alert_events", "fingerprint", nullable=False)
    op.create_index("ix_alert_events_fingerprint", "alert_events", ["fingerprint"])

    op.drop_index("uq_alert_events_open", table_name="alert_events")
    op.execute(
        "CREATE UNIQUE INDEX uq_alert_events_open_fingerprint "
        "ON alert_events (fingerprint) WHERE status = 'OPEN'"
    )


def downgrade() -> None:
    op.drop_index("uq_alert_events_open_fingerprint", table_name="alert_events")
    op.execute(
        "CREATE UNIQUE INDEX uq_alert_events_open "
        "ON alert_events (rule_id, scope_key) WHERE status = 'OPEN'"
    )
    op.drop_index("ix_alert_events_fingerprint", table_name="alert_events")
    op.alter_column("alert_events", "fingerprint", nullable=True)
    op.drop_column("alert_events", "fingerprint")

    op.drop_constraint(
        "ck_alert_events_recovered_after_opened", "alert_events", type_="check"
    )
    op.drop_constraint(
        "ck_alert_events_acknowledged_after_opened", "alert_events", type_="check"
    )
    op.drop_index("ix_alert_events_interface_id", table_name="alert_events")
    op.drop_constraint(
        "fk_alert_events_interface_id_interfaces", "alert_events", type_="foreignkey"
    )
    op.drop_column("alert_events", "message")
    op.drop_column("alert_events", "last_value")
    op.drop_column("alert_events", "recovered_at")
    op.drop_column("alert_events", "acknowledged_at")
    op.drop_column("alert_events", "interface_id")
