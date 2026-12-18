"""Align the notification claim recovery index metadata.

Revision ID: 0041_notification_claim_idx
Revises: 0040_notification_claim
"""

from alembic import op

revision = "0041_notification_claim_idx"
down_revision = "0040_notification_claim"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_index("ix_notifications_claim_recovery", table_name="notifications")
    op.create_index(
        "ix_notifications_claim_recovery",
        "notifications",
        ["status", "claim_expires_at"],
    )


def downgrade():
    raise RuntimeError("Notification claim index alignment downgrade is blocked.")
