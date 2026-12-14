"""Add optimistic-version columns to new financial settlement records."""

from alembic import op

revision = "0022_financial_versions"
down_revision = "0021_financial_settlement"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE customer_receipts ADD COLUMN version integer NOT NULL DEFAULT 1"
    )
    op.execute(
        "ALTER TABLE liability_settlements ADD COLUMN version integer NOT NULL DEFAULT 1"
    )


def downgrade():
    raise RuntimeError("Financial record version downgrade is intentionally blocked.")
