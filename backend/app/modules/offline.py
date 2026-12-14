from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity
from app.extensions import db


class OfflineDevice(Entity, db.Model):
    __tablename__ = "offline_devices"
    __table_args__ = (
        UniqueConstraint("public_key"),
        UniqueConstraint("branch_id", "identifier"),
    )
    branch_id: Mapped[UUID] = mapped_column(ForeignKey("branches.id"), index=True)
    operator_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"), index=True)
    registered_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    identifier: Mapped[str] = mapped_column(String(80))
    public_key: Mapped[str] = mapped_column(String(44))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OfflineGrant(Entity, db.Model):
    __tablename__ = "offline_grants"
    __table_args__ = (
        CheckConstraint("operation = 'milk.collection.create'", name="operation"),
        CheckConstraint("expires_at > created_at", name="expiry"),
    )
    device_id: Mapped[UUID] = mapped_column(ForeignKey("offline_devices.id"), index=True)
    issued_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    operation: Mapped[str] = mapped_column(String(40))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OfflineReplay(Entity, db.Model):
    __tablename__ = "offline_replays"
    __table_args__ = (
        UniqueConstraint("device_id", "operation_id"),
        CheckConstraint(
            "(status = 'accepted' AND collection_id IS NOT NULL AND conflict_code IS NULL) OR "
            "(status = 'conflict' AND collection_id IS NULL AND conflict_code IS NOT NULL)",
            name="outcome",
        ),
    )
    device_id: Mapped[UUID] = mapped_column(ForeignKey("offline_devices.id"), index=True)
    grant_id: Mapped[UUID] = mapped_column(ForeignKey("offline_grants.id"))
    collection_id: Mapped[UUID | None] = mapped_column(ForeignKey("collection_drafts.id"))
    operator_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    operation_id: Mapped[UUID]
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12))
    conflict_code: Mapped[int | None]
