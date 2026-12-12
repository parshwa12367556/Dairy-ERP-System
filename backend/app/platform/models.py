from uuid import UUID

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity
from app.extensions import db


class IdempotencyRecord(Entity, db.Model):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "namespace",
            "operation_key",
            name="uq_idempotency_records_organization_id",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    namespace: Mapped[str] = mapped_column(String(96))
    operation_key: Mapped[str] = mapped_column(String(160))
    payload_digest: Mapped[str] = mapped_column(String(64))
    outcome_reference: Mapped[str | None] = mapped_column(String(160))
