"""Align T035-R1 unique constraint names with SQLAlchemy metadata."""

from alembic import op

revision = "0019_enterprise_constraints"
down_revision = "0018_enterprise_hardening"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      ALTER TABLE employee_payables
        RENAME CONSTRAINT employee_payables_payroll_id_key TO uq_employee_payables_payroll_id;
      ALTER TABLE expense_payables
        RENAME CONSTRAINT expense_payables_expense_id_key TO uq_expense_payables_expense_id;
      ALTER TABLE configuration_change_requests
        RENAME CONSTRAINT uq_configuration_change_requests_org_configuration_revision
        TO uq_configuration_change_requests_organization_id_configuration_id_requested_revision;
    """)


def downgrade():
    raise RuntimeError("Enterprise constraint alignment downgrade is intentionally blocked.")
