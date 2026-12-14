from decimal import Decimal

from flask import abort, current_app
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.api.supply_common import has, synthetic
from app.core.directory_policy import policy
from app.core.settlement_policy import business_today
from app.extensions import db
from app.modules.amcs import AmcsCalibration, AmcsMeasurement
from app.modules.branches import Branch
from app.modules.chilling import Facility
from app.modules.collections import CollectionDraft
from app.modules.intake_ledger import RawMilkMovement, SourceBatch
from app.modules.supply import (
    StockItem,
    StockPosition,
    StockUnit,
    StorageLocation,
    SupplyOutbox,
    Warehouse,
)


def facility_for(actor, id):
    row = db.session.scalar(
        select(Facility)
        .join(Branch)
        .where(
            Facility.id == id,
            Facility.active.is_(True),
            Branch.organization_id == actor.organization_id,
        )
    )
    if row is None:
        abort(404)
    return row


def permit(actor, module, action, roles, facility):
    if not current_app.config["MANUFACTURING_DEV_ENABLED"]:
        abort(404)
    synthetic(actor)
    facility_for(actor, facility)
    if not has(actor, module, action, roles):
        abort(403)
    guard = policy()
    scope = ("L02", actor.organization_id) if actor.role_code == "R01" else ("L07", facility)
    if not guard.assigned(actor.id, *scope):
        abort(403)


def location_for(actor, id):
    result = db.session.execute(
        select(StorageLocation, Warehouse)
        .join(Warehouse)
        .where(StorageLocation.id == id, Warehouse.organization_id == actor.organization_id)
    ).one_or_none()
    if result is None:
        abort(404)
    location, warehouse = result
    if actor.role_code != "R01" and not policy().assigned(actor.id, "L12", warehouse.id):
        abort(403)
    return location, warehouse


def stock_lock(actor):
    db.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": "manufacturing:" + str(actor.organization_id)},
    )


def batch_unit(batch):
    if batch.collection_id:
        return db.session.get(CollectionDraft, batch.collection_id).unit
    item = db.session.get(StockItem, batch.item_id)
    return db.session.get(StockUnit, item.unit_id).code


def eligible(batch):
    return batch.state == "released" and (
        batch.expires_on is None or batch.expires_on >= business_today()
    )


def position_for(actor, id):
    row = db.session.scalar(select(StockPosition).where(StockPosition.id == id).with_for_update())
    if row is None:
        abort(404)
    _, warehouse = location_for(actor, row.location_id)
    batch = db.session.scalar(
        select(SourceBatch).where(SourceBatch.id == row.batch_id).with_for_update()
    )
    return row, warehouse, batch


def credit(location_id, batch, quantity, reference):
    inserted = db.session.scalar(
        insert(StockPosition)
        .values(
            location_id=location_id,
            batch_id=batch.id,
            on_hand=Decimal(0),
            reserved=Decimal(0),
        )
        .on_conflict_do_nothing(index_elements=["location_id", "batch_id"])
        .returning(StockPosition.id)
    )
    row = db.session.scalar(
        select(StockPosition)
        .where(
            StockPosition.location_id == location_id,
            StockPosition.batch_id == batch.id,
        )
        .with_for_update()
    )
    if inserted and row.id != inserted:
        abort(409)
    return move(row, batch, quantity, "in", reference)


def move(row, batch, quantity, direction, reference):
    if quantity <= 0 or (direction == "out" and row.on_hand - row.reserved < quantity):
        abort(409, description="Insufficient available stock")
    row.on_hand += quantity if direction == "in" else -quantity
    movement = RawMilkMovement(
        batch_id=batch.id,
        position_id=row.id,
        direction=direction,
        reference=reference,
        quantity=quantity,
        unit=batch_unit(batch),
    )
    db.session.add(movement)
    return movement


def outbox(actor, topic, id, payload):
    db.session.add(
        SupplyOutbox(
            organization_id=actor.organization_id,
            event_type=topic,
            resource_id=id,
            payload=payload,
        )
    )


def commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409)


def recorded_temperature(id, facility_id):
    reading = db.session.get(AmcsMeasurement, id)
    if (
        not reading
        or reading.facility_id != facility_id
        or reading.measure != "temperature"
        or reading.normalized_unit != "C"
        or reading.source != "simulator"
    ):
        abort(422, description="An approved-scope AMCS temperature reading is required")
    calibration = db.session.get(AmcsCalibration, reading.calibration_id)
    if (
        not calibration
        or not calibration.approved_at
        or not (calibration.approved_at <= reading.device_at < calibration.expires_at)
    ):
        abort(409, description="Measurement calibration was not valid at capture")
    return reading
