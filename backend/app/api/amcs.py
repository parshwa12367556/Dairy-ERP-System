from datetime import datetime, timedelta
from hmac import compare_digest

from flask import Blueprint, abort, current_app, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.milk_common import collection_for, event, serialized, synthetic
from app.core.amcs_adapters import Simulator
from app.core.auth_lifecycle import authenticated, now
from app.core.credentials import digest, new_secret
from app.core.directory_policy import policy
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.amcs import AmcsCalibration, AmcsDevice, AmcsDeviceEvent, AmcsMeasurement
from app.modules.auth import Account
from app.modules.branches import Branch
from app.modules.chilling import Facility
from app.modules.distribution import Asset

amcs = Blueprint("amcs", __name__, url_prefix="/api/v1/amcs")
READERS = {"R01", "R02", "R03", "R04", "R05"}


def access(actor, action, roles, facility=None, device=None):
    synthetic(actor)
    guard = policy()
    if actor.role_code not in roles or action not in guard.grants.get((actor.role_code, "M24"), ()):
        abort(403)
    if actor.role_code in {"R01", "R02"}:
        granted = guard.assigned(actor.id, "L02", actor.organization_id)
    else:
        granted = facility is not None and guard.assigned(actor.id, "L03", facility.branch_id)
        if device is not None and actor.role_code == "R04":
            granted = granted and guard.assigned(actor.id, "L09", device.id)
    if not granted:
        abort(403)


def read_device(actor, id, action="read", roles=READERS, lock=False):
    statement = select(AmcsDevice).where(
        AmcsDevice.id == id, AmcsDevice.organization_id == actor.organization_id
    )
    row = db.session.scalar(statement.with_for_update() if lock else statement)
    if row is None:
        abort(404)
    facility = db.session.get(Facility, row.facility_id)
    access(actor, action, roles, facility, row)
    return row, facility


def credential(row):
    if db.session.scalar(
        select(Asset.id)
        .where(
            Asset.device_id == row.id,
            Asset.state != "available",
        )
        .limit(1)
    ):
        abort(403, description="Equipment is unavailable")
    token = request.headers.get("X-AMCS-Device-Token", "")
    if (
        not row.active
        or len(token) != 43
        or not token.isascii()
        or not compare_digest(digest(token), row.credential_digest)
    ):
        abort(403)


def commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409)


def project(device):
    stamp = now()
    return {
        "id": str(device.id),
        "identifier": device.identifier,
        "facility_id": str(device.facility_id),
        "equipment_reference": device.equipment_reference,
        "category": device.category,
        "transport": device.transport,
        "active": device.active,
        "connection": (
            "inactive"
            if not device.active
            else "online"
            if device.last_seen_at and stamp - device.last_seen_at < timedelta(minutes=2)
            else "unknown"
        ),
        "version": device.version,
        "mode": "simulator",
    }


@amcs.post("/devices")
@authenticated(fresh=True)
def register(_session, actor):
    access(actor, "create", {"R01"})
    keys = {"identifier", "facility_id", "equipment_reference", "category", "transport"}
    values = body(keys, keys)
    facility_id = typed_id(values["facility_id"])
    facility = db.session.scalar(
        select(Facility)
        .join(Branch)
        .where(
            Facility.id == facility_id,
            Facility.active.is_(True),
            Branch.organization_id == actor.organization_id,
            Branch.active.is_(True),
        )
    )
    if not facility:
        abort(404)
    if values["category"] not in ("analyzer", "scale", "printer") or values["transport"] not in (
        "serial",
        "usb",
        "network",
    ):
        abort(422)
    token = new_secret()
    row = AmcsDevice(
        organization_id=actor.organization_id,
        facility_id=facility.id,
        identifier=text_value(values["identifier"], 80),
        equipment_reference=text_value(values["equipment_reference"], 120),
        category=values["category"],
        transport=values["transport"],
        registered_by=actor.id,
        credential_digest=digest(token),
    )
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    event(actor, "amcs.device.register", "amcs_device", row.id)
    commit()
    return serialized({**project(row), "device_token": token}, 201, row)


@amcs.get("/devices")
@authenticated()
def devices(_session, actor):
    synthetic(actor)
    if actor.role_code not in READERS or "read" not in policy().grants.get(
        (actor.role_code, "M24"), ()
    ):
        abort(403)
    query = (
        select(AmcsDevice).join(Facility).where(AmcsDevice.organization_id == actor.organization_id)
    )
    if actor.role_code in {"R01", "R02"}:
        access(actor, "read", READERS)
    else:

        def scope(code, resource):
            return (
                select(ScopeAssignment.id)
                .where(
                    ScopeAssignment.account_id == actor.id,
                    ScopeAssignment.scope_code == code,
                    ScopeAssignment.resource_id == resource,
                    ScopeAssignment.revoked_at.is_(None),
                )
                .exists()
            )

        query = query.where(scope("L03", Facility.branch_id))
        if actor.role_code == "R04":
            query = query.where(scope("L09", AmcsDevice.id))
    rows = db.session.scalars(query.order_by(AmcsDevice.identifier).limit(100))
    return serialized([project(row) for row in rows])


@amcs.get("/devices/<uuid:id>")
@authenticated()
def detail(_session, actor, id):
    row, facility = read_device(actor, id)
    return serialized({**project(row), "branch_id": str(facility.branch_id)}, entity=row)


@amcs.post("/devices/<uuid:id>/<any(activate,deactivate):action>")
@authenticated(fresh=True)
def state(_session, actor, id, action):
    row, _ = read_device(actor, id, "approve" if action == "activate" else "update", {"R01"}, True)
    precondition(row)
    row.active = action == "activate"
    row.last_seen_at = None
    event(actor, f"amcs.device.{action}", "amcs_device", row.id)
    commit()
    return serialized(project(row), entity=row)


@amcs.post("/devices/<uuid:id>/assign")
@authenticated(fresh=True)
def assign(_session, actor, id):
    row, facility = read_device(actor, id, "manage", {"R01"}, True)
    account = db.session.get(Account, typed_id(body({"account_id"}, {"account_id"})["account_id"]))
    if not account or not account.active or account.organization_id != actor.organization_id:
        abort(404)
    if account.role_code != "R04" or not policy().assigned(account.id, "L03", facility.branch_id):
        abort(403)
    assignment = db.session.scalar(
        select(ScopeAssignment).where(
            ScopeAssignment.account_id == account.id,
            ScopeAssignment.scope_code == "L09",
            ScopeAssignment.resource_id == row.id,
        )
    )
    if assignment:
        assignment.revoked_at = None
    else:
        db.session.add(ScopeAssignment(account_id=account.id, scope_code="L09", resource_id=row.id))
    event(actor, "amcs.device.assign", "amcs_device", row.id)
    commit()
    return serialized({"id": str(row.id), "account_id": str(account.id)})


def timestamp(raw):
    try:
        stamp = datetime.fromisoformat(raw)
        if stamp.utcoffset() is None:
            raise ValueError
        return stamp
    except (TypeError, ValueError, OverflowError):
        abort(422, description="Use an ISO timestamp with an offset")


@amcs.post("/devices/<uuid:id>/calibrations")
@authenticated(fresh=True)
def calibration_request(_session, actor, id):
    row, _ = read_device(actor, id, "create", {"R01", "R04"}, True)
    keys = {"evidence", "expires_at"}
    values = body(keys, keys)
    expiry = timestamp(values["expires_at"])
    if row.category == "printer" or expiry <= now():
        abort(422)
    calibration = AmcsCalibration(
        device_id=id,
        requested_by=actor.id,
        evidence=text_value(values["evidence"], 240),
        expires_at=expiry,
    )
    db.session.add(calibration)
    db.session.flush()
    event(actor, "amcs.calibration.request", "amcs_calibration", calibration.id)
    commit()
    return serialized({"id": str(calibration.id), "state": "pending"}, 201, calibration)


@amcs.post("/devices/<uuid:id>/calibrations/<uuid:calibration_id>/approve")
@authenticated(fresh=True)
def calibration_approve(_session, actor, id, calibration_id):
    read_device(actor, id, "approve", {"R01"}, True)
    row = db.session.scalar(
        select(AmcsCalibration)
        .where(
            AmcsCalibration.id == calibration_id,
            AmcsCalibration.device_id == id,
        )
        .with_for_update()
    )
    if not row:
        abort(404)
    precondition(row)
    if row.requested_by == actor.id:
        abort(403)
    if row.approved_at is not None or row.expires_at <= now():
        abort(409)
    row.approved_at, row.reviewed_by = now(), actor.id
    event(actor, "amcs.calibration.review", "amcs_calibration", row.id)
    commit()
    return serialized({"id": str(row.id), "state": "approved"}, entity=row)


@amcs.get("/devices/<uuid:id>/events")
@authenticated()
def history(_session, actor, id):
    read_device(actor, id)
    rows = db.session.scalars(
        select(AmcsDeviceEvent)
        .where(AmcsDeviceEvent.device_id == id)
        .order_by(AmcsDeviceEvent.created_at.desc(), AmcsDeviceEvent.id.desc())
        .limit(100)
    )
    return serialized(
        [
            {
                "id": str(row.id),
                "kind": row.kind,
                "detail": row.detail,
                "server_at": row.created_at.isoformat(),
                "operator_id": str(row.operator_id),
            }
            for row in rows
        ]
    )


@amcs.post("/devices/<uuid:id>/events")
@authenticated()
def device_event(_session, actor, id):
    row, _ = read_device(actor, id, "sync", {"R03", "R04"}, True)
    data = body({"kind", "detail"}, {"kind", "detail"})
    kind = data["kind"]
    if kind not in ("heartbeat", "failure", "print_failure") or (
        kind == "print_failure" and row.category != "printer"
    ):
        abort(422)
    if kind == "heartbeat":
        credential(row)
        row.last_seen_at = now()
    else:
        row.last_seen_at = None
    receipt = AmcsDeviceEvent(
        device_id=id,
        operator_id=actor.id,
        kind=kind,
        detail=text_value(data["detail"], 240),
    )
    db.session.add(receipt)
    db.session.flush()
    event(actor, f"amcs.device.{kind}", "amcs_device", id)
    commit()
    return serialized({"id": str(receipt.id), "kind": kind}, 201)


def measurement_output(row):
    return {
        "id": str(row.id),
        "device_id": str(row.device_id),
        "identifier": row.device_identifier,
        "category": row.device_category,
        "branch_id": str(row.branch_id),
        "facility_id": str(row.facility_id),
        "equipment_reference": row.equipment_reference,
        "farmer_id": str(row.farmer_id),
        "collection_id": str(row.collection_id),
        "calibration_id": str(row.calibration_id) if row.calibration_id else None,
        "type": row.measure,
        "original_value": row.original_value,
        "unit": row.unit,
        "normalized_value": str(row.normalized_value),
        "normalized_unit": row.normalized_unit,
        "device_at": row.device_at.isoformat(),
        "server_at": row.created_at.isoformat(),
        "operator_id": str(row.operator_id),
        "source": row.source,
        "reason": row.reason,
        "failure_id": str(row.failure_id) if row.failure_id else None,
        "validation": row.validation,
        "correlation_id": str(row.correlation_id),
    }


@amcs.post("/devices/<uuid:id>/measurements")
@authenticated()
def capture(_session, actor, id):
    device, facility = read_device(actor, id, "create", {"R04"}, True)
    required = {"collection_id", "type", "value", "unit", "device_at", "correlation_id"}
    values = body(required | {"fallback_reason", "failure_id"}, required)
    manual = "fallback_reason" in values
    if manual:
        if not current_app.config["AMCS_MANUAL_FALLBACK"]:
            abort(403)
        reason = text_value(values["fallback_reason"], 240)
        failure = db.session.get(AmcsDeviceEvent, typed_id(values.get("failure_id")))
        if not failure or failure.device_id != id or failure.kind != "failure":
            abort(422)
    else:
        if "failure_id" in values:
            abort(422)
        credential(device)
        failure, reason = None, None
    collection = collection_for(
        actor, typed_id(values["collection_id"]), "collection.update_draft", lock=True
    )
    if not facility.active or collection.branch_id != facility.branch_id:
        abort(403)
    correlation = typed_id(values["correlation_id"])
    stamp = timestamp(values["device_at"])
    measured = text_value(values["type"], 16)
    original = text_value(values["value"], 32)
    unit = text_value(values["unit"], 12)
    existing = db.session.scalar(
        select(AmcsMeasurement).where(
            AmcsMeasurement.device_id == id, AmcsMeasurement.correlation_id == correlation
        )
    )
    source = "manual" if manual else "simulator"
    if existing:
        if (
            existing.operator_id,
            existing.collection_id,
            existing.measure,
            existing.original_value,
            existing.unit,
            existing.device_at,
            existing.source,
            existing.reason,
            existing.failure_id,
        ) != (
            actor.id,
            collection.id,
            measured,
            original,
            unit,
            stamp,
            source,
            reason,
            failure.id if failure else None,
        ):
            abort(409)
        return serialized(measurement_output(existing))
    clock = now()
    if collection.status not in {"draft", "held"}:
        abort(409)
    try:
        if stamp > clock + timedelta(seconds=30) or stamp < clock - timedelta(minutes=5):
            abort(422, description="Measurement timestamp is outside the capture window")
    except OverflowError:
        abort(422)
    calibration = None
    if not manual:
        calibration = db.session.scalar(
            select(AmcsCalibration)
            .where(
                AmcsCalibration.device_id == id,
                AmcsCalibration.approved_at <= stamp,
            )
            .order_by(AmcsCalibration.approved_at.desc(), AmcsCalibration.id.desc())
            .limit(1)
        )
        if not calibration or calibration.expires_at <= clock:
            abort(409, description="A current approved calibration is required")
    try:
        normalized, normalized_unit = Simulator(device.category).reading(measured, original, unit)
    except ValueError as error:
        abort(422, description=str(error))
    row = AmcsMeasurement(
        device_id=id,
        collection_id=collection.id,
        farmer_id=collection.farmer_id,
        branch_id=collection.branch_id,
        facility_id=facility.id,
        operator_id=actor.id,
        calibration_id=calibration.id if calibration else None,
        failure_id=failure.id if failure else None,
        device_identifier=device.identifier,
        device_category=device.category,
        equipment_reference=device.equipment_reference,
        source=source,
        measure=measured,
        original_value=original,
        unit=unit,
        normalized_value=normalized,
        normalized_unit=normalized_unit,
        device_at=stamp,
        correlation_id=correlation,
        validation="pending_quality",
        reason=reason,
    )
    db.session.add(row)
    if not manual:
        device.last_seen_at = clock
    db.session.flush()
    event(actor, "amcs.reading.capture", "amcs_measurement", row.id)
    commit()
    return serialized(measurement_output(row), 201)


@amcs.post("/devices/<uuid:id>/print")
@authenticated()
def print_receipt(_session, actor, id):
    device, facility = read_device(actor, id, "sync", {"R04"}, True)
    credential(device)
    if device.category != "printer":
        abort(422)
    values = body({"collection_id"}, {"collection_id"})
    collection = collection_for(actor, typed_id(values["collection_id"]), "collection.read")
    if not facility.active or collection.branch_id != facility.branch_id:
        abort(403)
    if collection.status != "finalized":
        abort(409)
    device.last_seen_at = now()
    event(actor, "amcs.receipt.print", "amcs_device", id)
    commit()
    return serialized(
        {
            "receipt_number": Simulator(device.category).render(collection.receipt_number),
            "mode": "simulator",
        }
    )


@amcs.get("/devices/<uuid:id>/measurements")
@authenticated()
def measurements(_session, actor, id):
    read_device(actor, id)
    query = select(AmcsMeasurement).where(AmcsMeasurement.device_id == id)
    if actor.role_code == "R04":
        query = query.where(AmcsMeasurement.operator_id == actor.id)
    rows = db.session.scalars(
        query.order_by(AmcsMeasurement.created_at.desc(), AmcsMeasurement.id.desc()).limit(100)
    )
    return serialized([measurement_output(row) for row in rows])
