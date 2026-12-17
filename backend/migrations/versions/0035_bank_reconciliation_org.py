"""Align the bank-account organization foreign key metadata.

Revision ID: 0035_bank_reconciliation_org
Revises: 0034_bank_reconciliation_fk
"""

from alembic import op

revision = "0035_bank_reconciliation_org"
down_revision = "0034_bank_reconciliation_fk"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        "fk_bank_accounts_organization_id_organizations",
        "bank_accounts",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_bank_accounts_organization_id_organizations",
        "bank_accounts",
        "organizations",
        ["organization_id"],
        ["id"],
    )


def downgrade():
    raise RuntimeError("Bank reconciliation organization alignment downgrade is blocked.")
