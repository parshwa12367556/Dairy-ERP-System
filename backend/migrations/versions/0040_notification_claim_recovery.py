"""Add recoverable notification processing claims.

Revision ID: 0040_notification_claim
Revises: 0039_notification_worker
Create Date: 2026-12-17 20:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0040_notification_claim"
down_revision = "0039_notification_worker"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "notifications",
        sa.Column("claim_token", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "notifications",
        sa.Column("claim_owner", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "notifications",
        sa.Column("claim_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_notifications_claim_recovery",
        "notifications",
        ["status", "claim_expires_at"],
    )


def downgrade():
    raise RuntimeError("Notification claim recovery downgrade is intentionally blocked.")
