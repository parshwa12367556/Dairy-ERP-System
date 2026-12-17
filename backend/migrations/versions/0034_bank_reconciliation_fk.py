"""Align 0033 bank reconciliation foreign-key metadata.

Revision ID: 0034_bank_reconciliation_fk
Revises: 0033_bank_reconciliation
Create Date: 2026-12-17 17:00:00.000000
"""

from alembic import op

revision = "0034_bank_reconciliation_fk"
down_revision = "0033_bank_reconciliation"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        "fk_bank_accounts_branch_id_branches",
        "bank_accounts",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_bank_accounts_branch_id_branches",
        "bank_accounts",
        "branches",
        ["branch_id"],
        ["id"],
    )
    op.drop_constraint(
        "fk_bank_statement_drafts_account_id",
        "bank_statement_drafts",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_bank_statement_drafts_account_id_bank_accounts",
        "bank_statement_drafts",
        "bank_accounts",
        ["account_id"],
        ["id"],
    )
    op.drop_constraint(
        "fk_bank_reconciliation_records_account_id",
        "bank_reconciliation_records",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_bank_reconciliation_records_account_id_bank_accounts",
        "bank_reconciliation_records",
        "bank_accounts",
        ["account_id"],
        ["id"],
    )
    op.drop_constraint(
        "fk_bank_reconciliation_records_branch_id",
        "bank_reconciliation_records",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_bank_reconciliation_records_branch_id_branches",
        "bank_reconciliation_records",
        "branches",
        ["branch_id"],
        ["id"],
    )
    op.drop_constraint(
        "fk_bank_reconciliation_matches_transaction_id",
        "bank_reconciliation_matches",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_bank_reconciliation_matches_transaction_id_bank_transactions",
        "bank_reconciliation_matches",
        "bank_transactions",
        ["transaction_id"],
        ["id"],
    )


def downgrade():
    raise RuntimeError("Bank reconciliation alignment downgrade is intentionally blocked.")
