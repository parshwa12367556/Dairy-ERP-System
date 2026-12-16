from datetime import date, datetime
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
from app.modules.supply import OrganizationRecord


class ColdRoom(OrganizationRecord, db.Model):
    __tablename__ = "cold_rooms"
    __table_args__ = (CheckConstraint("capacity > 0", name="capacity"),)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"), unique=True)
    equipment_id: Mapped[UUID] = mapped_column(ForeignKey("amcs_devices.id"))
    unit: Mapped[str] = mapped_column(String(12))
    capacity: Mapped[Decimal] = mapped_column(Numeric(19, 6))


class ColdPolicy(Entity, db.Model):
    __tablename__ = "cold_chain_policies"
    __table_args__ = (
        UniqueConstraint("room_id", "revision"),
        CheckConstraint("minimum < maximum AND revision > 0", name="bounds"),
    )
    room_id: Mapped[UUID] = mapped_column(ForeignKey("cold_rooms.id"))
    revision: Mapped[int]
    minimum: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    maximum: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class ColdReading(Entity, db.Model):
    __tablename__ = "cold_chain_readings"
    __table_args__ = (UniqueConstraint("room_id", "operation_id"),)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("cold_rooms.id"))
    policy_id: Mapped[UUID] = mapped_column(ForeignKey("cold_chain_policies.id"))
    measurement_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("amcs_measurements.id"), unique=True
    )
    operation_id: Mapped[UUID]
    temperature: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    humidity: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    excursion: Mapped[bool]
    seconds: Mapped[int]
    evidence: Mapped[str] = mapped_column(String(240))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class ColdDisposition(Entity, db.Model):
    __tablename__ = "cold_chain_dispositions"
    reading_id: Mapped[UUID] = mapped_column(ForeignKey("cold_chain_readings.id"), unique=True)
    inspector_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    evidence: Mapped[str] = mapped_column(String(240))


class Asset(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "maintenance_assets"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(device_id, vehicle_id, tank_id, line_id) = 1", name="existing_equipment"
        ),
        CheckConstraint("state IN ('available','unsafe','retired')", name="state"),
    )
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    device_id: Mapped[UUID | None] = mapped_column(ForeignKey("amcs_devices.id"), unique=True)
    vehicle_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("transport_vehicles.id"), unique=True
    )
    tank_id: Mapped[UUID | None] = mapped_column(ForeignKey("bmc_tanks.id"), unique=True)
    line_id: Mapped[UUID | None] = mapped_column(ForeignKey("processing_lines.id"), unique=True)
    state: Mapped[str] = mapped_column(String(12), server_default=text("'available'"))
    installed_on: Mapped[date]
    warranty_until: Mapped[date | None]


class MaintenanceWork(Entity, Versioned, db.Model):
    __tablename__ = "maintenance_work"
    __table_args__ = (
        CheckConstraint("kind IN ('preventive','corrective','disposal')", name="kind"),
        CheckConstraint("approved_by IS NULL OR approved_by <> requested_by", name="independent"),
    )
    asset_id: Mapped[UUID] = mapped_column(ForeignKey("maintenance_assets.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(240))
    planned_for: Mapped[date | None]
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    technician_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str | None] = mapped_column(String(240))


class Customer(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        CheckConstraint("kind IN ('direct','distributor','retailer','household')", name="kind"),
        CheckConstraint("state IN ('pending','active','suspended')", name="state"),
    )
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16))
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"), unique=True)
    territory: Mapped[str | None] = mapped_column(String(120))
    contact_ciphertext: Mapped[str] = mapped_column(String(4096))
    registered_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    activated_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))


class SalesRate(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "sales_rate_versions"
    __table_args__ = (
        UniqueConstraint("location_id", "product_id", "effective_on"),
        CheckConstraint("price > 0", name="positive"),
        CheckConstraint("approved_by IS NULL OR approved_by <> created_by", name="independent"),
    )
    product_id: Mapped[UUID] = mapped_column(ForeignKey("stock_items.id"))
    location_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"))
    effective_on: Mapped[date]
    price: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class CreditRequest(Entity, Versioned, db.Model):
    __tablename__ = "distributor_credit_requests"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="credit"),
        CheckConstraint("approved_by IS NULL OR approved_by <> requested_by", name="independent"),
    )
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    evidence: Mapped[str] = mapped_column(String(240))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Subscription(Entity, Versioned, db.Model):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "ends_on >= starts_on AND quantity > 0 AND frequency BETWEEN 1 AND 30", name="schedule"
        ),
        CheckConstraint(
            "state IN ('active','paused','cancelled') AND shift IN ('morning','evening')",
            name="state",
        ),
    )
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    rate_id: Mapped[UUID] = mapped_column(ForeignKey("sales_rate_versions.id"))
    route_id: Mapped[UUID] = mapped_column(ForeignKey("transport_routes.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    frequency: Mapped[int]
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    shift: Mapped[str] = mapped_column(String(8))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'active'"))


class SubscriptionChange(Entity, db.Model):
    __tablename__ = "subscription_changes"
    subscription_id: Mapped[UUID] = mapped_column(ForeignKey("subscriptions.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    state: Mapped[str] = mapped_column(String(12))
    effective_on: Mapped[date]


class SalesOrder(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint("customer_id", "reference"),
        UniqueConstraint("subscription_id", "delivery_on"),
        CheckConstraint("quantity > 0 AND unit_price > 0 AND total > 0", name="commercial_terms"),
        CheckConstraint(
            "status IN ('placed','reserved','sent','confirmed','failed','skipped','cancelled')",
            name="state",
        ),
    )
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    rate_id: Mapped[UUID] = mapped_column(ForeignKey("sales_rate_versions.id"))
    subscription_id: Mapped[UUID | None] = mapped_column(ForeignKey("subscriptions.id"))
    route_id: Mapped[UUID] = mapped_column(ForeignKey("transport_routes.id"))
    assigned_to: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    delivery_on: Mapped[date]
    reference: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    total: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'placed'"))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str | None] = mapped_column(String(240))


class SalesAllocation(Entity, db.Model):
    __tablename__ = "sales_allocations"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    reservation_id: Mapped[UUID] = mapped_column(ForeignKey("stock_reservations.id"), unique=True)


class SalesInvoice(Entity, db.Model):
    __tablename__ = "sales_invoices"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("sales_orders.id"), unique=True)
    journal_id: Mapped[UUID] = mapped_column(ForeignKey("journal_entries.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    due_date: Mapped[date | None] = mapped_column()


class CustomerRequest(Entity, db.Model):
    __tablename__ = "customer_requests"
    __table_args__ = (
        UniqueConstraint("order_id", "kind"),
        CheckConstraint("kind IN ('return','refund')", name="request_kind"),
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("sales_orders.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    kind: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(String(240))
