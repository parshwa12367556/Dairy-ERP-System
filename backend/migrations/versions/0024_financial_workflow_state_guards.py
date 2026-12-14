"""Narrow expense and payroll guards to terminal immutable workflow states."""

from alembic import op

revision = "0024_financial_workflows"
down_revision = "0023_financial_state"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      DROP TRIGGER IF EXISTS expense_history_guard ON expense_claims;
      DROP TRIGGER IF EXISTS payroll_history_guard ON payroll_records;

      CREATE TRIGGER expense_claim_terminal_guard BEFORE UPDATE OR DELETE ON expense_claims
        FOR EACH ROW
        WHEN (OLD.state='paid')
        EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER payroll_record_terminal_guard BEFORE UPDATE OR DELETE ON payroll_records
        FOR EACH ROW
        WHEN (OLD.state='paid')
        EXECUTE FUNCTION guard_manufacturing_immutable();
    """)


def downgrade():
    raise RuntimeError("Financial workflow state guard downgrade is blocked.")
