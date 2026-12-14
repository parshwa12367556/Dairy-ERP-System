"""Add independent liability authorization and execution evidence fields."""

from alembic import op

revision = "0025_financial_auth"
down_revision = "0024_financial_workflows"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      ALTER TABLE liability_settlements
        ADD COLUMN first_approved_by uuid REFERENCES auth_accounts(id),
        ADD COLUMN second_authorized_by uuid REFERENCES auth_accounts(id),
        ADD COLUMN executed_by uuid REFERENCES auth_accounts(id);
      GRANT SELECT, UPDATE ON TABLE liability_settlements TO smb_erp_runtime;
      GRANT SELECT, INSERT ON TABLE receivable_allocations TO smb_erp_runtime;
      GRANT UPDATE ON bank_transactions,customer_receipts TO smb_erp_runtime;
    """)


def downgrade():
    raise RuntimeError("Financial workflow authorization downgrade is blocked.")
