import re
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from flask import Blueprint, abort, current_app, g, jsonify
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.supply_common import synthetic
from app.core.auth_lifecycle import audit, authenticated
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.branches import Branch
from app.modules.chilling import Facility
from app.modules.distribution import SalesAllocation
from app.modules.intake_ledger import RawMilkMovement, SourceBatch
from app.modules.manufacturing import ProductionInput
from app.modules.supply import (
    GoodsReceipt,
    ItemCategory,
    PurchaseInvoice,
    PurchaseOrder,
    PurchaseRequest,
    PurchaseReturn,
    StockAdjustment,
    StockItem,
    StockPosition,
    StockReservation,
    StockUnit,
    StockWastage,
    StorageLocation,
    Supplier,
    SupplierItem,
    SupplierPayable,
    SupplierQuotation,
    SupplyOutbox,
    Warehouse,
)

inventory = Blueprint("inventory", __name__, url_prefix="/api/v1/inventory")
suppliers = Blueprint("suppliers", __name__, url_prefix="/api/v1/suppliers")
procurement = Blueprint("procurement", __name__, url_prefix="/api/v1/procurement")


def response(data, code=200, entity=None):
    output = jsonify(data=data, request_id=g.request_id)
    if entity is not None:
        output.set_etag(str(entity.version))
    return output, code


def decimal_value(value, *, positive=False):
    if not isinstance(value, str) or not re.fullmatch(r"-?\d{1,13}(\.\d{1,6})?", value):
        abort(422)
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        abort(422)
    if not amount.is_finite() or positive and amount <= 0:
        abort(422)
    return amount


def assigned(actor, scope, resource_id):
    return bool(
        db.session.scalar(
            select(ScopeAssignment.id).where(
                ScopeAssignment.account_id == actor.id,
                ScopeAssignment.scope_code == scope,
                ScopeAssignment.resource_id == resource_id,
                ScopeAssignment.revoked_at.is_(None),
            )
        )
    )


def require_module(actor, module, category):
    synthetic(actor)
    if actor.role_code == "R01" and not assigned(actor, "L02", actor.organization_id):
        abort(403)
    grants = current_app.extensions["access_policy"].grants
    if category not in grants.get((actor.role_code, module), ()):
        abort(403)


def require_procurement_branch(actor, branch_id):
    branch = db.session.get(Branch, branch_id)
    if branch is None or branch.organization_id != actor.organization_id:
        abort(404)
    scope, key = ("L03", branch.id) if actor.role_code == "R03" else ("L02", branch.organization_id)
    if not assigned(actor, scope, key):
        abort(403)
    return branch


def require_receipt_scope(actor, receipt):
    order = db.session.get(PurchaseOrder, receipt.order_id)
    requisition = db.session.get(PurchaseRequest, order.requisition_id)
    require_procurement_branch(actor, requisition.branch_id)
    return order


def require_warehouse(actor, warehouse_id, category="read"):
    warehouse = db.session.scalar(
        select(Warehouse).where(
            Warehouse.id == warehouse_id,
            Warehouse.organization_id == actor.organization_id,
        )
    )
    if not warehouse:
        abort(404)
    require_module(actor, "M09", category)
    if actor.role_code != "R01" and not assigned(actor, "L12", warehouse.id):
        abort(403)
    return warehouse


def record(actor, action, kind, resource_id, subject=None):
    audit(
        actor.id,
        subject or actor.id,
        action,
        resource_type=kind,
        resource_id=resource_id,
    )


# Inventory reference data
@inventory.get("")
@authenticated()
def inventory_root(_session, actor):
    require_module(actor, "M09", "read")
    warehouses = db.session.scalars(
        select(Warehouse).where(Warehouse.organization_id == actor.organization_id).limit(100)
    )
    positions = db.session.scalars(
        select(StockPosition)
        .join(StorageLocation, StorageLocation.id == StockPosition.location_id)
        .join(Warehouse, Warehouse.id == StorageLocation.warehouse_id)
        .where(Warehouse.organization_id == actor.organization_id)
        .where(
            or_(
                actor.role_code == "R01",
                select(ScopeAssignment.id)
                .where(
                    ScopeAssignment.account_id == actor.id,
                    ScopeAssignment.scope_code == "L12",
                    ScopeAssignment.resource_id == Warehouse.id,
                    ScopeAssignment.revoked_at.is_(None),
                )
                .exists(),
            )
        )
        .limit(100)
    )
    return response(
        {
            "warehouses": [
                {
                    "id": str(row.id),
                    "code": row.code,
                    "name": row.name,
                    "facility_id": str(row.facility_id),
                }
                for row in warehouses
                if assigned(actor, "L12", row.id) or actor.role_code == "R01"
            ],
            "positions": [
                {
                    "id": str(row.id),
                    "location_id": str(row.location_id),
                    "batch_id": str(row.batch_id),
                    "on_hand": str(row.on_hand),
                    "reserved": str(row.reserved),
                    "available": str(row.on_hand - row.reserved),
                    "version": row.version,
                }
                for row in positions
            ],
        }
    )


@inventory.get("/items")
@authenticated()
def items(_session, actor):
    require_module(actor, "M09", "read")
    rows = db.session.scalars(
        select(StockItem).where(StockItem.organization_id == actor.organization_id).limit(100)
    )
    return response(
        [
            {
                "id": str(row.id),
                "code": row.code,
                "name": row.name,
                "category_id": str(row.category_id),
                "unit_id": str(row.unit_id),
                "kind": row.kind,
                "minimum": str(row.minimum),
                "version": row.version,
            }
            for row in rows
        ]
    )


@inventory.post("/items")
@authenticated(fresh=True)
def create_item(_session, actor):
    require_module(actor, "M09", "create")
    values = body(
        {"code", "name", "category_id", "unit_id", "kind", "minimum"},
        {"code", "name", "category_id", "unit_id", "kind"},
    )
    code = text_value(values["code"], 32)
    name = text_value(values["name"], 160)
    kind = values["kind"]
    if kind not in {"packaging", "consumable", "spare", "finished"}:
        abort(422)
    category = db.session.get(ItemCategory, typed_id(values["category_id"]))
    unit = db.session.get(StockUnit, typed_id(values["unit_id"]))
    if (
        not category
        or not unit
        or category.organization_id != actor.organization_id
        or unit.organization_id != actor.organization_id
    ):
        abort(404)
    item = StockItem(
        organization_id=actor.organization_id,
        code=code,
        name=name,
        category_id=category.id,
        unit_id=unit.id,
        kind=kind,
        minimum=decimal_value(values.get("minimum", "0"), positive=False),
    )
    db.session.add(item)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "inventory.item.create", "stock_item", item.id)
    db.session.commit()
    return response({"id": str(item.id), "code": item.code, "name": item.name}, 201, item)


@inventory.post("/warehouses")
@authenticated(fresh=True)
def create_warehouse(_session, actor):
    require_module(actor, "M09", "create")
    values = body({"code", "name", "facility_id"}, {"code", "name", "facility_id"})
    facility = db.session.get(Facility, typed_id(values["facility_id"]))
    branch = db.session.get(Branch, facility.branch_id) if facility else None
    if not branch or branch.organization_id != actor.organization_id or not facility.active:
        abort(404)
    warehouse = Warehouse(
        organization_id=actor.organization_id,
        code=text_value(values["code"], 32),
        name=text_value(values["name"], 160),
        facility_id=facility.id,
    )
    db.session.add(warehouse)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "inventory.warehouse.create", "warehouse", warehouse.id)
    db.session.commit()
    return response(
        {"id": str(warehouse.id), "code": warehouse.code, "name": warehouse.name}, 201, warehouse
    )


@inventory.post("/<uuid:warehouse_id>/locations")
@authenticated(fresh=True)
def create_location(_session, actor, warehouse_id):
    warehouse = require_warehouse(actor, warehouse_id, "create")
    values = body({"code", "name"}, {"code", "name"})
    location = StorageLocation(
        warehouse_id=warehouse.id,
        code=text_value(values["code"], 32),
        name=text_value(values["name"], 160),
    )
    db.session.add(location)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "inventory.location.create", "storage_location", location.id)
    db.session.commit()
    return response({"id": str(location.id), "code": location.code, "name": location.name}, 201)


@inventory.get("/categories")
@authenticated()
def category_list(_session, actor):
    require_module(actor, "M09", "read")
    rows = db.session.scalars(
        select(ItemCategory).where(ItemCategory.organization_id == actor.organization_id).limit(100)
    )
    return response([{"id": str(row.id), "code": row.code, "name": row.name} for row in rows])


@inventory.post("/categories")
@authenticated(fresh=True)
def category_create(_session, actor):
    require_module(actor, "M09", "create")
    values = body({"code", "name"}, {"code", "name"})
    row = ItemCategory(
        organization_id=actor.organization_id,
        code=text_value(values["code"], 32),
        name=text_value(values["name"], 160),
    )
    db.session.add(row)
    db.session.flush()
    record(actor, "inventory.category.create", "item_category", row.id)
    db.session.commit()
    return response({"id": str(row.id), "code": row.code, "name": row.name}, 201)


@inventory.get("/units")
@authenticated()
def unit_list(_session, actor):
    require_module(actor, "M09", "read")
    rows = db.session.scalars(
        select(StockUnit).where(StockUnit.organization_id == actor.organization_id).limit(100)
    )
    return response([{"id": str(row.id), "code": row.code, "name": row.name} for row in rows])


@inventory.post("/units")
@authenticated(fresh=True)
def unit_create(_session, actor):
    require_module(actor, "M09", "create")
    values = body({"code", "name"}, {"code", "name"})
    row = StockUnit(
        organization_id=actor.organization_id,
        code=text_value(values["code"], 12),
        name=text_value(values["name"], 80),
    )
    db.session.add(row)
    db.session.flush()
    record(actor, "inventory.unit.create", "stock_unit", row.id)
    db.session.commit()
    return response({"id": str(row.id), "code": row.code, "name": row.name}, 201)


@inventory.post("/receipts")
@authenticated(fresh=True)
def receive(_session, actor):
    require_module(actor, "M09", "create")
    values = body(
        {
            "location_id",
            "item_id",
            "lot_code",
            "quantity",
            "manufactured_on",
            "expires_on",
            "supplier_id",
        },
        {"location_id", "item_id", "lot_code", "quantity"},
    )
    location = db.session.get(StorageLocation, typed_id(values["location_id"]))
    if not location:
        abort(404)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "create")
    item = db.session.get(StockItem, typed_id(values["item_id"]))
    if not item or item.organization_id != actor.organization_id:
        abort(404)
    quantity = decimal_value(values["quantity"], positive=True)
    try:
        manufactured = (
            date.fromisoformat(values["manufactured_on"]) if "manufactured_on" in values else None
        )
        expires = date.fromisoformat(values["expires_on"]) if "expires_on" in values else None
    except (TypeError, ValueError):
        abort(422)
    if expires and manufactured and expires < manufactured:
        abort(422)
    supplier_id = typed_id(values["supplier_id"]) if values.get("supplier_id") else None
    if supplier_id:
        supplier = db.session.get(Supplier, supplier_id)
        if (
            not supplier
            or supplier.organization_id != actor.organization_id
            or supplier.status != "active"
        ):
            abort(409)
    unit = db.session.get(StockUnit, item.unit_id)
    batch = SourceBatch(
        collection_id=None,
        item_id=item.id,
        supplier_id=supplier_id,
        lot_code=text_value(values["lot_code"], 80),
        manufactured_on=manufactured,
        expires_on=expires,
        state="held" if item.kind == "finished" else "released",
    )
    position = db.session.scalar(
        select(StockPosition).where(
            StockPosition.location_id == location.id,
            StockPosition.batch_id == batch.id,
        )
    )
    db.session.add(batch)
    db.session.flush()
    position = db.session.scalar(
        select(StockPosition)
        .where(StockPosition.location_id == location.id, StockPosition.batch_id == batch.id)
        .with_for_update()
    )
    if position is None:
        position = StockPosition(
            location_id=location.id,
            batch_id=batch.id,
            on_hand=quantity,
            reserved=Decimal(0),
        )
        db.session.add(position)
    else:
        position.on_hand += quantity
    db.session.flush()
    movement = RawMilkMovement(
        batch_id=batch.id,
        position_id=position.id,
        direction="in",
        reference=uuid4().hex,
        quantity=quantity,
        unit=unit.code,
    )
    db.session.add(movement)
    outbox = SupplyOutbox(
        organization_id=actor.organization_id,
        event_type="inventory.receipt",
        resource_id=batch.id,
        payload={"batch_id": str(batch.id), "quantity": str(quantity)},
    )
    db.session.add(outbox)
    record(actor, "inventory.receipt", "stock_batch", batch.id)
    db.session.commit()
    return response(
        {"batch_id": str(batch.id), "position_id": str(position.id), "quantity": str(quantity)}, 201
    )


@inventory.get("/alerts")
@authenticated()
def inventory_alerts(_session, actor):
    require_module(actor, "M09", "read")
    low = []
    for item in db.session.scalars(
        select(StockItem).where(StockItem.organization_id == actor.organization_id)
    ):
        total = db.session.scalar(
            select(func.coalesce(func.sum(StockPosition.on_hand), 0))
            .join(StorageLocation, StorageLocation.id == StockPosition.location_id)
            .join(Warehouse, Warehouse.id == StorageLocation.warehouse_id)
            .join(SourceBatch, SourceBatch.id == StockPosition.batch_id)
            .where(
                Warehouse.organization_id == actor.organization_id,
                SourceBatch.item_id == item.id,
            )
        )
        if Decimal(str(total or 0)) < item.minimum:
            low.append(
                {
                    "item_id": str(item.id),
                    "code": item.code,
                    "name": item.name,
                    "minimum": str(item.minimum),
                    "balance": str(total),
                    "type": "low_stock",
                }
            )
    expiry = []
    today = date.today()
    for position in db.session.scalars(
        select(StockPosition).join(StorageLocation).join(Warehouse).join(SourceBatch)
    ):
        batch = db.session.get(SourceBatch, position.batch_id)
        if (
            batch.expires_on is not None
            and batch.expires_on >= today
            and (batch.expires_on - today).days <= 30
        ):
            expiry.append(
                {
                    "batch_id": str(batch.id),
                    "expires_on": batch.expires_on.isoformat(),
                    "on_hand": str(position.on_hand),
                    "type": "expiry",
                }
            )
    return response({"low_stock": low, "expiry": expiry})


@inventory.get("/movements")
@authenticated()
def movement_history(_session, actor):
    require_module(actor, "M09", "read")
    rows = db.session.scalars(
        select(RawMilkMovement)
        .join(StockPosition, StockPosition.id == RawMilkMovement.position_id)
        .join(StorageLocation, StorageLocation.id == StockPosition.location_id)
        .join(Warehouse, Warehouse.id == StorageLocation.warehouse_id)
        .where(Warehouse.organization_id == actor.organization_id)
        .order_by(RawMilkMovement.created_at.desc())
        .limit(100)
    )
    return response(
        [
            {
                "id": str(row.id),
                "batch_id": str(row.batch_id),
                "position_id": str(row.position_id) if row.position_id else None,
                "direction": row.direction,
                "reference": row.reference,
                "quantity": str(row.quantity),
                "unit": row.unit,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    )


@inventory.post("/wastage")
@authenticated(fresh=True)
def record_wastage(_session, actor):
    require_module(actor, "M09", "create")
    values = body(
        {"position_id", "quantity", "kind", "reason"}, {"position_id", "quantity", "kind", "reason"}
    )
    kind = values["kind"]
    if kind not in {"damage", "wastage", "expiry"}:
        abort(422)
    position = db.session.scalar(
        select(StockPosition)
        .where(StockPosition.id == typed_id(values["position_id"]))
        .with_for_update()
    )
    if not position:
        abort(404)
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "create")
    quantity = decimal_value(values["quantity"], positive=True)
    if quantity > position.on_hand - position.reserved:
        abort(409, description="Wastage exceeds eligible stock")
    position.on_hand -= quantity
    row = StockWastage(
        position_id=position.id,
        recorded_by=actor.id,
        quantity=quantity,
        kind=kind,
        reason=text_value(values["reason"], 240),
    )
    db.session.add(row)
    db.session.flush()
    batch = db.session.get(SourceBatch, position.batch_id)
    item = db.session.get(StockItem, batch.item_id) if batch.item_id else None
    unit = db.session.get(StockUnit, item.unit_id) if item else None
    db.session.add(
        RawMilkMovement(
            batch_id=batch.id,
            position_id=position.id,
            direction="out",
            reference=f"wastage:{row.id}",
            quantity=quantity,
            unit=unit.code if unit else "EA",
        )
    )
    record(actor, "inventory.wastage.record", "stock_wastage", row.id)
    db.session.commit()
    return response({"id": str(row.id), "quantity": str(quantity), "kind": kind}, 201)


@inventory.post("/wastage/<uuid:id>/approve")
@authenticated(fresh=True)
def approve_wastage(_session, actor, id):
    require_module(actor, "M09", "approve")
    row = db.session.scalar(select(StockWastage).where(StockWastage.id == id).with_for_update())
    if not row:
        abort(404)
    if row.approved_by is not None:
        abort(409)
    if row.recorded_by == actor.id:
        abort(403)
    position = db.session.scalar(
        select(StockPosition).where(StockPosition.id == row.position_id).with_for_update()
    )
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "approve")
    row.approved_by = actor.id
    record(actor, "inventory.wastage.approve", "stock_wastage", row.id)
    db.session.commit()
    return response({"id": str(row.id), "status": "approved"})


@inventory.post("/reservations")
@authenticated(fresh=True)
def reserve(_session, actor):
    require_module(actor, "M09", "create")
    values = body({"position_id", "quantity"}, {"position_id", "quantity"})
    position = db.session.scalar(
        select(StockPosition)
        .where(StockPosition.id == typed_id(values["position_id"]))
        .with_for_update()
    )
    if not position:
        abort(404)
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "create")
    batch = db.session.get(SourceBatch, position.batch_id)
    if batch.state != "released":
        abort(409, description="Batch is not released")
    if batch.expires_on is not None and batch.expires_on < date.today():
        abort(409, description="Batch is expired")
    quantity = decimal_value(values["quantity"], positive=True)
    if quantity > position.on_hand - position.reserved:
        abort(409, description="Insufficient eligible stock")
    reservation = StockReservation(
        position_id=position.id,
        requested_by=actor.id,
        quantity=quantity,
        status="reserved",
    )
    position.reserved += quantity
    db.session.add(reservation)
    record(actor, "inventory.reserve", "stock_reservation", reservation.id)
    db.session.commit()
    return response(
        {"id": str(reservation.id), "quantity": str(quantity), "status": "reserved"},
        201,
        reservation,
    )


@inventory.post("/reservations/fefo")
@authenticated(fresh=True)
def reserve_fefo(_session, actor):
    require_module(actor, "M09", "create")
    values = body({"warehouse_id", "item_id", "quantity"}, {"warehouse_id", "item_id", "quantity"})
    warehouse = require_warehouse(actor, typed_id(values["warehouse_id"]), "create")
    item = db.session.get(StockItem, typed_id(values["item_id"]))
    if not item or item.organization_id != actor.organization_id:
        abort(404)
    quantity = decimal_value(values["quantity"], positive=True)
    remaining = quantity
    reservations = []
    positions = db.session.scalars(
        select(StockPosition)
        .join(StorageLocation, StorageLocation.id == StockPosition.location_id)
        .join(SourceBatch, SourceBatch.id == StockPosition.batch_id)
        .where(
            StorageLocation.warehouse_id == warehouse.id,
            SourceBatch.item_id == item.id,
            SourceBatch.state == "released",
            or_(SourceBatch.expires_on.is_(None), SourceBatch.expires_on >= date.today()),
        )
        .order_by(SourceBatch.expires_on.asc().nulls_last(), StockPosition.id)
        .with_for_update(of=StockPosition)
    )
    for position in positions:
        if remaining <= 0:
            break
        eligible = position.on_hand - position.reserved
        if eligible <= 0:
            continue
        allocated = min(remaining, eligible)
        position.reserved += allocated
        remaining -= allocated
        reservation = StockReservation(
            position_id=position.id,
            requested_by=actor.id,
            quantity=allocated,
            status="reserved",
        )
        db.session.add(reservation)
        reservations.append(reservation)
    if remaining > 0:
        db.session.rollback()
        abort(409, description="Insufficient eligible FEFO stock")
    for reservation in reservations:
        record(actor, "inventory.reserve.fefo", "stock_reservation", reservation.id)
    db.session.commit()
    return response(
        [
            {"id": str(row.id), "position_id": str(row.position_id), "quantity": str(row.quantity)}
            for row in reservations
        ],
        201,
    )


@inventory.post("/reservations/<uuid:id>/cancel")
@authenticated(fresh=True)
def cancel_reservation(_session, actor, id):
    reservation = db.session.scalar(
        select(StockReservation).where(StockReservation.id == id).with_for_update()
    )
    if not reservation:
        abort(404)
    if db.session.scalar(
        select(SalesAllocation.id).where(SalesAllocation.reservation_id == reservation.id)
    ):
        abort(409, description="This reservation is controlled by a sales order")
    if db.session.scalar(
        select(ProductionInput.id).where(ProductionInput.reservation_id == reservation.id)
    ):
        abort(409, description="This reservation is controlled by a production order")
    position = db.session.scalar(
        select(StockPosition).where(StockPosition.id == reservation.position_id).with_for_update()
    )
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "update")
    if reservation.status != "reserved":
        abort(409)
    position.reserved -= reservation.quantity
    reservation.status = "released"
    record(actor, "inventory.reservation.cancel", "stock_reservation", reservation.id)
    db.session.commit()
    return response({"id": str(reservation.id), "status": "released"}, entity=reservation)


@inventory.post("/reservations/<uuid:id>/issue")
@authenticated(fresh=True)
def issue_reservation(_session, actor, id):
    reservation = db.session.scalar(
        select(StockReservation).where(StockReservation.id == id).with_for_update()
    )
    if not reservation:
        abort(404)
    if db.session.scalar(
        select(SalesAllocation.id).where(SalesAllocation.reservation_id == reservation.id)
    ):
        abort(409, description="This reservation is controlled by a sales order")
    if db.session.scalar(
        select(ProductionInput.id).where(ProductionInput.reservation_id == reservation.id)
    ):
        abort(409, description="This reservation is controlled by a production order")
    position = db.session.scalar(
        select(StockPosition).where(StockPosition.id == reservation.position_id).with_for_update()
    )
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "update")
    batch = db.session.get(SourceBatch, position.batch_id)
    if reservation.status != "reserved":
        abort(409)
    if (
        batch.state != "released"
        or batch.expires_on is not None
        and batch.expires_on < date.today()
    ):
        abort(409, description="Batch is held or expired")
    position.reserved -= reservation.quantity
    position.on_hand -= reservation.quantity
    reservation.status = "issued"
    item = db.session.get(StockItem, batch.item_id)
    unit = db.session.get(StockUnit, item.unit_id) if item else None
    movement = RawMilkMovement(
        batch_id=batch.id,
        position_id=position.id,
        direction="out",
        reference=str(reservation.id),
        quantity=reservation.quantity,
        unit=unit.code if unit else "EA",
    )
    db.session.add(movement)
    record(actor, "inventory.issue", "stock_reservation", reservation.id)
    db.session.commit()
    return response({"id": str(reservation.id), "status": "issued"}, entity=reservation)


@inventory.post("/issues")
@authenticated(fresh=True)
def direct_issue(_session, actor):
    require_module(actor, "M09", "update")
    values = body(
        {"position_id", "quantity", "reference"},
        {"position_id", "quantity", "reference"},
    )
    position = db.session.scalar(
        select(StockPosition)
        .where(StockPosition.id == typed_id(values["position_id"]))
        .with_for_update()
    )
    if not position:
        abort(404)
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "update")
    batch = db.session.get(SourceBatch, position.batch_id)
    if (
        batch.state != "released"
        or batch.expires_on is not None
        and batch.expires_on < date.today()
    ):
        abort(409, description="Batch is held or expired")
    quantity = decimal_value(values["quantity"], positive=True)
    if quantity > position.on_hand - position.reserved:
        abort(409, description="Insufficient eligible stock")
    position.on_hand -= quantity
    item = db.session.get(StockItem, batch.item_id)
    unit = db.session.get(StockUnit, item.unit_id) if item else None
    movement = RawMilkMovement(
        batch_id=batch.id,
        position_id=position.id,
        direction="out",
        reference=text_value(values["reference"], 80),
        quantity=quantity,
        unit=unit.code if unit else "EA",
    )
    db.session.add(movement)
    record(actor, "inventory.issue.direct", "stock_position", position.id)
    db.session.commit()
    return response(
        {
            "position_id": str(position.id),
            "batch_id": str(batch.id),
            "quantity": str(quantity),
        },
        201,
    )


@inventory.post("/transfers")
@authenticated(fresh=True)
def transfer(_session, actor):
    require_module(actor, "M09", "create")
    values = body(
        {"source_location_id", "destination_location_id", "batch_id", "quantity", "reference"},
        {"source_location_id", "destination_location_id", "batch_id", "quantity", "reference"},
    )
    source = db.session.scalar(
        select(StorageLocation).where(StorageLocation.id == typed_id(values["source_location_id"]))
    )
    destination = db.session.scalar(
        select(StorageLocation).where(
            StorageLocation.id == typed_id(values["destination_location_id"])
        )
    )
    if not source or not destination:
        abort(404)
    source_warehouse = db.session.get(Warehouse, source.warehouse_id)
    destination_warehouse = db.session.get(Warehouse, destination.warehouse_id)
    require_warehouse(actor, source_warehouse.id, "create")
    require_warehouse(actor, destination_warehouse.id, "create")
    batch = db.session.get(SourceBatch, typed_id(values["batch_id"]))
    if not batch or batch.state != "released":
        abort(409)
    if batch.expires_on is not None and batch.expires_on < date.today():
        abort(409, description="Batch is expired")
    quantity = decimal_value(values["quantity"], positive=True)
    source_position = db.session.scalar(
        select(StockPosition)
        .where(
            StockPosition.location_id == source.id,
            StockPosition.batch_id == batch.id,
        )
        .with_for_update()
    )
    if not source_position or quantity > source_position.on_hand - source_position.reserved:
        abort(409, description="Insufficient eligible stock")
    destination_position = db.session.scalar(
        select(StockPosition)
        .where(
            StockPosition.location_id == destination.id,
            StockPosition.batch_id == batch.id,
        )
        .with_for_update()
    )
    source_position.on_hand -= quantity
    if destination_position is None:
        destination_position = StockPosition(
            location_id=destination.id,
            batch_id=batch.id,
            on_hand=quantity,
            reserved=Decimal(0),
        )
        db.session.add(destination_position)
        db.session.flush()
    else:
        destination_position.on_hand += quantity
    reference = text_value(values["reference"], 80)
    item = db.session.get(StockItem, batch.item_id)
    unit = db.session.get(StockUnit, item.unit_id) if item else None
    db.session.add_all(
        [
            RawMilkMovement(
                batch_id=batch.id,
                position_id=source_position.id,
                direction="out",
                reference=reference,
                quantity=quantity,
                unit=unit.code if unit else "EA",
            ),
            RawMilkMovement(
                batch_id=batch.id,
                position_id=destination_position.id,
                direction="in",
                reference=reference,
                quantity=quantity,
                unit=unit.code if unit else "EA",
            ),
        ]
    )
    record(actor, "inventory.transfer", "stock_batch", batch.id)
    db.session.commit()
    return response(
        {
            "batch_id": str(batch.id),
            "quantity": str(quantity),
            "source_position_id": str(source_position.id),
            "destination_position_id": str(destination_position.id),
        },
        201,
    )


@inventory.post("/adjustments")
@authenticated(fresh=True)
def adjustment(_session, actor):
    require_module(actor, "M09", "create")
    values = body({"position_id", "counted", "reason"}, {"position_id", "counted", "reason"})
    position = db.session.scalar(
        select(StockPosition)
        .where(StockPosition.id == typed_id(values["position_id"]))
        .with_for_update()
    )
    if not position:
        abort(404)
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "create")
    counted = decimal_value(values["counted"])
    if counted < 0:
        abort(422)
    item = StockAdjustment(
        position_id=position.id,
        requested_by=actor.id,
        position_version=position.version,
        counted=counted,
        reason=text_value(values["reason"], 240),
    )
    db.session.add(item)
    record(actor, "inventory.adjustment.request", "stock_adjustment", item.id)
    db.session.commit()
    return response({"id": str(item.id), "status": "pending"}, 201, item)


@inventory.post("/adjustments/<uuid:id>/approve")
@authenticated(fresh=True)
def approve_adjustment(_session, actor, id):
    require_module(actor, "M09", "approve")
    adjustment = db.session.scalar(
        select(StockAdjustment).where(StockAdjustment.id == id).with_for_update()
    )
    if not adjustment:
        abort(404)
    if adjustment.approved_by is not None:
        abort(409)
    if adjustment.requested_by == actor.id:
        abort(403)
    precondition(adjustment)
    position = db.session.scalar(
        select(StockPosition).where(StockPosition.id == adjustment.position_id).with_for_update()
    )
    if position.version != adjustment.position_version:
        abort(409, description="Stock position changed")
    if adjustment.counted < position.reserved:
        abort(409, description="Counted stock is below reserved stock")
    location = db.session.get(StorageLocation, position.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "approve")
    delta = adjustment.counted - position.on_hand
    position.on_hand = adjustment.counted
    adjustment.approved_by = actor.id
    if delta:
        batch = db.session.get(SourceBatch, position.batch_id)
        item = db.session.get(StockItem, batch.item_id) if batch.item_id else None
        unit = db.session.get(StockUnit, item.unit_id) if item else None
        db.session.add(
            RawMilkMovement(
                batch_id=batch.id,
                position_id=position.id,
                direction="in" if delta > 0 else "out",
                reference=f"adjustment:{adjustment.id}",
                quantity=abs(delta),
                unit=unit.code if unit else "EA",
            )
        )
    record(actor, "inventory.adjustment.approve", "stock_adjustment", adjustment.id)
    db.session.commit()
    return response({"id": str(adjustment.id), "status": "approved"}, entity=adjustment)


# Supplier management
@suppliers.get("")
@authenticated()
def supplier_list(_session, actor):
    require_module(actor, "M10", "read")
    rows = db.session.scalars(
        select(Supplier).where(Supplier.organization_id == actor.organization_id).limit(100)
    )
    return response(
        [
            {
                "id": str(row.id),
                "code": row.code,
                "name": row.name,
                "category": row.category,
                "contact": row.contact,
                "address": row.address,
                "status": row.status,
                "version": row.version,
            }
            for row in rows
        ]
    )


@suppliers.post("")
@authenticated(fresh=True)
def supplier_create(_session, actor):
    require_module(actor, "M10", "create")
    values = body(
        {"name", "category", "contact", "address"},
        {"name", "category", "contact", "address"},
    )
    supplier = Supplier(
        organization_id=actor.organization_id,
        code=f"SUP-{uuid4().hex[:8].upper()}",
        name=text_value(values["name"], 160),
        category=text_value(values["category"], 80),
        contact=text_value(values["contact"], 24),
        address=text_value(values["address"], 240),
        registered_by=actor.id,
        status="pending",
    )
    db.session.add(supplier)
    db.session.flush()
    record(actor, "supplier.register", "supplier", supplier.id)
    db.session.commit()
    return response(
        {
            "id": str(supplier.id),
            "code": supplier.code,
            "name": supplier.name,
            "status": supplier.status,
        },
        201,
        supplier,
    )


@suppliers.post("/<uuid:id>/verify")
@authenticated(fresh=True)
def supplier_verify(_session, actor, id):
    require_module(actor, "M10", "approve")
    supplier = db.session.scalar(
        select(Supplier)
        .where(
            Supplier.id == id,
            Supplier.organization_id == actor.organization_id,
        )
        .with_for_update()
    )
    if not supplier:
        abort(404)
    precondition(supplier)
    if supplier.registered_by == actor.id:
        abort(403)
    if supplier.status != "pending":
        abort(409)
    supplier.status = "verified"
    supplier.verified_by = actor.id
    record(actor, "supplier.verify", "supplier", supplier.id)
    db.session.commit()
    return response({"id": str(supplier.id), "status": "verified"}, entity=supplier)


@suppliers.patch("/<uuid:id>")
@authenticated(fresh=True)
def supplier_state(_session, actor, id):
    require_module(actor, "M10", "update")
    supplier = db.session.scalar(
        select(Supplier)
        .where(
            Supplier.id == id,
            Supplier.organization_id == actor.organization_id,
        )
        .with_for_update()
    )
    if not supplier:
        abort(404)
    precondition(supplier)
    values = body({"status", "bank_reference", "bank_details"}, {"status"})
    status = values["status"]
    if status not in {"active", "inactive"}:
        abort(422)
    if not supplier.verified_by or supplier.status == "pending":
        abort(409)
    if "bank_reference" in values or "bank_details" in values:
        abort(409, description="Supplier banking changes require a separate approval workflow")
    supplier.status = status
    record(actor, "supplier.state.update", "supplier", supplier.id)
    db.session.commit()
    result = {
        "id": str(supplier.id),
        "code": supplier.code,
        "name": supplier.name,
        "status": supplier.status,
    }
    return response(result, entity=supplier)


@suppliers.post("/<uuid:id>/items")
@authenticated(fresh=True)
def supplier_add_item(_session, actor, id):
    require_module(actor, "M10", "create")
    supplier = db.session.get(Supplier, id)
    if not supplier or supplier.organization_id != actor.organization_id:
        abort(404)
    values = body({"item_id"}, {"item_id"})
    item = db.session.get(StockItem, typed_id(values["item_id"]))
    if not item or item.organization_id != actor.organization_id:
        abort(404)
    row = SupplierItem(supplier_id=supplier.id, item_id=item.id)
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "supplier.catalogue.update", "supplier", supplier.id)
    db.session.commit()
    return response({"supplier_id": str(supplier.id), "item_id": str(item.id)}, 201)


@suppliers.get("/<uuid:id>/statement")
@authenticated()
def supplier_statement(_session, actor, id):
    require_module(actor, "M10", "read")
    supplier = db.session.scalar(
        select(Supplier).where(
            Supplier.id == id,
            Supplier.organization_id == actor.organization_id,
        )
    )
    if not supplier:
        abort(404)
    invoices = db.session.scalars(
        select(PurchaseInvoice)
        .where(PurchaseInvoice.supplier_id == supplier.id)
        .order_by(PurchaseInvoice.created_at.desc())
        .limit(100)
    )
    payables = db.session.scalars(
        select(SupplierPayable)
        .join(PurchaseInvoice, PurchaseInvoice.id == SupplierPayable.invoice_id)
        .where(PurchaseInvoice.supplier_id == supplier.id)
        .limit(100)
    )
    payable_rows = [
        {"id": str(row.id), "invoice_id": str(row.invoice_id), "amount": str(row.amount)}
        for row in payables
    ]
    outstanding = sum(
        (
            row.amount
            for row in db.session.scalars(
                select(SupplierPayable)
                .join(PurchaseInvoice, PurchaseInvoice.id == SupplierPayable.invoice_id)
                .where(PurchaseInvoice.supplier_id == supplier.id)
            )
        ),
        Decimal(0),
    )
    return response(
        {
            "supplier_id": str(supplier.id),
            "supplier_code": supplier.code,
            "supplier_name": supplier.name,
            "status": supplier.status,
            "invoices": [
                {
                    "id": str(row.id),
                    "reference": row.reference,
                    "amount": str(row.amount),
                    "created_at": row.created_at.isoformat(),
                }
                for row in invoices
            ],
            "payables": payable_rows,
            "outstanding": str(outstanding),
        }
    )


# Procurement management
@procurement.get("/requisitions")
@authenticated()
def requisition_list(_session, actor):
    require_module(actor, "M11", "read")
    query = select(PurchaseRequest).where(PurchaseRequest.organization_id == actor.organization_id)
    if actor.role_code == "R03":
        branch_ids = select(ScopeAssignment.resource_id).where(
            ScopeAssignment.account_id == actor.id,
            ScopeAssignment.scope_code == "L03",
            ScopeAssignment.revoked_at.is_(None),
        )
        query = query.where(PurchaseRequest.branch_id.in_(branch_ids))
    elif not assigned(actor, "L02", actor.organization_id):
        abort(403)
    rows = db.session.scalars(query.order_by(PurchaseRequest.created_at.desc()).limit(100))
    return response(
        [
            {
                "id": str(row.id),
                "branch_id": str(row.branch_id),
                "item_id": str(row.item_id),
                "quantity": str(row.quantity),
                "reason": row.reason,
                "approved": row.approved_by is not None,
                "version": row.version,
            }
            for row in rows
        ]
    )


@procurement.post("/requisitions")
@authenticated(fresh=True)
def requisition_create(_session, actor):
    require_module(actor, "M11", "create")
    values = body(
        {"branch_id", "item_id", "quantity", "reason"},
        {"branch_id", "item_id", "quantity", "reason"},
    )
    item = db.session.get(StockItem, typed_id(values["item_id"]))
    if not item or item.organization_id != actor.organization_id:
        abort(404)
    branch = require_procurement_branch(actor, typed_id(values["branch_id"]))
    request = PurchaseRequest(
        organization_id=actor.organization_id,
        branch_id=branch.id,
        item_id=item.id,
        requested_by=actor.id,
        quantity=decimal_value(values["quantity"], positive=True),
        reason=text_value(values["reason"], 240),
    )
    db.session.add(request)
    db.session.flush()
    record(actor, "procurement.requisition.create", "purchase_requisition", request.id)
    db.session.commit()
    return response(
        {
            "id": str(request.id),
            "branch_id": str(request.branch_id),
            "quantity": str(request.quantity),
            "status": "pending",
        },
        201,
        request,
    )


@procurement.post("/requisitions/<uuid:id>/approve")
@authenticated(fresh=True)
def requisition_approve(_session, actor, id):
    require_module(actor, "M11", "approve")
    request = db.session.scalar(
        select(PurchaseRequest)
        .where(
            PurchaseRequest.id == id,
            PurchaseRequest.organization_id == actor.organization_id,
        )
        .with_for_update()
    )
    if not request:
        abort(404)
    require_procurement_branch(actor, request.branch_id)
    precondition(request)
    if request.requested_by == actor.id:
        abort(403)
    if request.approved_by is not None:
        abort(409)
    request.approved_by = actor.id
    record(actor, "procurement.requisition.approve", "purchase_requisition", request.id)
    db.session.commit()
    return response({"id": str(request.id), "status": "approved"}, entity=request)


@procurement.post("/quotations")
@authenticated(fresh=True)
def quotation_create(_session, actor):
    require_module(actor, "M11", "create")
    values = body(
        {"requisition_id", "supplier_id", "reference", "unit_price", "valid_through"},
        {"requisition_id", "supplier_id", "reference", "unit_price", "valid_through"},
    )
    request = db.session.get(PurchaseRequest, typed_id(values["requisition_id"]))
    supplier = db.session.get(Supplier, typed_id(values["supplier_id"]))
    if not request or request.organization_id != actor.organization_id:
        abort(404)
    require_procurement_branch(actor, request.branch_id)
    if request.approved_by is None:
        abort(409)
    if (
        not supplier
        or supplier.organization_id != actor.organization_id
        or supplier.status != "active"
    ):
        abort(409)
    try:
        valid_through = date.fromisoformat(values["valid_through"])
    except (TypeError, ValueError):
        abort(422)
    quote = SupplierQuotation(
        requisition_id=request.id,
        supplier_id=supplier.id,
        reference=text_value(values["reference"], 80),
        unit_price=decimal_value(values["unit_price"], positive=True),
        valid_through=valid_through,
    )
    db.session.add(quote)
    db.session.flush()
    record(actor, "procurement.quotation.create", "supplier_quotation", quote.id)
    db.session.commit()
    return response({"id": str(quote.id), "unit_price": str(quote.unit_price)}, 201)


@procurement.post("/orders")
@authenticated(fresh=True)
def order_create(_session, actor):
    require_module(actor, "M11", "create")
    values = body(
        {"requisition_id", "quotation_id", "quantity"},
        {"requisition_id", "quotation_id", "quantity"},
    )
    request = db.session.get(PurchaseRequest, typed_id(values["requisition_id"]))
    quote = db.session.get(SupplierQuotation, typed_id(values["quotation_id"]))
    if (
        not request
        or request.organization_id != actor.organization_id
        or not quote
        or quote.requisition_id != request.id
    ):
        abort(404)
    require_procurement_branch(actor, request.branch_id)
    supplier = db.session.get(Supplier, quote.supplier_id)
    if supplier.status != "active":
        abort(409, description="Supplier is inactive")
    if request.approved_by is None:
        abort(409, description="Requisition is not approved")
    quantity = decimal_value(values["quantity"], positive=True)
    if quantity > request.quantity:
        abort(422)
    order = PurchaseOrder(
        requisition_id=request.id,
        quotation_id=quote.id,
        created_by=actor.id,
        quantity=quantity,
        accepted=Decimal(0),
    )
    db.session.add(order)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "procurement.order.create", "purchase_order", order.id)
    db.session.commit()
    return response(
        {"id": str(order.id), "quantity": str(order.quantity), "status": "pending"}, 201, order
    )


@procurement.post("/orders/<uuid:id>/approve")
@authenticated(fresh=True)
def order_approve(_session, actor, id):
    require_module(actor, "M11", "approve")
    order = db.session.scalar(select(PurchaseOrder).where(PurchaseOrder.id == id).with_for_update())
    if not order:
        abort(404)
    requisition = db.session.get(PurchaseRequest, order.requisition_id)
    require_procurement_branch(actor, requisition.branch_id)
    if order.created_by == actor.id:
        abort(403)
    precondition(order)
    if order.approved_by is not None:
        abort(409)
    order.approved_by = actor.id
    record(actor, "procurement.order.approve", "purchase_order", order.id)
    db.session.commit()
    return response({"id": str(order.id), "status": "approved"}, entity=order)


@procurement.post("/receipts")
@authenticated(fresh=True)
def receipt_create(_session, actor):
    require_module(actor, "M11", "create")
    values = body(
        {
            "order_id",
            "location_id",
            "reference",
            "evidence",
            "received",
            "accepted",
            "held",
            "rejected",
            "lot_code",
            "expires_on",
        },
        {
            "order_id",
            "location_id",
            "reference",
            "evidence",
            "received",
            "accepted",
            "held",
            "rejected",
            "lot_code",
        },
    )
    order = db.session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == typed_id(values["order_id"]))
        .with_for_update()
    )
    if not order:
        abort(404)
    requisition = db.session.get(PurchaseRequest, order.requisition_id)
    branch = require_procurement_branch(actor, requisition.branch_id)
    if order.approved_by is None:
        abort(409, description="Purchase order is not approved")
    location = db.session.get(StorageLocation, typed_id(values["location_id"]))
    if not location:
        abort(404)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    require_warehouse(actor, warehouse.id, "create")
    facility = db.session.get(Facility, warehouse.facility_id)
    if not facility.active or facility.branch_id != branch.id:
        abort(403)
    quote = db.session.get(SupplierQuotation, order.quotation_id)
    received = decimal_value(values["received"], positive=True)
    accepted = decimal_value(values["accepted"])
    held = decimal_value(values["held"])
    rejected = decimal_value(values["rejected"])
    if accepted < 0 or held < 0 or rejected < 0 or accepted + held + rejected != received:
        abort(422)
    if order.accepted + accepted > order.quantity:
        abort(409, description="Received quantity exceeds purchase order")
    try:
        expires = date.fromisoformat(values["expires_on"]) if values.get("expires_on") else None
    except (TypeError, ValueError):
        abort(422)
    item = db.session.get(StockItem, requisition.item_id)
    if item.kind == "finished" and accepted:
        abort(409, description="Finished products require approved release evidence")
    batch = SourceBatch(
        collection_id=None,
        item_id=requisition.item_id,
        supplier_id=quote.supplier_id,
        lot_code=text_value(values["lot_code"], 80),
        expires_on=expires,
        state="held" if held > 0 else "released",
    )
    db.session.add(batch)
    db.session.flush()
    receipt = GoodsReceipt(
        order_id=order.id,
        location_id=location.id,
        batch_id=batch.id,
        received_by=actor.id,
        reference=text_value(values["reference"], 80),
        evidence=text_value(values["evidence"], 240),
        received=received,
        accepted=accepted,
        held=held,
        rejected=rejected,
    )
    db.session.add(receipt)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    if accepted > 0:
        position = db.session.scalar(
            select(StockPosition)
            .where(
                StockPosition.location_id == location.id,
                StockPosition.batch_id == batch.id,
            )
            .with_for_update()
        )
        if position is None:
            position = StockPosition(
                location_id=location.id,
                batch_id=batch.id,
                on_hand=accepted,
                reserved=Decimal(0),
            )
            db.session.add(position)
            db.session.flush()
        else:
            position.on_hand += accepted
        item = db.session.get(StockItem, requisition.item_id)
        unit = db.session.get(StockUnit, item.unit_id)
        db.session.add(
            RawMilkMovement(
                batch_id=batch.id,
                position_id=position.id,
                direction="in",
                reference=receipt.reference,
                quantity=accepted,
                unit=unit.code,
            )
        )
    order.accepted += accepted
    db.session.add(
        SupplyOutbox(
            organization_id=actor.organization_id,
            event_type="procurement.goods_receipt",
            resource_id=receipt.id,
            payload={"order_id": str(order.id), "accepted": str(accepted)},
        )
    )
    record(actor, "procurement.receipt.create", "goods_receipt", receipt.id)
    db.session.commit()
    return response(
        {
            "id": str(receipt.id),
            "accepted": str(receipt.accepted),
            "held": str(receipt.held),
            "rejected": str(receipt.rejected),
        },
        201,
        receipt,
    )


@procurement.post("/invoices")
@authenticated(fresh=True)
def invoice_create(_session, actor):
    require_module(actor, "M11", "create")
    values = body(
        {"receipt_id", "supplier_id", "reference", "amount", "due_date"},
        {"receipt_id", "supplier_id", "reference", "amount"},
    )
    due_date = None
    if "due_date" in values:
        try:
            due_date = date.fromisoformat(values["due_date"])
        except (TypeError, ValueError):
            abort(422)
        if due_date.isoformat() != values["due_date"]:
            abort(422)
    receipt = db.session.scalar(
        select(GoodsReceipt)
        .where(GoodsReceipt.id == typed_id(values["receipt_id"]))
        .with_for_update()
    )
    supplier = db.session.get(Supplier, typed_id(values["supplier_id"]))
    if not receipt or not supplier or supplier.organization_id != actor.organization_id:
        abort(404)
    order = require_receipt_scope(actor, receipt)
    quote = db.session.get(SupplierQuotation, order.quotation_id)
    if quote.supplier_id != supplier.id:
        abort(409, description="Supplier does not match the purchase order")
    amount = decimal_value(values["amount"], positive=True)
    expected = (receipt.accepted * quote.unit_price).quantize(Decimal("0.0001"))
    if amount != expected:
        abort(422, description="Invoice amount does not match accepted goods")
    invoice = PurchaseInvoice(
        supplier_id=supplier.id,
        receipt_id=receipt.id,
        reference=text_value(values["reference"], 80),
        amount=amount,
        due_date=due_date,
    )
    db.session.add(invoice)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    payable = SupplierPayable(invoice_id=invoice.id, amount=amount)
    db.session.add(payable)
    db.session.flush()
    db.session.add(
        SupplyOutbox(
            organization_id=actor.organization_id,
            event_type="procurement.synthetic_payable",
            resource_id=payable.id,
            payload={"invoice_id": str(invoice.id), "amount": str(amount), "synthetic": True},
        )
    )
    record(actor, "procurement.invoice.match", "purchase_invoice", invoice.id)
    db.session.commit()
    return response(
        {
            "id": str(invoice.id),
            "payable_id": str(payable.id),
            "amount": str(amount),
            "synthetic": True,
        },
        201,
    )


@procurement.post("/returns")
@authenticated(fresh=True)
def purchase_return(_session, actor):
    require_module(actor, "M11", "create")
    values = body(
        {"receipt_id", "quantity", "reference", "reason"},
        {"receipt_id", "quantity", "reference", "reason"},
    )
    receipt = db.session.scalar(
        select(GoodsReceipt)
        .where(GoodsReceipt.id == typed_id(values["receipt_id"]))
        .with_for_update()
    )
    if not receipt:
        abort(404)
    require_receipt_scope(actor, receipt)
    quantity = decimal_value(values["quantity"], positive=True)
    if quantity > receipt.accepted:
        abort(409, description="Return exceeds accepted quantity")
    row = PurchaseReturn(
        receipt_id=receipt.id,
        created_by=actor.id,
        quantity=quantity,
        reference=text_value(values["reference"], 80),
        reason=text_value(values["reason"], 240),
    )
    db.session.add(row)
    db.session.flush()
    record(actor, "procurement.purchase_return", "purchase_return", row.id)
    db.session.commit()
    return response(
        {"id": str(row.id), "quantity": str(quantity), "status": "pending_approval"}, 201
    )


@procurement.post("/returns/<uuid:id>/approve")
@authenticated(fresh=True)
def purchase_return_approve(_session, actor, id):
    require_module(actor, "M11", "approve")
    row = db.session.scalar(select(PurchaseReturn).where(PurchaseReturn.id == id).with_for_update())
    if not row:
        abort(404)
    receipt = db.session.get(GoodsReceipt, row.receipt_id)
    require_receipt_scope(actor, receipt)
    if row.approved_by is not None:
        abort(409)
    if row.created_by == actor.id:
        abort(403)
    quantity = row.quantity
    position = db.session.scalar(
        select(StockPosition)
        .where(
            StockPosition.location_id == receipt.location_id,
            StockPosition.batch_id == receipt.batch_id,
        )
        .with_for_update()
    )
    if not position or quantity > position.on_hand - position.reserved:
        abort(409, description="Insufficient stock for return")
    position.on_hand -= quantity
    batch = db.session.get(SourceBatch, receipt.batch_id)
    item = db.session.get(StockItem, batch.item_id)
    unit = db.session.get(StockUnit, item.unit_id) if item else None
    row.approved_by = actor.id
    db.session.flush()
    db.session.add(
        RawMilkMovement(
            batch_id=receipt.batch_id,
            position_id=position.id,
            direction="out",
            reference=f"purchase-return:{row.id}",
            quantity=row.quantity,
            unit=unit.code if unit else "EA",
        )
    )
    record(actor, "procurement.purchase_return.approve", "purchase_return", row.id)
    db.session.commit()
    return response({"id": str(row.id), "status": "approved"})
