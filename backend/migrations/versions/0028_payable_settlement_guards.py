"""Allow payable partial settlement while preserving payable source and amount immutability."""

from alembic import op

revision = "0028_payable_settlement"
down_revision = "0027_financial_completion"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      DROP TRIGGER IF EXISTS expense_payable_history_guard ON expense_payables;
      DROP TRIGGER IF EXISTS employee_payable_history_guard ON employee_payables;

      CREATE FUNCTION guard_expense_payable_settlement() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF TG_OP='DELETE' OR NEW.organization_id<>OLD.organization_id
          OR NEW.expense_id<>OLD.expense_id OR NEW.amount<>OLD.amount
          OR NEW.paid_amount<0 OR NEW.paid_amount>NEW.amount THEN
          RAISE EXCEPTION 'Expense payable source or amount is immutable' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
      END $$;
      CREATE TRIGGER expense_payable_settlement_guard BEFORE UPDATE OR DELETE ON expense_payables
        FOR EACH ROW EXECUTE FUNCTION guard_expense_payable_settlement();

      CREATE FUNCTION guard_employee_payable_settlement() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF TG_OP='DELETE' OR NEW.organization_id<>OLD.organization_id
          OR NEW.payroll_id<>OLD.payroll_id OR NEW.amount<>OLD.amount
          OR NEW.paid_amount<0 OR NEW.paid_amount>NEW.amount THEN
          RAISE EXCEPTION 'Employee payable source or amount is immutable' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
      END $$;
      CREATE TRIGGER employee_payable_settlement_guard BEFORE UPDATE OR DELETE ON employee_payables
        FOR EACH ROW EXECUTE FUNCTION guard_employee_payable_settlement();

      CREATE FUNCTION guard_supplier_payable_settlement() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        IF TG_OP='DELETE' OR NEW.invoice_id<>OLD.invoice_id
          OR NEW.amount<>OLD.amount OR NEW.paid_amount<0 OR NEW.paid_amount>NEW.amount THEN
          RAISE EXCEPTION 'Supplier payable source or amount is immutable' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
      END $$;
      CREATE TRIGGER supplier_payable_settlement_guard BEFORE UPDATE OR DELETE ON supplier_payables
        FOR EACH ROW EXECUTE FUNCTION guard_supplier_payable_settlement();
    """)


def downgrade():
    raise RuntimeError("Payable settlement guard downgrade is blocked.")
