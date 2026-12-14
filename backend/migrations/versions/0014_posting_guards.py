
"""Preserve approved stock exits and immutable posted order terms."""

from alembic import op

revision = "0014_posting_guards"
down_revision = "0013_manufacturing_evidence"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION guard_outward_batch() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.direction='out' AND NOT EXISTS (
            SELECT 1 FROM source_batches b WHERE b.id=NEW.batch_id AND b.state='released'
              AND (b.expires_on IS NULL OR b.expires_on >= (now() AT TIME ZONE 'Asia/Kolkata')::date)
            FOR SHARE
          ) AND NOT EXISTS (
              SELECT 1 FROM stock_wastage w WHERE w.position_id=NEW.position_id
               AND NEW.reference='wastage:'||w.id::text AND NEW.quantity=w.quantity
          ) AND NOT EXISTS (
              SELECT 1 FROM stock_adjustments a WHERE a.position_id=NEW.position_id
               AND NEW.reference='adjustment:'||a.id::text AND a.approved_by IS NOT NULL
          ) AND NOT EXISTS (
              SELECT 1 FROM purchase_returns r
              JOIN goods_receipts g ON g.id=r.receipt_id
              JOIN stock_positions p ON p.location_id=g.location_id AND p.batch_id=g.batch_id
               WHERE p.id=NEW.position_id AND NEW.batch_id=g.batch_id
                 AND NEW.reference='purchase-return:'||r.id::text
                 AND NEW.quantity=r.quantity AND r.approved_by IS NOT NULL
          ) THEN
            RAISE EXCEPTION 'Stock is unavailable for movement' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$;
        CREATE UNIQUE INDEX uq_manufacturing_controlled_withdrawal
          ON inventory_movements(position_id,reference)
          WHERE direction='out' AND reference ~ '^(wastage|adjustment|purchase-return):';
        CREATE FUNCTION guard_posted_production() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' OR OLD.status='completed' OR (
            OLD.output_batch_id IS NOT NULL AND
            (NEW.output_batch_id,NEW.actual_quantity,NEW.loss_quantity,NEW.package_amount,
             NEW.package_count,NEW.label_reference,NEW.recipe_id,NEW.destination_id,
             NEW.line_id,NEW.planned_quantity)
            IS DISTINCT FROM
            (OLD.output_batch_id,OLD.actual_quantity,OLD.loss_quantity,OLD.package_amount,
             OLD.package_count,OLD.label_reference,OLD.recipe_id,OLD.destination_id,
             OLD.line_id,OLD.planned_quantity)
          ) THEN
            RAISE EXCEPTION 'Posted production terms are immutable' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER posted_production_guard BEFORE UPDATE OR DELETE ON production_orders
          FOR EACH ROW EXECUTE FUNCTION guard_posted_production();
    """)


def downgrade():
    raise RuntimeError("Posted movement controls require a reviewed, forward migration")

