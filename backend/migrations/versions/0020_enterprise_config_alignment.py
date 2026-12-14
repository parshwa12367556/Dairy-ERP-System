"""Use a PostgreSQL-safe configuration change request constraint name."""

from alembic import op

revision = "0020_enterprise_config"
down_revision = "0019_enterprise_constraints"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      DO $$
      DECLARE existing_name text;
      BEGIN
        SELECT conname INTO existing_name
        FROM pg_constraint
        WHERE conrelid='configuration_change_requests'::regclass
          AND contype='u';
        IF existing_name IS NOT NULL AND existing_name <> 'uq_configuration_change_request' THEN
          EXECUTE format(
            'ALTER TABLE configuration_change_requests RENAME CONSTRAINT %I TO uq_configuration_change_request',
            existing_name
          );
        END IF;
      END $$;
    """)


def downgrade():
    raise RuntimeError("Enterprise configuration constraint alignment downgrade is blocked.")
