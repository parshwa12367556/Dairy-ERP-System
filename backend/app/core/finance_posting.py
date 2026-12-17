from flask import abort
from sqlalchemy import func, select

from app.core.settlement_policy import business_today
from app.extensions import db
from app.modules.finance import AccountingPeriod, JournalLine, LedgerAccount
from app.modules.intake_ledger import JournalEntry


def add_journal(entry):
    """Use the existing journal, with the two persisted legs kept in the same transaction."""
    if entry.debit != entry.credit or entry.debit < 0:
        abort(422, description="Journal debits and credits must balance")
    if entry.organization_id and entry.period_id:
        period = db.session.scalar(
            select(AccountingPeriod).where(
                AccountingPeriod.id == entry.period_id,
                AccountingPeriod.organization_id == entry.organization_id,
            ).with_for_update()
        )
        if not period or period.closed:
            abort(409, description="Posting is prohibited in a closed or invalid accounting period")
    db.session.add(entry)
    db.session.flush()
    db.session.add_all(
        [
            JournalLine(
                journal_id=entry.id,
                side="debit",
                account_code=entry.debit_account,
                amount=entry.debit,
            ),
            JournalLine(
                journal_id=entry.id,
                side="credit",
                account_code=entry.credit_account,
                amount=entry.credit,
            ),
        ]
    )
    return entry


def open_period(organization_id):
    today = business_today()
    periods = list(
        db.session.scalars(
            select(AccountingPeriod)
            .where(
                AccountingPeriod.organization_id == organization_id,
                AccountingPeriod.start_date <= today,
                AccountingPeriod.end_date > today,
            )
            .with_for_update()
        )
    )
    if len(periods) != 1 or periods[0].closed:
        abort(409, description="A unique open accounting period is required")
    return periods[0]


def payment_journal(payment, settlement):
    period = open_period(settlement.organization_id)
    accounts = set(
        db.session.scalars(
            select(LedgerAccount.code).where(
                LedgerAccount.organization_id == settlement.organization_id,
                LedgerAccount.code.in_(("farmer_payable", "bank")),
            )
        )
    )
    if accounts != {"farmer_payable", "bank"}:
        abort(409, description="Synthetic chart of accounts is incomplete")
    return add_journal(
        JournalEntry(
            organization_id=settlement.organization_id,
            branch_id=settlement.branch_id,
            payment_id=payment.id,
            period_id=period.id,
            source_key=f"payment:{payment.id}",
            debit_account="farmer_payable",
            credit_account="bank",
            debit=payment.amount,
            credit=payment.amount,
        )
    )



def invoice_allocated_amount(invoice_id):
    from app.modules.enterprise import ReceivableAllocation

    return (
        select(func.coalesce(func.sum(ReceivableAllocation.amount), 0))
        .where(ReceivableAllocation.invoice_id == invoice_id)
        .scalar_subquery()
    )


def customer_allocated_amount(customer_id):
    from app.modules.distribution import SalesInvoice, SalesOrder
    from app.modules.enterprise import ReceivableAllocation

    return (
        select(func.coalesce(func.sum(ReceivableAllocation.amount), 0))
        .join(SalesInvoice)
        .join(SalesOrder)
        .where(SalesOrder.customer_id == customer_id)
        .scalar_subquery()
    )
