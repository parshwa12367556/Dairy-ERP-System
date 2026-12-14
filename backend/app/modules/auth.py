from datetime import datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity
from app.extensions import db


class Account(Entity, db.Model):
    __tablename__ = "auth_accounts"
    __table_args__ = (
        UniqueConstraint("organization_id", "login_id"),
        UniqueConstraint("organization_id", "id", name="uq_auth_accounts_org_id"),
        CheckConstraint("role_code ~ '^R(0[1-9]|1[0-9]|2[01])$'", name="role_code"),
        CheckConstraint("failed_attempts >= 0", name="nonnegative_failed_attempts"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    login_id: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role_code: Mapped[str] = mapped_column(String(3))
    active: Mapped[bool] = mapped_column(server_default=text("false"))
    failed_attempts: Mapped[int] = mapped_column(server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_ciphertext: Mapped[str | None] = mapped_column(String(512))
    last_totp_step: Mapped[int | None]
    phone_verified: Mapped[bool] = mapped_column(server_default=text("false"))
    temporary_password: Mapped[bool] = mapped_column(server_default=text("false"))
    phone_ciphertext: Mapped[str | None] = mapped_column(String(512))


class AuthSession(Entity, db.Model):
    __tablename__ = "auth_sessions"

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), index=True
    )
    refresh_digest: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_digest: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mfa_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fresh_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UsedRefresh(Entity, db.Model):
    __tablename__ = "auth_used_refresh"

    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_sessions.id", ondelete="CASCADE"), index=True
    )
    refresh_digest: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_digest: Mapped[str] = mapped_column(String(64))


class AuthChallenge(Entity, db.Model):
    __tablename__ = "auth_challenges"

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(32))
    secret_hash: Mapped[str] = mapped_column(String(64), unique=True)
    delivery_ciphertext: Mapped[str | None] = mapped_column(String(1024))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthThrottle(db.Model):
    __tablename__ = "auth_throttles"

    bucket: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class SecurityAudit(Entity, db.Model):
    __tablename__ = "security_audit"
    __table_args__: ClassVar[dict[str, bool]] = {"implicit_returning": False}

    actor_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="RESTRICT"), index=True
    )
    action: Mapped[str] = mapped_column(String(80))
    resource_type: Mapped[str | None] = mapped_column(String(32))
    resource_id: Mapped[UUID | None] = mapped_column(index=True)
    request_id: Mapped[str] = mapped_column(String(64))
