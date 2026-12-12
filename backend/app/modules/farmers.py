from uuid import UUID

from sqlalchemy import ForeignKeyConstraint, Index, String, UniqueConstraint, text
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
        Index("ix_farmers_organization_branch", "organization_id", "branch_id"),
    )
    organization_id: Mapped[UUID] = mapped_column()
    branch_id: Mapped[UUID] = mapped_column()
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(server_default=text("false"))
