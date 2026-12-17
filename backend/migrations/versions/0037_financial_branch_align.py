"""Align the journal branch foreign key metadata.

Revision ID: 0037_financial_branch_align
Revises: 0036_financial_statement_branch
"""

from alembic import op

revision = "0037_financial_branch_align"
down_revision = "0036_financial_statement_branch"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        "fk_journal_entries_branch_id_branches",
        "journal_entries",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_journal_entries_branch_id_branches",
        "journal_entries",
        "branches",
        ["branch_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade():
    raise RuntimeError("Financial statement branch alignment downgrade is intentionally blocked.")
