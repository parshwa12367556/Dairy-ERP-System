import hmac
import json
import re
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, current_app
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.branches import response
from app.api.directory_validation import (
    PLACE_FIELDS,
    body,
    contacts,
    phone,
    precondition,
    search,
    text_value,
    typed_id,
)
from app.core.auth_lifecycle import (
    audit,
    authenticated,
    invalidate_challenges,
    now,
    revoke_all,
    simulator_enabled,
)
from app.core.credentials import decrypt_secret, encrypt_totp, hasher
from app.core.directory_policy import require, scoped
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.auth import Account
from app.modules.branches import Branch
from app.modules.farmers import Farmer, FarmerChangeRequest, farmer_number

farmers = Blueprint("farmers", __name__, url_prefix="/api/v1/farmers")
ROUTINE = {"name": 160, **PLACE_FIELDS}
REGISTRATION = {
    "branch_id",
    "registered_phone",
    "alternative_phone",
    "milk_types",
    "bank",
    *ROUTINE,
}
REQUIRED = {"branch_id", "registered_phone", "milk_types", "name", "address", "village", "state"}


def projection(farmer, actor):
    data = {
        "id": str(farmer.id),
        "code": farmer.code,
        "branch_id": str(farmer.branch_id),
        "status": farmer.status,
        "version": farmer.version,
        "registration_date": farmer.registration_date.isoformat()
        if farmer.registration_date
        else None,
        "milk_types": [milk for milk in ("cow", "buffalo") if getattr(farmer, milk)],
        **{name: getattr(farmer, name) for name in ROUTINE},
    }
    if actor.role_code in {"R01", "R11"} and farmer.bank_last4:
        data["bank_account_masked"] = "****" + farmer.bank_last4
    return data


def read_farmer(actor, farmer_id, operation, lock=False):
    query = select(Farmer).where(
        Farmer.id == farmer_id, Farmer.organization_id == actor.organization_id
    )
    farmer = db.session.scalar(query.with_for_update() if lock else query)
    if farmer is None:
        abort(404)
    require(actor, operation, farmer=farmer)
    return farmer


def require_active_branch(actor, branch_id, operation):
    branch = db.session.scalar(
        select(Branch)
        .where(
            Branch.id == branch_id,
            Branch.organization_id == actor.organization_id,
        )
        .with_for_update(read=True)
    )
    if not branch:
        abort(404)
    require(actor, operation, branch=branch)
    if not branch.active:
        abort(409)
    return branch


def fingerprint(farmer, contact):
    name, village, state = (
        " ".join(getattr(farmer, key).casefold().split()) for key in ("name", "village", "state")
    )
    parts = json.dumps([str(farmer.organization_id), name, village, state, contact])
    return hmac.digest(
        current_app.config["AUTH_TOTP_KEY"].encode("ascii"), parts.encode(), "sha256"
    ).hex()


def record(actor, farmer, action):
    audit(
        actor.id,
        farmer.account_id or actor.id,
        action,
        resource_type="farmer",
        resource_id=farmer.id,
    )


def bank_payload(value):
    keys = {"account_holder", "bank_name", "account_number", "ifsc"}
    if not isinstance(value, dict) or value.keys() != keys:
        abort(422)
    bank = {key: text_value(item, 120) for key, item in value.items()}
    bank["ifsc"] = bank["ifsc"].upper()
    if not re.fullmatch(r"[0-9]{6,24}", bank["account_number"]) or not re.fullmatch(
        r"[A-Z]{4}0[A-Z0-9]{6}", bank["ifsc"]
    ):
        abort(422)
    return encrypt_totp(json.dumps(bank)), bank["account_number"][-4:]


def commit_conflict():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409)


@farmers.get("")
@authenticated()
def listing(_session, actor):
    query = scoped(select(Farmer), actor, "farmer.read", Farmer)
    return response([projection(f, actor) for f in db.session.scalars(search(query, Farmer))])


@farmers.get("/me")
@authenticated()
def me(_session, actor):
    if actor.role_code != "R11":
        abort(403)
    query = scoped(select(Farmer), actor, "farmer.read", Farmer).where(
        Farmer.account_id == actor.id
    )
    farmer = db.session.scalar(query)
    if not farmer:
        abort(404)
    return response(projection(farmer, actor), entity=farmer)


@farmers.get("/<uuid:farmer_id>")
@authenticated()
def detail(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmer.read")
    return response(projection(farmer, actor), entity=farmer)


@farmers.post("")
@authenticated(fresh=True)
def register(_session, actor):
    if not simulator_enabled():
        abort(404)
    data = body(REGISTRATION, REQUIRED)
    branch = require_active_branch(actor, typed_id(data["branch_id"]), "farmer.register")
    contact = phone(data["registered_phone"])
    variants = data["milk_types"]
    if (
        not isinstance(variants, list)
        or not variants
        or len(variants) > 2
        or any(not isinstance(value, str) or value not in {"cow", "buffalo"} for value in variants)
        or len(set(variants)) != len(variants)
    ):
        abort(422)
    farmer = Farmer(
        organization_id=branch.organization_id,
        branch_id=branch.id,
        registered_by=actor.id,
        registration_date=now().astimezone(ZoneInfo("Asia/Kolkata")).date(),
        cow="cow" in variants,
        buffalo="buffalo" in variants,
        **contacts(data, ROUTINE),
    )
    if data.get("alternative_phone") is not None:
        farmer.alternative_phone_ciphertext = encrypt_totp(phone(data["alternative_phone"]))
    if data.get("bank") is not None:
        farmer.bank_ciphertext, farmer.bank_last4 = bank_payload(data["bank"])
    farmer.duplicate_key = fingerprint(farmer, contact)
    if db.session.scalar(
        select(Farmer.id).where(
            Farmer.organization_id == farmer.organization_id,
            Farmer.duplicate_key == farmer.duplicate_key,
        )
    ):
        abort(409)
    farmer.code = f"F{db.session.scalar(select(farmer_number.next_value())):06d}"
    account = Account(
        organization_id=farmer.organization_id,
        login_id=farmer.code,
        password_hash=hasher.hash(contact),
        role_code="R11",
        active=False,
        temporary_password=True,
        phone_ciphertext=encrypt_totp(contact),
    )
    db.session.add(account)
    try:
        db.session.flush()
        farmer.account_id = account.id
        db.session.add(farmer)
        db.session.flush()
        record(actor, farmer, "farmer.register")
    except IntegrityError:
        db.session.rollback()
        abort(409)
    commit_conflict()
    return response(projection(farmer, actor), 201, farmer)


@farmers.patch("/<uuid:farmer_id>")
@authenticated(fresh=True)
def patch(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmer.update_routine", lock=True)
    precondition(farmer)
    values = contacts(body(ROUTINE), ROUTINE)
    if not values or farmer.status == "inactive":
        abort(422)
    for key, value in values.items():
        setattr(farmer, key, value)
    if farmer.account_id:
        account = db.session.get(Account, farmer.account_id)
        farmer.duplicate_key = fingerprint(farmer, decrypt_secret(account.phone_ciphertext))
    if farmer.status == "verified":
        farmer.status = "pending"
        farmer.verification_reference = None
        farmer.verified_at = None
        farmer.verified_by = None
    record(actor, farmer, "farmer.update_routine")
    commit_conflict()
    return response(projection(farmer, actor), entity=farmer)


@farmers.post("/<uuid:farmer_id>/verify")
@authenticated(fresh=True)
def verify(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmers.profile.approve", lock=True)
    if farmer.status != "pending" or not farmer.account_id:
        abort(409)
    if actor.id == farmer.registered_by:
        abort(403)
    evidence = text_value(body({"reference"}, {"reference"})["reference"], 160)
    farmer.verification_reference = evidence
    farmer.verified_by, farmer.verified_at = actor.id, now()
    farmer.status = "verified"
    record(actor, farmer, "farmers.profile.approve")
    db.session.commit()
    return response(projection(farmer, actor), entity=farmer)


@farmers.post("/<uuid:farmer_id>/activate")
@authenticated(fresh=True)
def activate(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmer.activate_verified", lock=True)
    if farmer.status != "verified" or not farmer.verified_by:
        abort(409)
    require_active_branch(actor, farmer.branch_id, "farmer.activate_verified")
    account = db.session.scalar(
        select(Account).where(Account.id == farmer.account_id).with_for_update()
    )
    if not account or account.role_code != "R11" or account.active:
        abort(409)
    account.active = farmer.active = True
    farmer.status = "active"
    db.session.add(ScopeAssignment(account_id=account.id, scope_code="L05", resource_id=account.id))
    record(actor, farmer, "farmer.activate_verified")
    commit_conflict()
    return response(projection(farmer, actor), entity=farmer)


@farmers.post("/<uuid:farmer_id>/deactivate")
@authenticated(fresh=True)
def deactivate(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmer.deactivate", lock=True)
    if farmer.status != "active":
        abort(409)
    farmer.active = False
    farmer.status = "inactive"
    if farmer.account_id:
        account = db.session.scalar(
            select(Account).where(Account.id == farmer.account_id).with_for_update()
        )
        account.active = False
        revoke_all(account.id)
        invalidate_challenges(account.id, "phone", "reset", "enroll", "mfa_login", "recovery_code")
    record(actor, farmer, "farmer.deactivate")
    db.session.commit()
    return response(projection(farmer, actor), entity=farmer)


@farmers.post("/<uuid:farmer_id>/transfer-requests")
@authenticated(fresh=True)
def request_transfer(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmer.request_transfer", lock=True)
    data = body({"target_branch_id", "reason"}, {"target_branch_id", "reason"})
    target = db.session.scalar(
        select(Branch).where(
            Branch.id == typed_id(data["target_branch_id"]),
            Branch.organization_id == farmer.organization_id,
            Branch.active.is_(True),
        )
    )
    if target is None:
        abort(404)
    if target.id == farmer.branch_id or not farmer.active:
        abort(409)
    item = FarmerChangeRequest(
        farmer_id=farmer.id,
        requested_by=actor.id,
        kind="transfer",
        target_branch_id=target.id,
        context={"reason": text_value(data["reason"], 240)},
    )
    db.session.add(item)
    record(actor, farmer, "farmer.request_transfer")
    commit_conflict()
    return response({"request_id": str(item.id), "status": item.status}, 201)


@farmers.post("/<uuid:farmer_id>/bank-change-requests")
@authenticated(fresh=True)
def request_bank(_session, actor, farmer_id):
    farmer = read_farmer(actor, farmer_id, "farmer.request_bank_change", lock=True)
    if not farmer.active:
        abort(409)
    cipher, _ = bank_payload(body({"bank"}, {"bank"})["bank"])
    item = FarmerChangeRequest(
        farmer_id=farmer.id, requested_by=actor.id, kind="bank", protected_payload=cipher
    )
    db.session.add(item)
    record(actor, farmer, "farmer.request_bank_change")
    commit_conflict()
    return response({"request_id": str(item.id), "status": item.status}, 201)
