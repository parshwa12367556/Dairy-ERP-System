"""Add explicit journal branch scope for financial statements.

Revision ID: 0036_financial_statement_branch
Revises: 0035_bank_reconciliation_org
Create Date: 2026-12-17 16:45:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0036_financial_statement_branch"
down_revision = "0035_bank_reconciliation_org"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("journal_entries", sa.Column("branch_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_journal_entries_branch_id_branches",
        "journal_entries",
        "branches",
        ["branch_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_journal_entries_branch_id", "journal_entries", ["branch_id"])



def downgrade():
    raise RuntimeError("Financial statement branch downgrade is intentionally blocked.")
