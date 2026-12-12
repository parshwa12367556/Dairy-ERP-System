from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity
from app.extensions import db


class ScopeAssignment(Entity, db.Model):
    __tablename__ = "auth_scope_assignments"
    __table_args__ = (
        UniqueConstraint("account_id", "scope_code", "resource_id"),
        CheckConstraint(
            "scope_code IN ('L01', 'L02', 'L03', 'L04', 'L05', 'L06', 'L07', 'L08', 'L09', 'L10', 'L11', 'L12')",
            name="valid_scope",
        ),
    )
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), index=True
    )
    scope_code: Mapped[str] = mapped_column(String(3))
    resource_id: Mapped[UUID] = mapped_column(index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PermissionSnapshot(db.Model):
    __tablename__ = "permission_snapshots"

    role_code: Mapped[str] = mapped_column(String(3), primary_key=True)
    module_code: Mapped[str] = mapped_column(String(3), primary_key=True)
    allowed: Mapped[str] = mapped_column(String(100))
