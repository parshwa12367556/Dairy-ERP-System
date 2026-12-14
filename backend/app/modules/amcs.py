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


class AmcsDevice(Entity, Versioned, db.Model):
    __tablename__ = "amcs_devices"
    __table_args__ = (
        UniqueConstraint("organization_id", "identifier"),
        CheckConstraint("category IN ('analyzer','scale','printer')", name="category"),
        CheckConstraint("transport IN ('serial','usb','network')", name="transport"),
    )
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"), index=True)
    identifier: Mapped[str] = mapped_column(String(80))
    equipment_reference: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(16))
    transport: Mapped[str] = mapped_column(String(16))
    credential_digest: Mapped[str] = mapped_column(String(64))
    registered_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    active: Mapped[bool] = mapped_column(server_default=text("false"))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AmcsCalibration(Entity, Versioned, db.Model):
    __tablename__ = "amcs_calibrations"
    __table_args__ = (
        CheckConstraint("reviewed_by IS NULL OR reviewed_by <> requested_by", name="independent"),
    )
    device_id: Mapped[UUID] = mapped_column(ForeignKey("amcs_devices.id"), index=True)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    reviewed_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    evidence: Mapped[str] = mapped_column(String(240))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AmcsDeviceEvent(Entity, db.Model):
    __tablename__ = "amcs_device_events"
    __table_args__ = (
        CheckConstraint("kind IN ('heartbeat','failure','print_failure')", name="kind"),
    )
    device_id: Mapped[UUID] = mapped_column(ForeignKey("amcs_devices.id"), index=True)
    operator_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str] = mapped_column(String(240))


class AmcsMeasurement(Entity, db.Model):
    __tablename__ = "amcs_measurements"
    __table_args__ = (
        UniqueConstraint("device_id", "correlation_id"),
        CheckConstraint("source IN ('simulator','manual')", name="source"),
        CheckConstraint(
            "(source = 'manual' AND reason IS NOT NULL AND calibration_id IS NULL) OR "
            "(source = 'simulator' AND reason IS NULL AND calibration_id IS NOT NULL)",
            name="provenance",
        ),
    )
    device_id: Mapped[UUID] = mapped_column(ForeignKey("amcs_devices.id"), index=True)
    calibration_id: Mapped[UUID | None] = mapped_column(ForeignKey("amcs_calibrations.id"))
    failure_id: Mapped[UUID | None] = mapped_column(ForeignKey("amcs_device_events.id"))
    collection_id: Mapped[UUID] = mapped_column(ForeignKey("collection_drafts.id"), index=True)
    farmer_id: Mapped[UUID] = mapped_column(ForeignKey("farmers.id"))
    branch_id: Mapped[UUID] = mapped_column(ForeignKey("branches.id"))
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    operator_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    device_identifier: Mapped[str] = mapped_column(String(80))
    device_category: Mapped[str] = mapped_column(String(16))
    equipment_reference: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(12))
    measure: Mapped[str] = mapped_column(String(16))
    original_value: Mapped[str] = mapped_column(String(32))
    unit: Mapped[str] = mapped_column(String(12))
    normalized_value: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    normalized_unit: Mapped[str] = mapped_column(String(12))
    device_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    correlation_id: Mapped[UUID]
    validation: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(240))
