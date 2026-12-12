from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity
from app.extensions import db


class LedgerAccount(Entity, db.Model):
    __tablename__ = "ledger_accounts"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(16))


class AccountingPeriod(Entity, db.Model):
    __tablename__ = "accounting_periods"
    __table_args__ = (
        UniqueConstraint("organization_id", "start_date"),
        CheckConstraint("end_date > start_date", name="period"),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    start_date: Mapped[date]
    end_date: Mapped[date]
    closed: Mapped[bool]


class JournalLine(Entity, db.Model):
    __tablename__ = "journal_lines"
    __table_args__ = (
        UniqueConstraint("journal_id", "side"),
        CheckConstraint("side IN ('debit','credit') AND amount >= 0", name="side_amount"),
    )
    journal_id: Mapped[UUID] = mapped_column(
        ForeignKey("journal_entries.id", ondelete="RESTRICT"), index=True
    )
    side: Mapped[str] = mapped_column(String(6))
    account_code: Mapped[str] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))


class JournalReversalRequest(Entity, db.Model):
    __tablename__ = "journal_reversal_requests"
    journal_id: Mapped[UUID] = mapped_column(
        ForeignKey("journal_entries.id", ondelete="RESTRICT"), unique=True
    )
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    reviewer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    reason: Mapped[str] = mapped_column(String(240))
