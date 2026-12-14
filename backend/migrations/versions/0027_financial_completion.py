"""Complete supplier settlement and persistent receivable allocation integrity."""

from alembic import op

revision = "0027_financial_completion"
down_revision = "0026_bank_reconciliation"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      ALTER TABLE supplier_payables
        ADD COLUMN paid_amount numeric(19,4) NOT NULL DEFAULT 0,
        ADD CONSTRAINT ck_supplier_payable_amount
          CHECK (amount>=0 AND paid_amount>=0 AND paid_amount<=amount);

      ALTER TABLE receivable_allocations
        ADD COLUMN operation_id uuid;
      UPDATE receivable_allocations SET operation_id=gen_random_uuid() WHERE operation_id IS NULL;
      ALTER TABLE receivable_allocations
        ALTER COLUMN operation_id SET NOT NULL,
        ADD CONSTRAINT uq_receivable_allocations_receipt_operation UNIQUE (receipt_id,operation_id);

      ALTER TABLE liability_settlements DROP CONSTRAINT ck_liability_source;
      ALTER TABLE liability_settlements
        ADD CONSTRAINT ck_liability_source CHECK (source_kind IN ('expense','payroll','supplier'));

      GRANT SELECT, UPDATE ON TABLE supplier_payables TO smb_erp_runtime;
      GRANT SELECT, INSERT ON TABLE receivable_allocations TO smb_erp_runtime;
    """)


def downgrade():
    raise RuntimeError("Financial completion downgrade is intentionally blocked.")
