import hashlib
import json
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.milk_common import (
    branch_for,
    business_date,
    collection_for,
    decimal_value,
    event,
    optional_money,
    serialized,
)
from app.api.milk_quality import (
    RESULTS,
    acceptable,
    apply_results,
    new_sample,
    sample_data,
    submit_review,
)
from app.api.milk_rates import applicable
from app.core.auth_lifecycle import authenticated, now
from app.core.intake_posting import post_intake
from app.core.milk_pricing import calculate
from app.extensions import db
from app.modules.branches import BranchShift
from app.modules.collections import CollectionCorrection, CollectionDraft, CollectionShiftRun
from app.modules.farmers import Farmer
from app.modules.pricing import CollectionPriceSnapshot
from app.modules.quality import MilkQualityPolicy, MilkQualitySample
from app.platform.models import IdempotencyRecord

collections = Blueprint("milk_collections", __name__, url_prefix="/api/v1/collections")


def project(item):
    return {
        "id": str(item.id),
        "branch_id": str(item.branch_id),
        "farmer_id": str(item.farmer_id),
        "date": item.business_date.isoformat(),
        "shift": item.shift,
        "milk_type": item.milk_type,
        "quantity": str(item.quantity),
        "unit": item.unit,
        "status": item.status,
        "version": item.version,
        "mode": "synthetic",
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def eligible(branch, farmer_id, milk_type):
    db.session.refresh(branch, with_for_update={"read": True})
    farmer = db.session.scalar(
        select(Farmer)
        .where(
            Farmer.id == farmer_id,
            Farmer.organization_id == branch.organization_id,
            Farmer.branch_id == branch.id,
        )
        .with_for_update(read=True)
    )
    if not farmer:
        abort(404)
    if not branch.active or not branch.configuration.get("collection_enabled", True):
        abort(409, description="Branch collection is disabled")
    if not farmer.active or farmer.status != "active" or not getattr(farmer, milk_type):
        abort(409, description="Farmer is not eligible")
    return farmer


def configured_shift(branch, label):
    if label not in ("morning", "evening"):
        abort(422)
    config = db.session.scalar(
        select(BranchShift).where(BranchShift.branch_id == branch.id, BranchShift.name == label)
    )
    if not config:
        abort(409, description="No configured branch shift")
    return config


def open_run(shift, day):
    run = db.session.scalar(
        select(CollectionShiftRun)
        .where(
            CollectionShiftRun.branch_shift_id == shift.id, CollectionShiftRun.business_date == day
        )
        .with_for_update(read=True)
    )
    if not run or run.closed_at:
        abort(409, description="Collection shift is closed")
    return run


def set_quantity(item, quantity, unit):
    if unit not in ("L", "kg"):
        abort(422)
    amount = decimal_value(quantity, positive=True)
    item.unit = unit
    item.quantity_litres = amount if unit == "L" else None
    item.quantity_kg = amount if unit == "kg" else None


def selected_branch(actor, action):
    return branch_for(actor, typed_id(request.args.get("branch_id")), action)


@collections.post("/shifts/open")
@authenticated(fresh=True)
def open_shift(_session, actor):
    values = body({"branch_id", "date", "shift"}, {"branch_id", "date", "shift"})
    branch = branch_for(actor, typed_id(values["branch_id"]), "collection.shift")
    if not branch.active or not branch.configuration.get("collection_enabled", True):
        abort(409)
    day = business_date(values["date"])
    if day > now().astimezone(ZoneInfo("Asia/Kolkata")).date():
        abort(422)
    shift = configured_shift(branch, values["shift"])
    run = CollectionShiftRun(branch_shift_id=shift.id, business_date=day, opened_by=actor.id)
    db.session.add(run)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    event(actor, "collection.shift.open", "collection_shift", run.id)
    db.session.commit()
    return serialized({"id": str(run.id), "status": "open"}, 201)


@collections.post("/shifts/<uuid:id>/close")
@authenticated(fresh=True)
def close_shift(_session, actor, id):
    result = db.session.execute(
        select(CollectionShiftRun, BranchShift.branch_id)
        .join(BranchShift, BranchShift.id == CollectionShiftRun.branch_shift_id)
        .where(CollectionShiftRun.id == id)
        .with_for_update(of=CollectionShiftRun)
    ).one_or_none()
    if not result:
        abort(404)
    run, branch_id = result
    branch_for(actor, branch_id, "collection.shift")
    if run.closed_at:
        abort(409)
    if db.session.scalar(
        select(CollectionDraft.id)
        .where(
            CollectionDraft.shift_run_id == run.id,
            CollectionDraft.status.in_(("draft", "review", "accepted")),
        )
        .limit(1)
    ):
        abort(409, description="Complete outstanding collections before closing this shift")
    run.closed_at, run.closed_by = now(), actor.id
    event(actor, "collection.shift.close", "collection_shift", run.id)
    db.session.commit()
    return serialized({"id": str(run.id), "status": "closed"})


@collections.get("")
@authenticated()
def listing(_session, actor):
    branch = selected_branch(actor, "collection.read")
    query = (
        select(CollectionDraft)
        .where(
            CollectionDraft.organization_id == actor.organization_id,
            CollectionDraft.branch_id == branch.id,
        )
        .order_by(CollectionDraft.created_at.desc())
        .limit(100)
    )
    if day := request.args.get("date"):
        query = query.where(CollectionDraft.business_date == business_date(day))
    if farmer_id := request.args.get("farmer_id"):
        query = query.where(CollectionDraft.farmer_id == typed_id(farmer_id))
    return serialized([project(item) for item in db.session.scalars(query)])


DRAFT_FIELDS = {"branch_id", "farmer_id", "date", "shift", "milk_type", "quantity", "unit"}


@collections.post("")
@authenticated()
def create(_session, actor):
    values = body(DRAFT_FIELDS, DRAFT_FIELDS)
    key = text_value(request.headers.get("Idempotency-Key"), 160)
    item, created = create_draft(actor, values, key)
    db.session.commit()
    return serialized(project(item), 201 if created else 200, item)


def create_draft(actor, values, key):
    branch = branch_for(actor, typed_id(values["branch_id"]), "milk.collection.create")
    day, shift = business_date(values["date"]), configured_shift(branch, values["shift"])
    milk_type = values["milk_type"]
    if milk_type not in ("cow", "buffalo"):
        abort(422)
    fingerprint = hashlib.sha256(
        json.dumps([str(actor.id), values], sort_keys=True).encode()
    ).hexdigest()
    inserted = db.session.scalar(
        insert(IdempotencyRecord)
        .values(
            organization_id=branch.organization_id,
            namespace="milk.collection.create",
            operation_key=key,
            payload_digest=fingerprint,
        )
        .on_conflict_do_nothing(index_elements=["organization_id", "namespace", "operation_key"])
        .returning(IdempotencyRecord.id)
    )
    if inserted is None:
        existing = db.session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.organization_id == branch.organization_id,
                IdempotencyRecord.namespace == "milk.collection.create",
                IdempotencyRecord.operation_key == key,
            )
        )
        if existing.payload_digest != fingerprint or not existing.outcome_reference:
            abort(409)
        item = collection_for(actor, typed_id(existing.outcome_reference), "milk.collection.create")
        return item, False
    run = open_run(shift, day)
    farmer = eligible(branch, typed_id(values["farmer_id"]), milk_type)
    item = CollectionDraft(
        organization_id=branch.organization_id,
        branch_id=branch.id,
        farmer_id=farmer.id,
        business_date=day,
        shift=shift.name,
        milk_type=milk_type,
        shift_run_id=run.id,
        operator_id=actor.id,
        status="draft",
    )
    set_quantity(item, values["quantity"], values["unit"])
    db.session.add(item)
    db.session.flush()
    db.session.get(IdempotencyRecord, inserted).outcome_reference = str(item.id)
    event(actor, "milk.collection.create", "collection", item.id)
    return item, True


@collections.get("/<uuid:id>")
@authenticated()
def detail(_session, actor, id):
    item = collection_for(actor, id, "collection.read")
    return serialized(project(item), entity=item)


@collections.patch("/<uuid:id>")
@authenticated()
def patch(_session, actor, id):
    item = collection_for(actor, id, "collection.update_draft", lock=True)
    precondition(item)
    if item.status != "draft" or item.operator_id != actor.id:
        abort(409)
    if db.session.scalar(
        select(MilkQualitySample.id).where(MilkQualitySample.collection_id == id).limit(1)
    ):
        abort(409, description="Measurements have already been recorded")
    fields = {"quantity", "unit"}
    values = body(fields, fields)
    set_quantity(item, values["quantity"], values["unit"])
    event(actor, "collection.draft.updated", "collection", id)
    db.session.commit()
    return serialized(project(item), entity=item)


@collections.post("/<uuid:id>/quality-readings")
@authenticated()
def readings(_session, actor, id):
    item = collection_for(actor, id, "quality.capture", lock=True)
    precondition(item)
    data = body(RESULTS, {"fat", "evidence", "added_water", "adulteration"})
    sample = new_sample(actor, item, "manual")
    apply_results(sample, data)
    submit_review(sample, item)
    event(actor, "quality.sample.submitted", "quality_sample", sample.id)
    db.session.commit()
    return serialized(sample_data(sample), 201, sample)


def snapshot_for(id):
    return db.session.scalar(
        select(CollectionPriceSnapshot).where(CollectionPriceSnapshot.collection_id == id)
    )


@collections.post("/<uuid:id>/finalize")
@authenticated(fresh=True)
def finalize(_session, actor, id):
    item = collection_for(actor, id, "collection.finalize", lock=True)
    if item.status == "finalized":
        return receipt_data(item)
    precondition(item)
    if item.status != "accepted":
        abort(409)
    branch = branch_for(actor, item.branch_id, "collection.finalize")
    shift = configured_shift(branch, item.shift)
    if open_run(shift, item.business_date).id != item.shift_run_id:
        abort(409)
    farmer = eligible(branch, item.farmer_id, item.milk_type)
    sample = db.session.scalar(
        select(MilkQualitySample)
        .where(MilkQualitySample.collection_id == id, MilkQualitySample.status == "accepted")
        .order_by(MilkQualitySample.created_at.desc())
        .limit(1)
    )
    if not sample or not acceptable(sample, db.session.get(MilkQualityPolicy, sample.policy_id)):
        abort(409)
    chart = applicable(item.organization_id, item.branch_id, item.milk_type, item.business_date)
    try:
        price = calculate(
            chart,
            item.quantity,
            item.unit,
            sample.fat,
            sample.snf,
            clr=sample.clr,
            density=sample.density,
        )
    except ValueError:
        abort(422)
    db.session.add(
        CollectionPriceSnapshot(
            collection_id=id,
            chart_id=chart.id,
            sample_id=sample.id,
            chart_version=chart.version,
            quantity=item.quantity,
            unit=item.unit,
            fat=price.fat,
            snf=price.snf,
            rate=price.rate,
            amount=price.amount,
            inputs={
                "method": chart.method,
                "basis": chart.basis,
                "fat_rate": str(chart.fat_rate),
                "snf_rate": str(chart.snf_rate),
                "basis_quantity": str(price.basis_quantity),
                "precision": chart.precision,
                "rounding": chart.rounding,
                "quality_policy_id": str(sample.policy_id),
                "farmer_name": farmer.name,
                "farmer_code": farmer.code,
            },
        )
    )
    post_intake(item, price.amount)
    item.status = "finalized"
    event(actor, "collection.synthetic_finalized", "collection", id)
    db.session.commit()
    return receipt_data(item)


def receipt_data(item, *, branch_name=None):
    snapshot = snapshot_for(item.id)
    farmer = db.session.get(Farmer, item.farmer_id)
    sample = (
        db.session.scalar(
            select(MilkQualitySample)
            .where(MilkQualitySample.collection_id == item.id)
            .order_by(MilkQualitySample.created_at.desc())
            .limit(1)
        )
        if not snapshot
        else None
    )
    return serialized(
        {
            **project(item),
            "receipt_number": item.receipt_number,
            **({"branch_name": branch_name} if branch_name else {}),
            "receipt_type": "synthetic_finalized" if snapshot else "provisional",
            "farmer_code": snapshot.inputs.get("farmer_code", farmer.code)
            if snapshot
            else farmer.code,
            "farmer_name": snapshot.inputs.get("farmer_name", farmer.name)
            if snapshot
            else farmer.name,
            "fat": optional_money(snapshot.fat if snapshot else sample.fat if sample else None),
            "snf": optional_money(snapshot.snf if snapshot else sample.snf if sample else None),
            "rate": optional_money(snapshot.rate) if snapshot else None,
            "payable": optional_money(snapshot.amount) if snapshot else None,
        },
        entity=item,
    )


@collections.get("/<uuid:id>/receipt")
@authenticated()
def receipt(_session, actor, id):
    return receipt_data(collection_for(actor, id, "collection.read"))


def correction(actor, id, kind, action):
    item = collection_for(actor, id, action, lock=True)
    if item.status != "finalized":
        abort(409)
    reason = text_value(body({"reason"}, {"reason"})["reason"], 240)
    correction = CollectionCorrection(
        collection_id=id, kind=kind, requested_by=actor.id, reason=reason
    )
    db.session.add(correction)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    event(actor, action, "collection", id)
    db.session.commit()
    return serialized({"id": str(correction.id), "status": "pending_independent_review"}, 201)


@collections.post("/<uuid:id>/correction-requests")
@authenticated(fresh=True)
def request_correction(_session, actor, id):
    return correction(actor, id, "correction", "milk.collection.request_correction")


@collections.post("/<uuid:id>/cancellation-requests")
@authenticated(fresh=True)
def request_cancellation(_session, actor, id):
    return correction(actor, id, "cancellation", "collection.request_cancellation")


@collections.get("/summary")
@authenticated()
def summary(_session, actor):
    branch = selected_branch(actor, "collection.read")
    day = business_date(request.args.get("date"))
    quantity = func.coalesce(CollectionDraft.quantity_litres, CollectionDraft.quantity_kg)
    snap = CollectionPriceSnapshot
    item = CollectionDraft
    rows = db.session.execute(
        select(
            item.shift,
            item.milk_type,
            item.unit,
            item.status,
            func.count(item.id),
            func.sum(quantity),
            func.sum(snap.amount),
            func.sum(snap.fat * snap.quantity),
            func.sum(snap.snf * snap.quantity),
            func.sum(snap.quantity),
            func.sum(snap.quantity).filter(snap.snf.is_not(None)),
        )
        .outerjoin(snap, snap.collection_id == item.id)
        .where(
            item.organization_id == actor.organization_id,
            item.branch_id == branch.id,
            item.business_date == day,
        )
        .group_by(item.shift, item.milk_type, item.unit, item.status)
    )
    totals = {}
    counts = {"accepted": 0, "held": 0, "rejected": 0, "finalized": 0}
    amount = Decimal(0)
    for shift, milk, unit, status, count, qty, value, fat, snf, fat_qty, snf_qty in rows:
        if status in counts:
            counts[status] += count
        if status == "finalized":
            group = totals.setdefault((shift, milk, unit), [Decimal(0)] * 5)
            for i, v in enumerate((qty, fat, snf, fat_qty, snf_qty)):
                group[i] += v or Decimal(0)
            amount += value or Decimal(0)
    groups = [
        {
            "shift": shift,
            "milk_type": milk,
            "unit": unit,
            "quantity": str(qty),
            "weighted_fat": str((fat / fqty).quantize(Decimal(".000001"))) if fqty else None,
            "weighted_snf": str((snf / sqty).quantize(Decimal(".000001"))) if sqty else None,
        }
        for (shift, milk, unit), (qty, fat, snf, fqty, sqty) in sorted(totals.items())
    ]
    unit_totals = {
        unit: str(sum(Decimal(g["quantity"]) for g in groups if g["unit"] == unit))
        for unit in {g["unit"] for g in groups}
    }
    return serialized(
        {
            "date": day.isoformat(),
            "counts": counts,
            "finalized_groups": groups,
            "quantity_by_unit": unit_totals,
            "eligible_amount": str(amount),
        }
    )
