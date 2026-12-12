from flask import Blueprint, abort, current_app, request
from sqlalchemy import func, select

from app.api.directory_validation import typed_id
from app.api.milk_collections import receipt_data
from app.api.milk_common import branch_for, business_date, serialized
from app.core.auth_lifecycle import authenticated
from app.core.directory_policy import category, policy, scoped
from app.core.directory_seed import SEED_CODE
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.branches import Branch, BranchShift, Organization
from app.modules.collections import CollectionDraft, CollectionShiftRun
from app.modules.farmers import Farmer
from app.modules.pricing import CollectionPriceSnapshot
from app.modules.settlements import SettlementDutyGrant

portal = Blueprint("portal", __name__, url_prefix="/api/v1/portal")


def gate(actor, module, roles):
    return actor.role_code in roles and "read" in policy().grants.get((actor.role_code, module), ())


@portal.get("")
@authenticated()
def overview(_session, actor):
    role = actor.role_code
    guard = policy()
    is_org = role in {"R01", "R02", "R06"} and guard.assigned(
        actor.id, "L02", actor.organization_id
    )
    branch_ids = select(ScopeAssignment.resource_id).where(
        ScopeAssignment.account_id == actor.id,
        ScopeAssignment.scope_code == "L03",
        ScopeAssignment.revoked_at.is_(None),
    )
    org = db.session.get(Organization, actor.organization_id)
    synthetic = org and (
        org.code == SEED_CODE or (current_app.testing and org.code.startswith("SMB-MILK-TEST-"))
    )
    milk = bool(current_app.config["MILK_DEV_ENABLED"] and synthetic)
    finance = bool(current_app.config["FINANCE_DEV_ENABLED"] and synthetic)
    supply = bool(current_app.config["SUPPLY_DEV_ENABLED"] and synthetic)
    branch_read = bool(category(actor, "branch.read"))
    farmer_read = bool(category(actor, "farmer.read"))
    branch_choices = (
        branch_read
        or milk
        and any(
            gate(actor, module, roles)
            for module, roles in (
                ("M05", {"R01", "R03", "R04"}),
                ("M06", {"R01", "R03", "R04", "R05"}),
                ("M07", {"R01", "R02", "R03", "R04", "R05"}),
            )
        )
        or finance
        and gate(actor, "M08", {"R01", "R02", "R03", "R06"})
    )
    choices = []
    if branch_choices:
        query = select(Branch).where(Branch.organization_id == actor.organization_id)
        if not is_org:
            query = query.where(Branch.id.in_(branch_ids))
        choices = [
            {"id": str(b.id), "name": b.name, "code": b.code, "active": b.active}
            for b in db.session.scalars(query.order_by(Branch.code).limit(200))
        ]
    counts = {}
    if branch_read:
        query = scoped(select(Branch), actor, "branch.read", Branch).subquery()
        total, active = db.session.execute(
            select(func.count(), func.count().filter(query.c.active.is_(True))).select_from(query)
        ).one()
        counts.update(branches=total, active_branches=active)
    if farmer_read and role != "R11":
        query = scoped(select(Farmer), actor, "farmer.read", Farmer).subquery()
        total, active, pending = db.session.execute(
            select(
                func.count(),
                func.count().filter(query.c.active.is_(True)),
                func.count().filter(query.c.status == "pending"),
            ).select_from(query)
        ).one()
        counts.update(farmers=total, active_farmers=active, pending_farmers=pending)
    operational = bool(choices)
    duties = (
        set(
            db.session.scalars(
                select(SettlementDutyGrant.duty).where(SettlementDutyGrant.account_id == actor.id)
            )
        )
        if finance and role == "R02" and is_org
        else set()
    )
    return serialized(
        {
            "organization": org.name if org else "",
            "branches": choices,
            "counts": counts,
            "screens": {
                "branches": branch_read,
                "farmers": farmer_read and role != "R11",
                "own_profile": farmer_read and role == "R11",
                "collections": milk and operational and gate(actor, "M05", {"R01", "R03", "R04"}),
                "own_collections": milk and role == "R11" and gate(actor, "M05", {"R11"}),
                "quality": milk
                and operational
                and gate(actor, "M06", {"R01", "R03", "R04", "R05"}),
                "pricing": milk
                and operational
                and gate(actor, "M07", {"R01", "R02", "R03", "R04", "R05"}),
                "settlements": finance and gate(actor, "M08", {"R01", "R02", "R03", "R06"}),
                "own_finance": finance and role == "R11" and gate(actor, "M08", {"R11"}),
                "first_approval": "first" in duties,
                "second_authorization": "second" in duties,
                "reverse_journal": "reverse" in duties,
                "accounting": finance and is_org and gate(actor, "M14", {"R01", "R02", "R06"}),
                "inventory": supply and gate(actor, "M09", {"R01", "R02", "R03", "R07"}),
                "suppliers": supply and gate(actor, "M10", {"R01", "R06", "R08"}),
                "procurement": supply and gate(actor, "M11", {"R01", "R02", "R03", "R08"}),
            },
        }
    )


def own_collection_query(actor):
    if not current_app.config["MILK_DEV_ENABLED"] or not gate(actor, "M05", {"R11"}):
        abort(404)
    org = db.session.get(Organization, actor.organization_id)
    if not org or (
        org.code != SEED_CODE
        and not (current_app.testing and org.code.startswith("SMB-MILK-TEST-"))
    ):
        abort(404)
    if not policy().assigned(actor.id, "L05", actor.id):
        abort(403)
    return (
        select(CollectionDraft)
        .join(Farmer, Farmer.id == CollectionDraft.farmer_id)
        .where(
            CollectionDraft.organization_id == actor.organization_id,
            Farmer.organization_id == actor.organization_id,
            Farmer.active.is_(True),
            Farmer.account_id == actor.id,
            CollectionDraft.status == "finalized",
        )
    )


@portal.get("/farmer/collections")
@authenticated()
def own_collections(_session, actor):
    query = own_collection_query(actor).add_columns(CollectionPriceSnapshot).join(
        CollectionPriceSnapshot, CollectionPriceSnapshot.collection_id == CollectionDraft.id
    )
    if day := request.args.get("date"):
        query = query.where(CollectionDraft.business_date == business_date(day))
    return serialized(
        [
            {
                "id": str(row.id),
                "date": row.business_date.isoformat(),
                "shift": row.shift,
                "milk_type": row.milk_type,
                "quantity": str(row.quantity),
                "unit": row.unit,
                "status": row.status,
                "receipt_number": row.receipt_number,
                "fat": str(snapshot.fat),
                "snf": str(snapshot.snf) if snapshot.snf is not None else None,
                "payable": str(snapshot.amount),
            }
            for row, snapshot in db.session.execute(
                query.order_by(
                    CollectionDraft.business_date.desc(), CollectionDraft.id.desc()
                ).limit(100)
            )
        ]
    )


@portal.get("/farmer/collections/<uuid:id>/receipt")
@authenticated()
def own_receipt(_session, actor, id):
    item = db.session.scalar(own_collection_query(actor).where(CollectionDraft.id == id))
    if not item:
        abort(404)
    return receipt_data(item, branch_name=db.session.get(Branch, item.branch_id).name)


@portal.get("/collections/farmers")
@authenticated()
def collection_farmers(_session, actor):
    branch = branch_for(actor, typed_id(request.args.get("branch_id")), "milk.collection.create")
    query = select(Farmer).where(
        Farmer.organization_id == branch.organization_id,
        Farmer.branch_id == branch.id,
        Farmer.active.is_(True),
        Farmer.status == "active",
    )
    q = request.args.get("q", "").strip()[:100]
    if q:
        query = query.where(
            Farmer.code.icontains(q, autoescape=True) | Farmer.name.icontains(q, autoescape=True)
        )
    return serialized(
        [
            {"id": str(f.id), "code": f.code, "name": f.name}
            for f in db.session.scalars(query.order_by(Farmer.code).limit(50))
        ]
    )


@portal.get("/collections/shifts")
@authenticated()
def collection_shifts(_session, actor):
    branch = branch_for(actor, typed_id(request.args.get("branch_id")), "collection.read")
    day = business_date(request.args.get("date"))
    query = (
        select(BranchShift, CollectionShiftRun)
        .outerjoin(
            CollectionShiftRun,
            (CollectionShiftRun.branch_shift_id == BranchShift.id)
            & (CollectionShiftRun.business_date == day),
        )
        .where(BranchShift.branch_id == branch.id)
        .order_by(BranchShift.name)
    )
    return serialized(
        [
            {
                "name": shift.name,
                "id": str(run.id) if run else None,
                "status": ("closed" if run.closed_at else "open") if run else "unopened",
            }
            for shift, run in db.session.execute(query)
        ]
    )

