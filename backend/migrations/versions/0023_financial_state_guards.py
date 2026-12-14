"""Allow explicit financial receipt, settlement and reconciliation state transitions."""

from alembic import op

revision = "0023_financial_state"
down_revision = "0022_financial_versions"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      DROP TRIGGER IF EXISTS customer_receipt_history_guard ON customer_receipts;
      DROP TRIGGER IF EXISTS liability_settlement_history_guard ON liability_settlements;
      DROP TRIGGER IF EXISTS bank_statement_history_guard ON bank_statement_drafts;

      CREATE TRIGGER customer_receipt_immutable_verified BEFORE UPDATE OR DELETE ON customer_receipts
        FOR EACH ROW
        WHEN (OLD.status='verified')
        EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER liability_settlement_immutable_terminal BEFORE UPDATE OR DELETE ON liability_settlements
        FOR EACH ROW
        WHEN (OLD.status IN ('settled','rejected','failed'))
        EXECUTE FUNCTION guard_manufacturing_immutable();
    """)


def downgrade():
    raise RuntimeError("Financial state guard downgrade is intentionally blocked.")
