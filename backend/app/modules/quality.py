from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class MilkQualityPolicy(Entity, db.Model):
    __tablename__ = "milk_quality_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "milk_type", "revision"),
        CheckConstraint("milk_type IN ('cow','buffalo')", name="milk_type"),
        CheckConstraint("revision > 0", name="revision"),
        CheckConstraint("mode = 'synthetic'", name="synthetic_only"),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    milk_type: Mapped[str] = mapped_column(String(8))
    revision: Mapped[int]
    mode: Mapped[str] = mapped_column(String(12))
    # Decimal thresholds are strings here. Policy creation is offline via a synthetic-only seed.
    rules: Mapped[dict] = mapped_column(JSONB)


class MilkQualitySample(Entity, Versioned, db.Model):
    __tablename__ = "milk_quality_samples"
    __table_args__ = (
        CheckConstraint("source IN ('manual','hardware')", name="source"),
        CheckConstraint(
            "status IN ('draft','submitted','accepted','held','rejected')", name="status"
        ),
        CheckConstraint("fat IS NULL OR fat BETWEEN 0 AND 100", name="fat"),
        CheckConstraint("snf IS NULL OR snf BETWEEN 0 AND 100", name="snf"),
    )
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_drafts.id", ondelete="RESTRICT"), index=True
    )
    policy_id: Mapped[UUID] = mapped_column(
        ForeignKey("milk_quality_policies.id", ondelete="RESTRICT")
    )
    submitted_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    reviewed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    source: Mapped[str] = mapped_column(String(12))
    equipment_reference: Mapped[str | None] = mapped_column(String(100))
    calibrated: Mapped[bool | None] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(12))
    fat: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    snf: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    clr: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    lactometer: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    density: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    temperature: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    acidity: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    added_water: Mapped[bool | None]
    adulteration: Mapped[bool | None]
    evidence: Mapped[str | None] = mapped_column(String(160))
    reason: Mapped[str | None] = mapped_column(String(240))
    inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
