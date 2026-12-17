from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity
from app.extensions import db


class SourceBatch(Entity, db.Model):
    __tablename__ = "source_batches"
    __table_args__ = (
        CheckConstraint("(collection_id IS NULL) <> (item_id IS NULL)", name="origin"),
        CheckConstraint("state IN ('released','held','rejected')", name="state"),
        CheckConstraint(
            "expires_on IS NULL OR manufactured_on IS NULL OR expires_on >= manufactured_on",
            name="dates",
        ),
    )
    collection_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("collection_drafts.id", ondelete="RESTRICT"), unique=True
    )
    item_id: Mapped[UUID | None] = mapped_column(ForeignKey("stock_items.id"), index=True)
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    lot_code: Mapped[str | None] = mapped_column(String(80))
    manufactured_on: Mapped[date | None]
    expires_on: Mapped[date | None]
    state: Mapped[str] = mapped_column(String(12), server_default=text("'released'"))


class RawMilkMovement(Entity, db.Model):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint(
            "(position_id IS NULL AND direction IS NULL) OR "
            "(position_id IS NOT NULL AND direction IN ('in','out') AND direction IS NOT NULL)",
            name="position_direction",
        ),
        Index(
            "uq_manufacturing_controlled_withdrawal",
            "position_id",
            "reference",
            unique=True,
            postgresql_where=text(
                "direction='out' AND reference ~ '^(wastage|adjustment|purchase-return):'"
            ),
        ),
        Index(
            "uq_intake_movement_batch",
            "batch_id",
            unique=True,
            postgresql_where=text("position_id IS NULL"),
        ),
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id", ondelete="RESTRICT"))
    position_id: Mapped[UUID | None] = mapped_column(ForeignKey("stock_positions.id"), index=True)
    direction: Mapped[str | None] = mapped_column(String(3))
    reference: Mapped[str | None] = mapped_column(String(80))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    unit: Mapped[str] = mapped_column(String(12))


class FarmerPayable(Entity, db.Model):
    __tablename__ = "farmer_payables"
    __table_args__ = (CheckConstraint("amount >= 0", name="amount"),)
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_drafts.id", ondelete="RESTRICT"), unique=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))


class JournalEntry(Entity, db.Model):
    __tablename__ = "journal_entries"
    __table_args__ = (CheckConstraint("debit = credit AND debit >= 0", name="balanced"),)
    payable_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("farmer_payables.id", ondelete="RESTRICT"), unique=True
    )
    organization_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("branches.id", ondelete="RESTRICT"), index=True
    )
    payment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("payment_requests.id", ondelete="RESTRICT"), unique=True
    )
    reversal_of_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("journal_entries.id", ondelete="RESTRICT"), unique=True
    )
    period_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("accounting_periods.id", ondelete="RESTRICT")
    )
    source_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    debit_account: Mapped[str] = mapped_column(String(40))
    credit_account: Mapped[str] = mapped_column(String(40))
    debit: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    credit: Mapped[Decimal] = mapped_column(Numeric(19, 4))


class IntakeOutbox(Entity, db.Model):
    __tablename__ = "outbox_events"
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_drafts.id", ondelete="RESTRICT"), unique=True
    )
    event_type: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSONB)
