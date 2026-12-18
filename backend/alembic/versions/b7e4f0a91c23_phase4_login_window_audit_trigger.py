"""login window anchor, interface ip uniqueness, audit append-only trigger

Phase 4 / Phase 3 follow-up review:
- users.login_window_started_at anchors the failed-login observation window at
  the FIRST counted failure, so the counter cannot drift across gaps shorter
  than the window (previous behaviour counted failures spanning many windows).
- ux_interfaces_ip_address enforces duplicate-IP allocation prevention at the
  database level (partial: NULLs allowed — L2 ports have no address).
- audit_logs gets database-level append-only protection (REQUIREMENTS FR-N9):
  UPDATE/DELETE/TRUNCATE raise, except the FK SET NULL performed when a user
  row is deleted (actor_user_id -> NULL, every other column unchanged).

Revision ID: b7e4f0a91c23
Revises: 063e8a2ce555
Create Date: 2026-12-18 09:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b7e4f0a91c23"
down_revision = "063e8a2ce555"
branch_labels = None
depends_on = None

_AUDIT_FUNCTION = """
CREATE OR REPLACE FUNCTION audit_logs_append_only() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'audit_logs is append-only: DELETE is not permitted';
    END IF;
    IF TG_OP = 'TRUNCATE' THEN
        RAISE EXCEPTION 'audit_logs is append-only: TRUNCATE is not permitted';
    END IF;
    IF TG_OP = 'UPDATE' THEN
        -- Only the ON DELETE SET NULL action from deleting a referenced user
        -- may touch a row: actor_user_id becomes NULL and nothing else moves.
        IF NEW.actor_user_id IS NOT NULL
            OR OLD.actor_user_id IS NULL
            OR NEW.id IS DISTINCT FROM OLD.id
            OR NEW.ts IS DISTINCT FROM OLD.ts
            OR NEW.actor_username IS DISTINCT FROM OLD.actor_username
            OR NEW.action IS DISTINCT FROM OLD.action
            OR NEW.resource_type IS DISTINCT FROM OLD.resource_type
            OR NEW.resource_id IS DISTINCT FROM OLD.resource_id
            OR NEW.outcome IS DISTINCT FROM OLD.outcome
            OR NEW.request_id IS DISTINCT FROM OLD.request_id
            OR NEW.ip IS DISTINCT FROM OLD.ip
            OR NEW.user_agent IS DISTINCT FROM OLD.user_agent
            OR NEW.details IS DISTINCT FROM OLD.details
        THEN
            RAISE EXCEPTION 'audit_logs is append-only: UPDATE is not permitted';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("login_window_started_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index(
        "ux_interfaces_ip_address",
        "interfaces",
        ["ip_address"],
        unique=True,
        postgresql_where=sa.text("ip_address IS NOT NULL"),
    )
    op.execute(_AUDIT_FUNCTION)
    op.execute(
        "CREATE TRIGGER audit_logs_append_only "
        "BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only()"
    )
    op.execute(
        "CREATE TRIGGER audit_logs_no_truncate "
        "BEFORE TRUNCATE ON audit_logs "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_append_only()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_append_only()")
    op.drop_index("ux_interfaces_ip_address", table_name="interfaces")
    op.drop_column("users", "login_window_started_at")
