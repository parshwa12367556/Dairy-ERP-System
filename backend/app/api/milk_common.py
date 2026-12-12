import re
from datetime import date
from decimal import Decimal

from flask import abort, current_app
from sqlalchemy import select

from app.api.branches import response
from app.core.auth_lifecycle import audit
from app.core.directory_policy import policy
from app.extensions import db
from app.modules.branches import Branch, Organization
from app.modules.collections import CollectionDraft

# Internal route keys are individually derived from WF05–WF07 and the module matrix.
RULES = {
    "collection.read": ("M05", "read", {"R01", "R03", "R04"}),
    "milk.collection.create": ("M05", "create", {"R01", "R03", "R04"}),
    "collection.update_draft": ("M05", "update", {"R01", "R03", "R04"}),
    "collection.shift": ("M05", "create", {"R01", "R03", "R04"}),
    "collection.finalize": ("M05", "create", {"R01", "R03", "R04"}),
    "milk.collection.request_correction": ("M05", "read", {"R01", "R03", "R04"}),
    "collection.request_cancellation": ("M05", "read", {"R01", "R03"}),
    "quality.read": ("M06", "read", {"R01", "R03", "R04", "R05"}),
    "quality.capture": ("M06", "create", {"R01", "R03", "R04", "R05"}),
    "quality.review": ("M06", "approve", {"R05"}),
    "quality.reject": ("M06", "reject", {"R05"}),
    "pricing.read": ("M07", "read", {"R01", "R02", "R03", "R04", "R05"}),
    "pricing.rate.create": ("M07", "create", {"R01"}),
    "pricing.rate.approve": ("M07", "approve", {"R01", "R02"}),
    "pricing.rate.reject": ("M07", "reject", {"R01", "R02"}),
}


def synthetic(actor):
    if not current_app.config["MILK_DEV_ENABLED"]:
        abort(404)
    org = db.session.get(Organization, actor.organization_id)
    isolated = current_app.testing and org and org.code.startswith("SMB-MILK-TEST-")
    if not org or (org.code != "SMB-DIRECTORY-SYNTHETIC" and not isolated):
        abort(403)


def require(actor, action, branch_id=None):
    synthetic(actor)
    rule = RULES.get(action)
    if not rule:
        abort(403)
    module, category, roles = rule
    guard = policy()
    if actor.role_code not in roles or category not in guard.grants.get(
        (actor.role_code, module), ()
    ):
        abort(403)
    if actor.role_code in {"R01", "R02"}:
        granted = guard.assigned(actor.id, "L02", actor.organization_id)
    else:
        granted = branch_id is not None and guard.assigned(actor.id, "L03", branch_id)
    if not granted:
        abort(403)


def branch_for(actor, id, action):
    require(actor, action, id)
    branch = db.session.scalar(
        select(Branch).where(
            Branch.id == id,
            Branch.organization_id == actor.organization_id,
        )
    )
    if not branch:
        abort(404)
    return branch


def collection_for(actor, id, action, *, lock=False):
    query = select(CollectionDraft).where(
        CollectionDraft.id == id, CollectionDraft.organization_id == actor.organization_id
    )
    item = db.session.scalar(query.with_for_update() if lock else query)
    if not item:
        abort(404)
    require(actor, action, item.branch_id)
    return item


def decimal_value(value, *, positive=False):
    if not isinstance(value, str) or not re.fullmatch(r"-?\d{1,12}(\.\d{1,6})?", value):
        abort(422, description="Use an exact decimal string")
    decimal = Decimal(value)
    if positive and decimal <= 0:
        abort(422)
    return decimal


def business_date(value):
    try:
        day = date.fromisoformat(value)
    except (ValueError, TypeError):
        abort(422)
    if day.isoformat() != value:
        abort(422)
    return day


def optional_money(value):
    return str(value) if value is not None else None


def event(actor, action, kind, resource_id):
    audit(actor.id, actor.id, action, resource_type=kind, resource_id=resource_id)


def serialized(data, code=200, entity=None):
    return response(data, code=code, entity=entity)
