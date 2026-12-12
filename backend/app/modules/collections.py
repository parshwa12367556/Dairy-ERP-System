from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, ForeignKeyConstraint, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class CollectionDraft(Entity, Versioned, db.Model):
    __tablename__ = "collection_drafts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "farmer_id"],
            ["farmers.organization_id", "farmers.branch_id", "farmers.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity_litres > 0", name="positive_quantity"),
        CheckConstraint("shift IN ('morning', 'evening')", name="valid_shift"),
        Index("ix_collection_drafts_scope_date", "organization_id", "branch_id", "business_date"),
        Index("ix_collection_drafts_farmer", "organization_id", "branch_id", "farmer_id"),
    )
    organization_id: Mapped[UUID] = mapped_column()
    branch_id: Mapped[UUID] = mapped_column()
    farmer_id: Mapped[UUID] = mapped_column()
    business_date: Mapped[date] = mapped_column(Date)
    shift: Mapped[str] = mapped_column(String(12))
    quantity_litres: Mapped[Decimal] = mapped_column(Numeric(19, 6))
