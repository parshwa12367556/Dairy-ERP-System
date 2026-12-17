from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, request
from sqlalchemy import case, func, select

from app.api.directory_validation import body, text_value, typed_id
from app.api.milk_common import business_date, event, serialized
from app.api.settlements import payment_data, settlement_data
from app.core.auth_lifecycle import authenticated
from app.core.directory_policy import policy
from app.core.finance_posting import add_journal, open_period
from app.core.settlement_policy import can_read, financial_action, synthetic
from app.extensions import db
from app.modules.branches import Branch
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
        actor.role_code not in {"R01", "R02", "R06", "R12"}
        or "read" not in p.grants.get((actor.role_code, "M14"), ())
    ):
        abort(403)
    if actor.role_code != "R12" and not p.assigned(actor.id, "L02", actor.organization_id):
        abort(403)


def report_scope(actor):
    period_id = typed_id(request.args["period_id"]) if "period_id" in request.args else None
    branch_id = typed_id(request.args["branch_id"]) if "branch_id" in request.args else None
    as_of = business_date(request.args["as_of"]) if "as_of" in request.args else None
    start = business_date(request.args["from_date"]) if "from_date" in request.args else None
    end = business_date(request.args["to_date"]) if "to_date" in request.args else None
    if start and end and start > end:
        abort(422)

    period = None
    if period_id:
        period = db.session.scalar(
            select(AccountingPeriod).where(
                AccountingPeriod.id == period_id,
                AccountingPeriod.organization_id == actor.organization_id,
            )
        )
        if not period:
            abort(404)
        if start or end:
            if start and start < period.start_date:
                abort(422)
            if end and end > period.end_date:
                abort(422)
        start = period.start_date
        end = period.end_date

    if branch_id:
        branch = db.session.scalar(
            select(Branch.id).where(
                Branch.id == branch_id,
                Branch.organization_id == actor.organization_id,
            )
        )
        if not branch:
            abort(404)

    zone = ZoneInfo("Asia/Kolkata")
    query = (
        select(JournalLine, JournalEntry)
        .join(JournalEntry, JournalLine.journal_id == JournalEntry.id)
        .where(
            JournalEntry.organization_id == actor.organization_id,
            JournalLine.journal_id.is_not(None),
        )
    )
    if period_id:
        query = query.where(JournalEntry.period_id == period_id)
    if branch_id:
        query = query.where(JournalEntry.branch_id == branch_id)
    if as_of:
        query = query.where(
            JournalEntry.created_at < datetime.combine(as_of + timedelta(days=1), time.min, zone)
        )
    if start:
        query = query.where(
            JournalEntry.created_at >= datetime.combine(start, time.min, zone)
        )
    if end:
        query = query.where(
            JournalEntry.created_at < datetime.combine(end + timedelta(days=1), time.min, zone)
        )
    return query, {
        "period_id": str(period_id) if period_id else None,
        "branch_id": str(branch_id) if branch_id else None,
        "as_of": as_of.isoformat() if as_of else None,
        "from_date": start.isoformat() if start else None,
        "to_date": end.isoformat() if end else None,
    }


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
    _scoped, filters = report_scope(actor)
    # Aggregate directly from a scoped line query for deterministic account totals.
    line_query = (
        select(
            JournalLine.account_code,
            func.sum(case((JournalLine.side == "debit", JournalLine.amount), else_=Decimal(0))),
            func.sum(case((JournalLine.side == "credit", JournalLine.amount), else_=Decimal(0))),
        )
        .join(JournalEntry, JournalLine.journal_id == JournalEntry.id)
        .where(JournalEntry.organization_id == actor.organization_id)
        .group_by(JournalLine.account_code)
    )
    # Reapply report_scope filters without relying on the report helper's selected rows.
    period_id = typed_id(request.args["period_id"]) if "period_id" in request.args else None
    branch_id = typed_id(request.args["branch_id"]) if "branch_id" in request.args else None
    as_of = business_date(request.args["as_of"]) if "as_of" in request.args else None
    start = business_date(request.args["from_date"]) if "from_date" in request.args else None
    end = business_date(request.args["to_date"]) if "to_date" in request.args else None
    if period_id:
        line_query = line_query.where(JournalEntry.period_id == period_id)
    if branch_id:
        line_query = line_query.where(JournalEntry.branch_id == branch_id)
    zone = ZoneInfo("Asia/Kolkata")
    if as_of:
        line_query = line_query.where(
            JournalEntry.created_at < datetime.combine(as_of + timedelta(days=1), time.min, zone)
        )
    if start:
        line_query = line_query.where(
            JournalEntry.created_at >= datetime.combine(start, time.min, zone)
        )
    if end:
        line_query = line_query.where(
            JournalEntry.created_at < datetime.combine(end + timedelta(days=1), time.min, zone)
        )
    line_query = line_query.order_by(JournalLine.account_code)
    rows = list(db.session.execute(line_query))
    codes = [row[0] for row in rows]
    accounts = {
        row.code: row
        for row in db.session.scalars(
            select(LedgerAccount).where(
                LedgerAccount.organization_id == actor.organization_id,
                LedgerAccount.code.in_(codes),
            )
        )
    }
    debit = sum((Decimal(row[1] or 0) for row in rows), Decimal(0)).quantize(Decimal("0.0001"))
    credit = sum((Decimal(row[2] or 0) for row in rows), Decimal(0)).quantize(Decimal("0.0001"))
    account_rows = []
    unclassified = []
    for code, debit_total, credit_total in rows:
        debit_total = Decimal(debit_total or 0).quantize(Decimal("0.0001"))
        credit_total = Decimal(credit_total or 0).quantize(Decimal("0.0001"))
        net_debit = max(debit_total - credit_total, Decimal(0)).quantize(Decimal("0.0001"))
        net_credit = max(credit_total - debit_total, Decimal(0)).quantize(Decimal("0.0001"))
        account = accounts.get(code)
        account_rows.append({
            "code": code,
            "name": account.name if account else None,
            "category": account.category if account else "unclassified",
            "debit": str(net_debit),
            "credit": str(net_credit),
        })
        if not account:
            unclassified.append(code)
    return serialized(
        {
            "accounts": account_rows,
            "debit": str(debit.quantize(Decimal("0.0001"))),
            "credit": str(credit.quantize(Decimal("0.0001"))),
            "balanced": debit == credit,
            "unclassified_accounts": unclassified,
            "filters": filters,
            "mode": "synthetic",
        }
    )


@accounting.get("/statements/balance-sheet")
@authenticated()
def balance_sheet(_session, actor):
    ledger_read(actor)
    scoped, filters = report_scope(actor)
    totals = {}
    for line, _entry in db.session.execute(scoped):
        totals.setdefault(line.account_code, [Decimal(0), Decimal(0)])
        if line.side == "debit":
            totals[line.account_code][0] += line.amount
        else:
            totals[line.account_code][1] += line.amount
    accounts = {
        row.code: row
        for row in db.session.scalars(
            select(LedgerAccount).where(
                LedgerAccount.organization_id == actor.organization_id,
                LedgerAccount.code.in_(list(totals)),
            )
        )
    }
    assets = liabilities = equity = Decimal(0)
    unclassified = []
    result = []
    for code in sorted(totals):
        debit, credit = totals[code]
        account = accounts.get(code)
        category = account.category if account else "unclassified"
        if category == "asset":
            assets += debit - credit
        elif category == "liability":
            liabilities += credit - debit
        elif category == "equity":
            equity += credit - debit
        elif category not in {"income", "expense"}:
            unclassified.append(code)
        result.append({
            "code": code,
            "name": account.name if account else None,
            "category": category,
            "debit": str(debit.quantize(Decimal("0.0001"))),
            "credit": str(credit.quantize(Decimal("0.0001"))),
        })
    assets = assets.quantize(Decimal("0.0001"))
    liabilities = liabilities.quantize(Decimal("0.0001"))
    equity = equity.quantize(Decimal("0.0001"))
    equation_supported = (
        not unclassified
        and "equity" in {account.category for account in accounts.values()}
        and "asset" in {account.category for account in accounts.values()}
        and "liability" in {account.category for account in accounts.values()}
    )
    equation_balanced = equation_supported and assets == liabilities + equity
    reason = None
    if unclassified:
        reason = "Unclassified accounts prevent balance-sheet certification."
    elif not equation_supported:
        reason = "Approved asset, liability and equity classifications and opening balances are incomplete."
    elif not equation_balanced:
        reason = "Assets do not equal liabilities plus equity."
    return serialized(
        {
            "accounts": result,
            "as_of": filters["as_of"],
            "filters": filters,
            "assets": str(assets),
            "liabilities": str(liabilities),
            "equity": str(equity),
            "equation_supported": equation_supported,
            "equation_balanced": equation_balanced,
            "certification_reason": reason,
            "opening_balances_supported": False,
            "unclassified_accounts": unclassified,
            "bank_reconciliation_integration": "bank-side-only",
            "mode": "synthetic",
            "certified": False,
        }
    )


@accounting.get("/statements/profit-and-loss")
@authenticated()
def profit_and_loss(_session, actor):
    ledger_read(actor)
    scoped, filters = report_scope(actor)
    totals = {}
    for line, _entry in db.session.execute(scoped):
        totals.setdefault(line.account_code, [Decimal(0), Decimal(0)])
        if line.side == "debit":
            totals[line.account_code][0] += line.amount
        else:
            totals[line.account_code][1] += line.amount
    accounts = {
        row.code: row
        for row in db.session.scalars(
            select(LedgerAccount).where(
                LedgerAccount.organization_id == actor.organization_id,
                LedgerAccount.code.in_(list(totals)),
            )
        )
    }
    revenue = Decimal(0)
    expenses = Decimal(0)
    unclassified = []
    result = []
    for code in sorted(totals):
        debit, credit = totals[code]
        account = accounts.get(code)
        category = account.category if account else "unclassified"
        if category == "income":
            revenue += credit - debit
        elif category == "expense":
            expenses += debit - credit
        elif category not in {"asset", "liability", "equity"}:
            unclassified.append(code)
        result.append({
            "code": code,
            "name": account.name if account else None,
            "category": category,
            "debit": str(debit.quantize(Decimal("0.0001"))),
            "credit": str(credit.quantize(Decimal("0.0001"))),
        })
    revenue = revenue.quantize(Decimal("0.0001"))
    expenses = expenses.quantize(Decimal("0.0001"))
    net_profit = revenue - expenses
    return serialized(
        {
            "accounts": result,
            "filters": filters,
            "revenue": str(revenue),
            "expenses": str(expenses),
            "gross_profit": None,
            "gross_profit_supported": False,
            "net_profit": str(net_profit),
            "unclassified_accounts": unclassified,
            "certification_reason": (
                "Direct-cost and indirect-cost classifications are not approved."
                if unclassified
                else "Direct-cost, indirect-cost, recognition and tax policies are not fully approved."
            ),
            "period_start": filters["from_date"],
            "period_end": filters["to_date"],
            "mode": "synthetic",
            "certified": False,
        }
    )


@accounting.get("/statements/summary")
@authenticated()
def financial_statement_summary(_session, actor):
    ledger_read(actor)
    _, filters = report_scope(actor)
    if "branch_id" in request.args:
        abort(422, description="Branch-level liability and unallocated-receipt summaries are policy-gated")

    from app.modules.enterprise import (
        CustomerReceipt,
        EmployeePayable,
        ExpensePayable,
        ReceivableAllocation,
    )
    from app.modules.intake_ledger import FarmerPayable
    from app.modules.settlements import FarmerSettlement, SettlementAllocation
    from app.modules.supply import PurchaseInvoice, Supplier, SupplierPayable

    verified_receipts = db.session.scalar(
        select(func.coalesce(func.sum(CustomerReceipt.amount), 0)).where(
            CustomerReceipt.organization_id == actor.organization_id,
            CustomerReceipt.status == "verified",
        )
    ) or Decimal(0)
    allocated_receipts = db.session.scalar(
        select(func.coalesce(func.sum(ReceivableAllocation.amount), 0))
        .join(CustomerReceipt, ReceivableAllocation.receipt_id == CustomerReceipt.id)
        .where(CustomerReceipt.organization_id == actor.organization_id)
    ) or Decimal(0)
    unallocated_receipts = max(
        Decimal(verified_receipts) - Decimal(allocated_receipts),
        Decimal(0),
    )
    supplier = db.session.execute(
        select(
            func.coalesce(func.sum(SupplierPayable.amount), 0),
            func.coalesce(func.sum(SupplierPayable.paid_amount), 0),
        )
        .join(PurchaseInvoice, PurchaseInvoice.id == SupplierPayable.invoice_id)
        .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
        .where(Supplier.organization_id == actor.organization_id)
    ).one()
    expense = db.session.scalar(
        select(func.coalesce(func.sum(ExpensePayable.amount - ExpensePayable.paid_amount), 0)).where(
            ExpensePayable.organization_id == actor.organization_id,
        )
    ) or Decimal(0)
    payroll = db.session.scalar(
        select(func.coalesce(func.sum(EmployeePayable.amount - EmployeePayable.paid_amount), 0)).where(
            EmployeePayable.organization_id == actor.organization_id,
        )
    ) or Decimal(0)
    farmer_paid = db.session.scalar(
        select(func.coalesce(func.sum(SettlementAllocation.amount), 0)).where(
            SettlementAllocation.paid_at.is_not(None),
            SettlementAllocation.settlement_id.in_(
                select(FarmerSettlement.id).where(
                    FarmerSettlement.organization_id == actor.organization_id
                )
            ),
        )
    ) or Decimal(0)
    farmer_original = db.session.scalar(
        select(func.coalesce(func.sum(FarmerPayable.amount), 0))
        .join(CollectionDraft, FarmerPayable.collection_id == CollectionDraft.id)
        .where(CollectionDraft.organization_id == actor.organization_id)
    ) or Decimal(0)
    farmer_outstanding = max(Decimal(farmer_original) - Decimal(farmer_paid), Decimal(0))
    return serialized({
        "filters": filters,
        "currency": "INR",
        "unallocated_customer_receipts": {
            "amount": str(unallocated_receipts.quantize(Decimal("0.0001"))),
            "financial_statement_treatment": "unsupported_policy_gated",
        },
        "supplier_liabilities": {
            "amount": str((Decimal(supplier[0]) - Decimal(supplier[1])).quantize(Decimal("0.0001"))),
            "financial_statement_treatment": "unsupported_policy_gated",
        },
        "expense_liabilities": {
            "amount": str(Decimal(expense).quantize(Decimal("0.0001"))),
            "financial_statement_treatment": "unsupported_policy_gated",
        },
        "payroll_liabilities": {
            "amount": str(Decimal(payroll).quantize(Decimal("0.0001"))),
            "financial_statement_treatment": "unsupported_policy_gated",
        },
        "farmer_payment_liabilities": {
            "amount": str(farmer_outstanding.quantize(Decimal("0.0001"))),
            "financial_statement_treatment": "unsupported_policy_gated",
        },
        "bank_reconciliation": {
            "treatment": "bank-side-only",
            "book_side_supported": False,
        },
        "mode": "synthetic",
    })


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
            branch_id=journal.branch_id,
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
