from decimal import Decimal

from flask import Blueprint, abort
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.amcs import timestamp
from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.manufacturing_common import (
    batch_unit,
    commit,
    credit,
    eligible,
    facility_for,
    location_for,
    move,
    outbox,
    permit,
    position_for,
    recorded_temperature,
    stock_lock,
)
from app.api.milk_common import decimal_value, event, serialized
from app.api.supply_common import idempotent, owned, page
from app.core.auth_lifecycle import authenticated, now
from app.extensions import db
from app.modules.collections import CollectionDraft
from app.modules.intake_ledger import RawMilkMovement, SourceBatch
from app.modules.manufacturing import (
    BmcTank,
    ChillingPolicy,
    TankActivity,
    TankReceipt,
    TankTemperature,
)
from app.modules.supply import StockPosition
from app.modules.transport import TransportTrip

bmc = Blueprint("bmc", __name__, url_prefix="/api/v1/bmc")
READ = {"R01", "R02", "R03", "R05", "R07", "R09", "R13", "R14", "R15", "R17"}
OPERATE = {"R01", "R03", "R17"}


def tank_for(actor, id, action="read", roles=READ):
    tank = owned(BmcTank, id, actor)
    _, warehouse = location_for(actor, tank.location_id)
    permit(actor, "M25", action, roles, warehouse.facility_id)
    return tank, warehouse.facility_id


def compatible(tank, batch):
    collection = (
        db.session.get(CollectionDraft, batch.collection_id) if batch.collection_id else None
    )
    if (
        not tank.active
        or not collection
        or collection.milk_type != tank.milk
        or batch_unit(batch) != tank.unit
    ):
        abort(409, description="The tank requires compatible milk and units")


def total(tank):
    return db.session.scalar(
        select(func.coalesce(func.sum(StockPosition.on_hand), 0)).where(
            StockPosition.location_id == tank.location_id
        )
    )


def capacity(tank, quantity):
    if total(tank) + quantity > tank.capacity:
        abort(409, description="Tank capacity exceeded")


@bmc.post("/policies")
@authenticated(fresh=True)
def policy_create(_session, actor):
    keys = {"facility_id", "minimum", "maximum"}
    data = body(keys, keys)
    facility = typed_id(data["facility_id"])
    permit(actor, "M25", "manage", {"R01"}, facility)
    stock_lock(actor)
    low, high = decimal_value(data["minimum"]), decimal_value(data["maximum"])
    if low >= high or abs(low) >= 1000 or abs(high) >= 1000:
        abort(422)
    revision = (
        db.session.scalar(
            select(func.coalesce(func.max(ChillingPolicy.revision), 0)).where(
                ChillingPolicy.facility_id == facility
            )
        )
        + 1
    )
    row = ChillingPolicy(
        organization_id=actor.organization_id,
        facility_id=facility,
        revision=revision,
        minimum=low,
        maximum=high,
        created_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "bmc.policy.create", "chilling_policy", row.id)
    commit()
    return serialized({"id": str(row.id), "revision": revision, "mode": "synthetic"}, 201)


@bmc.post("/tanks")
@authenticated(fresh=True)
def register(_session, actor):
    keys = {"location_id", "policy_id", "code", "capacity", "unit", "milk"}
    data = body(keys, keys)
    location, warehouse = location_for(actor, typed_id(data["location_id"]))
    permit(actor, "M25", "create", {"R01"}, warehouse.facility_id)
    stock_lock(actor)
    policy = owned(ChillingPolicy, typed_id(data["policy_id"]), actor)
    if (
        policy.facility_id != warehouse.facility_id
        or data["unit"] not in ("L", "kg")
        or data["milk"] not in ("cow", "buffalo")
    ):
        abort(422)
    if db.session.scalar(
        select(StockPosition.id).where(StockPosition.location_id == location.id).limit(1)
    ):
        abort(409)
    tank = BmcTank(
        organization_id=actor.organization_id,
        location_id=location.id,
        policy_id=policy.id,
        code=text_value(data["code"], 40),
        capacity=decimal_value(data["capacity"], positive=True),
        unit=data["unit"],
        milk=data["milk"],
    )
    db.session.add(tank)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    event(actor, "bmc.tank.register", "bmc_tank", tank.id)
    commit()
    return serialized(project(tank), 201, tank)


def project(tank):
    return {
        "id": str(tank.id),
        "code": tank.code,
        "capacity": str(tank.capacity),
        "on_hand": str(total(tank)),
        "location_id": str(tank.location_id),
        "unit": tank.unit,
        "milk": tank.milk,
        "active": tank.active,
        "version": tank.version,
        "policy_id": str(tank.policy_id),
    }


@bmc.get("/tanks/<uuid:id>")
@authenticated()
def read(_session, actor, id):
    tank, _ = tank_for(actor, id)
    return serialized(project(tank), entity=tank)


@bmc.get("/tanks/<uuid:id>/<any(receipts,temperatures,activities):kind>")
@authenticated()
def history(_session, actor, id, kind):
    tank_for(actor, id)
    model, fields = {
        "receipts": (
            TankReceipt,
            ("batch_id", "trip_id", "intake_movement_id", "quantity", "reference", "evidence"),
        ),
        "temperatures": (
            TankTemperature,
            (
                "policy_id",
                "measured_at",
                "temperature",
                "out_of_range",
                "excursion_seconds",
                "evidence",
            ),
        ),
        "activities": (TankActivity, ("kind", "reference", "evidence", "actor_id")),
    }[kind]
    rows = page(select(model).where(model.tank_id == id), model)
    return serialized(
        [
            {
                "id": str(row.id),
                "server_at": row.created_at.isoformat(),
                **{
                    field: str(value)
                    if value is not None and not isinstance(value, (bool, int))
                    else value
                    for field in fields
                    if (value := getattr(row, field)) is not None
                },
            }
            for row in rows
        ]
    )


@bmc.patch("/tanks/<uuid:id>")
@authenticated(fresh=True)
def configuration(_session, actor, id):
    stock_lock(actor)
    tank, facility = tank_for(actor, id, "manage", {"R01"})
    precondition(tank)
    values = body({"active", "policy_id"})
    if "active" in values:
        if type(values["active"]) is not bool:
            abort(422)
        if not values["active"] and total(tank):
            abort(409)
        tank.active = values["active"]
    if "policy_id" in values:
        policy = owned(ChillingPolicy, typed_id(values["policy_id"]), actor)
        if policy.facility_id != facility:
            abort(403)
        tank.policy_id = policy.id
    event(actor, "bmc.tank.configure", "bmc_tank", id)
    commit()
    return serialized(project(tank), entity=tank)


@idempotent("bmc.receipt")
def post_receipt(actor, values, tank, facility):
    trip = None
    intake = None
    if values.get("trip_id"):
        trip = owned(TransportTrip, typed_id(values["trip_id"]), actor, lock=True)
        if (
            trip.status not in ("received", "closed")
            or trip.destination_location_id != tank.location_id
            or trip.received_quantity <= 0
        ):
            abort(409)
        batch = db.session.get(SourceBatch, trip.source_batch_id)
        quantity = trip.received_quantity
    else:
        intake = db.session.get(RawMilkMovement, typed_id(values["intake_movement_id"]))
        if not intake or intake.position_id is not None:
            abort(404)
        batch = db.session.get(SourceBatch, intake.batch_id)
        collection = (
            db.session.get(CollectionDraft, batch.collection_id) if batch.collection_id else None
        )
        if (
            not collection
            or collection.organization_id != actor.organization_id
            or collection.branch_id != facility_for(actor, facility).branch_id
        ):
            abort(404)
        quantity = intake.quantity
    compatible(tank, batch)
    if trip is None:
        if not eligible(batch):
            abort(409)
        if db.session.scalar(
            select(TankReceipt.id).where(TankReceipt.intake_movement_id == intake.id)
        ):
            abort(409)
        capacity(tank, quantity)
        credit(tank.location_id, batch, quantity, "bmc-intake:" + str(intake.id))
    row = TankReceipt(
        tank_id=tank.id,
        batch_id=batch.id,
        trip_id=trip.id if trip else None,
        intake_movement_id=intake.id if intake else None,
        quantity=quantity,
        reference=text_value(values["reference"], 80),
        evidence=text_value(values["evidence"], 240),
        received_by=actor.id,
    )
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    return row


@bmc.post("/tanks/<uuid:id>/receipts")
@authenticated(fresh=True)
def receive(_session, actor, id):
    tank, facility = tank_for(actor, id, "create", OPERATE)
    values = body(
        {"reference", "evidence", "trip_id", "intake_movement_id"}, {"reference", "evidence"}
    )
    if bool(values.get("trip_id")) == bool(values.get("intake_movement_id")):
        abort(422)
    stock_lock(actor)
    db.session.refresh(tank)
    return post_receipt(actor, {**values, "tank_id": str(id)}, tank, facility)


@idempotent("bmc.transfer")
def transfer_post(actor, values, source, destination):
    position, warehouse, batch = position_for(actor, typed_id(values["position_id"]))
    permit(actor, "M25", "update", OPERATE, warehouse.facility_id)
    if position.location_id != source.location_id or not eligible(batch):
        abort(409)
    compatible(destination, batch)
    quantity = decimal_value(values["quantity"], positive=True)
    capacity(destination, quantity)
    reference = text_value(values["reference"], 80)
    outward = move(position, batch, quantity, "out", reference)
    credit(destination.location_id, batch, quantity, reference)
    return outward


@bmc.post("/transfers")
@authenticated(fresh=True)
def transfer(_session, actor):
    keys = {"source_id", "destination_id", "position_id", "quantity", "reference"}
    values = body(keys, keys)
    source, _ = tank_for(actor, typed_id(values["source_id"]), "update", OPERATE)
    dest, _ = tank_for(actor, typed_id(values["destination_id"]), "update", OPERATE)
    if source.id == dest.id:
        abort(422)
    stock_lock(actor)
    return transfer_post(actor, values, source, dest)


@bmc.post("/tanks/<uuid:id>/temperatures")
@authenticated()
def temperature(_session, actor, id):
    tank, facility = tank_for(actor, id, "create", OPERATE | {"R05", "R14"})
    stock_lock(actor)
    values = body({"temperature", "measured_at", "evidence", "amcs_measurement_id"}, {"evidence"})
    measurement = None
    if "amcs_measurement_id" in values:
        if "temperature" in values or "measured_at" in values:
            abort(422)
        measurement = recorded_temperature(typed_id(values["amcs_measurement_id"]), facility)
        score, stamp = measurement.normalized_value, measurement.device_at
    else:
        score = decimal_value(values.get("temperature"))
        stamp = timestamp(values.get("measured_at"))
    if abs(score) >= 1000 or stamp > now():
        abort(422)
    policy = db.session.get(ChillingPolicy, tank.policy_id)
    previous = db.session.scalar(
        select(TankTemperature)
        .where(TankTemperature.tank_id == id)
        .order_by(TankTemperature.measured_at.desc())
        .limit(1)
    )
    if previous and stamp <= previous.measured_at:
        abort(409)
    excursion = score < policy.minimum or score > policy.maximum
    seconds = 0
    if excursion and previous and previous.out_of_range and previous.policy_id == policy.id:
        seconds = previous.excursion_seconds + int((stamp - previous.measured_at).total_seconds())
    row = TankTemperature(
        amcs_measurement_id=measurement.id if measurement else None,
        tank_id=id,
        policy_id=policy.id,
        measured_at=stamp,
        temperature=score,
        evidence=text_value(values["evidence"], 240),
        out_of_range=excursion,
        excursion_seconds=seconds,
        recorded_by=actor.id,
    )
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    if excursion:
        batches = db.session.scalars(
            select(SourceBatch)
            .join(StockPosition)
            .where(
                StockPosition.location_id == tank.location_id,
                StockPosition.on_hand > Decimal(0),
            )
            .order_by(SourceBatch.id)
            .with_for_update(of=SourceBatch)
        )
        for batch in batches:
            if batch.state == "released":
                batch.state = "held"
        outbox(
            actor,
            "bmc.temperature.excursion",
            row.id,
            {"tank_id": str(id), "policy_id": str(policy.id)},
        )
    event(actor, "bmc.temperature.record", "tank_reading", row.id)
    commit()
    return serialized(
        {
            "id": str(row.id),
            "out_of_range": excursion,
            "excursion_seconds": seconds,
            "source": "simulator" if measurement else "manual",
            "calibration_id": str(measurement.calibration_id) if measurement else None,
            "policy_id": str(policy.id),
        },
        201,
    )


@bmc.post("/tanks/<uuid:id>/activities")
@authenticated(fresh=True)
def activity(_session, actor, id):
    tank, _ = tank_for(actor, id, "update", OPERATE)
    stock_lock(actor)
    keys = {"kind", "reference", "evidence"}
    values = body(keys, keys)
    if values["kind"] not in ("cleaning", "maintenance"):
        abort(422)
    if values["kind"] == "cleaning" and total(tank):
        abort(409)
    row = TankActivity(
        tank_id=id,
        kind=values["kind"],
        reference=text_value(values["reference"], 80),
        evidence=text_value(values["evidence"], 240),
        actor_id=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "bmc.tank.activity", "bmc_tank", id)
    commit()
    return serialized({"id": str(row.id)}, 201)
