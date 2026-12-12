from uuid import UUID

from sqlalchemy import ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class Facility(Entity, Versioned, db.Model):
    __tablename__ = "facilities"
    __table_args__ = (UniqueConstraint("branch_id", "code"),)
    branch_id: Mapped[UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="RESTRICT"), index=True
    )
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
