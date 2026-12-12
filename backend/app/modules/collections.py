from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class CollectionDraft(Entity, Versioned, db.Model):
    __tablename__ = "collection_drafts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "farmer_id"],
            ["farmers.organization_id", "farmers.branch_id", "farmers.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(unit = 'L' AND quantity_litres IS NOT NULL AND quantity_litres > 0 AND quantity_kg IS NULL)"
            " OR (unit = 'kg' AND quantity_kg IS NOT NULL AND quantity_kg > 0 AND quantity_litres IS NULL)",
            name="quantity_unit",
        ),
        CheckConstraint("milk_type IN ('cow','buffalo')", name="milk_type"),
        CheckConstraint(
            "status IN ('draft','review','accepted','held','rejected','finalized')", name="status"
        ),
        CheckConstraint("shift IN ('morning', 'evening')", name="valid_shift"),
        Index("ix_collection_drafts_scope_date", "organization_id", "branch_id", "business_date"),
        Index("ix_collection_drafts_farmer", "organization_id", "branch_id", "farmer_id"),
    )
    organization_id: Mapped[UUID] = mapped_column()
    branch_id: Mapped[UUID] = mapped_column()
    farmer_id: Mapped[UUID] = mapped_column()
    business_date: Mapped[date] = mapped_column(Date)
    shift: Mapped[str] = mapped_column(String(12))
    quantity_litres: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    quantity_kg: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    unit: Mapped[str] = mapped_column(String(2), server_default=text("'L'"))
    milk_type: Mapped[str] = mapped_column(String(8), server_default=text("'cow'"))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))
    operator_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), index=True
    )
    shift_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("collection_shift_runs.id", ondelete="RESTRICT"), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def quantity(self):
        return self.quantity_kg if self.unit == "kg" else self.quantity_litres

    @property
    def receipt_number(self):
        return "MC" + self.id.hex.upper()


class CollectionShiftRun(Entity, db.Model):
    __tablename__ = "collection_shift_runs"
    __table_args__ = (UniqueConstraint("branch_shift_id", "business_date"),)
    branch_shift_id: Mapped[UUID] = mapped_column(
        ForeignKey("branch_shifts.id", ondelete="RESTRICT"), index=True
    )
    business_date: Mapped[date] = mapped_column(Date)
    opened_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )


class CollectionCorrection(Entity, db.Model):
    __tablename__ = "collection_correction_requests"
    __table_args__ = (
        CheckConstraint("kind IN ('correction','cancellation')", name="kind"),
        UniqueConstraint("collection_id", "kind"),
    )
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_drafts.id", ondelete="RESTRICT"), index=True
    )
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str] = mapped_column(String(240))
