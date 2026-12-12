from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Sequence,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class Farmer(Entity, Versioned, db.Model):
    __tablename__ = "farmers"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_farmers_organization_id"),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "account_id"],
            ["auth_accounts.organization_id", "auth_accounts.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("account_id"),
        UniqueConstraint("organization_id", "duplicate_key"),
        CheckConstraint("status IN ('pending', 'verified', 'active', 'inactive')", name="status"),
        CheckConstraint("active = (status = 'active')", name="active_status"),
        Index("ix_farmers_organization_branch", "organization_id", "branch_id"),
    )
    organization_id: Mapped[UUID] = mapped_column()
    branch_id: Mapped[UUID] = mapped_column()
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(server_default=text("false"))

    account_id: Mapped[UUID | None] = mapped_column()
    registered_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    verified_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT")
    )
    verification_reference: Mapped[str | None] = mapped_column(String(160))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    registration_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))
    address: Mapped[str | None] = mapped_column(String(240))
    village: Mapped[str | None] = mapped_column(String(120))
    taluka: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    cow: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    buffalo: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    alternative_phone_ciphertext: Mapped[str | None] = mapped_column(String(512))
    bank_ciphertext: Mapped[str | None] = mapped_column(String(2048))
    bank_last4: Mapped[str | None] = mapped_column(String(4))
    duplicate_key: Mapped[str | None] = mapped_column(String(64))


farmer_number = Sequence("farmer_number")


class FarmerChangeRequest(Entity, db.Model):
    __tablename__ = "farmer_change_requests"
    __table_args__ = (
        CheckConstraint("kind IN ('transfer', 'bank')", name="kind"),
        Index(
            "uq_pending_farmer_change",
            "farmer_id",
            "kind",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )
    farmer_id: Mapped[UUID] = mapped_column(
        ForeignKey("farmers.id", ondelete="RESTRICT"), index=True
    )
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))
    target_branch_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("branches.id", ondelete="RESTRICT")
    )
    protected_payload: Mapped[str | None] = mapped_column(String(2048))
    context: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
