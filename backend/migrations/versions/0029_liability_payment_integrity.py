"""Protect centralized liability terms and approval history."""

from alembic import op

revision = "0029_liability_integrity"
down_revision = "0028_payable_settlement"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION guard_liability_payment_terms() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Liability payment history cannot be deleted' USING ERRCODE = '23514';
          END IF;
          IF ROW(NEW.source_kind, NEW.source_id, NEW.operation_id, NEW.amount,
                 NEW.currency, NEW.prepared_by, NEW.approved_by)
             IS DISTINCT FROM
             ROW(OLD.source_kind, OLD.source_id, OLD.operation_id, OLD.amount,
                 OLD.currency, OLD.prepared_by, OLD.approved_by)
          OR (OLD.first_approved_by IS NOT NULL
              AND NEW.first_approved_by IS DISTINCT FROM OLD.first_approved_by)
          OR (OLD.second_authorized_by IS NOT NULL
              AND NEW.second_authorized_by IS DISTINCT FROM OLD.second_authorized_by)
          OR (OLD.executed_by IS NOT NULL AND NEW.executed_by IS DISTINCT FROM OLD.executed_by)
          OR (OLD.status = 'approved' AND NEW.status = 'approved'
              AND NEW.evidence IS DISTINCT FROM OLD.evidence) THEN
            RAISE EXCEPTION 'Liability terms and approval history are immutable'
              USING ERRCODE = '23514';
          END IF;
          IF NEW.status = 'approved' AND OLD.status <> 'approved'
          AND (OLD.status <> 'prepared'
               OR NEW.first_approved_by IS NULL OR NEW.second_authorized_by IS NULL
               OR NEW.first_approved_by IN (NEW.prepared_by, NEW.second_authorized_by)
               OR NEW.second_authorized_by = NEW.prepared_by
               OR NEW.executed_by IS NOT NULL OR NEW.evidence IS NULL) THEN
            RAISE EXCEPTION 'Liability approval requires independent authorization'
              USING ERRCODE = '23514';
          END IF;
          IF NEW.executed_by IS NOT NULL AND
             (OLD.status <> 'approved' OR NEW.first_approved_by IS NULL
              OR NEW.second_authorized_by IS NULL
              OR NEW.executed_by IN (NEW.prepared_by, NEW.first_approved_by, NEW.second_authorized_by)) THEN
            RAISE EXCEPTION 'Liability execution requires an independent executor'
              USING ERRCODE = '23514';
          END IF;
          IF NEW.status IN ('settled', 'failed') AND
             (OLD.status <> 'approved' OR OLD.executed_by IS NULL
              OR NEW.evidence IS NULL OR NEW.evidence IS NOT DISTINCT FROM OLD.evidence) THEN
            RAISE EXCEPTION 'Liability outcome requires a committed dispatch and evidence'
              USING ERRCODE = '23514';
          END IF;
          IF OLD.status = 'approved' AND NEW.status = 'prepared' THEN
            RAISE EXCEPTION 'Liability authorization cannot be moved back to preparation'
              USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END
        $$;

        CREATE TRIGGER liability_payment_terms_guard
        BEFORE UPDATE OR DELETE ON liability_settlements
        FOR EACH ROW EXECUTE FUNCTION guard_liability_payment_terms();
    """)


def downgrade():
    raise RuntimeError("Liability payment integrity downgrade is disabled.")
