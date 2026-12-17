"""Add durable notification scheduling and delivery state.

Revision ID: 0039_notification_worker
Revises: 0038_audit_history_immutable
Create Date: 2026-12-17 19:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0039_notification_worker"
down_revision = "0038_audit_history_immutable"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "notifications",
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "notifications",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "notifications",
        sa.Column("last_error", sa.String(length=240), nullable=True),
    )
    op.add_column(
        "notifications",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "notification_attempt_count",
        "notifications",
        "attempt_count >= 0",
    )
    op.create_check_constraint(
        "notification_status",
        "notifications",
        "status IN ('queued','delivering','delivered','failed','disabled')",
    )
    op.create_index(
        "ix_notifications_worker",
        "notifications",
        ["status", "next_attempt_at", "created_at"],
    )


def downgrade():
    raise RuntimeError("Notification worker downgrade is intentionally blocked.")
