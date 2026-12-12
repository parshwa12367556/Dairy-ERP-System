from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class MilkRateChart(Entity, Versioned, db.Model):
    __tablename__ = "milk_rate_charts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("milk_type IN ('cow','buffalo')", name="milk_type"),
        CheckConstraint("method IN ('fat_only','fat_snf')", name="method"),
        CheckConstraint("basis IN ('L','kg')", name="basis"),
        CheckConstraint("mode = 'synthetic'", name="synthetic_only"),
        CheckConstraint("status IN ('draft','submitted','approved','rejected')", name="status"),
        CheckConstraint("end_date IS NULL OR end_date > start_date", name="period"),
        CheckConstraint("fat_rate >= 0 AND snf_rate >= 0", name="nonnegative_rates"),
        CheckConstraint("precision BETWEEN 0 AND 4", name="precision"),
        Index(
            "ix_rate_lookup", "organization_id", "branch_id", "milk_type", "status", "start_date"
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    branch_id: Mapped[UUID | None]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    approved_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_version: Mapped[int | None]
    milk_type: Mapped[str] = mapped_column(String(8))
    method: Mapped[str] = mapped_column(String(8))
    basis: Mapped[str] = mapped_column(String(2))
    mode: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    start_date: Mapped[date]
    end_date: Mapped[date | None]
    fat_rate: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    snf_rate: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    precision: Mapped[int]
    rounding: Mapped[str] = mapped_column(String(12))
    allow_density: Mapped[bool]
    clr_formula: Mapped[dict | None] = mapped_column(JSONB)


class CollectionPriceSnapshot(Entity, db.Model):
    __tablename__ = "collection_price_snapshots"
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_drafts.id", ondelete="RESTRICT"), unique=True
    )
    chart_id: Mapped[UUID] = mapped_column(ForeignKey("milk_rate_charts.id", ondelete="RESTRICT"))
    sample_id: Mapped[UUID] = mapped_column(
        ForeignKey("milk_quality_samples.id", ondelete="RESTRICT")
    )
    chart_version: Mapped[int]
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    unit: Mapped[str] = mapped_column(String(2))
    fat: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    snf: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    rate: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    inputs: Mapped[dict] = mapped_column(JSONB)
