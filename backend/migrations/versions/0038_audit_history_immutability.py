"""Make security audit history immutable to operational database changes.

Revision ID: 0038_audit_history_immutable
Revises: 0037_financial_branch_align
Create Date: 2026-12-17 17:50:00.000000
"""

from alembic import op

revision = "0038_audit_history_immutable"
down_revision = "0037_financial_branch_align"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION guard_security_audit_immutable()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'Security audit history is immutable'
            USING ERRCODE = '23514';
        END $$;

        CREATE TRIGGER security_audit_history_immutable
        BEFORE UPDATE OR DELETE ON security_audit
        FOR EACH ROW EXECUTE FUNCTION guard_security_audit_immutable();
    """)


def downgrade():
    raise RuntimeError("Security audit history immutability downgrade is blocked.")
