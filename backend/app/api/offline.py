import base64
import binascii
import hashlib
import json
from datetime import timedelta

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from flask import Blueprint, abort
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from app.api.amcs import timestamp
from app.api.directory_validation import body, text_value, typed_id
from app.api.milk_collections import DRAFT_FIELDS, create_draft
from app.api.milk_common import event, serialized, synthetic
from app.core.auth_lifecycle import authenticated, now
from app.core.directory_policy import policy
from app.extensions import db
from app.modules.auth import Account
from app.modules.branches import Branch
from app.modules.offline import OfflineDevice, OfflineGrant, OfflineReplay

offline = Blueprint("offline", __name__, url_prefix="/api/v1/offline")
OPERATION = "milk.collection.create"


def online_admin(actor):
    synthetic(actor)
    guard = policy()
    if (
        actor.role_code != "R01"
        or "manage" not in guard.grants.get((actor.role_code, "M05"), ())
        or not guard.assigned(actor.id, "L02", actor.organization_id)
    ):
        abort(403)


def operator_allowed(actor, branch):
    guard = policy()
    return (
        actor.active
        and branch.active
        and actor.organization_id == branch.organization_id
        and actor.role_code in {"R03", "R04"}
        and {"create", "sync"} <= guard.grants.get((actor.role_code, "M05"), frozenset())
        and guard.assigned(actor.id, "L03", branch.id)
    )


def decode(raw, length):
    if not isinstance(raw, str) or len(raw) != 4 * ((length + 2) // 3):
        abort(422)
    try:
        decoded = base64.b64decode(raw, validate=True)
    except (ValueError, binascii.Error):
        abort(422)
    if len(decoded) != length or base64.b64encode(decoded).decode() != raw:
        abort(422)
    return decoded


def scoped_device(actor, id):
    device = db.session.scalar(
        select(OfflineDevice)
        .join(Branch)
        .where(
            OfflineDevice.id == id,
            Branch.organization_id == actor.organization_id,
        )
        .with_for_update(of=OfflineDevice)
    )
    if not device:
        abort(404)
    return device, db.session.get(Branch, device.branch_id)


@offline.post("/devices")
@authenticated(fresh=True)
def register(_session, actor):
    online_admin(actor)
    keys = {"branch_id", "operator_id", "identifier", "public_key"}
    values = body(keys, keys)
    branch = db.session.get(Branch, typed_id(values["branch_id"]))
    operator = db.session.get(Account, typed_id(values["operator_id"]))
    if not branch or not operator or branch.organization_id != actor.organization_id:
        abort(404)
    if not operator_allowed(operator, branch):
        abort(403)
    decode(values["public_key"], 32)
    device = OfflineDevice(
        branch_id=branch.id,
        operator_id=operator.id,
        registered_by=actor.id,
        identifier=text_value(values["identifier"], 80),
        public_key=values["public_key"],
    )
    db.session.add(device)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    event(actor, "offline.device.register", "offline_device", device.id)
    db.session.commit()
    return serialized({"id": str(device.id)}, 201)


@offline.post("/devices/<uuid:id>/grants")
@authenticated(fresh=True)
def issue(_session, actor, id):
    online_admin(actor)
    device, branch = scoped_device(actor, id)
    keys = {"operation", "expires_at"}
    values = body(keys, keys)
    if values["operation"] != OPERATION:
        abort(422)
    expiry = timestamp(values["expires_at"])
    clock = now()
    if not clock < expiry <= clock + timedelta(hours=12):
        abort(422, description="Synthetic grant must expire within 12 hours")
    if device.revoked_at or not operator_allowed(
        db.session.get(Account, device.operator_id), branch
    ):
        abort(403)
    grant = OfflineGrant(
        device_id=id, issued_by=actor.id, operation=OPERATION, expires_at=expiry, created_at=clock
    )
    db.session.add(grant)
    db.session.flush()
    event(actor, "offline.grant.issue", "offline_grant", grant.id)
    db.session.commit()
    return serialized(
        {
            "id": str(grant.id),
            "device_id": str(id),
            "operator_id": str(device.operator_id),
            "branch_id": str(branch.id),
            "operation": grant.operation,
            "issued_at": grant.created_at.isoformat(),
            "expires_at": grant.expires_at.isoformat(),
        },
        201,
    )


@offline.post("/devices/<uuid:id>/revoke")
@authenticated(fresh=True)
def revoke_device(_session, actor, id):
    online_admin(actor)
    device, _ = scoped_device(actor, id)
    if not device.revoked_at:
        device.revoked_at = now()
        event(actor, "offline.device.revoke", "offline_device", id)
        db.session.commit()
    return serialized({"id": str(id), "revoked": True})


@offline.post("/devices/<uuid:id>/grants/<uuid:grant_id>/revoke")
@authenticated(fresh=True)
def revoke_grant(_session, actor, id, grant_id):
    online_admin(actor)
    scoped_device(actor, id)
    grant = db.session.get(OfflineGrant, grant_id)
    if not grant or grant.device_id != id:
        abort(404)
    if not grant.revoked_at:
        grant.revoked_at = now()
        event(actor, "offline.grant.revoke", "offline_grant", grant.id)
        db.session.commit()
    return serialized({"id": str(grant.id), "revoked": True})


def outcome(row):
    return {
        "id": str(row.id),
        "operation_id": str(row.operation_id),
        "status": row.status,
        "collection_id": str(row.collection_id) if row.collection_id else None,
        "conflict_code": row.conflict_code,
    }


@offline.post("/devices/<uuid:id>/replay")
@authenticated(fresh=True)
def replay(_session, actor, id):
    synthetic(actor)
    device, branch = scoped_device(actor, id)
    if device.revoked_at or device.operator_id != actor.id or not operator_allowed(actor, branch):
        abort(403)
    keys = {"grant_id", "operation_id", "operation", "captured_at", "payload", "signature"}
    values = body(keys, keys)
    grant = db.session.scalar(
        select(OfflineGrant)
        .where(OfflineGrant.id == typed_id(values["grant_id"]))
        .with_for_update()
    )
    clock = now()
    captured = timestamp(values["captured_at"])
    if not grant or grant.device_id != id or grant.revoked_at or grant.expires_at <= clock:
        abort(403)
    if captured < grant.created_at or captured > clock or values["operation"] != grant.operation:
        abort(422)
    operation_id = typed_id(values["operation_id"])
    payload = values["payload"]
    if (
        not isinstance(payload, dict)
        or payload.keys() != DRAFT_FIELDS
        or typed_id(payload["branch_id"]) != branch.id
    ):
        abort(422)
    envelope = {key: value for key, value in values.items() if key != "signature"}
    message = json.dumps(
        {"device_id": str(id), **envelope}, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")
    try:
        Ed25519PublicKey.from_public_bytes(decode(device.public_key, 32)).verify(
            decode(values["signature"], 64), message
        )
    except InvalidSignature:
        abort(403)
    fingerprint = hashlib.sha256(message).hexdigest()
    found = db.session.scalar(
        select(OfflineReplay).where(
            OfflineReplay.device_id == id,
            OfflineReplay.operation_id == operation_id,
        )
    )
    if found:
        if found.payload_digest != fingerprint:
            abort(409)
        return serialized(outcome(found), 200 if found.status == "accepted" else 409)
    collection_id, conflict = None, None
    try:
        with db.session.begin_nested():
            collection, _ = create_draft(actor, payload, f"offline:{operation_id}")
            collection_id = collection.id
    except HTTPException as error:
        if error.code not in {409, 412, 422}:
            raise
        conflict = error.code
    row = OfflineReplay(
        device_id=id,
        grant_id=grant.id,
        collection_id=collection_id,
        operator_id=actor.id,
        operation_id=operation_id,
        captured_at=captured,
        payload_digest=fingerprint,
        status="accepted" if collection_id else "conflict",
        conflict_code=conflict,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "offline.replay." + row.status, "offline_replay", row.id)
    db.session.commit()
    return serialized(outcome(row), 201 if collection_id else 409)
