import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from ipaddress import IPv6Address
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from flask.testing import FlaskClient
from sqlalchemy import func, select
from test_auth import account
from test_branch_farmer import headers, user
from test_postgres import postgres  # noqa: F401

from app import create_app
from app.core.auth_lifecycle import now
from app.core.milk_pricing import calculate, from_clr
from app.extensions import db
from app.models import (
    Branch,
    BranchShift,
    CollectionDraft,
    CollectionPriceSnapshot,
    Farmer,
    FarmerPayable,
    IntakeOutbox,
    JournalEntry,
    MilkQualityPolicy,
    RawMilkMovement,
    ScopeAssignment,
    SecurityAudit,
    SourceBatch,
)

COLLECTIONS = "/api/v1/collections"
RATES = "/api/v1/pricing/rate-charts"
QUALITY = "/api/v1/quality/samples"


def test_t001_a_examples_and_rounding():
    d = Decimal
    cfg = SimpleNamespace(
        method="fat_only",
        basis="L",
        allow_density=False,
        fat_rate=d(8),
        snf_rate=d(0),
        precision=2,
        rounding="half_up",
        clr_formula=None,
    )
    assert calculate(cfg, d(10), "L", d(4)).amount == d("320")
    cfg.method, cfg.fat_rate, cfg.snf_rate = "fat_snf", d(450), d(250)
    cow = calculate(cfg, d(10), "L", d(4), d("8.5"))
    assert (cow.amount, cow.rate) == (d("392.50"), d("39.25"))
    assert calculate(cfg, d(10), "L", d(7), d("9.5")).amount == d("552.50")
    assert from_clr(d(28), d(4), {"divisor": "4", "fat_factor": ".25", "offset": ".44"}) == d(
        "8.44"
    )
    cfg.fat_rate, cfg.snf_rate = d("100.5"), d(0)
    assert calculate(cfg, d(1), "L", d(1), d(0)).amount == d("1.01")
    cfg.rounding = "half_even"
    assert calculate(cfg, d(1), "L", d(1), d(0)).amount == d("1.00")
    cfg.basis = "kg"
    with pytest.raises(ValueError):
        calculate(cfg, d(1), "L", d(1), d(0), density=d("1.02"))
    cfg.allow_density = True
    assert calculate(cfg, d(10), "L", d(1), d(0), density=d("1.02")).basis_quantity == d("10.2")
    with pytest.raises(ValueError):
        calculate(cfg, d(0), "kg", d(1), d(0))


@pytest.fixture()
def intake(request):
    request.getfixturevalue("postgres")
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"],
            "AUTH_ENABLED": True,
            "MILK_DEV_ENABLED": True,
            "AMCS_DEV_ENABLED": True,
            "AMCS_MANUAL_FALLBACK": True,
            "OFFLINE_DEV_ENABLED": True,
            "SUPPLY_DEV_ENABLED": True,
            "MANUFACTURING_DEV_ENABLED": True,
            "DISTRIBUTION_DEV_ENABLED": True,
            "DISTRIBUTION_DEV_POSTING": True,
            "FINANCE_DEV_ENABLED": True,
            "JWT_SECRET_KEY": "test-intake-signing-key-that-is-not-for-production",
            "AUTH_TOTP_KEY": Fernet.generate_key().decode(),
        }
    )
    test_ip = str(IPv6Address(uuid4().int))

    class IsolatedIntakeClient(FlaskClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.environ_base["REMOTE_ADDR"] = test_ip

    app.test_client_class = IsolatedIntakeClient
    with app.app_context():
        from app.models import Organization

        admin, _ = account("R01")
        org = db.session.get(Organization, admin.organization_id)
        org.code = "SMB-MILK-TEST-" + uuid4().hex[:12]
        checker, _ = user(admin, "R02")
        operator, _ = user(admin, "R04")
        inspector, _ = user(admin, "R05")
        branch = Branch(organization_id=org.id, code="BR-IN", name="Intake", active=True)
        other = Branch(organization_id=org.id, code="BR-OUT", name="Other", active=True)
        db.session.add_all([branch, other])
        db.session.flush()
        farmer = Farmer(
            organization_id=org.id,
            branch_id=branch.id,
            code="TEST-F01",
            name="Synthetic Intake Farmer",
            active=True,
            status="active",
            cow=True,
            buffalo=True,
        )
        db.session.add(farmer)
        for shift in ("morning", "evening"):
            db.session.add(BranchShift(branch_id=branch.id, name=shift))
        for principal in (admin, checker):
            db.session.add(
                ScopeAssignment(account_id=principal.id, scope_code="L02", resource_id=org.id)
            )
        for principal in (operator, inspector):
            db.session.add(
                ScopeAssignment(account_id=principal.id, scope_code="L03", resource_id=branch.id)
            )
        for milk in ("cow", "buffalo"):
            db.session.add(
                MilkQualityPolicy(
                    organization_id=org.id,
                    milk_type=milk,
                    revision=1,
                    mode="synthetic",
                    rules={"required": ["temperature"], "bounds": {"temperature": ["0", "12"]}},
                )
            )
        db.session.commit()
        yield SimpleNamespace(
            app=app,
            client=app.test_client(),
            admin=headers(admin),
            checker=headers(checker),
            operator=headers(operator),
            inspector=headers(inspector),
            branch=str(branch.id),
            other=str(other.id),
            farmer=str(farmer.id),
            day=now().astimezone(ZoneInfo("Asia/Kolkata")).date(),
        )


def post(ctx, path, actor, payload=None, version=None, key=None):
    headers = dict(getattr(ctx, actor))
    if version:
        headers["If-Match"] = version
    if key:
        headers["Idempotency-Key"] = key
    return ctx.client.post(path, json=payload, headers=headers)


def rate(ctx, *, start=None, milk="cow", approval=200):
    data = {
        "milk_type": milk,
        "method": "fat_snf",
        "basis": "L",
        "start_date": (start or ctx.day).isoformat(),
        "fat_rate": "450",
        "snf_rate": "250",
        "precision": 2,
        "rounding": "half_up",
        "allow_density": False,
        "clr_formula": {"divisor": "4", "fat_factor": "0.25", "offset": "0.44"},
    }
    assert post(ctx, RATES, "operator", data).status_code == 403
    created = post(ctx, RATES, "admin", data)
    assert created.status_code == 201, created.json
    url = RATES + "/" + created.json["data"]["id"]
    submitted = post(ctx, url + "/submit", "admin", version=created.headers["ETag"])
    assert submitted.status_code == 200, submitted.json
    assert (
        post(ctx, url + "/approve", "admin", version=submitted.headers["ETag"]).status_code == 403
    )
    review = post(ctx, url + "/approve", "checker", version=submitted.headers["ETag"])
    assert review.status_code == approval, review.json
    return review


def open_shift(ctx, shift="morning"):
    opened = post(
        ctx,
        COLLECTIONS + "/shifts/open",
        "operator",
        {"branch_id": ctx.branch, "date": ctx.day.isoformat(), "shift": shift},
    )
    assert opened.status_code == 201, opened.json
    return opened.json["data"]["id"]


def data(ctx, **updates):
    return dict(
        {
            "branch_id": ctx.branch,
            "farmer_id": ctx.farmer,
            "date": ctx.day.isoformat(),
            "shift": "morning",
            "milk_type": "cow",
            "quantity": "10",
            "unit": "L",
        },
        **updates,
    )


def draft(ctx, key=None):
    result = post(ctx, COLLECTIONS, "operator", data(ctx), key=key or uuid4().hex)
    assert result.status_code == 201, result.json
    return result


def review(ctx, created, decision="accepted", **updates):
    path = COLLECTIONS + "/" + created.json["data"]["id"]
    values = dict(
        {
            "fat": "4",
            "snf": "8.5",
            "temperature": "4",
            "evidence": "synthetic-test",
            "added_water": False,
            "adulteration": False,
        },
        **updates,
    )
    read = post(
        ctx, path + "/quality-readings", "operator", values, version=created.headers["ETag"]
    )
    assert read.status_code == 201, read.json
    target = QUALITY + "/" + read.json["data"]["id"] + "/review"
    reviewed = post(
        ctx,
        target,
        "inspector",
        {"decision": decision, "reason": "Synthetic review"},
        version=read.headers["ETag"],
    )
    assert reviewed.status_code == 200, reviewed.json
    item = ctx.client.get(path, headers=ctx.operator)
    return path, item.headers["ETag"]


def test_rate_maker_checker_future_overlap_and_history(intake):
    ctx = intake
    tomorrow = ctx.day.fromordinal(ctx.day.toordinal() + 1)
    future = rate(ctx, start=tomorrow)
    assert future.json["data"]["status"] == "approved"
    query = {"branch_id": ctx.branch, "milk_type": "cow", "date": ctx.day.isoformat()}
    assert (
        ctx.client.get(
            "/api/v1/pricing/applicable-rates", query_string=query, headers=ctx.operator
        ).status_code
        == 409
    )
    rate(ctx, approval=409)
    rate(ctx, milk="buffalo")
    url = RATES + "/" + future.json["data"]["id"]
    assert post(ctx, url + "/submit", "admin", version=future.headers["ETag"]).status_code == 409


def test_shift_scope_replay_and_concurrent_idempotency(intake):
    ctx = intake
    assert post(ctx, COLLECTIONS, "operator", data(ctx), key=uuid4().hex).status_code == 409
    run = open_shift(ctx)
    assert (
        post(
            ctx, COLLECTIONS, "operator", data(ctx, branch_id=ctx.other), key=uuid4().hex
        ).status_code
        == 403
    )
    assert post(ctx, COLLECTIONS, "inspector", data(ctx), key=uuid4().hex).status_code == 403
    assert (
        post(ctx, COLLECTIONS, "operator", data(ctx, quantity="0"), key=uuid4().hex).status_code
        == 422
    )
    key = uuid4().hex

    def submit(_):
        return ctx.app.test_client().post(
            COLLECTIONS, json=data(ctx), headers={**ctx.operator, "Idempotency-Key": key}
        )

    with ThreadPoolExecutor(max_workers=2) as worker:
        outcomes = list(worker.map(submit, range(2)))
    assert sorted(r.status_code for r in outcomes) == [200, 201]
    assert len({r.json["data"]["id"] for r in outcomes}) == 1
    assert post(ctx, COLLECTIONS, "operator", data(ctx, quantity="2"), key=key).status_code == 409
    assert post(ctx, COLLECTIONS + f"/shifts/{run}/close", "operator").status_code == 409
    farmer = db.session.get(Farmer, outcomes[0].json["data"]["farmer_id"])
    farmer.active = False
    farmer.status = "inactive"
    db.session.commit()
    assert post(ctx, COLLECTIONS, "operator", data(ctx), key=uuid4().hex).status_code == 409


def test_finalize_receipt_inventory_ledger_trace_and_rollback(intake, monkeypatch):
    ctx = intake
    rate(ctx)
    open_shift(ctx)
    created = draft(ctx)
    url = COLLECTIONS + "/" + created.json["data"]["id"]
    incomplete = post(
        ctx,
        url + "/quality-readings",
        "operator",
        {"fat": "4", "evidence": "synthetic", "added_water": False, "adulteration": False},
        version=created.headers["ETag"],
    )
    assert incomplete.status_code == 422
    path, version = review(ctx, created)
    assert ctx.client.get(path + "/receipt", headers=ctx.operator).json["data"]["payable"] is None
    from app.api import milk_collections

    original = milk_collections.post_intake

    def fail(item, amount):
        original(item, amount)
        raise RuntimeError("Synthetic failure before commit")

    with monkeypatch.context() as patch:
        patch.setattr(milk_collections, "post_intake", fail)
        assert post(ctx, path + "/finalize", "operator", version=version).status_code == 500
    id = created.json["data"]["id"]
    db.session.expire_all()
    assert db.session.get(CollectionDraft, id).status == "accepted"
    assert db.session.scalar(select(FarmerPayable).where(FarmerPayable.collection_id == id)) is None
    assert (
        db.session.scalar(
            select(CollectionPriceSnapshot).where(CollectionPriceSnapshot.collection_id == id)
        )
        is None
    )
    assert db.session.scalar(select(SourceBatch).where(SourceBatch.collection_id == id)) is None
    result = post(ctx, path + "/finalize", "operator", version=version)
    assert result.status_code == 200, result.json
    assert result.json["data"]["payable"] == "392.5000"
    assert result.json["data"]["receipt_type"] == "synthetic_finalized"
    assert post(ctx, path + "/finalize", "operator", version=version).status_code == 200
    payable = db.session.scalar(select(FarmerPayable).where(FarmerPayable.collection_id == id))
    batch = db.session.scalar(select(SourceBatch).where(SourceBatch.collection_id == id))
    movement = db.session.scalar(
        select(RawMilkMovement).where(RawMilkMovement.batch_id == batch.id)
    )
    journal = db.session.scalar(select(JournalEntry).where(JournalEntry.payable_id == payable.id))
    assert movement.quantity == 10 and movement.unit == "L"
    assert journal.debit == journal.credit == payable.amount == Decimal("392.50")
    assert db.session.scalar(select(IntakeOutbox).where(IntakeOutbox.collection_id == id))
    assert (
        db.session.scalar(
            select(func.count())
            .select_from(SecurityAudit)
            .where(
                SecurityAudit.resource_id == id,
                SecurityAudit.action == "collection.synthetic_finalized",
            )
        )
        == 1
    )
    assert (
        ctx.client.patch(
            path,
            json={"quantity": "9", "unit": "L"},
            headers={**ctx.operator, "If-Match": result.headers["ETag"]},
        ).status_code
        == 409
    )
    fix = post(ctx, path + "/correction-requests", "operator", {"reason": "Synthetic request"})
    assert fix.json["data"]["status"] == "pending_independent_review"
    summary = ctx.client.get(
        COLLECTIONS + "/summary",
        headers=ctx.operator,
        query_string={"branch_id": ctx.branch, "date": ctx.day.isoformat()},
    )
    assert summary.json["data"]["eligible_amount"] == "392.5000"


def test_held_rejected_and_missing_rate_never_post(intake):
    ctx = intake
    open_shift(ctx)
    for decision in ("held", "rejected", "accepted"):
        created = draft(ctx)
        route, version = review(ctx, created, decision)
        assert post(ctx, route + "/finalize", "operator", version=version).status_code == 409
        assert (
            ctx.client.get(route + "/receipt", headers=ctx.operator).json["data"]["payable"] is None
        )
        assert (
            db.session.scalar(
                select(FarmerPayable).where(
                    FarmerPayable.collection_id == created.json["data"]["id"]
                )
            )
            is None
        )
    # Closing an empty evening shift prohibits later intake.
    evening = open_shift(ctx, "evening")
    assert post(ctx, COLLECTIONS + f"/shifts/{evening}/close", "operator").status_code == 200
    assert (
        post(ctx, COLLECTIONS, "operator", data(ctx, shift="evening"), key=uuid4().hex).status_code
        == 409
    )
