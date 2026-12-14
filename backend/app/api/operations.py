from decimal import Decimal

from flask import Blueprint, abort, current_app, request
from sqlalchemy import select

from app.api.amcs import timestamp
from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.manufacturing_common import (
    commit,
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
from app.api.milk_common import business_date, decimal_value, event, serialized
from app.api.production import qualified
from app.api.supply_common import owned, page, synthetic
from app.core.auth_lifecycle import authenticated, now
from app.core.directory_policy import policy
from app.extensions import db
from app.modules.amcs import AmcsDevice
from app.modules.auth import Account
from app.modules.distribution import (
    Asset,
    ColdDisposition,
    ColdPolicy,
    ColdReading,
    ColdRoom,
    MaintenanceWork,
)
from app.modules.intake_ledger import SourceBatch
from app.modules.manufacturing import BmcTank, ProcessingLine
from app.modules.supply import StockItem, StockPosition

cold_chain = Blueprint("cold_chain", __name__, url_prefix="/api/v1/cold-chain")
assets = Blueprint("assets", __name__, url_prefix="/api/v1/assets")
maintenance = Blueprint("maintenance", __name__, url_prefix="/api/v1/maintenance")


def gate(actor):
    if not current_app.config["DISTRIBUTION_DEV_ENABLED"]:
        abort(404)
    synthetic(actor)


def room_for(actor, id, action, roles, lock=False):
    gate(actor)
    room = owned(ColdRoom, id, actor, lock)
    _, warehouse = location_for(actor, room.location_id)
    permit(actor, "M28", action, roles, warehouse.facility_id)
    return room, warehouse.facility_id


@cold_chain.post("/rooms")
@authenticated(fresh=True)
def create_room(_session, actor):
    gate(actor)
    required = {"location_id", "equipment_id", "capacity", "unit"}
    values = body(required, required)
    location, warehouse = location_for(actor, typed_id(values["location_id"]))
    permit(actor, "M28", "manage", {"R01"}, warehouse.facility_id)
    stock_lock(actor)
    device = owned(AmcsDevice, typed_id(values["equipment_id"]), actor)
    if device.facility_id != warehouse.facility_id or device.category != "analyzer":
        abort(422)
    if db.session.scalar(
        select(StockPosition.id).where(StockPosition.location_id == location.id).limit(1)
    ) or db.session.scalar(select(BmcTank.id).where(BmcTank.location_id == location.id)):
        abort(409, description="Use an empty location distinct from BMC tanks")
    row = ColdRoom(
        organization_id=actor.organization_id,
        location_id=location.id,
        equipment_id=device.id,
        capacity=decimal_value(values["capacity"], positive=True),
        unit=text_value(values["unit"], 12),
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "coldchain.room.create", "cold_room", row.id)
    commit()
    return serialized({"id": str(row.id)}, 201)


@cold_chain.post("/rooms/<uuid:id>/policies")
@authenticated(fresh=True)
def create_policy(_session, actor, id):
    room_for(actor, id, "manage", {"R01"}, True)
    values = body({"minimum", "maximum"}, {"minimum", "maximum"})
    low, high = decimal_value(values["minimum"]), decimal_value(values["maximum"])
    if low >= high or abs(low) >= 1000 or abs(high) >= 1000:
        abort(422)
    previous = db.session.scalar(
        select(ColdPolicy.revision)
        .where(ColdPolicy.room_id == id)
        .order_by(ColdPolicy.revision.desc())
        .limit(1)
    )
    row = ColdPolicy(
        room_id=id, revision=(previous or 0) + 1, minimum=low, maximum=high, author_id=actor.id
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "coldchain.policy.create", "cold_chain_policy", row.id)
    commit()
    return serialized({"id": str(row.id), "revision": row.revision, "mode": "synthetic"}, 201)


def reading_data(row):
    return {
        "id": str(row.id),
        "policy_id": str(row.policy_id),
        "operation_id": str(row.operation_id),
        "source": "simulator" if row.measurement_id else "manual",
        "temperature": str(row.temperature),
        "humidity": str(row.humidity) if row.humidity is not None else None,
        "measured_at": row.measured_at.isoformat(),
        "server_at": row.created_at.isoformat(),
        "excursion": row.excursion,
        "excursion_seconds": row.seconds,
    }


@cold_chain.post("/rooms/<uuid:id>/readings")
@authenticated()
def capture(_session, actor, id):
    stock_lock(actor)
    room, facility = room_for(actor, id, "create", {"R01", "R05", "R17"}, True)
    if actor.role_code == "R17" and not policy().assigned(actor.id, "L09", room.equipment_id):
        abort(403)
    keys = {"operation_id", "evidence"}
    values = body(keys | {"temperature", "measured_at", "measurement_id", "humidity"}, keys)
    operation = typed_id(values["operation_id"])
    if "measurement_id" in values:
        if "temperature" in values or "measured_at" in values:
            abort(422)
        measurement = recorded_temperature(typed_id(values["measurement_id"]), facility)
        if measurement.device_id != room.equipment_id:
            abort(403)
        temp, stamp, source = measurement.normalized_value, measurement.device_at, measurement.id
    else:
        temp, stamp, source = (
            decimal_value(values.get("temperature")),
            timestamp(values.get("measured_at")),
            None,
        )
    humidity = decimal_value(values["humidity"]) if "humidity" in values else None
    evidence = text_value(values["evidence"], 240)
    if (
        abs(temp) >= 1000
        or stamp > now()
        or (
            humidity is not None
            and (not 0 <= humidity <= 100 or humidity != humidity.quantize(Decimal("0.0001")))
        )
    ):
        abort(422)
    previous = db.session.scalar(
        select(ColdReading).where(ColdReading.room_id == id, ColdReading.operation_id == operation)
    )
    if previous:
        if (
            previous.actor_id,
            previous.temperature,
            previous.measured_at,
            previous.measurement_id,
            previous.evidence,
            previous.humidity,
        ) != (actor.id, temp, stamp, source, evidence, humidity):
            abort(409)
        return serialized(reading_data(previous))
    version = db.session.scalar(
        select(ColdPolicy)
        .where(ColdPolicy.room_id == id)
        .order_by(ColdPolicy.revision.desc())
        .limit(1)
    )
    if not version or version.created_at > stamp:
        abort(409, description="No applicable room policy")
    last = db.session.scalar(
        select(ColdReading)
        .where(ColdReading.room_id == id)
        .order_by(ColdReading.measured_at.desc())
        .limit(1)
    )
    if last and last.measured_at >= stamp:
        abort(409)
    excursion = not version.minimum <= temp <= version.maximum
    seconds = (
        last.seconds + int((stamp - last.measured_at).total_seconds())
        if excursion and last and last.excursion and last.policy_id == version.id
        else 0
    )
    row = ColdReading(
        room_id=id,
        policy_id=version.id,
        measurement_id=source,
        operation_id=operation,
        temperature=temp,
        humidity=humidity,
        measured_at=stamp,
        excursion=excursion,
        seconds=seconds,
        evidence=evidence,
        actor_id=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    if excursion:
        stock = db.session.scalars(
            select(SourceBatch)
            .join(StockPosition)
            .where(
                StockPosition.location_id == room.location_id,
                StockPosition.on_hand > 0,
            )
            .order_by(SourceBatch.id)
            .with_for_update(of=SourceBatch)
        )
        for batch in stock:
            if batch.state == "released":
                batch.state = "held"
        outbox(
            actor,
            "coldchain.excursion.detected",
            row.id,
            {"room_id": str(id), "policy_id": str(version.id)},
        )
    event(actor, "coldchain.reading.capture", "cold_chain_reading", row.id)
    commit()
    return serialized(reading_data(row), 201)


@cold_chain.get("/rooms/<uuid:id>/readings")
@authenticated()
def readings(_session, actor, id):
    room_for(actor, id, "read", {"R01", "R02", "R05", "R15", "R17"})
    query = select(ColdReading).where(ColdReading.room_id == id)
    if request.args.get("excursion") == "true":
        query = query.where(ColdReading.excursion.is_(True))
    return serialized([reading_data(row) for row in page(query, ColdReading)])


@cold_chain.post("/rooms/<uuid:id>/readings/<uuid:reading_id>/acknowledge")
@authenticated(fresh=True)
def acknowledge(_session, actor, id, reading_id):
    _, facility = room_for(actor, id, "approve", {"R05"}, True)
    qualified(actor, facility, "traceability.batch.release")
    reading = db.session.get(ColdReading, reading_id)
    if not reading or reading.room_id != id or not reading.excursion:
        abort(404)
    if reading.actor_id == actor.id:
        abort(403)
    if db.session.scalar(
        select(ColdDisposition.id).where(ColdDisposition.reading_id == reading_id)
    ):
        abort(409)
    values = body({"evidence"}, {"evidence"})
    row = ColdDisposition(
        reading_id=reading_id, inspector_id=actor.id, evidence=text_value(values["evidence"], 240)
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "coldchain.incident.review", "cold_chain_reading", reading_id)
    commit()
    return serialized({"id": str(row.id), "quarantine_retained": True}, 201)


def equipment_id(asset):
    return asset.device_id or asset.tank_id or asset.line_id or asset.vehicle_id


@assets.post("")
@authenticated(fresh=True)
def create_asset(_session, actor):
    gate(actor)
    keys = {"facility_id", "kind", "equipment_id", "installed_on"}
    values = body(keys | {"warranty_until"}, keys)
    facility = typed_id(values["facility_id"])
    permit(actor, "M29", "manage", {"R01"}, facility)
    kind = values["kind"]
    id = typed_id(values["equipment_id"])
    if kind in ("device", "line"):
        row = owned(AmcsDevice if kind == "device" else ProcessingLine, id, actor)
        if row.facility_id != facility:
            abort(403)
    elif kind == "tank":
        row = owned(BmcTank, id, actor)
        _, warehouse = location_for(actor, row.location_id)
        if warehouse.facility_id != facility:
            abort(403)
    else:
        abort(422, description="This equipment type has no verified facility linkage")
    installed = business_date(values["installed_on"])
    warranty = business_date(values["warranty_until"]) if values.get("warranty_until") else None
    if warranty and warranty < installed:
        abort(422)
    existing = db.session.scalar(select(Asset.id).where(getattr(Asset, kind + "_id") == id))
    if existing:
        abort(409)
    asset = Asset(
        organization_id=actor.organization_id,
        facility_id=facility,
        installed_on=installed,
        warranty_until=warranty,
        **{kind + "_id": id},
    )
    db.session.add(asset)
    db.session.flush()
    event(actor, "assets.register", "maintenance_asset", asset.id)
    commit()
    return serialized({"id": str(asset.id), "state": asset.state}, 201, asset)


@assets.get("/<uuid:id>")
@authenticated()
def asset_detail(_session, actor, id):
    gate(actor)
    row = owned(Asset, id, actor)
    permit(actor, "M29", "read", {"R01", "R02", "R15", "R17"}, row.facility_id)
    if actor.role_code == "R15" and not policy().assigned(actor.id, "L09", equipment_id(row)):
        abort(403)
    return serialized(
        {
            "id": str(row.id),
            "facility_id": str(row.facility_id),
            "equipment_id": str(equipment_id(row)),
            "state": row.state,
        },
        entity=row,
    )


@maintenance.post("/requests")
@authenticated(fresh=True)
def request_work(_session, actor):
    gate(actor)
    keys = {"asset_id", "kind", "reason"}
    values = body(keys | {"planned_for"}, keys)
    asset = owned(Asset, typed_id(values["asset_id"]), actor, lock=True)
    facility_for(actor, asset.facility_id)
    kind = values["kind"]
    if kind not in ("preventive", "corrective", "disposal") or asset.state == "retired":
        abort(422)
    guard = policy()
    equipment = guard.assigned(actor.id, "L09", equipment_id(asset))
    facility = guard.assigned(actor.id, "L07", asset.facility_id)
    if actor.role_code == "R10" and kind == "corrective":
        # Exact T002-V4 F02 exception, no list or work-order authority.
        if not (equipment or facility):
            abort(403)
    else:
        permit(actor, "M29", "create", {"R15"}, asset.facility_id)
        if not equipment:
            abort(403)
    work = MaintenanceWork(
        asset_id=asset.id,
        kind=kind,
        reason=text_value(values["reason"], 240),
        planned_for=business_date(values["planned_for"]) if values.get("planned_for") else None,
        requested_by=actor.id,
    )
    db.session.add(work)
    db.session.flush()
    event(
        actor,
        "assets.disposal.request" if kind == "disposal" else "assets.maintenance.request",
        "maintenance_work",
        work.id,
    )
    commit()
    return serialized(work_data(work), 201, work)


def work_data(row):
    return {
        "id": str(row.id),
        "kind": row.kind,
        "approved": row.approved_by is not None,
        "completed": row.completed_at is not None,
        "version": row.version,
    }


def work_for(actor, id):
    gate(actor)
    work = db.session.scalar(
        select(MaintenanceWork)
        .join(Asset)
        .where(
            MaintenanceWork.id == id,
            Asset.organization_id == actor.organization_id,
        )
        .with_for_update(of=MaintenanceWork)
    )
    if not work:
        abort(404)
    return work, owned(Asset, work.asset_id, actor, lock=True)


@maintenance.post("/requests/<uuid:id>/approve")
@authenticated(fresh=True)
def approve(_session, actor, id):
    work, asset = work_for(actor, id)
    dispose = work.kind == "disposal"
    permit(actor, "M29", "approve", {"R01"} if dispose else {"R01", "R02"}, asset.facility_id)
    if dispose and not policy().assigned(actor.id, "L09", equipment_id(asset)):
        abort(403)
    precondition(work)
    if work.requested_by == actor.id:
        abort(403)
    if work.approved_by or asset.state == "retired":
        abort(409)
    if not dispose:
        values = body({"technician_id"}, {"technician_id"})
        technician = db.session.get(Account, typed_id(values["technician_id"]))
        if (
            not technician
            or not technician.active
            or technician.role_code != "R15"
            or technician.organization_id != actor.organization_id
            or not all(
                (
                    policy().assigned(technician.id, "L07", asset.facility_id),
                    policy().assigned(technician.id, "L09", equipment_id(asset)),
                )
            )
        ):
            abort(422)
        work.technician_id = technician.id
    work.approved_by = actor.id
    if dispose:
        asset.state, work.completed_at = "retired", now()
    elif work.kind == "corrective":
        asset.state = "unsafe"
    event(
        actor,
        "assets.disposal.approve" if dispose else "assets.maintenance.approve",
        "maintenance_work",
        id,
    )
    commit()
    return serialized(work_data(work), entity=work)


@maintenance.post("/requests/<uuid:id>/complete")
@authenticated(fresh=True)
def complete(_session, actor, id):
    stock_lock(actor)
    work, asset = work_for(actor, id)
    permit(actor, "M29", "update", {"R01"}, asset.facility_id)
    technician = db.session.get(Account, work.technician_id) if work.technician_id else None
    if (
        not technician
        or not technician.active
        or not policy().assigned(technician.id, "L09", equipment_id(asset))
    ):
        abort(403)
    precondition(work)
    if not work.approved_by or work.completed_at or asset.state == "retired":
        abort(409)
    values = body({"evidence", "spares"}, {"evidence"})
    for spare in (
        values.get("spares", []) if isinstance(values.get("spares", []), list) else abort(422)
    ):
        if not isinstance(spare, dict) or spare.keys() != {"position_id", "quantity"}:
            abort(422)
        position, warehouse, batch = position_for(actor, typed_id(spare["position_id"]))
        item = db.session.get(StockItem, batch.item_id) if batch.item_id else None
        if (
            warehouse.facility_id != asset.facility_id
            or not item
            or item.kind != "spare"
            or not eligible(batch)
        ):
            abort(409)
        move(
            position,
            batch,
            decimal_value(spare["quantity"], positive=True),
            "maintenance:" + str(id),
        )
    work.evidence = text_value(values["evidence"], 240)
    work.completed_at = now()
    asset.state = "available"
    event(actor, "assets.maintenance.complete", "maintenance_work", id)
    commit()
    return serialized(work_data(work), entity=work)
