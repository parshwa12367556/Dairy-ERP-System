from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class OrganizationRecord(Entity):
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)


class TransportVehicle(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "transport_vehicles"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "registration", name="uq_transport_vehicles_org_registration"
        ),
        CheckConstraint("capacity >= 0", name="vehicle_capacity"),
        CheckConstraint("status IN ('active','maintenance','inactive')", name="vehicle_status"),
    )
    registration: Mapped[str] = mapped_column(String(24))
    capacity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'active'"))


class TransportDriver(OrganizationRecord, db.Model):
    __tablename__ = "transport_drivers"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "license_number", name="uq_transport_drivers_org_license"
        ),
    )
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(24))
    license_number: Mapped[str] = mapped_column(String(40))
    active: Mapped[bool] = mapped_column(default=True)


class TransportRoute(OrganizationRecord, db.Model):
    __tablename__ = "transport_routes"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_transport_routes_org_code"),
    )
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    origin_facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    destination_facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))


class TransportTrip(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "transport_trips"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference", name="uq_transport_trips_org_reference"),
        CheckConstraint(
            "loaded_quantity >= 0 AND received_quantity >= 0 AND discrepancy_quantity >= 0",
            name="trip_quantities",
        ),
        CheckConstraint(
            "status IN ('scheduled','loaded','in_transit','received','closed','cancelled')",
            name="trip_status",
        ),
    )
    reference: Mapped[str] = mapped_column(String(80))
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("transport_vehicles.id"))
    driver_id: Mapped[UUID] = mapped_column(ForeignKey("transport_drivers.id"))
    route_id: Mapped[UUID] = mapped_column(ForeignKey("transport_routes.id"))
    source_batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"))
    origin_location_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"))
    destination_location_id: Mapped[UUID | None] = mapped_column(ForeignKey("storage_locations.id"))
    loaded_quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))
    discrepancy_quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'scheduled'"))
    departed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fuel_expense_reference: Mapped[str | None] = mapped_column(String(80))
    maintenance_reference: Mapped[str | None] = mapped_column(String(80))
