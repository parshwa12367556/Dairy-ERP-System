from decimal import Decimal

from flask import Blueprint, abort, request
from sqlalchemy import select

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.milk_common import (
    branch_for,
    collection_for,
    decimal_value,
    event,
    serialized,
)
from app.core.auth_lifecycle import authenticated, now
from app.extensions import db
from app.modules.collections import CollectionDraft
from app.modules.quality import MilkQualityPolicy, MilkQualitySample

quality = Blueprint("milk_quality", __name__, url_prefix="/api/v1/quality")
MEASURES = {"fat", "snf", "clr", "lactometer", "density", "temperature", "acidity"}
TESTS = {"added_water", "adulteration"}
RESULTS = MEASURES | TESTS | {"evidence"}


def sample_data(sample):
    return {
        "id": str(sample.id),
        "collection_id": str(sample.collection_id),
        "policy_id": str(sample.policy_id),
        "version": sample.version,
        "status": sample.status,
        "source": sample.source,
        "evidence_reference": sample.evidence,
        "reason": sample.reason,
        "inspected_at": sample.inspected_at.isoformat() if sample.inspected_at else None,
        "reviewed_by": str(sample.reviewed_by) if sample.reviewed_by else None,
        "results": {
            name: str(getattr(sample, name)) if getattr(sample, name) is not None else None
            for name in sorted(MEASURES)
        },
        **{name: getattr(sample, name) for name in sorted(TESTS)},
    }


def new_sample(actor, collection, source):
    if source != "manual":
        abort(422, description="Hardware is disabled")
    if collection.status not in {"draft", "held"}:
        abort(409)
    if db.session.scalar(
        select(MilkQualitySample.id)
        .where(
            MilkQualitySample.collection_id == collection.id,
            MilkQualitySample.status.in_(("draft", "submitted")),
        )
        .limit(1)
    ):
        abort(409)
    policy = db.session.scalar(
        select(MilkQualityPolicy)
        .where(
            MilkQualityPolicy.organization_id == collection.organization_id,
            MilkQualityPolicy.milk_type == collection.milk_type,
            MilkQualityPolicy.mode == "synthetic",
        )
        .order_by(MilkQualityPolicy.revision.desc())
        .limit(1)
    )
    if not policy:
        abort(409, description="No synthetic quality policy is configured")
    sample = MilkQualitySample(
        collection_id=collection.id,
        policy_id=policy.id,
        submitted_by=actor.id,
        status="draft",
        source=source,
    )
    db.session.add(sample)
    db.session.flush()
    event(actor, "quality.sample.created", "quality_sample", sample.id)
    return sample


def apply_results(sample, values):
    for key, raw in values.items():
        if key in MEASURES:
            value = decimal_value(raw)
            if abs(value) >= 1_000_000:
                abort(422)
            if key in {"fat", "snf"} and not 0 <= value <= 100:
                abort(422)
            if key == "density" and value <= 0:
                abort(422)
            if key != "temperature" and value < 0:
                abort(422)
        elif key in TESTS:
            if type(raw) is not bool:
                abort(422)
            value = raw
        elif key == "evidence":
            value = text_value(raw, 160)
        else:
            abort(400)
        setattr(sample, key, value)


def submit_review(sample, collection):
    if (
        sample.fat is None
        or (sample.snf is None and sample.clr is None)
        or not sample.evidence
        or sample.added_water is None
        or sample.adulteration is None
    ):
        abort(422, description="Required readings and test evidence are missing")
    if collection.status not in {"draft", "held"} or sample.status != "draft":
        abort(409)
    sample.status = "submitted"
    collection.status = "review"


def get_sample(actor, id, action, lock=False):
    sample = db.session.get(MilkQualitySample, id)
    if not sample:
        abort(404)
    collection = collection_for(actor, sample.collection_id, action, lock=lock)
    if lock:
        db.session.refresh(sample, with_for_update=True)
    return sample, collection


@quality.post("/samples")
@authenticated()
def create(_session, actor):
    data = body({"collection_id", "source"}, {"collection_id", "source"})
    collection = collection_for(
        actor, typed_id(data["collection_id"]), "quality.capture", lock=True
    )
    sample = new_sample(actor, collection, data["source"])
    db.session.commit()
    return serialized(sample_data(sample), 201, sample)


@quality.get("/samples")
@authenticated()
def listing(_session, actor):
    branch = branch_for(actor, typed_id(request.args.get("branch_id")), "quality.read")
    query = (
        select(MilkQualitySample)
        .join(CollectionDraft)
        .where(
            CollectionDraft.organization_id == actor.organization_id,
            CollectionDraft.branch_id == branch.id,
        )
        .order_by(MilkQualitySample.created_at.desc())
        .limit(100)
    )
    return serialized([sample_data(sample) for sample in db.session.scalars(query)])


@quality.get("/samples/<uuid:id>")
@authenticated()
def detail(_session, actor, id):
    sample, _ = get_sample(actor, id, "quality.read")
    return serialized(sample_data(sample), entity=sample)


@quality.post("/samples/<uuid:id>/results")
@authenticated()
def results(_session, actor, id):
    sample, _ = get_sample(actor, id, "quality.capture", lock=True)
    precondition(sample)
    if sample.status != "draft" or sample.submitted_by != actor.id:
        abort(409)
    data = body(RESULTS)
    if not data:
        abort(422)
    apply_results(sample, data)
    event(actor, "quality.results.recorded", "quality_sample", id)
    db.session.commit()
    return serialized(sample_data(sample), entity=sample)


@quality.post("/samples/<uuid:id>/submit")
@authenticated()
def submit(_session, actor, id):
    sample, collection = get_sample(actor, id, "quality.capture", lock=True)
    precondition(sample)
    if sample.submitted_by != actor.id:
        abort(403)
    submit_review(sample, collection)
    event(actor, "quality.sample.submitted", "quality_sample", id)
    db.session.commit()
    return serialized(sample_data(sample), entity=sample)


def acceptable(sample, policy):
    if (
        policy.mode != "synthetic"
        or not sample.evidence
        or sample.fat is None
        or (sample.snf is None and sample.clr is None)
        or sample.added_water is not False
        or sample.adulteration is not False
    ):
        return False
    required = policy.rules.get("required", [])
    bounds = policy.rules.get("bounds", {})
    if not isinstance(required, list) or not isinstance(bounds, dict):
        return False
    for name in required:
        if name not in MEASURES or getattr(sample, name) is None:
            return False
    for name, interval in bounds.items():
        if name not in MEASURES or not isinstance(interval, list) or len(interval) != 2:
            return False
        value = getattr(sample, name)
        if value is None or not Decimal(interval[0]) <= value <= Decimal(interval[1]):
            return False
    return True


@quality.post("/samples/<uuid:id>/review")
@authenticated(fresh=True)
def review(_session, actor, id):
    values = body({"decision", "reason"}, {"decision"})
    decision = values["decision"]
    if decision not in ("accepted", "held", "rejected"):
        abort(422)
    action = "quality.reject" if decision == "rejected" else "quality.review"
    sample, collection = get_sample(actor, id, action, lock=True)
    precondition(sample)
    if sample.status != "submitted" or collection.status != "review":
        abort(409)
    if actor.id in (sample.submitted_by, collection.operator_id):
        abort(403)
    policy = db.session.get(MilkQualityPolicy, sample.policy_id)
    if decision == "accepted" and not acceptable(sample, policy):
        abort(409, description="Hold or reject milk that does not satisfy the selected policy")
    sample.reason = text_value(values.get("reason"), 240) if decision != "accepted" else None
    sample.status = collection.status = decision
    sample.reviewed_by, sample.inspected_at = actor.id, now()
    event(actor, "quality.sample." + decision, "quality_sample", id)
    db.session.commit()
    return serialized(sample_data(sample), entity=sample)


@quality.get("/policies")
@authenticated()
def policies(_session, actor):
    branch = branch_for(actor, typed_id(request.args.get("branch_id")), "quality.read")
    query = select(MilkQualityPolicy).where(
        MilkQualityPolicy.organization_id == branch.organization_id
    )
    return serialized(
        [
            {
                "id": str(p.id),
                "milk_type": p.milk_type,
                "revision": p.revision,
                "mode": p.mode,
                "rules": p.rules,
            }
            for p in db.session.scalars(query)
        ]
    )
