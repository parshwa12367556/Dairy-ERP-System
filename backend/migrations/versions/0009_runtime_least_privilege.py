"""Use explicit runtime grants instead of broad future-object defaults."""

from alembic import op

revision = "0009_runtime_least_privilege"
down_revision = "0008_transport"
branch_labels = None
depends_on = None


TABLES = (
    "item_categories",
    "stock_units",
    "stock_items",
    "warehouses",
    "storage_locations",
    "stock_positions",
    "stock_reservations",
    "stock_adjustments",
    "suppliers",
    "supplier_items",
    "purchase_requisitions",
    "supplier_quotations",
    "purchase_orders",
    "goods_receipts",
    "purchase_invoices",
    "supplier_payables",
    "supply_outbox_events",
    "stock_wastage",
    "purchase_returns",
    "transport_vehicles",
    "transport_drivers",
    "transport_routes",
    "transport_trips",
)

UPDATABLE_TABLES = (
    "stock_positions",
    "stock_reservations",
    "stock_adjustments",
    "stock_wastage",
    "suppliers",
    "purchase_requisitions",
    "purchase_orders",
    "purchase_returns",
    "transport_trips",
)


def upgrade():
    op.execute(
        """
        DO $$
        BEGIN
          IF current_user = 'smb_erp_migrator' THEN
            EXECUTE 'ALTER DEFAULT PRIVILEGES FOR ROLE smb_erp_migrator IN SCHEMA public '
                    'REVOKE SELECT, INSERT ON TABLES FROM smb_erp_runtime';
            EXECUTE 'ALTER DEFAULT PRIVILEGES FOR ROLE smb_erp_migrator IN SCHEMA public '
                    'REVOKE USAGE, SELECT ON SEQUENCES FROM smb_erp_runtime';
          END IF;
        END;
        $$
        """
    )
    op.execute("GRANT SELECT ON TABLE public.alembic_version TO smb_erp_runtime")
    for table in TABLES:
        op.execute(
            f"GRANT SELECT, INSERT ON TABLE public.{table} TO smb_erp_runtime"
        )
    for table in UPDATABLE_TABLES:
        op.execute(f"GRANT UPDATE ON TABLE public.{table} TO smb_erp_runtime")
    op.execute(
        "REVOKE SELECT ON TABLE public.security_audit FROM smb_erp_runtime"
    )
    op.execute(
        "REVOKE ALL ON TABLE public.permission_snapshots FROM smb_erp_runtime"
    )
    op.execute(
        "REVOKE SELECT ON TABLE public.supply_outbox_events FROM smb_erp_runtime"
    )
    op.execute(
        "GRANT INSERT ON TABLE public.security_audit TO smb_erp_runtime"
    )
    op.execute(
        "GRANT USAGE ON SEQUENCE public.branch_number, public.farmer_number "
        "TO smb_erp_runtime"
    )


def downgrade():
    raise RuntimeError(
        "Runtime ACL hardening cannot be downgraded automatically; review grants manually."
    )
