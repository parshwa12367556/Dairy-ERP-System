"""Add independently recorded, immutable incoming synthetic provider evidence."""

from alembic import op

revision = "0031_incoming_provider_events"
down_revision = "0030_durable_liability_provider"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE incoming_provider_events (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            organization_id uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
            customer_id uuid NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
            transaction_reference varchar(80) NOT NULL,
            event_reference varchar(80) NOT NULL,
            operation_id uuid NOT NULL,
            amount numeric(19,4) NOT NULL,
            currency varchar(3) NOT NULL,
            outcome varchar(12) NOT NULL,
            provenance varchar(24) NOT NULL,
            processed_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_incoming_provider_event_reference UNIQUE (event_reference),
            CONSTRAINT uq_incoming_provider_operation UNIQUE (operation_id),
            CONSTRAINT ck_incoming_provider_amount CHECK (amount > 0),
            CONSTRAINT ck_incoming_provider_outcome CHECK (outcome IN ('success','failed','unknown')),
            CONSTRAINT ck_incoming_provider_provenance CHECK (provenance = 'incoming-simulator-v1')
        );
        CREATE INDEX ix_incoming_provider_events_organization_id ON incoming_provider_events(organization_id);
        CREATE UNIQUE INDEX uq_incoming_provider_success_reference
            ON incoming_provider_events(transaction_reference) WHERE outcome = 'success';
        CREATE TRIGGER incoming_provider_event_immutable
            BEFORE UPDATE OR DELETE ON incoming_provider_events
            FOR EACH ROW EXECUTE FUNCTION guard_manufacturing_immutable();
        REVOKE ALL ON incoming_provider_events FROM PUBLIC, smb_erp_runtime;
        GRANT SELECT ON incoming_provider_events TO smb_erp_runtime;

        ALTER TABLE customer_receipts ADD COLUMN provider_event_id uuid;
        ALTER TABLE customer_receipts ADD CONSTRAINT fk_customer_receipts_incoming_provider_event
            FOREIGN KEY (provider_event_id) REFERENCES incoming_provider_events(id) ON DELETE RESTRICT;
        ALTER TABLE customer_receipts ADD CONSTRAINT uq_customer_receipts_provider_event UNIQUE (provider_event_id);

        CREATE FUNCTION guard_customer_receipt_provider() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'INSERT' THEN
            IF NEW.status <> 'draft' OR NEW.provider_event_id IS NOT NULL THEN
              RAISE EXCEPTION 'Receipt must begin in draft' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
          END IF;
          IF ROW(NEW.organization_id, NEW.customer_id, NEW.operation_id, NEW.reference, NEW.amount, NEW.currency)
             IS DISTINCT FROM
             ROW(OLD.organization_id, OLD.customer_id, OLD.operation_id, OLD.reference, OLD.amount, OLD.currency)
             OR (OLD.status <> 'draft' AND NEW.status IS DISTINCT FROM OLD.status) THEN
            RAISE EXCEPTION 'Receipt terms and completed states are immutable' USING ERRCODE = '23514';
          END IF;
          IF NEW.status = 'verified' AND NOT EXISTS (
            SELECT 1 FROM incoming_provider_events AS provider
            WHERE provider.id = NEW.provider_event_id
              AND provider.organization_id = NEW.organization_id
              AND provider.customer_id = NEW.customer_id
              AND provider.transaction_reference = NEW.reference
              AND provider.transaction_reference = NEW.evidence
              AND provider.amount = NEW.amount
              AND provider.currency = NEW.currency
              AND provider.outcome = 'success'
          ) THEN
            RAISE EXCEPTION 'Receipt requires matching provider evidence' USING ERRCODE = '23514';
          END IF;
          IF NEW.status <> 'verified' AND NEW.provider_event_id IS NOT NULL THEN
            RAISE EXCEPTION 'Provider evidence may be consumed only by verification' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END;
        $$;
        CREATE TRIGGER customer_receipt_provider_guard
            BEFORE INSERT OR UPDATE ON customer_receipts
            FOR EACH ROW EXECUTE FUNCTION guard_customer_receipt_provider();
    """)


def downgrade():
    raise RuntimeError("Incoming provider evidence history downgrade is disabled.")
