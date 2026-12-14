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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db
from app.modules.supply import OrganizationRecord


class ChillingPolicy(OrganizationRecord, db.Model):
    __tablename__ = "chilling_policies"
    __table_args__ = (
        UniqueConstraint("facility_id", "revision"),
        CheckConstraint("minimum < maximum", name="range"),
    )
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    revision: Mapped[int]
    minimum: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    maximum: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class BmcTank(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "bmc_tanks"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        CheckConstraint(
            "capacity > 0 AND unit IN ('L','kg') AND milk IN ('cow','buffalo')", name="spec"
        ),
    )
    location_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"), unique=True)
    policy_id: Mapped[UUID] = mapped_column(ForeignKey("chilling_policies.id"))
    code: Mapped[str] = mapped_column(String(40))
    capacity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    unit: Mapped[str] = mapped_column(String(2))
    milk: Mapped[str] = mapped_column(String(8))
    active: Mapped[bool] = mapped_column(server_default=text("true"))


class TankReceipt(Entity, db.Model):
    __tablename__ = "tank_receipts"
    __table_args__ = (
        UniqueConstraint("tank_id", "reference"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("(trip_id IS NULL) <> (intake_movement_id IS NULL)", name="origin"),
    )
    tank_id: Mapped[UUID] = mapped_column(ForeignKey("bmc_tanks.id"), index=True)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"))
    trip_id: Mapped[UUID | None] = mapped_column(ForeignKey("transport_trips.id"), unique=True)
    intake_movement_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("inventory_movements.id"), unique=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    reference: Mapped[str] = mapped_column(String(80))
    evidence: Mapped[str] = mapped_column(String(240))
    received_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class TankTemperature(Entity, db.Model):
    __tablename__ = "tank_temperature_readings"
    amcs_measurement_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("amcs_measurements.id"), unique=True
    )
    tank_id: Mapped[UUID] = mapped_column(ForeignKey("bmc_tanks.id"), index=True)
    policy_id: Mapped[UUID] = mapped_column(ForeignKey("chilling_policies.id"))
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    temperature: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    evidence: Mapped[str] = mapped_column(String(240))
    out_of_range: Mapped[bool]
    excursion_seconds: Mapped[int]
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class TankActivity(Entity, db.Model):
    __tablename__ = "tank_activities"
    __table_args__ = (CheckConstraint("kind IN ('cleaning','maintenance')", name="kind"),)
    tank_id: Mapped[UUID] = mapped_column(ForeignKey("bmc_tanks.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str] = mapped_column(String(80))
    evidence: Mapped[str] = mapped_column(String(240))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class ProcessingLine(OrganizationRecord, db.Model):
    __tablename__ = "processing_lines"
    __table_args__ = (
        UniqueConstraint("facility_id", "code"),
        CheckConstraint("kind IN ('processing','packaging')", name="kind"),
    )
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    code: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(12))


class RecipeVersion(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "recipe_versions"
    __table_args__ = (
        UniqueConstraint("line_id", "code", "revision"),
        CheckConstraint("output_quantity > 0 AND revision > 0", name="recipe_values"),
        CheckConstraint("approved_by IS NULL OR approved_by <> created_by", name="independent"),
    )
    line_id: Mapped[UUID] = mapped_column(ForeignKey("processing_lines.id"))
    product_id: Mapped[UUID] = mapped_column(ForeignKey("stock_items.id"))
    code: Mapped[str] = mapped_column(String(40))
    revision: Mapped[int]
    ingredients: Mapped[list] = mapped_column(JSONB)
    output_quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    effective_on: Mapped[date]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class ProductionOrder(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "production_orders"
    __table_args__ = (
        UniqueConstraint("line_id", "reference"),
        CheckConstraint("planned_quantity > 0", name="planned_quantity"),
        CheckConstraint(
            "status IN ('planned','approved','reserved','in_progress','quality_review','held','released','completed')",
            name="status",
        ),
        CheckConstraint("approved_by IS NULL OR approved_by <> created_by", name="independent"),
    )
    line_id: Mapped[UUID] = mapped_column(ForeignKey("processing_lines.id"))
    recipe_id: Mapped[UUID] = mapped_column(ForeignKey("recipe_versions.id"))
    destination_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"))
    output_batch_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("source_batches.id"), unique=True
    )
    reference: Mapped[str] = mapped_column(String(80))
    planned_date: Mapped[date]
    planned_quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    actual_quantity: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    loss_quantity: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    package_amount: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    package_count: Mapped[int | None]
    label_reference: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'planned'"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    operator_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class ProductionInput(Entity, db.Model):
    __tablename__ = "production_inputs"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_orders.id"), index=True)
    reservation_id: Mapped[UUID] = mapped_column(ForeignKey("stock_reservations.id"), unique=True)


class ProductionStage(Entity, db.Model):
    __tablename__ = "production_stages"
    amcs_measurement_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("amcs_measurements.id"), unique=True
    )
    __table_args__ = (UniqueConstraint("order_id", "reference"),)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_orders.id"), index=True)
    reference: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(32))
    temperature: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    seconds: Mapped[int]
    evidence: Mapped[str] = mapped_column(String(240))
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class QualityAuthority(Entity, db.Model):
    __tablename__ = "production_quality_authorities"
    __table_args__ = (UniqueConstraint("account_id", "facility_id", "action"),)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    laboratory_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    action: Mapped[str] = mapped_column(String(40))
    evidence: Mapped[str] = mapped_column(String(240))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class ProductionReview(Entity, db.Model):
    __tablename__ = "production_quality_reviews"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_orders.id"), unique=True)
    reviewed_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    evidence: Mapped[str] = mapped_column(String(240))
    released: Mapped[bool]


class BatchLineage(Entity, db.Model):
    __tablename__ = "batch_lineage_links"
    __table_args__ = (
        UniqueConstraint("parent_id", "child_id", "kind"),
        CheckConstraint("parent_id <> child_id AND quantity > 0", name="lineage"),
    )
    parent_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"), index=True)
    child_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    unit: Mapped[str] = mapped_column(String(12))


class RecallIncident(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "recall_incidents"
    root_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"))
    reason: Mapped[str] = mapped_column(String(240))
    opened_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    closed_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    closure_evidence: Mapped[str | None] = mapped_column(String(240))


class RecallAffected(Entity, db.Model):
    __tablename__ = "recall_affected_batches"
    __table_args__ = (
        UniqueConstraint("incident_id", "batch_id"),
        CheckConstraint(
            "quantity >= 0 AND recovered >= 0 AND recovered <= quantity", name="reconciliation"
        ),
    )
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("recall_incidents.id"), index=True)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    recovered: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))
    evidence: Mapped[str | None] = mapped_column(String(240))
