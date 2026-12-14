"""Align enterprise migration constraint names and indexes with SQLAlchemy metadata."""

from alembic import op

revision = "0017_enterprise_alignment"
down_revision = "0016_enterprise"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      CREATE INDEX ix_attendance_corrections_attendance_id ON attendance_corrections(attendance_id);
      CREATE INDEX ix_attendance_records_employee_id ON attendance_records(employee_id);
      CREATE INDEX ix_attendance_records_organization_id ON attendance_records(organization_id);
      CREATE INDEX ix_bank_reconciliation_records_organization_id ON bank_reconciliation_records(organization_id);
      CREATE INDEX ix_configuration_versions_organization_id ON configuration_versions(organization_id);
      CREATE INDEX ix_employee_assignments_employee_id ON employee_assignments(employee_id);
      CREATE INDEX ix_employee_profiles_organization_id ON employee_profiles(organization_id);
      CREATE INDEX ix_expense_categories_organization_id ON expense_categories(organization_id);
      CREATE INDEX ix_expense_claims_organization_id ON expense_claims(organization_id);
      CREATE INDEX ix_leave_requests_employee_id ON leave_requests(employee_id);
      CREATE INDEX ix_notification_delivery_attempts_notification_id ON notification_delivery_attempts(notification_id);
      CREATE INDEX ix_notification_templates_organization_id ON notification_templates(organization_id);
      CREATE INDEX ix_notifications_organization_id ON notifications(organization_id);
      CREATE INDEX ix_payroll_periods_organization_id ON payroll_periods(organization_id);
      CREATE INDEX ix_payroll_records_employee_id ON payroll_records(employee_id);
      CREATE INDEX ix_payroll_records_organization_id ON payroll_records(organization_id);
      CREATE INDEX ix_payroll_records_period_id ON payroll_records(period_id);
      CREATE INDEX ix_report_export_jobs_organization_id ON report_export_jobs(organization_id);
      CREATE INDEX ix_salary_structure_versions_employee_id ON salary_structure_versions(employee_id);
      CREATE INDEX ix_salary_structure_versions_organization_id ON salary_structure_versions(organization_id);

      ALTER TABLE accounting_period_close_requests RENAME CONSTRAINT accounting_period_close_requests_period_id_key
        TO uq_accounting_period_close_requests_period_id;
      ALTER TABLE attendance_records RENAME CONSTRAINT uq_attendance_employee_date_shift
        TO uq_attendance_records_employee_id_business_date_shift;
      ALTER TABLE bank_reconciliation_records RENAME CONSTRAINT uq_bank_reconciliation_org_reference
        TO uq_bank_reconciliation_records_organization_id_reference;
      ALTER TABLE configuration_versions RENAME CONSTRAINT uq_configuration_org_key_revision
        TO uq_configuration_versions_organization_id_key_revision;
      ALTER TABLE employee_profiles RENAME CONSTRAINT employee_profiles_account_id_key
        TO uq_employee_profiles_account_id;
      ALTER TABLE employee_profiles RENAME CONSTRAINT uq_employee_profiles_org_code
        TO uq_employee_profiles_organization_id_code;
      ALTER TABLE expense_categories RENAME CONSTRAINT uq_expense_category_org_code
        TO uq_expense_categories_organization_id_code;
      ALTER TABLE expense_claims RENAME CONSTRAINT expense_claims_journal_id_key
        TO uq_expense_claims_journal_id;
      ALTER TABLE expense_claims RENAME CONSTRAINT uq_expense_org_reference
        TO uq_expense_claims_organization_id_reference;
      ALTER TABLE notification_delivery_attempts RENAME CONSTRAINT uq_notification_attempt
        TO uq_notification_delivery_attempts_notification_id_attempt_no;
      ALTER TABLE notification_preferences RENAME CONSTRAINT uq_notification_preference_account_category
        TO uq_notification_preferences_account_id_category;
      ALTER TABLE notification_templates RENAME CONSTRAINT uq_notification_template_org_code_revision
        TO uq_notification_templates_organization_id_code_revision;
      ALTER TABLE notifications RENAME CONSTRAINT uq_notification_org_operation
        TO uq_notifications_organization_id_operation_id;
      ALTER TABLE payroll_periods RENAME CONSTRAINT uq_payroll_org_range
        TO uq_payroll_periods_organization_id_start_date_end_date;
      ALTER TABLE payroll_records RENAME CONSTRAINT payroll_records_journal_id_key
        TO uq_payroll_records_journal_id;
      ALTER TABLE payroll_records RENAME CONSTRAINT uq_payroll_employee_period
        TO uq_payroll_records_employee_id_period_id;
      ALTER TABLE report_export_jobs RENAME CONSTRAINT uq_report_export_org_operation
        TO uq_report_export_jobs_organization_id_operation_id;
      ALTER TABLE salary_structure_versions RENAME CONSTRAINT uq_salary_employee_effective
        TO uq_salary_structure_versions_employee_id_effective_on;
    """)


def downgrade():
    raise RuntimeError("Enterprise schema alignment downgrade is intentionally blocked.")
