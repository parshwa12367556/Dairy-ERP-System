"""Employee, expense, notification, report and configuration foundations."""

from alembic import op

revision = "0016_enterprise"
down_revision = "0015_distribution"
branch_labels = None
depends_on = None


TABLES = (
    "employee_profiles",
    "employee_assignments",
    "attendance_records",
    "attendance_corrections",
    "leave_requests",
    "salary_structure_versions",
    "payroll_periods",
    "payroll_records",
    "expense_categories",
    "expense_claims",
    "accounting_period_close_requests",
    "bank_reconciliation_records",
    "notification_templates",
    "notification_preferences",
    "notifications",
    "notification_delivery_attempts",
    "configuration_versions",
    "report_export_jobs",
)


def upgrade():
    op.execute("""
    CREATE TABLE employee_profiles (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), account_id uuid NOT NULL UNIQUE REFERENCES auth_accounts(id),
      code varchar(32) NOT NULL, name varchar(160) NOT NULL, branch_id uuid NOT NULL REFERENCES branches(id),
      facility_id uuid REFERENCES facilities(id), department varchar(80) NOT NULL, designation varchar(80) NOT NULL,
      manager_id uuid REFERENCES auth_accounts(id), start_date date NOT NULL,
      state varchar(12) NOT NULL DEFAULT 'pending', bank_ciphertext varchar(4096),
      emergency_ciphertext varchar(4096), verified_by uuid REFERENCES auth_accounts(id),
      version integer NOT NULL DEFAULT 1,
      CONSTRAINT ck_employee_profiles_state CHECK (state IN ('pending','active','inactive','transferred')),
      CONSTRAINT uq_employee_profiles_org_code UNIQUE (organization_id,code)
    );
    CREATE TABLE employee_assignments (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      employee_id uuid NOT NULL REFERENCES employee_profiles(id), branch_id uuid NOT NULL REFERENCES branches(id),
      facility_id uuid REFERENCES facilities(id), department varchar(80) NOT NULL, effective_on date NOT NULL,
      actor_id uuid NOT NULL REFERENCES auth_accounts(id)
    );
    CREATE TABLE attendance_records (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), employee_id uuid NOT NULL REFERENCES employee_profiles(id),
      business_date date NOT NULL, shift varchar(16) NOT NULL, checkin_at timestamptz,
      checkout_at timestamptz, status varchar(12) NOT NULL DEFAULT 'present',
      recorded_by uuid NOT NULL REFERENCES auth_accounts(id),
      CONSTRAINT uq_attendance_employee_date_shift UNIQUE (employee_id,business_date,shift),
      CONSTRAINT ck_attendance_status CHECK (status IN ('present','absent','leave','corrected'))
    );
    CREATE TABLE attendance_corrections (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      attendance_id uuid NOT NULL REFERENCES attendance_records(id),
      requested_by uuid NOT NULL REFERENCES auth_accounts(id), approved_by uuid REFERENCES auth_accounts(id),
      reason varchar(240) NOT NULL, corrected_status varchar(12) NOT NULL,
      CONSTRAINT ck_attendance_correction_independent CHECK (approved_by IS NULL OR approved_by<>requested_by)
    );
    CREATE TABLE leave_requests (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      employee_id uuid NOT NULL REFERENCES employee_profiles(id), starts_on date NOT NULL, ends_on date NOT NULL,
      kind varchar(32) NOT NULL, reason varchar(240) NOT NULL,
      state varchar(12) NOT NULL DEFAULT 'requested', requested_by uuid NOT NULL REFERENCES auth_accounts(id),
      approved_by uuid REFERENCES auth_accounts(id),
      CONSTRAINT ck_leave_range CHECK (ends_on>=starts_on),
      CONSTRAINT ck_leave_state CHECK (state IN ('requested','approved','rejected','cancelled'))
    );
    CREATE TABLE salary_structure_versions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), employee_id uuid NOT NULL REFERENCES employee_profiles(id),
      effective_on date NOT NULL, basic numeric(19,4) NOT NULL, allowances numeric(19,4) NOT NULL,
      deductions numeric(19,4) NOT NULL, created_by uuid NOT NULL REFERENCES auth_accounts(id),
      approved_by uuid REFERENCES auth_accounts(id), version integer NOT NULL DEFAULT 1,
      CONSTRAINT uq_salary_employee_effective UNIQUE (employee_id,effective_on),
      CONSTRAINT ck_salary_positive CHECK (basic>=0 AND allowances>=0 AND deductions>=0),
      CONSTRAINT ck_salary_independent CHECK (approved_by IS NULL OR approved_by<>created_by)
    );
    CREATE TABLE payroll_periods (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), start_date date NOT NULL, end_date date NOT NULL,
      state varchar(12) NOT NULL DEFAULT 'draft',
      CONSTRAINT uq_payroll_org_range UNIQUE (organization_id,start_date,end_date),
      CONSTRAINT ck_payroll_range CHECK (end_date>=start_date),
      CONSTRAINT ck_payroll_state CHECK (state IN ('draft','prepared','approved','paid'))
    );
    CREATE TABLE payroll_records (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), employee_id uuid NOT NULL REFERENCES employee_profiles(id),
      period_id uuid NOT NULL REFERENCES payroll_periods(id), structure_id uuid NOT NULL REFERENCES salary_structure_versions(id),
      gross numeric(19,4) NOT NULL, net numeric(19,4) NOT NULL,
      prepared_by uuid NOT NULL REFERENCES auth_accounts(id), approved_by uuid REFERENCES auth_accounts(id),
      journal_id uuid UNIQUE REFERENCES journal_entries(id), state varchar(12) NOT NULL DEFAULT 'draft',
      CONSTRAINT uq_payroll_employee_period UNIQUE (employee_id,period_id),
      CONSTRAINT ck_payroll_amount CHECK (gross>=net AND net>=0),
      CONSTRAINT ck_payroll_independent CHECK (approved_by IS NULL OR approved_by<>prepared_by),
      CONSTRAINT ck_payroll_record_state CHECK (state IN ('draft','prepared','approved','paid'))
    );
    CREATE TABLE expense_categories (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), code varchar(32) NOT NULL, name varchar(160) NOT NULL,
      CONSTRAINT uq_expense_category_org_code UNIQUE (organization_id,code)
    );
    CREATE TABLE expense_claims (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), category_id uuid NOT NULL REFERENCES expense_categories(id),
      employee_id uuid REFERENCES employee_profiles(id), branch_id uuid REFERENCES branches(id),
      facility_id uuid REFERENCES facilities(id), reference varchar(80) NOT NULL, description varchar(240) NOT NULL,
      amount numeric(19,4) NOT NULL, expense_date date NOT NULL,
      submitted_by uuid NOT NULL REFERENCES auth_accounts(id), approved_by uuid REFERENCES auth_accounts(id),
      journal_id uuid UNIQUE REFERENCES journal_entries(id), state varchar(12) NOT NULL DEFAULT 'draft',
      version integer NOT NULL DEFAULT 1,
      CONSTRAINT uq_expense_org_reference UNIQUE (organization_id,reference),
      CONSTRAINT ck_expense_positive CHECK (amount>0),
      CONSTRAINT ck_expense_state CHECK (state IN ('draft','submitted','approved','rejected','cancelled','paid')),
      CONSTRAINT ck_expense_independent CHECK (approved_by IS NULL OR approved_by<>submitted_by)
    );
    CREATE TABLE accounting_period_close_requests (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      period_id uuid NOT NULL UNIQUE REFERENCES accounting_periods(id),
      requested_by uuid NOT NULL REFERENCES auth_accounts(id), approved_by uuid REFERENCES auth_accounts(id),
      evidence varchar(240) NOT NULL, state varchar(12) NOT NULL DEFAULT 'pending', version integer NOT NULL DEFAULT 1,
      CONSTRAINT ck_close_independent CHECK (approved_by IS NULL OR approved_by<>requested_by)
    );
    CREATE TABLE bank_reconciliation_records (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), period_id uuid NOT NULL REFERENCES accounting_periods(id),
      reference varchar(80) NOT NULL, requested_by uuid NOT NULL REFERENCES auth_accounts(id),
      approved_by uuid REFERENCES auth_accounts(id), evidence varchar(240) NOT NULL,
      state varchar(12) NOT NULL DEFAULT 'draft', version integer NOT NULL DEFAULT 1,
      CONSTRAINT uq_bank_reconciliation_org_reference UNIQUE (organization_id,reference),
      CONSTRAINT ck_reconciliation_independent CHECK (approved_by IS NULL OR approved_by<>requested_by)
    );
    CREATE TABLE notification_templates (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), code varchar(80) NOT NULL, revision integer NOT NULL,
      subject varchar(160) NOT NULL, body varchar(4096) NOT NULL, version integer NOT NULL DEFAULT 1,
      CONSTRAINT uq_notification_template_org_code_revision UNIQUE (organization_id,code,revision),
      CONSTRAINT ck_notification_template_revision CHECK (revision>0)
    );
    CREATE TABLE notification_preferences (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      account_id uuid NOT NULL REFERENCES auth_accounts(id), category varchar(80) NOT NULL, enabled boolean NOT NULL,
      CONSTRAINT uq_notification_preference_account_category UNIQUE (account_id,category)
    );
    CREATE TABLE notifications (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), operation_id uuid NOT NULL,
      recipient_id uuid NOT NULL REFERENCES auth_accounts(id), category varchar(80) NOT NULL,
      payload varchar(4096) NOT NULL, status varchar(12) NOT NULL DEFAULT 'queued',
      read_at timestamptz,
      CONSTRAINT uq_notification_org_operation UNIQUE (organization_id,operation_id)
    );
    CREATE TABLE notification_delivery_attempts (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      notification_id uuid NOT NULL REFERENCES notifications(id),
      attempt_no integer NOT NULL, outcome varchar(16) NOT NULL, evidence varchar(240) NOT NULL,
      CONSTRAINT ck_notification_attempt_positive CHECK (attempt_no>0),
      CONSTRAINT uq_notification_attempt UNIQUE (notification_id,attempt_no)
    );
    CREATE TABLE configuration_versions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), key varchar(80) NOT NULL, revision integer NOT NULL,
      value_json varchar(4096) NOT NULL, effective_on date NOT NULL,
      created_by uuid NOT NULL REFERENCES auth_accounts(id), approved_by uuid REFERENCES auth_accounts(id),
      version integer NOT NULL DEFAULT 1,
      CONSTRAINT uq_configuration_org_key_revision UNIQUE (organization_id,key,revision),
      CONSTRAINT ck_configuration_revision CHECK (revision>0)
    );
    CREATE TABLE report_export_jobs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
      organization_id uuid NOT NULL REFERENCES organizations(id), operation_id uuid NOT NULL,
      report_code varchar(80) NOT NULL, filters_json varchar(4096) NOT NULL,
      state varchar(12) NOT NULL DEFAULT 'queued', requested_by uuid NOT NULL REFERENCES auth_accounts(id),
      CONSTRAINT uq_report_export_org_operation UNIQUE (organization_id,operation_id),
      CONSTRAINT ck_export_state CHECK (state IN ('queued','running','completed','failed'))
    );
    """)

    for table in TABLES:
        op.execute(
            f"GRANT SELECT, INSERT ON TABLE public.{table} TO smb_erp_runtime"
        )
    op.execute(
        "GRANT UPDATE ON employee_profiles,employee_assignments,attendance_records,"
        "attendance_corrections,leave_requests,salary_structure_versions,payroll_periods,"
        "payroll_records,expense_claims,accounting_period_close_requests,"
        "bank_reconciliation_records,notification_preferences,notifications,"
        "configuration_versions,report_export_jobs TO smb_erp_runtime"
    )
    op.execute("""
      CREATE TRIGGER employee_history_guard BEFORE UPDATE OR DELETE ON employee_profiles
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER employee_assignment_history_guard BEFORE UPDATE OR DELETE ON employee_assignments
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER payroll_history_guard BEFORE UPDATE OR DELETE ON payroll_records
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER expense_history_guard BEFORE UPDATE OR DELETE ON expense_claims
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
      CREATE TRIGGER configuration_history_guard BEFORE UPDATE OR DELETE ON configuration_versions
        FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
    """)


def downgrade():
    raise RuntimeError("T033-T035 enterprise downgrade is intentionally blocked.")
