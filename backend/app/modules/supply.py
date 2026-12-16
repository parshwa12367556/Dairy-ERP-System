from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db


class OrganizationRecord(Entity):
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)


class ItemCategory(OrganizationRecord, db.Model):
    __tablename__ = "item_categories"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))


class StockUnit(OrganizationRecord, db.Model):
    __tablename__ = "stock_units"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    code: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(80))


class StockItem(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "stock_items"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        CheckConstraint("kind IN ('packaging','consumable','spare','finished')", name="kind"),
        CheckConstraint("minimum >= 0", name="minimum"),
    )
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    category_id: Mapped[UUID] = mapped_column(ForeignKey("item_categories.id"))
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("stock_units.id"))
    kind: Mapped[str] = mapped_column(String(16))
    minimum: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))


class Warehouse(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "warehouses"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"), index=True)


class StorageLocation(Entity, db.Model):
    __tablename__ = "storage_locations"
    __table_args__ = (UniqueConstraint("warehouse_id", "code"),)
    warehouse_id: Mapped[UUID] = mapped_column(ForeignKey("warehouses.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))


class StockPosition(Entity, Versioned, db.Model):
    __tablename__ = "stock_positions"
    __table_args__ = (
        UniqueConstraint("location_id", "batch_id"),
        CheckConstraint("on_hand >= reserved AND reserved >= 0", name="available"),
    )
    location_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"), index=True)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"), index=True)
    on_hand: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))
    reserved: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))


class StockReservation(Entity, Versioned, db.Model):
    __tablename__ = "stock_reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("status IN ('reserved','released','issued')", name="status"),
    )
    position_id: Mapped[UUID] = mapped_column(ForeignKey("stock_positions.id"), index=True)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'reserved'"))


class StockAdjustment(Entity, Versioned, db.Model):
    __tablename__ = "stock_adjustments"
    __table_args__ = (CheckConstraint("counted >= 0", name="counted"),)
    position_id: Mapped[UUID] = mapped_column(ForeignKey("stock_positions.id"), index=True)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    position_version: Mapped[int]
    counted: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    reason: Mapped[str] = mapped_column(String(240))


class Supplier(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "suppliers"
    sequence = db.Sequence("supplier_code_seq")
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        CheckConstraint("status IN ('pending','verified','active','inactive')", name="status"),
    )
    code: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(80))
    contact: Mapped[str] = mapped_column(String(24))
    address: Mapped[str] = mapped_column(String(240))
    registered_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    verified_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))
    bank_ciphertext: Mapped[str | None] = mapped_column(String(512))
    bank_reference: Mapped[str | None] = mapped_column(String(160))


class SupplierItem(Entity, db.Model):
    __tablename__ = "supplier_items"
    __table_args__ = (UniqueConstraint("supplier_id", "item_id"),)
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("stock_items.id"))


class PurchaseRequest(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "purchase_requisitions"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)
    branch_id: Mapped[UUID] = mapped_column(ForeignKey("branches.id"), index=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("stock_items.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    reason: Mapped[str] = mapped_column(String(240))


class SupplierQuotation(Entity, db.Model):
    __tablename__ = "supplier_quotations"
    __table_args__ = (
        UniqueConstraint("requisition_id", "supplier_id", "reference"),
        CheckConstraint("unit_price > 0", name="price"),
    )
    requisition_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_requisitions.id"), index=True)
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"))
    reference: Mapped[str] = mapped_column(String(80))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    valid_through: Mapped[date]


class PurchaseOrder(Entity, Versioned, db.Model):
    __tablename__ = "purchase_orders"
    __table_args__ = (CheckConstraint("accepted >= 0 AND accepted <= quantity", name="accepted"),)
    requisition_id: Mapped[UUID] = mapped_column(
        ForeignKey("purchase_requisitions.id"), unique=True
    )
    quotation_id: Mapped[UUID] = mapped_column(ForeignKey("supplier_quotations.id"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    accepted: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default=text("0"))


class GoodsReceipt(Entity, Versioned, db.Model):
    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("order_id", "reference"),
        CheckConstraint("received > 0", name="received"),
        CheckConstraint("accepted >= 0 AND held >= 0 AND rejected >= 0", name="disposition"),
        CheckConstraint("accepted + held + rejected = received", name="reconciled"),
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("storage_locations.id"))
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"), unique=True)
    received_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    reference: Mapped[str] = mapped_column(String(80))
    evidence: Mapped[str] = mapped_column(String(240))
    received: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    accepted: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    held: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    rejected: Mapped[Decimal] = mapped_column(Numeric(19, 6))


class PurchaseInvoice(Entity, db.Model):
    __tablename__ = "purchase_invoices"
    __table_args__ = (
        UniqueConstraint("supplier_id", "reference"),
        CheckConstraint("amount > 0", name="amount"),
    )
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("goods_receipts.id"), unique=True)
    reference: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    due_date: Mapped[date | None] = mapped_column()


class SupplierPayable(Entity, db.Model):
    __tablename__ = "supplier_payables"
    __table_args__ = (
        UniqueConstraint("invoice_id"),
        CheckConstraint(
            "amount >= 0 AND paid_amount >= 0 AND paid_amount <= amount",
            name="supplier_payable_amount",
        ),
    )
    invoice_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_invoices.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), server_default=text("0")
    )


class SupplyOutbox(OrganizationRecord, db.Model):
    __tablename__ = "supply_outbox_events"
    __table_args__ = (UniqueConstraint("event_type", "resource_id"), {"implicit_returning": False})
    event_type: Mapped[str] = mapped_column(String(60))
    resource_id: Mapped[UUID]
    payload: Mapped[dict] = mapped_column(JSONB)


class StockWastage(Entity, db.Model):
    __tablename__ = "stock_wastage"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="wastage_quantity"),
        CheckConstraint("kind IN ('damage','wastage','expiry')", name="wastage_kind"),
    )
    position_id: Mapped[UUID] = mapped_column(ForeignKey("stock_positions.id"), index=True)
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    kind: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str] = mapped_column(String(240))


class PurchaseReturn(Entity, db.Model):
    __tablename__ = "purchase_returns"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="purchase_return_quantity"),
        UniqueConstraint("receipt_id", "reference"),
    )
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("goods_receipts.id"), index=True)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    reference: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(240))
