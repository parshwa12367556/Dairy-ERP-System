"""Add invoice due dates for payable and receivable aging reports.

Revision ID: 0032_aging_report_due_dates
Revises: 0031_incoming_provider_events
Create Date: 2026-12-14 00:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0032_aging_report_due_dates"
down_revision = "0031_incoming_provider_events"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "purchase_invoices",
        sa.Column("due_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "sales_invoices",
        sa.Column("due_date", sa.Date(), nullable=True),
    )


def downgrade():
    op.drop_column("purchase_invoices", "due_date")
    op.drop_column("sales_invoices", "due_date")
