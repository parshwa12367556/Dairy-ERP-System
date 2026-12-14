"""T035-R2-B synthetic receivable, liability and bank reconciliation structures."""

from alembic import op

revision = "0021_financial_settlement"
down_revision = "0020_enterprise_config"
branch_labels = None
depends_on = None


TABLES = (
    "customer_receipts",
    "receivable_allocations",
    "liability_settlements",
    "bank_statement_drafts",
    "bank_transactions",
)


def upgrade():
    op.execute("""
      CREATE TABLE customer_receipts (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        organization_id uuid NOT NULL REFERENCES organizations(id),
        customer_id uuid NOT NULL REFERENCES customers(id),
        operation_id uuid NOT NULL,
        reference varchar(80) NOT NULL,
        amount numeric(19,4) NOT NULL,
        currency varchar(3) NOT NULL DEFAULT 'INR',
        evidence varchar(240) NOT NULL,
        status varchar(12) NOT NULL DEFAULT 'draft',
        CONSTRAINT uq_customer_receipts_org_operation UNIQUE (organization_id,operation_id),
        CONSTRAINT uq_customer_receipts_org_reference UNIQUE (organization_id,reference),
        CONSTRAINT ck_customer_receipt_terms CHECK (amount>0 AND currency='INR'),
        CONSTRAINT ck_customer_receipt_status CHECK (status IN ('draft','verified','rejected'))
      );
      CREATE TABLE receivable_allocations (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        receipt_id uuid NOT NULL REFERENCES customer_receipts(id),
        invoice_id uuid NOT NULL REFERENCES sales_invoices(id),
        amount numeric(19,4) NOT NULL,
        CONSTRAINT uq_receivable_allocations_receipt_invoice UNIQUE (receipt_id,invoice_id),
        CONSTRAINT ck_receivable_allocation_amount CHECK (amount>0)
      );
      CREATE TABLE liability_settlements (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        source_kind varchar(16) NOT NULL,
        source_id uuid NOT NULL,
        operation_id uuid NOT NULL,
        amount numeric(19,4) NOT NULL,
        currency varchar(3) NOT NULL DEFAULT 'INR',
        prepared_by uuid NOT NULL REFERENCES auth_accounts(id),
        approved_by uuid REFERENCES auth_accounts(id),
        status varchar(16) NOT NULL DEFAULT 'prepared',
        evidence varchar(240),
        CONSTRAINT uq_liability_settlements_source_operation UNIQUE (source_kind,source_id,operation_id),
        CONSTRAINT ck_liability_source CHECK (source_kind IN ('expense','payroll')),
        CONSTRAINT ck_liability_terms CHECK (amount>0 AND currency='INR'),
        CONSTRAINT ck_liability_status CHECK (status IN ('prepared','approved','settled','rejected','failed')),
        CONSTRAINT ck_liability_independent CHECK (approved_by IS NULL OR approved_by<>prepared_by)
      );
      CREATE TABLE bank_statement_drafts (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        organization_id uuid NOT NULL REFERENCES organizations(id),
        reference varchar(80) NOT NULL,
        period_id uuid NOT NULL REFERENCES accounting_periods(id),
        status varchar(12) NOT NULL DEFAULT 'draft',
        submitted_by uuid NOT NULL REFERENCES auth_accounts(id),
        approved_by uuid REFERENCES auth_accounts(id),
        CONSTRAINT uq_bank_statement_drafts_org_reference UNIQUE (organization_id,reference),
        CONSTRAINT ck_bank_statement_status CHECK (status IN ('draft','submitted','approved'))
      );
      CREATE TABLE bank_transactions (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        statement_id uuid NOT NULL REFERENCES bank_statement_drafts(id),
        reference varchar(80) NOT NULL,
        amount numeric(19,4) NOT NULL,
        currency varchar(3) NOT NULL DEFAULT 'INR',
        status varchar(12) NOT NULL DEFAULT 'unmatched',
        CONSTRAINT uq_bank_transactions_statement_reference UNIQUE (statement_id,reference),
        CONSTRAINT ck_bank_transaction_amount CHECK (amount>=0),
        CONSTRAINT ck_bank_transaction_status CHECK (status IN ('unmatched','matched','disputed'))
      );
      CREATE INDEX ix_customer_receipts_customer_id ON customer_receipts(customer_id);
      CREATE INDEX ix_customer_receipts_organization_id ON customer_receipts(organization_id);
      CREATE INDEX ix_receivable_allocations_receipt_id ON receivable_allocations(receipt_id);
      CREATE INDEX ix_receivable_allocations_invoice_id ON receivable_allocations(invoice_id);
      CREATE INDEX ix_bank_statement_drafts_organization_id ON bank_statement_drafts(organization_id);
      CREATE INDEX ix_bank_transactions_statement_id ON bank_transactions(statement_id);

      CREATE TRIGGER customer_receipt_history_guard BEFORE UPDATE OR DELETE ON customer_receipts
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER receivable_allocation_history_guard BEFORE UPDATE OR DELETE ON receivable_allocations
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER liability_settlement_history_guard BEFORE UPDATE OR DELETE ON liability_settlements
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER bank_statement_history_guard BEFORE UPDATE OR DELETE ON bank_statement_drafts
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER bank_transaction_history_guard BEFORE UPDATE OR DELETE ON bank_transactions
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
    """)
    for table in TABLES:
        op.execute(f"GRANT SELECT, INSERT ON TABLE public.{table} TO smb_erp_runtime")
    op.execute(
        "GRANT UPDATE ON customer_receipts,liability_settlements,"
        "bank_statement_drafts,bank_transactions TO smb_erp_runtime"
    )


def downgrade():
    raise RuntimeError("T035-R2-B financial migration downgrade is intentionally blocked.")
