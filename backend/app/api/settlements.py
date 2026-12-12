import hashlib
import json
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, request
from sqlalchemy import exists, func, select

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.milk_common import business_date, event, serialized
from app.core.auth_lifecycle import authenticated, now
from app.core.directory_policy import policy
from app.core.finance_posting import payment_journal
from app.core.payment_simulator import SCENARIOS, SyntheticProvider, evidence_dict
from app.core.settlement_policy import (
    business_today,
    can_act,
    cycle_start,
    financial_action,
    scope_read,
    settlement_amount,
    synthetic,
    upcoming_cycles,
)
from app.extensions import db
from app.modules.auth import Account
from app.modules.branches import Branch
from app.modules.collections import CollectionDraft
from app.modules.farmers import Farmer
from app.modules.intake_ledger import FarmerPayable, JournalEntry
from app.modules.pricing import CollectionPriceSnapshot
from app.modules.settlements import (
    FarmerSettlement,
    PaymentAttempt,
    PaymentExecutionIntent,
    PaymentProviderEvent,
    PaymentRequest,
    SettlementAllocation,
)

payments = Blueprint("settlements", __name__, url_prefix="/api/v1/payments")
provider = SyntheticProvider()


def settlement_data(row):
    return {
        "id": str(row.id),
        "farmer_id": str(row.farmer_id),
        "branch_id": str(row.branch_id),
        "cycle_date": row.cycle_date.isoformat(),
        "period_start": row.period_start.isoformat(),
        "opening": str(row.opening),
        "earnings": str(row.earnings),
        "amount": str(row.amount),
        "currency": "INR",
        "status": row.status,
        "version": row.version,
        "mode": "synthetic",
    }


def payment_data(row):
    return {
        "id": str(row.id),
        "settlement_id": str(row.settlement_id),
        "amount": str(row.amount),
        "currency": row.currency,
        "status": row.status,
        "version": row.version,
        "posted_at": row.posted_at.isoformat() if row.posted_at else None,
        "mode": "synthetic",
    }


def get_settlement(actor, id, action=None, lock=False):
    stmt = select(FarmerSettlement).where(
        FarmerSettlement.id == id,
        FarmerSettlement.organization_id == actor.organization_id,
    )
    row = db.session.scalar(stmt.with_for_update() if lock else stmt)
    if not row:
        abort(404)
    if action:
        financial_action(actor, row.organization_id, action)
    else:
        scope_read(actor, row, db.session.get(Farmer, row.farmer_id))
    return row


def get_payment(actor, id, action=None, lock=False):
    # Payment then settlement is the lock order for every payment mutation.
    stmt = (
        select(PaymentRequest)
        .join(FarmerSettlement)
        .where(PaymentRequest.id == id, FarmerSettlement.organization_id == actor.organization_id)
    )
    row = db.session.scalar(stmt.with_for_update(of=PaymentRequest) if lock else stmt)
    if not row:
        abort(404)
    return row, get_settlement(actor, row.settlement_id, action, lock)


def allocations(row, lock=False):
    query = (
        select(SettlementAllocation)
        .where(SettlementAllocation.settlement_id == row.id)
        .order_by(SettlementAllocation.payable_id)
    )
    return list(db.session.scalars(query.with_for_update() if lock else query))


def digest(row):
    terms = [
        str(row.id),
        str(row.organization_id),
        str(row.branch_id),
        str(row.farmer_id),
        row.cycle_date.isoformat(),
        row.period_start.isoformat(),
        format(row.amount, ".4f"),
        "INR",
        [(str(item.payable_id), format(item.amount, ".4f")) for item in allocations(row)],
    ]
    return hashlib.sha256(json.dumps(terms, separators=(",", ":")).encode()).hexdigest()


@payments.get("/cycles")
@authenticated()
def cycles(_session, actor):
    synthetic(actor)
    if "read" not in policy().grants.get((actor.role_code, "M08"), ()):
        abort(403)
    return serialized(
        [
            {
                "cycle_date": day.isoformat(),
                "default_start": cycle_start(day).isoformat(),
                "mode": "synthetic",
            }
            for day in upcoming_cycles(business_today())
        ]
    )


def settlements_query(actor):
    synthetic(actor)
    if "read" not in policy().grants.get((actor.role_code, "M08"), ()):
        abort(403)
    query = select(FarmerSettlement).where(
        FarmerSettlement.organization_id == actor.organization_id
    )
    if actor.role_code in {"R01", "R02", "R06"}:
        scope, key = "L02", FarmerSettlement.organization_id
    elif actor.role_code == "R03":
        scope, key = "L03", FarmerSettlement.branch_id
    elif actor.role_code == "R11":
        scope, key = "L05", Farmer.account_id
        query = query.join(Farmer, Farmer.id == FarmerSettlement.farmer_id).where(Farmer.active)
    else:
        abort(403)
    query = policy().scoped_query(query, actor, "M08", scope, key, FarmerSettlement.organization_id)
    if request.args.get("branch_id"):
        query = query.where(FarmerSettlement.branch_id == typed_id(request.args["branch_id"]))
    if request.args.get("farmer_id"):
        query = query.where(FarmerSettlement.farmer_id == typed_id(request.args["farmer_id"]))
    if request.args.get("cycle_date"):
        query = query.where(
            FarmerSettlement.cycle_date == business_date(request.args["cycle_date"])
        )
    return query


@payments.get("/settlements")
@authenticated()
def list_settlements(_session, actor):
    query = settlements_query(actor)
    return serialized(
        [
            settlement_data(s)
            for s in db.session.scalars(
                query.order_by(FarmerSettlement.created_at.desc()).limit(100)
            )
        ]
    )


@payments.get("/settlements/summary")
@authenticated()
def summary(_session, actor):
    scoped = settlements_query(actor).subquery()
    values = db.session.execute(
        select(scoped.c.status, func.count(), func.sum(scoped.c.amount)).group_by(scoped.c.status)
    )
    return serialized(
        [
            {"status": state, "count": count, "amount": str(amount), "mode": "synthetic"}
            for state, count, amount in values
        ]
    )


@payments.get("/settlements/<uuid:id>")
@authenticated()
def settlement_detail(_session, actor, id):
    row = get_settlement(actor, id)
    payment_id = db.session.scalar(select(PaymentRequest.id).where(PaymentRequest.settlement_id == id))
    return serialized(
        {
            **settlement_data(row),
            "payment_id": str(payment_id) if payment_id else None,
            "allocations": [
                {
                    "payable_id": str(item.payable_id),
                    "amount": str(item.amount),
                    "paid": bool(item.paid_at),
                }
                for item in allocations(row)
            ],
        },
        entity=row,
    )


def prepare_farmer(actor, farmer, cycle, start, overdue):
    query = (
        select(FarmerPayable, CollectionDraft.business_date)
        .join(CollectionDraft)
        .join(CollectionPriceSnapshot, CollectionPriceSnapshot.collection_id == CollectionDraft.id)
        .where(
            CollectionDraft.organization_id == actor.organization_id,
            CollectionDraft.branch_id == farmer.branch_id,
            CollectionDraft.farmer_id == farmer.id,
            CollectionDraft.status == "finalized",
            CollectionDraft.business_date < cycle,
            CollectionPriceSnapshot.amount == FarmerPayable.amount,
            FarmerPayable.amount > 0,
            ~exists().where(
                SettlementAllocation.payable_id == FarmerPayable.id,
                SettlementAllocation.released_at.is_(None),
            ),
        )
        .order_by(FarmerPayable.id)
        .with_for_update(of=FarmerPayable)
    )
    if not overdue:
        query = query.where(CollectionDraft.business_date >= start)
    selected = list(db.session.execute(query))
    opening = sum((payable.amount for payable, day in selected if day < start), Decimal(0))
    earnings = sum((payable.amount for payable, day in selected if day >= start), Decimal(0))
    net = settlement_amount(opening + earnings)
    if net <= 0 or net >= Decimal("1e15"):
        return None
    row = FarmerSettlement(
        organization_id=actor.organization_id,
        branch_id=farmer.branch_id,
        farmer_id=farmer.id,
        preparer_id=actor.id,
        cycle_date=cycle,
        period_start=start,
        status="prepared",
        opening=opening,
        earnings=earnings,
        amount=net,
    )
    db.session.add(row)
    db.session.flush()
    db.session.add_all(
        SettlementAllocation(settlement_id=row.id, payable_id=p.id, amount=p.amount)
        for p, _ in selected
    )
    event(actor, "settlement.prepared", "settlement", row.id)
    return row


@payments.post("/settlements")
@authenticated(fresh=True)
def prepare(_session, actor):
    financial_action(actor, actor.organization_id, "prepare")
    values = body(
        {"farmer_id", "branch_id", "cycle_date", "period_start", "include_overdue"}, {"cycle_date"}
    )
    if ("farmer_id" in values) == ("branch_id" in values):
        abort(422)
    cycle = business_date(values["cycle_date"])
    try:
        default = cycle_start(cycle)
    except ValueError:
        abort(422)
    start = business_date(values["period_start"]) if "period_start" in values else default
    overdue = values.get("include_overdue", False)
    if not default <= start < cycle or type(overdue) is not bool:
        abort(422)
    query = select(Farmer).where(Farmer.organization_id == actor.organization_id)
    if "farmer_id" in values:
        farmer = db.session.scalar(
            query.where(Farmer.id == typed_id(values["farmer_id"])).with_for_update()
        )
        if not farmer:
            abort(404)
        row = prepare_farmer(actor, farmer, cycle, start, overdue)
        if not row:
            abort(409, description="No eligible positive settlement balance")
        db.session.commit()
        return serialized(settlement_data(row), 201, row)
    branch_id = typed_id(values["branch_id"])
    if not db.session.scalar(
        select(Branch.id).where(
            Branch.id == branch_id, Branch.organization_id == actor.organization_id
        )
    ):
        abort(404)
    farmers = list(
        db.session.scalars(
            query.where(Farmer.branch_id == branch_id)
            .order_by(Farmer.id)
            .limit(101)
            .with_for_update()
        )
    )
    if len(farmers) > 100:
        abort(422, description="Use individual settlements for more than 100 farmers")
    result = [
        row for farmer in farmers if (row := prepare_farmer(actor, farmer, cycle, start, overdue))
    ]
    if not result:
        abort(409, description="No eligible positive settlements")
    db.session.commit()
    return serialized([settlement_data(row) for row in result], 201)


@payments.post("/settlements/<uuid:id>/submit")
@authenticated(fresh=True)
def submit(_session, actor, id):
    row = get_settlement(actor, id, "prepare", lock=True)
    precondition(row)
    if row.preparer_id != actor.id:
        abort(403)
    if row.status != "prepared":
        abort(409)
    row.status = "submitted"
    event(actor, "settlement.submitted", "settlement", id)
    db.session.commit()
    return serialized(settlement_data(row), entity=row)


def review(actor, id, approved):
    action = "payments.settlement.approve" if approved else "settlement.reject"
    row = get_settlement(actor, id, action, lock=True)
    precondition(row)
    if row.preparer_id == actor.id:
        abort(403)
    if row.status != "submitted":
        abort(409)
    row.first_approver_id = actor.id
    row.first_reviewed_at = now()
    if approved:
        row.first_digest = digest(row)
        row.status = "first_approved"
    else:
        row.status = "rejected"
        for entry in allocations(row, lock=True):
            entry.released_at = now()
    event(actor, action, "settlement", id)
    db.session.commit()
    return serialized(settlement_data(row), entity=row)


@payments.post("/settlements/<uuid:id>/approve")
@authenticated(fresh=True)
def approve(_session, actor, id):
    return review(actor, id, True)


@payments.post("/settlements/<uuid:id>/reject")
@authenticated(fresh=True)
def reject(_session, actor, id):
    return review(actor, id, False)


@payments.post("/requests")
@authenticated(fresh=True)
def request_payment(_session, actor):
    id = typed_id(body({"settlement_id"}, {"settlement_id"})["settlement_id"])
    row = get_settlement(actor, id, "prepare", lock=True)
    if row.preparer_id != actor.id:
        abort(403)
    if row.status != "first_approved" or not row.first_digest or digest(row) != row.first_digest:
        abort(409)
    existing = db.session.scalar(select(PaymentRequest).where(PaymentRequest.settlement_id == id))
    if existing:
        return serialized(payment_data(existing), entity=existing)
    request_row = PaymentRequest(
        settlement_id=id,
        beneficiary_id=row.farmer_id,
        amount=row.amount,
        currency="INR",
        digest=row.first_digest,
        status="pending_second",
    )
    db.session.add(request_row)
    db.session.flush()
    event(actor, "payment.requested", "payment", request_row.id)
    db.session.commit()
    return serialized(payment_data(request_row), 201, request_row)


@payments.get("/requests/<uuid:id>")
@authenticated()
def payment_detail(_session, actor, id):
    payment, _ = get_payment(actor, id)
    return serialized(payment_data(payment), entity=payment)


def valid_terms(payment, row):
    return (
        payment.amount == row.amount
        and payment.beneficiary_id == row.farmer_id
        and payment.currency == "INR"
        and payment.digest == row.first_digest == digest(row)
    )


@payments.post("/requests/<uuid:id>/second-authorize")
@authenticated(fresh=True)
def second(session, actor, id):
    payment, row = get_payment(actor, id, "payment.second_authorize", lock=True)
    precondition(payment)
    if not session.mfa_verified_at or actor.id in (row.preparer_id, row.first_approver_id):
        abort(403)
    if payment.status != "pending_second" or not valid_terms(payment, row):
        abort(409)
    payment.second_authorizer_id = actor.id
    payment.second_digest = payment.digest
    payment.second_at = now()
    payment.status = row.status = "second_authorized"
    event(actor, "payment.second_authorize", "payment", id)
    db.session.commit()
    return serialized(payment_data(payment), entity=payment)


def executing_identity(session, actor, payment, row):
    participants = (row.preparer_id, row.first_approver_id, payment.second_authorizer_id, actor.id)
    if not session.mfa_verified_at or None in participants or len(set(participants)) != 4:
        abort(403)
    for id, action in zip(
        participants[:3], ("prepare", "payments.settlement.approve", "payment.second_authorize")
    ):
        if not can_act(db.session.get(Account, id), row.organization_id, action):
            abort(403)
    if not valid_terms(payment, row) or payment.second_digest != payment.digest:
        abort(409)


def latest_attempt(payment):
    return db.session.execute(
        select(PaymentExecutionIntent, PaymentAttempt)
        .join(PaymentAttempt, PaymentAttempt.intent_id == PaymentExecutionIntent.id)
        .where(PaymentExecutionIntent.payment_id == payment.id)
        .order_by(PaymentExecutionIntent.ordinal.desc())
        .limit(1)
    ).one_or_none()


def store_evidence(attempt, payment, evidence):
    data = evidence_dict(evidence)
    exists = db.session.scalar(
        select(PaymentProviderEvent.id).where(PaymentProviderEvent.event_key == evidence.event_key)
    )
    if exists:
        return
    try:
        amount_matches = Decimal(evidence.amount) == payment.amount
    except InvalidOperation:
        amount_matches = False
    matches = (
        evidence.provider_request == attempt.provider_request
        and evidence.provider_transaction == f"SIM-TX-{attempt.id}"
        and evidence.beneficiary == str(payment.beneficiary_id)
        and evidence.currency == payment.currency
        and amount_matches
    )
    db.session.add(
        PaymentProviderEvent(
            attempt_id=attempt.id, event_key=evidence.event_key, evidence=data, matches=matches
        )
    )
    db.session.flush()


def settle_evidence(actor, id):
    payment, row = get_payment(actor, id, "payment.reconcile", lock=True)
    if payment.status == "posted":
        return serialized(payment_data(payment), entity=payment)
    latest = latest_attempt(payment)
    if not latest:
        abort(409)
    intent, attempt = latest
    evidence = list(
        db.session.scalars(
            select(PaymentProviderEvent)
            .where(PaymentProviderEvent.attempt_id == attempt.id)
            .order_by(PaymentProviderEvent.created_at.desc(), PaymentProviderEvent.id)
        )
    )
    success = next(
        (item for item in evidence if item.matches and item.evidence["outcome"] == "success"), None
    )
    failure = any(item.matches and item.evidence["outcome"] == "failed" for item in evidence)
    if success and not failure:
        if intent.digest != payment.digest or not valid_terms(payment, row):
            abort(409)
        parts = allocations(row, lock=True)
        if (
            any(item.paid_at or item.released_at for item in parts)
            or sum((item.amount for item in parts), Decimal(0)) != payment.amount
        ):
            abort(409)
        payment_journal(payment, row)
        stamp = now()
        for item in parts:
            item.paid_at = stamp
        payment.posted_at = stamp
        payment.status = row.status = "posted"
        attempt.status = "verified"
        event(actor, "payment.synthetic_verified_posted", "payment", id)
    elif failure and not success:
        attempt.status = payment.status = row.status = "failed"
        event(actor, "payment.synthetic_failed", "payment", id)
    else:
        if evidence or attempt.status != "authorized":
            attempt.status = (
                "pending"
                if evidence
                and all(item.matches and item.evidence["outcome"] == "pending" for item in evidence)
                else "uncertain"
            )
        payment.status = row.status = "reconciliation_required"
        event(actor, "payment.reconciliation_required", "payment", id)
    db.session.commit()
    return serialized(payment_data(payment), entity=payment)


def deliver(actor, payment, intent, attempt):
    # The intent and attempt have been committed. No retry is sent on uncertainty.
    get_payment(actor, payment.id, "payment.reconcile", lock=True)
    try:
        for item in provider.send(attempt, intent, payment):
            store_evidence(attempt, payment, item)
    except TimeoutError:
        attempt.status = "uncertain"
    db.session.commit()
    return settle_evidence(actor, payment.id)


def execute_payment(session, actor, id, retry):
    payment, row = get_payment(actor, id, "payments.transaction.execute", lock=True)
    key = text_value(request.headers.get("Idempotency-Key"), 160)
    scenario = body({"scenario"}, {"scenario"})["scenario"]
    if not isinstance(scenario, str) or scenario not in SCENARIOS:
        abort(422)
    existing = db.session.scalar(
        select(PaymentExecutionIntent).where(
            PaymentExecutionIntent.payment_id == id, PaymentExecutionIntent.idempotency_key == key
        )
    )
    if existing:
        if existing.executor_id != actor.id or existing.scenario != scenario:
            abort(409)
        return serialized(payment_data(payment), entity=payment)
    executing_identity(session, actor, payment, row)
    precondition(payment)
    latest = latest_attempt(payment)
    if retry:
        if payment.status != "failed" or not latest or latest[1].status != "failed":
            abort(409, description="Only a definitively failed transfer can be retried")
    elif payment.status != "second_authorized" or latest:
        abort(409)
    intent = PaymentExecutionIntent(
        payment_id=id,
        executor_id=actor.id,
        digest=payment.digest,
        ordinal=latest[0].ordinal + 1 if latest else 1,
        idempotency_key=key,
        scenario=scenario,
    )
    db.session.add(intent)
    db.session.flush()
    attempt = PaymentAttempt(
        intent_id=intent.id, provider_request=f"SIM-REQ-{intent.id}", status="authorized"
    )
    db.session.add(attempt)
    payment.status = row.status = "processing"
    event(actor, "payments.transaction.execute", "payment", id)
    db.session.commit()
    return deliver(actor, payment, intent, attempt)


@payments.post("/requests/<uuid:id>/execute")
@authenticated(fresh=True)
def execute(session, actor, id):
    return execute_payment(session, actor, id, False)


@payments.post("/requests/<uuid:id>/retry-request")
@authenticated(fresh=True)
def retry(session, actor, id):
    return execute_payment(session, actor, id, True)


@payments.post("/requests/<uuid:id>/reconcile")
@authenticated(fresh=True)
def reconcile(_session, actor, id):
    payment, _ = get_payment(actor, id, "payment.reconcile", lock=True)
    if payment.status in {"posted", "failed"}:
        return serialized(payment_data(payment), entity=payment)
    if payment.status not in {"processing", "reconciliation_required"}:
        abort(409)
    latest = latest_attempt(payment)
    if not latest:
        abort(409)
    _, attempt = latest
    existing = list(
        db.session.scalars(
            select(PaymentProviderEvent).where(PaymentProviderEvent.attempt_id == attempt.id)
        )
    )
    terminal = any(
        item.matches and item.evidence["outcome"] in {"success", "failed"} for item in existing
    )
    # A committed intent alone is not evidence a provider call happened.
    if not terminal and (existing or attempt.status == "uncertain"):
        store_evidence(attempt, payment, provider.lookup(attempt, payment))
    db.session.commit()
    return settle_evidence(actor, id)


@payments.get("/requests/<uuid:id>/receipt")
@authenticated()
def receipt(_session, actor, id):
    payment, _ = get_payment(actor, id)
    if payment.status != "posted":
        abort(409)
    journal = db.session.scalar(select(JournalEntry).where(JournalEntry.payment_id == id))
    return serialized(
        {
            **payment_data(payment),
            "receipt_number": f"SIM-{payment.id.hex.upper()}",
            "journal_id": str(journal.id),
        }
    )
