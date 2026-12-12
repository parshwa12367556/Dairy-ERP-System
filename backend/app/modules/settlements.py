from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class FarmerSettlement(Entity, Versioned, db.Model):
    __tablename__ = "farmer_settlements"
    __table_args__ = (
        CheckConstraint(
            "status IN ('prepared','submitted','first_approved','second_authorized','rejected',"
            "'execution_authorized','processing','reconciliation_required','failed','posted')",
            name="status",
        ),
        CheckConstraint("period_start < cycle_date", name="period"),
        CheckConstraint(
            "amount > 0 AND opening >= 0 AND earnings >= 0 AND amount = opening + earnings",
            name="amount",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="RESTRICT"), index=True
    )
    farmer_id: Mapped[UUID] = mapped_column(
        ForeignKey("farmers.id", ondelete="RESTRICT"), index=True
    )
    preparer_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    first_approver_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    cycle_date: Mapped[date]
    period_start: Mapped[date]
    status: Mapped[str] = mapped_column(String(32))
    opening: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    earnings: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    first_digest: Mapped[str | None] = mapped_column(String(64))
    first_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SettlementAllocation(Entity, db.Model):
    __tablename__ = "settlement_allocations"
    __table_args__ = (
        UniqueConstraint("settlement_id", "payable_id"),
        Index(
            "uq_reserved_settlement_payable",
            "payable_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        CheckConstraint(
            "amount >= 0 AND (released_at IS NULL OR paid_at IS NULL)", name="amount_state"
        ),
    )
    settlement_id: Mapped[UUID] = mapped_column(
        ForeignKey("farmer_settlements.id", ondelete="RESTRICT"), index=True
    )
    payable_id: Mapped[UUID] = mapped_column(
        ForeignKey("farmer_payables.id", ondelete="RESTRICT"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SettlementDutyGrant(db.Model):
    __tablename__ = "settlement_duty_grants"
    __table_args__ = (CheckConstraint("duty IN ('first','second','reverse')", name="duty"),)
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), primary_key=True
    )
    duty: Mapped[str] = mapped_column(String(10), primary_key=True)


class PaymentRequest(Entity, Versioned, db.Model):
    __tablename__ = "payment_requests"
    __table_args__ = (
        CheckConstraint("amount > 0 AND currency = 'INR'", name="terms"),
        CheckConstraint(
            "status IN ('pending_second','second_authorized','processing',"
            "'reconciliation_required','failed','posted')",
            name="status",
        ),
    )
    settlement_id: Mapped[UUID] = mapped_column(
        ForeignKey("farmer_settlements.id", ondelete="RESTRICT"), unique=True
    )
    beneficiary_id: Mapped[UUID] = mapped_column(ForeignKey("farmers.id", ondelete="RESTRICT"))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    second_authorizer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    second_digest: Mapped[str | None] = mapped_column(String(64))
    second_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentExecutionIntent(Entity, db.Model):
    __tablename__ = "payment_execution_intents"
    __table_args__ = (
        UniqueConstraint("payment_id", "ordinal"),
        UniqueConstraint("payment_id", "idempotency_key"),
    )
    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_requests.id", ondelete="RESTRICT"), index=True
    )
    executor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    digest: Mapped[str] = mapped_column(String(64))
    ordinal: Mapped[int]
    idempotency_key: Mapped[str] = mapped_column(String(160))
    scenario: Mapped[str] = mapped_column(String(20))


class PaymentAttempt(Entity, db.Model):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('authorized','pending','uncertain','failed','verified')", name="status"
        ),
    )
    intent_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_execution_intents.id", ondelete="RESTRICT"), unique=True
    )
    provider_request: Mapped[str] = mapped_column(String(72), unique=True)
    status: Mapped[str] = mapped_column(String(16))


class PaymentProviderEvent(Entity, db.Model):
    __tablename__ = "payment_provider_events"
    attempt_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_attempts.id", ondelete="RESTRICT"), index=True
    )
    event_key: Mapped[str] = mapped_column(String(96), unique=True)
    evidence: Mapped[dict] = mapped_column(JSONB)
    matches: Mapped[bool]
