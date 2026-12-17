"""Complete synthetic bank reconciliation evidence and matching structures.

Revision ID: 0033_bank_reconciliation
Revises: 0032_aging_report_due_dates
Create Date: 2026-12-17 16:30:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0033_bank_reconciliation"
down_revision = "0032_aging_report_due_dates"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "bank_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("account_reference", sa.String(length=80), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("status", sa.String(length=12), server_default="active", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "account_reference", name="uq_bank_accounts_org_reference"),
        sa.CheckConstraint("currency = 'INR'", name="bank_account_currency"),
        sa.CheckConstraint("status IN ('active','inactive')", name="bank_account_status"),
    )
    op.create_index("ix_bank_accounts_organization_id", "bank_accounts", ["organization_id"])
    op.create_index("ix_bank_accounts_branch_id", "bank_accounts", ["branch_id"])

    op.add_column("bank_statement_drafts", sa.Column("account_id", sa.Uuid(), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("opening_balance", sa.Numeric(19, 4), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("closing_balance", sa.Numeric(19, 4), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("statement_start", sa.Date(), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("statement_end", sa.Date(), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("import_adapter", sa.String(length=80), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("import_evidence", sa.String(length=240), nullable=True))
    op.add_column("bank_statement_drafts", sa.Column("import_hash", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "fk_bank_statement_drafts_account_id_bank_accounts",
        "bank_statement_drafts",
        "bank_accounts",
        ["account_id"],
        ["id"],
    )
    op.create_unique_constraint(
        "uq_bank_statement_drafts_org_import_hash",
        "bank_statement_drafts",
        ["organization_id", "import_hash"],
    )
    op.create_check_constraint(
        "bank_statement_dates",
        "bank_statement_drafts",
        "statement_start IS NULL OR statement_end IS NULL OR statement_end >= statement_start",
    )

    op.add_column("bank_transactions", sa.Column("transaction_date", sa.Date(), nullable=True))
    op.add_column("bank_transactions", sa.Column("direction", sa.String(length=8), server_default="unknown", nullable=False))
    op.add_column("bank_transactions", sa.Column("line_number", sa.Integer(), nullable=True))
    op.add_column("bank_transactions", sa.Column("original_evidence", sa.String(length=240), nullable=True))
    op.add_column("bank_transactions", sa.Column("source_kind", sa.String(length=16), nullable=True))
    op.add_column("bank_transactions", sa.Column("source_id", sa.Uuid(), nullable=True))
    op.add_column("bank_transactions", sa.Column("matched_amount", sa.Numeric(19, 4), server_default="0", nullable=False))
    op.create_unique_constraint(
        "uq_bank_transactions_statement_line",
        "bank_transactions",
        ["statement_id", "line_number"],
    )
    op.create_check_constraint(
        "bank_transaction_direction",
        "bank_transactions",
        "direction IN ('incoming','outgoing','unknown')",
    )
    op.create_check_constraint(
        "bank_transaction_line",
        "bank_transactions",
        "line_number IS NULL OR line_number > 0",
    )
    op.create_check_constraint(
        "bank_transaction_source",
        "bank_transactions",
        "source_kind IS NULL OR source_kind IN ('customer_receipt','liability_settlement','payment_request','journal','unclassified')",
    )

    op.add_column("bank_reconciliation_records", sa.Column("account_id", sa.Uuid(), nullable=True))
    op.add_column("bank_reconciliation_records", sa.Column("branch_id", sa.Uuid(), nullable=True))
    op.add_column("bank_reconciliation_records", sa.Column("opening_balance", sa.Numeric(19, 4), nullable=True))
    op.add_column("bank_reconciliation_records", sa.Column("closing_balance", sa.Numeric(19, 4), nullable=True))
    op.add_column("bank_reconciliation_records", sa.Column("matching_digest", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "fk_bank_reconciliation_records_account_id_bank_accounts",
        "bank_reconciliation_records",
        "bank_accounts",
        ["account_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_bank_reconciliation_records_branch_id_branches",
        "bank_reconciliation_records",
        "branches",
        ["branch_id"],
        ["id"],
    )

    op.add_column("bank_reconciliation_matches", sa.Column("transaction_id", sa.Uuid(), nullable=True))
    op.add_column("bank_reconciliation_matches", sa.Column("source_kind", sa.String(length=16), nullable=True))
    op.add_column("bank_reconciliation_matches", sa.Column("source_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_bank_reconciliation_matches_transaction_id_bank_transactions",
        "bank_reconciliation_matches",
        "bank_transactions",
        ["transaction_id"],
        ["id"],
    )
    op.create_unique_constraint(
        "uq_bank_reconciliation_matches_transaction",
        "bank_reconciliation_matches",
        ["transaction_id"],
    )


def downgrade():
    raise RuntimeError("Bank reconciliation completion downgrade is intentionally blocked.")
