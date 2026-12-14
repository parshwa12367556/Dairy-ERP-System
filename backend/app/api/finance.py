from decimal import Decimal

from flask import Blueprint, abort
from sqlalchemy import case, func, select

from app.api.directory_validation import body, text_value
from app.api.milk_common import event, serialized
from app.api.settlements import payment_data, settlement_data
from app.core.auth_lifecycle import authenticated
from app.core.directory_policy import policy
from app.core.finance_posting import add_journal, open_period
from app.core.settlement_policy import can_read, financial_action, synthetic
from app.extensions import db
from app.modules.collections import CollectionDraft
from app.modules.farmers import Farmer
from app.modules.finance import AccountingPeriod, JournalLine, JournalReversalRequest, LedgerAccount
from app.modules.intake_ledger import FarmerPayable, JournalEntry
from app.modules.settlements import FarmerSettlement, PaymentRequest, SettlementAllocation

accounting = Blueprint("accounting", __name__, url_prefix="/api/v1/accounting")
financial_views = Blueprint("farmer_financial_views", __name__, url_prefix="/api/v1/farmers")


def ledger_read(actor):
    synthetic(actor)
    p = policy()
    if (
        actor.role_code not in {"R01", "R02", "R06"}
        or "read" not in p.grants.get((actor.role_code, "M14"), ())
        or not p.assigned(actor.id, "L02", actor.organization_id)
    ):
        abort(403)


@accounting.get("/accounts")
@authenticated()
def accounts(_session, actor):
    ledger_read(actor)
    query = (
        select(LedgerAccount)
        .where(LedgerAccount.organization_id == actor.organization_id)
        .order_by(LedgerAccount.code)
    )
    return serialized(
        [
            {"code": a.code, "name": a.name, "category": a.category}
            for a in db.session.scalars(query)
        ]
    )


@accounting.get("/journals")
@authenticated()
def journals(_session, actor):
    ledger_read(actor)
    query = (
        select(JournalEntry)
        .where(JournalEntry.organization_id == actor.organization_id)
        .order_by(JournalEntry.created_at.desc())
        .limit(100)
    )
    return serialized(
        [
            {
                "id": str(j.id),
                "debit_account": j.debit_account,
                "credit_account": j.credit_account,
                "debit": str(j.debit),
                "credit": str(j.credit),
                "source_key": j.source_key,
                "reversal_of": str(j.reversal_of_id) if j.reversal_of_id else None,
                "mode": "synthetic",
            }
            for j in db.session.scalars(query)
        ]
    )


@accounting.get("/ledger")
@authenticated()
def ledger(_session, actor):
    ledger_read(actor)
    query = (
        select(JournalLine)
        .join(JournalEntry)
        .where(JournalEntry.organization_id == actor.organization_id)
        .order_by(JournalEntry.created_at.desc(), JournalLine.id)
        .limit(200)
    )
    return serialized(
        [
            {
                "journal_id": str(j.journal_id),
                "account": j.account_code,
                "side": j.side,
                "amount": str(j.amount),
                "mode": "synthetic",
            }
            for j in db.session.scalars(query)
        ]
    )


@accounting.get("/trial-balance")
@authenticated()
def trial(_session, actor):
    ledger_read(actor)
    line = JournalLine
    query = (
        select(
            line.account_code,
            func.sum(case((line.side == "debit", line.amount), else_=0)),
            func.sum(case((line.side == "credit", line.amount), else_=0)),
        )
        .join(JournalEntry)
        .where(JournalEntry.organization_id == actor.organization_id)
        .group_by(line.account_code)
        .order_by(line.account_code)
    )
    rows = list(db.session.execute(query))
    debit = sum((row[1] for row in rows), Decimal(0))
    credit = sum((row[2] for row in rows), Decimal(0))
    return serialized(
        {
            "accounts": [{"code": code, "debit": str(d), "credit": str(c)} for code, d, c in rows],
            "debit": str(debit),
            "credit": str(credit),
            "balanced": debit == credit,
            "mode": "synthetic",
        }
    )


@accounting.get("/statements/balance-sheet")
@authenticated()
def balance_sheet(_session, actor):
    ledger_read(actor)
    rows = list(
        db.session.execute(
            select(
                LedgerAccount.category,
                func.sum(case((JournalLine.side == "debit", JournalLine.amount), else_=0)),
                func.sum(case((JournalLine.side == "credit", JournalLine.amount), else_=0)),
            )
            .join(JournalEntry)
            .join(LedgerAccount, LedgerAccount.code == JournalLine.account_code)
            .where(JournalEntry.organization_id == actor.organization_id)
            .group_by(LedgerAccount.category)
        )
    )
    result = []
    for category, debit, credit in rows:
        result.append(
            {"category": category, "debit": str(debit), "credit": str(credit)}
        )
    return serialized(
        {
            "accounts": result,
            "mode": "synthetic",
            "certified": False,
        }
    )


@accounting.get("/statements/profit-and-loss")
@authenticated()
def profit_and_loss(_session, actor):
    ledger_read(actor)
    rows = list(
        db.session.execute(
            select(
                LedgerAccount.category,
                LedgerAccount.code,
                func.sum(case((JournalLine.side == "debit", JournalLine.amount), else_=0)),
                func.sum(case((JournalLine.side == "credit", JournalLine.amount), else_=0)),
            )
            .join(JournalEntry)
            .join(LedgerAccount, LedgerAccount.code == JournalLine.account_code)
            .where(
                JournalEntry.organization_id == actor.organization_id,
                LedgerAccount.category.in_(("income", "expense")),
            )
            .group_by(LedgerAccount.category, LedgerAccount.code)
        )
    )
    return serialized(
        {
            "accounts": [
                {"category": category, "code": code, "debit": str(debit), "credit": str(credit)}
                for category, code, debit, credit in rows
            ],
            "mode": "synthetic",
            "certified": False,
        }
    )


def get_payment_journal(actor, id):
    journal = db.session.scalar(
        select(JournalEntry)
        .where(JournalEntry.id == id, JournalEntry.organization_id == actor.organization_id)
        .with_for_update()
    )
    if not journal:
        abort(404)
    if not journal.payment_id:
        abort(409, description="Only payment journals support accounting-only reversal")
    return journal


@accounting.post("/journals/<uuid:id>/reversal-requests")
@authenticated(fresh=True)
def ask_reversal(_session, actor, id):
    financial_action(actor, actor.organization_id, "journal.reverse.request")
    journal = get_payment_journal(actor, id)
    reason = text_value(body({"reason"}, {"reason"})["reason"], 240)
    found = db.session.scalar(
        select(JournalReversalRequest).where(JournalReversalRequest.journal_id == id)
    )
    if found:
        abort(409)
    reversal = JournalReversalRequest(journal_id=journal.id, requested_by=actor.id, reason=reason)
    db.session.add(reversal)
    db.session.flush()
    event(actor, "journal.reverse.request", "journal", journal.id)
    db.session.commit()
    return serialized({"id": str(reversal.id), "status": "pending_independent_review"}, 201)


@accounting.post("/journals/<uuid:id>/reversal-requests/<uuid:request_id>/approve")
@authenticated(fresh=True)
def approve_reversal(session, actor, id, request_id):
    financial_action(actor, actor.organization_id, "accounting.journal.reverse")
    if not session.mfa_verified_at:
        abort(403)
    journal = get_payment_journal(actor, id)
    reversal = db.session.scalar(
        select(JournalReversalRequest)
        .where(
            JournalReversalRequest.id == request_id,
            JournalReversalRequest.journal_id == journal.id,
        )
        .with_for_update()
    )
    if not reversal:
        abort(404)
    if reversal.requested_by == actor.id:
        abort(403)
    period = open_period(actor.organization_id)
    original_period = db.session.scalar(
        select(AccountingPeriod).where(AccountingPeriod.id == journal.period_id).with_for_update()
    )
    if reversal.reviewer_id or not original_period or original_period.closed:
        abort(409)
    undo = add_journal(
        JournalEntry(
            organization_id=actor.organization_id,
            reversal_of_id=id,
            period_id=period.id,
            source_key=f"reversal:{id}",
            debit_account=journal.credit_account,
            credit_account=journal.debit_account,
            debit=journal.credit,
            credit=journal.debit,
        )
    )
    reversal.reviewer_id = actor.id
    event(actor, "accounting.journal.reverse", "journal", id)
    db.session.commit()
    return serialized(
        {
            "id": str(undo.id),
            "reversal_of": str(id),
            "external_payment_changed": False,
            "mode": "synthetic",
        },
        201,
    )


def statement(actor, id):
    synthetic(actor)
    farmer = db.session.scalar(
        select(Farmer).where(
            Farmer.id == id,
            Farmer.organization_id == actor.organization_id,
        )
    )
    if not farmer:
        abort(404)
    if not can_read(actor, farmer, farmer.branch_id):
        abort(403)
    payable = FarmerPayable
    paid = (
        select(SettlementAllocation.payable_id, func.sum(SettlementAllocation.amount).label("paid"))
        .where(SettlementAllocation.paid_at.is_not(None))
        .group_by(SettlementAllocation.payable_id)
        .subquery()
    )
    query = (
        select(payable, func.coalesce(paid.c.paid, 0))
        .join(CollectionDraft)
        .outerjoin(paid, paid.c.payable_id == payable.id)
        .where(
            CollectionDraft.farmer_id == id,
            CollectionDraft.organization_id == actor.organization_id,
        )
    )
    settlements = select(FarmerSettlement).where(
        FarmerSettlement.farmer_id == id, FarmerSettlement.organization_id == actor.organization_id
    )
    if actor.role_code == "R03":
        query = query.where(CollectionDraft.branch_id == farmer.branch_id)
        settlements = settlements.where(FarmerSettlement.branch_id == farmer.branch_id)
    entries = list(db.session.execute(query))
    earned = sum((entry.amount for entry, _ in entries), Decimal(0))
    received = sum((amount for _, amount in entries), Decimal(0))
    settlement_rows = list(
        db.session.scalars(settlements.order_by(FarmerSettlement.cycle_date.desc()).limit(100))
    )
    payments = db.session.scalars(
        select(PaymentRequest).where(
            PaymentRequest.settlement_id.in_([row.id for row in settlement_rows]),
            PaymentRequest.status == "posted",
        )
    )
    return serialized(
        {
            "farmer_code": farmer.code,
            "earnings": str(earned),
            "verified_paid": str(received),
            "outstanding": str(earned - received),
            "settlements": [settlement_data(row) for row in settlement_rows],
            "verified_payments": [payment_data(row) for row in payments],
            "mode": "synthetic",
        }
    )


@financial_views.get("/<uuid:id>/passbook")
@authenticated()
def passbook(_session, actor, id):
    return statement(actor, id)


@financial_views.get("/<uuid:id>/statement")
@authenticated()
def farmer_statement(_session, actor, id):
    return statement(actor, id)
