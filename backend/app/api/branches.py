from flask import Blueprint, abort, g, jsonify
from sqlalchemy import select

from app.api.directory_validation import (
    PLACE_FIELDS,
    body,
    contacts,
    precondition,
    search,
    typed_id,
)
from app.core.auth_lifecycle import audit, authenticated, invalidate_challenges, now, revoke_all
from app.core.directory_policy import require, scoped
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.auth import Account
from app.modules.branches import Branch, BranchShift, ManagerAssignment, branch_number
from app.modules.chilling import Facility

branches = Blueprint("branches", __name__, url_prefix="/api/v1/branches")
FIELDS = {"name": 160, "contact": 32, **PLACE_FIELDS}
REQUIRED = {"name", "contact", "address", "village", "district", "state"}


def response(data, code=200, entity=None):
    output = jsonify(data=data, request_id=g.request_id)
    if entity is not None:
        output.set_etag(str(entity.version))
    return output, code


def project(branch):
    return {
        "id": str(branch.id),
        "code": branch.code,
        "active": branch.active,
        "version": branch.version,
        "configuration": branch.configuration,
        **{field: getattr(branch, field) for field in FIELDS},
    }


def branch_record(actor, branch_id, operation="branch.read", lock=False):
    query = select(Branch).where(
        Branch.id == branch_id, Branch.organization_id == actor.organization_id
    )
    branch = db.session.scalar(query.with_for_update() if lock else query)
    if branch is None:
        abort(404)
    require(actor, operation, branch=branch)
    return branch


def changes(branch, values):
    for key, value in contacts(values, FIELDS).items():
        setattr(branch, key, value)
    if "configuration" in values:
        config = values["configuration"]
        if not isinstance(config, dict) or config.keys() - {"collection_enabled"}:
            abort(422)
        if "collection_enabled" in config and type(config["collection_enabled"]) is not bool:
            abort(422)
        branch.configuration = config


def record(actor, branch, action, subject=None):
    audit(actor.id, subject or actor.id, action, resource_type="branch", resource_id=branch.id)


@branches.get("")
@authenticated()
def listing(_session, actor):
    query = scoped(select(Branch), actor, "branch.read", Branch)
    return response([project(b) for b in db.session.scalars(search(query, Branch))])


@branches.get("/<uuid:branch_id>")
@authenticated()
def detail(_session, actor, branch_id):
    branch = branch_record(actor, branch_id)
    result = project(branch)
    if actor.role_code == "R01":
        manager = current_manager(branch)
        result["manager_account_id"] = str(manager.account_id) if manager else None
    return response(result, entity=branch)


@branches.post("")
@authenticated(fresh=True)
def create(_session, actor):
    require(actor, "branch.create")
    values = body(set(FIELDS) | {"configuration"}, REQUIRED)
    branch = Branch(organization_id=actor.organization_id, active=False)
    changes(branch, values)
    branch.code = f"BR{db.session.scalar(select(branch_number.next_value())):03d}"
    db.session.add(branch)
    db.session.flush()
    db.session.add_all(
        BranchShift(branch_id=branch.id, name=name) for name in ("morning", "evening")
    )
    record(actor, branch, "branch.create")
    db.session.commit()
    return response(project(branch), 201, branch)


@branches.patch("/<uuid:branch_id>")
@authenticated(fresh=True)
def patch(_session, actor, branch_id):
    branch = branch_record(actor, branch_id, "branch.update", lock=True)
    precondition(branch)
    values = body(set(FIELDS) | {"configuration"})
    if not values:
        abort(422)
    changes(branch, values)
    record(actor, branch, "branch.update")
    db.session.commit()
    return response(project(branch), entity=branch)


def current_manager(branch):
    return db.session.scalar(
        select(ManagerAssignment).where(
            ManagerAssignment.branch_id == branch.id, ManagerAssignment.ended_at.is_(None)
        )
    )


def state(actor, branch_id, active):
    action = "branch.activate" if active else "branch.deactivate"
    branch = branch_record(actor, branch_id, action, lock=True)
    if branch.active == active:
        abort(409)
    manager = current_manager(branch)
    if active and not manager:
        abort(409)
    if manager:
        account = db.session.scalar(
            select(Account).where(Account.id == manager.account_id).with_for_update()
        )
        if active and (not account.active or account.role_code != "R03"):
            abort(409)
        if not active:
            revoke_all(account.id)
    branch.active = active
    record(actor, branch, action)
    db.session.commit()
    return response(project(branch), entity=branch)


@branches.post("/<uuid:branch_id>/activate")
@authenticated(fresh=True)
def activate(_session, actor, branch_id):
    return state(actor, branch_id, True)


@branches.post("/<uuid:branch_id>/deactivate")
@authenticated(fresh=True)
def deactivate(_session, actor, branch_id):
    return state(actor, branch_id, False)


def change_manager(actor, branch_id, replacing):
    action = "branch.replace_manager" if replacing else "branch.assign_manager"
    branch = branch_record(actor, branch_id, action, lock=True)
    new_id = typed_id(body({"account_id"}, {"account_id"})["account_id"])
    previous = current_manager(branch)
    if bool(previous) != replacing or (previous and new_id == previous.account_id):
        abort(409)
    ids = [new_id, previous.account_id] if previous else [new_id]
    locked = {
        account.id: account
        for account in db.session.scalars(
            select(Account)
            .where(Account.organization_id == branch.organization_id, Account.id.in_(ids))
            .order_by(Account.id)
            .with_for_update()
        )
    }
    target = locked.get(new_id)
    if not target or not target.active or target.role_code != "R03":
        abort(422)
    if db.session.scalar(
        select(ManagerAssignment.id).where(
            ManagerAssignment.account_id == target.id, ManagerAssignment.ended_at.is_(None)
        )
    ):
        abort(409)
    stamp = now()
    if previous:
        previous.ended_at = stamp
        old_scope = db.session.scalar(
            select(ScopeAssignment).where(
                ScopeAssignment.account_id == previous.account_id,
                ScopeAssignment.scope_code == "L03",
                ScopeAssignment.resource_id == branch.id,
            )
        )
        if old_scope:
            old_scope.revoked_at = stamp
        revoke_all(previous.account_id)
        invalidate_challenges(previous.account_id, "phone", "reset", "enroll", "mfa_login")
        db.session.flush()
    new_scope = db.session.scalar(
        select(ScopeAssignment).where(
            ScopeAssignment.account_id == target.id,
            ScopeAssignment.scope_code == "L03",
            ScopeAssignment.resource_id == branch.id,
        )
    )
    if new_scope:
        new_scope.revoked_at = None
    else:
        db.session.add(
            ScopeAssignment(account_id=target.id, scope_code="L03", resource_id=branch.id)
        )
    db.session.add(
        ManagerAssignment(
            organization_id=branch.organization_id, branch_id=branch.id, account_id=target.id
        )
    )
    record(actor, branch, action, target.id)
    db.session.commit()
    return response({"branch_id": str(branch.id), "manager_account_id": str(target.id)})


@branches.post("/<uuid:branch_id>/assign-manager")
@authenticated(fresh=True)
def assign(_session, actor, branch_id):
    return change_manager(actor, branch_id, False)


@branches.post("/<uuid:branch_id>/replace-manager")
@authenticated(fresh=True)
def replace(_session, actor, branch_id):
    return change_manager(actor, branch_id, True)


@branches.get("/<uuid:branch_id>/shifts")
@authenticated()
def shifts(_session, actor, branch_id):
    branch = branch_record(actor, branch_id)
    query = (
        select(BranchShift)
        .where(BranchShift.branch_id == branch.id)
        .order_by(BranchShift.name.desc())
    )
    return response([{"id": str(s.id), "name": s.name} for s in db.session.scalars(query)])


@branches.get("/<uuid:branch_id>/facilities")
@authenticated()
def facilities(_session, actor, branch_id):
    branch = branch_record(actor, branch_id)
    query = select(Facility).where(Facility.branch_id == branch.id).order_by(Facility.code)
    return response(
        [
            {"id": str(f.id), "code": f.code, "name": f.name, "active": f.active}
            for f in db.session.scalars(query)
        ]
    )
