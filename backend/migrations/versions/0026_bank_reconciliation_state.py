"""Permit explicit bank transaction reconciliation state transitions."""

from alembic import op

revision = "0026_bank_reconciliation"
down_revision = "0025_financial_auth"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      DROP TRIGGER IF EXISTS bank_transaction_history_guard ON bank_transactions;
      DROP TRIGGER IF EXISTS bank_statement_history_guard ON bank_statement_drafts;
      CREATE TRIGGER bank_transaction_terminal_guard BEFORE UPDATE OR DELETE ON bank_transactions
        FOR EACH ROW
        WHEN (OLD.status='disputed')
        EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER bank_reconciliation_match_history_guard BEFORE UPDATE OR DELETE ON bank_reconciliation_matches
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
    """)


def downgrade():
    raise RuntimeError("Bank reconciliation state guard downgrade is blocked.")
