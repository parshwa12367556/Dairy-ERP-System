"""Persist independently committed synthetic liability provider transactions."""

from alembic import op

revision = "0030_durable_liability_provider"
down_revision = "0029_liability_integrity"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE liability_provider_transactions (
            settlement_id uuid PRIMARY KEY REFERENCES liability_settlements(id) ON DELETE RESTRICT,
            operation_id uuid NOT NULL,
            transaction_reference varchar(80) NOT NULL UNIQUE,
            recipient uuid NOT NULL,
            amount numeric(19,4) NOT NULL,
            currency varchar(3) NOT NULL,
            outcome varchar(12) NOT NULL,
            provenance varchar(24) NOT NULL,
            processed_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_liability_provider_terms CHECK (amount > 0 AND currency = 'INR'),
            CONSTRAINT ck_liability_provider_outcome CHECK (outcome IN ('success','failed','unknown'))
        );
        CREATE TRIGGER liability_provider_transaction_history
            BEFORE UPDATE OR DELETE ON liability_provider_transactions
            FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
        REVOKE UPDATE, DELETE ON liability_provider_transactions FROM smb_erp_runtime;
        GRANT SELECT, INSERT ON liability_provider_transactions TO smb_erp_runtime;
    """)


def downgrade():
    raise RuntimeError("Durable provider history downgrade is disabled.")
