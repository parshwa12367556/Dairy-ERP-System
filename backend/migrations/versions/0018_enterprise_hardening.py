"""T035-R1 enterprise payable, reconciliation and manufacturing output hardening."""

from alembic import op

revision = "0018_enterprise_hardening"
down_revision = "0017_enterprise_alignment"
branch_labels = None
depends_on = None


TABLES = (
    "employee_payables",
    "expense_payables",
    "bank_reconciliation_matches",
    "configuration_change_requests",
    "production_outputs",
)


def upgrade():
    op.execute("""
      CREATE TABLE employee_payables (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        organization_id uuid NOT NULL REFERENCES organizations(id),
        payroll_id uuid NOT NULL UNIQUE REFERENCES payroll_records(id),
        amount numeric(19,4) NOT NULL,
        paid_amount numeric(19,4) NOT NULL DEFAULT 0,
        CONSTRAINT uq_employee_payables_organization_id_payroll_id UNIQUE (organization_id,payroll_id),
        CONSTRAINT ck_employee_payable_amount CHECK (amount>=0 AND paid_amount>=0 AND paid_amount<=amount)
      );
      CREATE TABLE expense_payables (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        organization_id uuid NOT NULL REFERENCES organizations(id),
        expense_id uuid NOT NULL UNIQUE REFERENCES expense_claims(id),
        amount numeric(19,4) NOT NULL,
        paid_amount numeric(19,4) NOT NULL DEFAULT 0,
        CONSTRAINT uq_expense_payables_organization_id_expense_id UNIQUE (organization_id,expense_id),
        CONSTRAINT ck_expense_payable_amount CHECK (amount>=0 AND paid_amount>=0 AND paid_amount<=amount)
      );
      CREATE TABLE bank_reconciliation_matches (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        reconciliation_id uuid NOT NULL REFERENCES bank_reconciliation_records(id),
        operation_id uuid NOT NULL,
        journal_id uuid REFERENCES journal_entries(id),
        amount numeric(19,4) NOT NULL,
        status varchar(16) NOT NULL DEFAULT 'matched',
        CONSTRAINT uq_bank_reconciliation_matches_reconciliation_id_operation_id UNIQUE (reconciliation_id,operation_id)
      );
      CREATE TABLE configuration_change_requests (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        organization_id uuid NOT NULL REFERENCES organizations(id),
        configuration_id uuid REFERENCES configuration_versions(id),
        key varchar(80) NOT NULL,
        requested_revision integer NOT NULL,
        value_json varchar(4096) NOT NULL,
        effective_on date NOT NULL,
        requested_by uuid NOT NULL REFERENCES auth_accounts(id),
        approved_by uuid REFERENCES auth_accounts(id),
        state varchar(12) NOT NULL DEFAULT 'pending',
        version integer NOT NULL DEFAULT 1,
        CONSTRAINT uq_configuration_change_requests_org_configuration_revision UNIQUE (organization_id,configuration_id,requested_revision),
        CONSTRAINT ck_configuration_change_independent CHECK (approved_by IS NULL OR approved_by<>requested_by)
      );
      CREATE TABLE production_outputs (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
        order_id uuid NOT NULL REFERENCES production_orders(id),
        output_batch_id uuid NOT NULL REFERENCES source_batches(id),
        kind varchar(16) NOT NULL,
        quantity numeric(19,6) NOT NULL,
        unit varchar(12) NOT NULL,
        CONSTRAINT uq_production_outputs_order_id_output_batch_id UNIQUE (order_id,output_batch_id),
        CONSTRAINT ck_production_output_quantity CHECK (quantity>0)
      );
      CREATE INDEX ix_employee_payables_organization_id ON employee_payables(organization_id);
      CREATE INDEX ix_expense_payables_organization_id ON expense_payables(organization_id);
      CREATE INDEX ix_bank_reconciliation_matches_reconciliation_id ON bank_reconciliation_matches(reconciliation_id);
      CREATE INDEX ix_configuration_change_requests_organization_id ON configuration_change_requests(organization_id);
      CREATE INDEX ix_production_outputs_order_id ON production_outputs(order_id);

      CREATE TRIGGER employee_payable_history_guard BEFORE UPDATE OR DELETE ON employee_payables
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER expense_payable_history_guard BEFORE UPDATE OR DELETE ON expense_payables
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER configuration_change_history_guard BEFORE UPDATE OR DELETE ON configuration_change_requests
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER production_output_history_guard BEFORE UPDATE OR DELETE ON production_outputs
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
    """)
    for table in TABLES:
        op.execute(f"GRANT SELECT, INSERT ON TABLE public.{table} TO smb_erp_runtime")
    op.execute(
        "GRANT UPDATE ON employee_payables,expense_payables,"
        "bank_reconciliation_records,bank_reconciliation_matches,"
        "configuration_change_requests,production_outputs TO smb_erp_runtime"
    )


def downgrade():
    raise RuntimeError("T035-R1 downgrade is intentionally blocked.")
