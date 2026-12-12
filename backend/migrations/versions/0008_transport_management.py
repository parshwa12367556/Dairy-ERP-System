"""transport management"""

import sqlalchemy as sa
from alembic import op

revision = "0008_transport"
down_revision = "0007_supply"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "transport_vehicles",
        sa.Column("registration", sa.String(length=24), nullable=False),
        sa.Column("capacity", sa.Numeric(precision=19, scale=6), nullable=False),
        sa.Column("status", sa.String(length=12), server_default=sa.text("'active'"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint("capacity >= 0", name=op.f("ck_transport_vehicles_capacity")),
        sa.CheckConstraint("status IN ('active','maintenance','inactive')", name=op.f("ck_transport_vehicles_status")),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_transport_vehicles_org")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transport_vehicles")),
        sa.UniqueConstraint("organization_id", "registration", name=op.f("uq_transport_vehicles_org_registration")),
    )
    op.create_index(op.f("ix_transport_vehicles_organization_id"), "transport_vehicles", ["organization_id"], unique=False)
    op.create_table(
        "transport_drivers",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("phone", sa.String(length=24), nullable=False),
        sa.Column("license_number", sa.String(length=40), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_transport_drivers_org")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transport_drivers")),
        sa.UniqueConstraint("organization_id", "license_number", name=op.f("uq_transport_drivers_org_license")),
    )
    op.create_index(op.f("ix_transport_drivers_organization_id"), "transport_drivers", ["organization_id"], unique=False)
    op.create_table(
        "transport_routes",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("origin_facility_id", sa.Uuid(), nullable=False),
        sa.Column("destination_facility_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_transport_routes_org")),
        sa.ForeignKeyConstraint(["origin_facility_id"], ["facilities.id"], name=op.f("fk_transport_routes_origin")),
        sa.ForeignKeyConstraint(["destination_facility_id"], ["facilities.id"], name=op.f("fk_transport_routes_destination")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transport_routes")),
        sa.UniqueConstraint("organization_id", "code", name=op.f("uq_transport_routes_org_code")),
    )
    op.create_index(op.f("ix_transport_routes_organization_id"), "transport_routes", ["organization_id"], unique=False)
    op.create_table(
        "transport_trips",
        sa.Column("reference", sa.String(length=80), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("driver_id", sa.Uuid(), nullable=False),
        sa.Column("route_id", sa.Uuid(), nullable=False),
        sa.Column("source_batch_id", sa.Uuid(), nullable=False),
        sa.Column("origin_location_id", sa.Uuid(), nullable=False),
        sa.Column("destination_location_id", sa.Uuid(), nullable=True),
        sa.Column("loaded_quantity", sa.Numeric(precision=19, scale=6), server_default=sa.text("0"), nullable=False),
        sa.Column("received_quantity", sa.Numeric(precision=19, scale=6), server_default=sa.text("0"), nullable=False),
        sa.Column("discrepancy_quantity", sa.Numeric(precision=19, scale=6), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.String(length=12), server_default=sa.text("'scheduled'"), nullable=False),
        sa.Column("departed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fuel_expense_reference", sa.String(length=80), nullable=True),
        sa.Column("maintenance_reference", sa.String(length=80), nullable=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "loaded_quantity >= 0 AND received_quantity >= 0 AND discrepancy_quantity >= 0",
            name=op.f("ck_transport_trips_quantities"),
        ),
        sa.CheckConstraint(
            "status IN ('scheduled','loaded','in_transit','received','closed','cancelled')",
            name=op.f("ck_transport_trips_status"),
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_transport_trips_org")),
        sa.ForeignKeyConstraint(["vehicle_id"], ["transport_vehicles.id"], name=op.f("fk_transport_trips_vehicle")),
        sa.ForeignKeyConstraint(["driver_id"], ["transport_drivers.id"], name=op.f("fk_transport_trips_driver")),
        sa.ForeignKeyConstraint(["route_id"], ["transport_routes.id"], name=op.f("fk_transport_trips_route")),
        sa.ForeignKeyConstraint(["source_batch_id"], ["source_batches.id"], name=op.f("fk_transport_trips_batch")),
        sa.ForeignKeyConstraint(["origin_location_id"], ["storage_locations.id"], name=op.f("fk_transport_trips_origin")),
        sa.ForeignKeyConstraint(["destination_location_id"], ["storage_locations.id"], name=op.f("fk_transport_trips_destination")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transport_trips")),
        sa.UniqueConstraint("organization_id", "reference", name=op.f("uq_transport_trips_org_reference")),
    )
    op.create_index(op.f("ix_transport_trips_organization_id"), "transport_trips", ["organization_id"], unique=False)


def downgrade():
    op.drop_index(op.f("ix_transport_trips_organization_id"), table_name="transport_trips")
    op.drop_table("transport_trips")
    op.drop_index(op.f("ix_transport_routes_organization_id"), table_name="transport_routes")
    op.drop_table("transport_routes")
    op.drop_index(op.f("ix_transport_drivers_organization_id"), table_name="transport_drivers")
    op.drop_table("transport_drivers")
    op.drop_index(op.f("ix_transport_vehicles_organization_id"), table_name="transport_vehicles")
    op.drop_table("transport_vehicles")
