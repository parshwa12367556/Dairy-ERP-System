"""Read-only payable and receivable aging calculation."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import abort
from sqlalchemy import exists, func, select

from app.api.directory_validation import typed_id
from app.api.milk_common import business_date
from app.core.settlement_policy import business_today
from app.extensions import db
from app.modules.branches import Branch
from app.modules.chilling import Facility
from app.modules.collections import CollectionDraft
from app.modules.distribution import Customer, SalesInvoice, SalesOrder
from app.modules.enterprise import (
    CustomerReceipt,
    EmployeePayable,
    EmployeeProfile,
    ExpenseClaim,
    ExpensePayable,
    IncomingProviderEvent,
    LiabilityProviderTransaction,
    LiabilitySettlement,
    PayrollPeriod,
    PayrollRecord,
    ReceivableAllocation,
)
from app.modules.farmers import Farmer
from app.modules.intake_ledger import FarmerPayable
from app.modules.settlements import SettlementAllocation
from app.modules.supply import (
    GoodsReceipt,
    PurchaseInvoice,
    PurchaseOrder,
    PurchaseRequest,
    Supplier,
    SupplierPayable,
)
from app.modules.transport import TransportRoute

BUCKETS = ("not_yet_due", "1-30", "31-60", "61-90", "over_90", "no_due_date")
MONEY = Decimal("0.0001")
ZERO = Decimal("0.0000")
REPORT_TIMEZONE = ZoneInfo("Asia/Kolkata")


def aging_bucket(days_overdue):
    if days_overdue is None:
        return "no_due_date"
    if days_overdue <= 0:
        return "not_yet_due"
    if days_overdue <= 30:
        return "1-30"
    if days_overdue <= 60:
        return "31-60"
    if days_overdue <= 90:
        return "61-90"
    return "over_90"


def money(value):
    return Decimal(value or 0).quantize(MONEY)


def as_of_bound(as_of):
    """Exclusive upper bound for an Asia/Kolkata business date."""
    return datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=REPORT_TIMEZONE)


def settled_payables(source_kind, bound):
    payment_time = func.coalesce(
        LiabilityProviderTransaction.processed_at, LiabilitySettlement.created_at
    )
    return (
        select(
            LiabilitySettlement.source_id.label("source_id"),
            func.sum(LiabilitySettlement.amount).label("settled"),
        )
        .outerjoin(
            LiabilityProviderTransaction,
            LiabilityProviderTransaction.settlement_id == LiabilitySettlement.id,
        )
        .where(
            LiabilitySettlement.source_kind == source_kind,
            LiabilitySettlement.status == "settled",
            payment_time < bound,
        )
        .group_by(LiabilitySettlement.source_id)
        .subquery()
    )


def build_aging_report(actor, args):
    as_of_raw = args.get("as_of")
    as_of = business_date(as_of_raw) if as_of_raw else business_today()
    bound = as_of_bound(as_of)

    limit = args.get("limit", "50")
    if not limit.isdecimal() or len(limit) > 3 or not 1 <= int(limit) <= 100:
        abort(422)
    limit = int(limit)
    after = args.get("after")
    after_id = typed_id(after) if after else None

    branch_arg = args.get("branch_id")
    branch_id = typed_id(branch_arg) if branch_arg else None
    supplier_arg = args.get("supplier_id")
    supplier_id = typed_id(supplier_arg) if supplier_arg else None
    customer_arg = args.get("customer_id")
    customer_id = typed_id(customer_arg) if customer_arg else None

    status_filter = args.get("status", "outstanding")
    if status_filter not in ("outstanding", "settled", "all"):
        abort(422)
    bucket_filter = args.get("aging_bucket")
    if bucket_filter and bucket_filter not in BUCKETS:
        abort(422)

    if branch_id is not None:
        branch = db.session.scalar(
            select(Branch.id).where(
                Branch.id == branch_id, Branch.organization_id == actor.organization_id
            )
        )
        if not branch:
            abort(404)

    # A supplier filter selects only supplier payables. A customer filter selects only
    # customer receivables. Supplying both keeps both selected sides.
    only_payables = customer_id is None
    only_receivables = supplier_id is None

    items = []
    ap_total = ZERO
    ar_total = ZERO
    ap_counts = {name: 0 for name in BUCKETS}
    ar_counts = {name: 0 for name in BUCKETS}
    ap_amounts = {name: ZERO for name in BUCKETS}
    ar_amounts = {name: ZERO for name in BUCKETS}

    def add_item(side, item, outstanding, bucket):
        nonlocal ap_total, ar_total
        if status_filter == "outstanding" and outstanding <= 0:
            return
        if status_filter == "settled" and outstanding > 0:
            return
        if bucket_filter and bucket != bucket_filter:
            return
        target_counts = ap_counts if side == "payable" else ar_counts
        target_amounts = ap_amounts if side == "payable" else ar_amounts
        target_counts[bucket] += 1
        target_amounts[bucket] += outstanding
        if side == "payable":
            ap_total += outstanding
        else:
            ar_total += outstanding
        items.append(item)

    def aging_fields(due):
        days = (as_of - due).days if due else None
        return due, days, aging_bucket(days)

    # --- Accounts Payable: Supplier payables -----------------------------------------
    if only_payables and supplier_id is not None:
        paid = settled_payables("supplier", bound)
        query = (
            select(SupplierPayable, PurchaseInvoice, Supplier, paid.c.settled)
            .join(PurchaseInvoice, PurchaseInvoice.id == SupplierPayable.invoice_id)
            .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
            .outerjoin(paid, paid.c.source_id == PurchaseInvoice.id)
            .where(
                Supplier.organization_id == actor.organization_id,
                PurchaseInvoice.created_at < bound,
                Supplier.id == supplier_id,
            )
        )
    elif only_payables:
        paid = settled_payables("supplier", bound)
        query = (
            select(SupplierPayable, PurchaseInvoice, Supplier, paid.c.settled)
            .join(PurchaseInvoice, PurchaseInvoice.id == SupplierPayable.invoice_id)
            .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
            .outerjoin(paid, paid.c.source_id == PurchaseInvoice.id)
            .where(
                Supplier.organization_id == actor.organization_id,
                PurchaseInvoice.created_at < bound,
            )
        )
    else:
        query = None
    if query is not None:
        if branch_id is not None:
            query = (
                query.join(GoodsReceipt, PurchaseInvoice.receipt_id == GoodsReceipt.id)
                .join(PurchaseOrder, GoodsReceipt.order_id == PurchaseOrder.id)
                .join(PurchaseRequest, PurchaseOrder.requisition_id == PurchaseRequest.id)
                .where(PurchaseRequest.branch_id == branch_id)
            )
        for payable, invoice, supplier, paid_amount in db.session.execute(query):
            settled = min(max(money(paid_amount), ZERO), payable.amount)
            outstanding = max(payable.amount - settled, ZERO)
            due, days, bucket = aging_fields(invoice.due_date)
            add_item(
                "payable",
                {
                    "source": "supplier",
                    "source_id": str(invoice.id),
                    "invoice_id": str(invoice.id),
                    "supplier_id": str(supplier.id),
                    "supplier_name": supplier.name,
                    "supplier_code": supplier.code,
                    "reference": invoice.reference,
                    "original": str(money(payable.amount)),
                    "settled": str(settled),
                    "outstanding": str(outstanding),
                    "due_date": due.isoformat() if due else None,
                    "aging_days": days,
                    "aging_bucket": bucket,
                    "currency": "INR",
                    "as_of": as_of.isoformat(),
                    "_sort_key": (0, str(invoice.id)),
                },
                outstanding,
                bucket,
            )

    # --- Accounts Payable: Expense payables ------------------------------------------
    if only_payables:
        paid = settled_payables("expense", bound)
        query = (
            select(ExpensePayable, ExpenseClaim, paid.c.settled)
            .join(ExpenseClaim, ExpenseClaim.id == ExpensePayable.expense_id)
            .outerjoin(paid, paid.c.source_id == ExpenseClaim.id)
            .where(
                ExpenseClaim.organization_id == actor.organization_id,
                ExpensePayable.organization_id == actor.organization_id,
                ExpensePayable.created_at < bound,
            )
        )
        if branch_id is not None:
            query = query.where(ExpenseClaim.branch_id == branch_id)
        for payable, claim, paid_amount in db.session.execute(query):
            settled = min(max(money(paid_amount), ZERO), payable.amount)
            outstanding = max(payable.amount - settled, ZERO)
            due, days, bucket = aging_fields(claim.expense_date)
            add_item(
                "payable",
                {
                    "source": "expense",
                    "source_id": str(claim.id),
                    "expense_id": str(claim.id),
                    "reference": claim.reference,
                    "original": str(money(payable.amount)),
                    "settled": str(settled),
                    "outstanding": str(outstanding),
                    "due_date": due.isoformat() if due else None,
                    "aging_days": days,
                    "aging_bucket": bucket,
                    "currency": "INR",
                    "as_of": as_of.isoformat(),
                    "_sort_key": (1, str(claim.id)),
                },
                outstanding,
                bucket,
            )

    # --- Accounts Payable: Employee payroll payables ---------------------------------
    if only_payables:
        paid = settled_payables("payroll", bound)
        query = (
            select(EmployeePayable, PayrollRecord, PayrollPeriod, EmployeeProfile, paid.c.settled)
            .join(PayrollRecord, PayrollRecord.id == EmployeePayable.payroll_id)
            .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.period_id)
            .join(EmployeeProfile, EmployeeProfile.id == PayrollRecord.employee_id)
            .outerjoin(paid, paid.c.source_id == PayrollRecord.id)
            .where(
                PayrollRecord.organization_id == actor.organization_id,
                EmployeePayable.organization_id == actor.organization_id,
                EmployeePayable.created_at < bound,
            )
        )
        if branch_id is not None:
            query = query.where(EmployeeProfile.branch_id == branch_id)
        for payable, record, period, profile, paid_amount in db.session.execute(query):
            settled = min(max(money(paid_amount), ZERO), payable.amount)
            outstanding = max(payable.amount - settled, ZERO)
            due, days, bucket = aging_fields(period.end_date)
            add_item(
                "payable",
                {
                    "source": "payroll",
                    "source_id": str(record.id),
                    "payroll_id": str(record.id),
                    "employee_id": str(profile.id),
                    "employee_name": profile.name,
                    "employee_code": profile.code,
                    "original": str(money(payable.amount)),
                    "settled": str(settled),
                    "outstanding": str(outstanding),
                    "due_date": due.isoformat() if due else None,
                    "aging_days": days,
                    "aging_bucket": bucket,
                    "currency": "INR",
                    "as_of": as_of.isoformat(),
                    "_sort_key": (2, str(record.id)),
                },
                outstanding,
                bucket,
            )

    # --- Accounts Payable: Farmer payables -------------------------------------------
    if only_payables:
        farmer_paid = (
            select(
                SettlementAllocation.payable_id.label("payable_id"),
                func.sum(SettlementAllocation.amount).label("settled"),
            )
            .where(
                SettlementAllocation.paid_at.is_not(None),
                SettlementAllocation.paid_at < bound,
            )
            .group_by(SettlementAllocation.payable_id)
            .subquery()
        )
        query = (
            select(FarmerPayable, CollectionDraft, Farmer, farmer_paid.c.settled)
            .join(CollectionDraft, CollectionDraft.id == FarmerPayable.collection_id)
            .join(Farmer, Farmer.id == CollectionDraft.farmer_id)
            .outerjoin(farmer_paid, farmer_paid.c.payable_id == FarmerPayable.id)
            .where(
                CollectionDraft.organization_id == actor.organization_id,
                Farmer.organization_id == actor.organization_id,
                FarmerPayable.created_at < bound,
            )
        )
        if branch_id is not None:
            query = query.where(CollectionDraft.branch_id == branch_id)
        for payable, draft, farmer, paid_amount in db.session.execute(query):
            settled = min(max(money(paid_amount), ZERO), payable.amount)
            outstanding = max(payable.amount - settled, ZERO)
            due, days, bucket = aging_fields(draft.business_date)
            add_item(
                "payable",
                {
                    "source": "farmer",
                    "source_id": str(draft.id),
                    "collection_id": str(draft.id),
                    "farmer_id": str(farmer.id),
                    "farmer_name": farmer.name,
                    "farmer_code": farmer.code,
                    "original": str(money(payable.amount)),
                    "settled": str(settled),
                    "outstanding": str(outstanding),
                    "due_date": due.isoformat() if due else None,
                    "aging_days": days,
                    "aging_bucket": bucket,
                    "currency": "INR",
                    "as_of": as_of.isoformat(),
                    "_sort_key": (3, str(draft.id)),
                },
                outstanding,
                bucket,
            )

    # --- Accounts Receivable: Customer invoices --------------------------------------
    if only_receivables:
        invoice_allocated = (
            select(
                ReceivableAllocation.invoice_id.label("invoice_id"),
                func.sum(ReceivableAllocation.amount).label("allocated"),
            )
            .where(ReceivableAllocation.created_at < bound)
            .group_by(ReceivableAllocation.invoice_id)
            .subquery()
        )
        query = (
            select(SalesInvoice, SalesOrder, Customer, invoice_allocated.c.allocated)
            .join(SalesOrder, SalesOrder.id == SalesInvoice.order_id)
            .join(Customer, Customer.id == SalesOrder.customer_id)
            .outerjoin(invoice_allocated, invoice_allocated.c.invoice_id == SalesInvoice.id)
            .where(
                Customer.organization_id == actor.organization_id,
                SalesOrder.organization_id == actor.organization_id,
                SalesInvoice.created_at < bound,
            )
        )
        if customer_id is not None:
            query = query.where(Customer.id == customer_id)
        if branch_id is not None:
            query = (
                query.join(TransportRoute, TransportRoute.id == SalesOrder.route_id)
                .join(Facility, Facility.id == TransportRoute.origin_facility_id)
                .where(
                    TransportRoute.organization_id == actor.organization_id,
                    Facility.branch_id == branch_id,
                )
            )
        for invoice, order, customer, allocated_amount in db.session.execute(query):
            settled = max(money(allocated_amount), ZERO)
            outstanding = max(invoice.amount - settled, ZERO)
            due, days, bucket = aging_fields(invoice.due_date)
            add_item(
                "receivable",
                {
                    "source": "customer",
                    "source_id": str(invoice.id),
                    "invoice_id": str(invoice.id),
                    "customer_id": str(customer.id),
                    "customer_name": customer.name,
                    "customer_code": customer.code,
                    "order_id": str(order.id),
                    "reference": order.reference,
                    "original": str(money(invoice.amount)),
                    "settled": str(settled),
                    "outstanding": str(outstanding),
                    "due_date": due.isoformat() if due else None,
                    "aging_days": days,
                    "aging_bucket": bucket,
                    "currency": "INR",
                    "as_of": as_of.isoformat(),
                    "_sort_key": (4, str(invoice.id)),
                },
                outstanding,
                bucket,
            )

    # --- Unapplied verified customer receipts as of the report date -----------------
    unapplied_receipts = ZERO
    verified_receipts = ZERO
    allocated_receipts = ZERO
    if only_receivables:
        verified_at = func.coalesce(
            IncomingProviderEvent.processed_at, CustomerReceipt.created_at
        )
        receipt_query = (
            select(CustomerReceipt.id, CustomerReceipt.amount)
            .join(Customer, Customer.id == CustomerReceipt.customer_id)
            .outerjoin(
                IncomingProviderEvent,
                IncomingProviderEvent.id == CustomerReceipt.provider_event_id,
            )
            .where(
                CustomerReceipt.organization_id == actor.organization_id,
                Customer.organization_id == actor.organization_id,
                CustomerReceipt.status == "verified",
                verified_at < bound,
            )
        )
        if customer_id is not None:
            receipt_query = receipt_query.where(CustomerReceipt.customer_id == customer_id)
        if branch_id is not None:
            receipt_query = receipt_query.where(
                exists().where(
                    SalesOrder.customer_id == CustomerReceipt.customer_id,
                    SalesOrder.organization_id == actor.organization_id,
                    TransportRoute.id == SalesOrder.route_id,
                    TransportRoute.organization_id == actor.organization_id,
                    Facility.id == TransportRoute.origin_facility_id,
                    Facility.branch_id == branch_id,
                )
            )
        receipt_ids = receipt_query.subquery()
        verified_receipts = money(
            db.session.scalar(
                select(func.coalesce(func.sum(receipt_ids.c.amount), 0))
            )
        )
        allocated_receipts = min(
            money(
                db.session.scalar(
                    select(func.coalesce(func.sum(ReceivableAllocation.amount), 0)).where(
                        ReceivableAllocation.receipt_id.in_(select(receipt_ids.c.id)),
                        ReceivableAllocation.created_at < bound,
                    )
                )
            ),
            verified_receipts,
        )
        unapplied_receipts = max(verified_receipts - allocated_receipts, ZERO)

    # --- Deterministic ordering and stable cursor pagination ------------------------
    items.sort(key=lambda item: item["_sort_key"])
    if after_id is not None:
        cursor = str(after_id)
        for index, item in enumerate(items):
            if item["source_id"] == cursor:
                items = items[index + 1 :]
                break
        else:
            items = []

    has_more = len(items) > limit
    page_items = items[:limit]
    next_cursor = page_items[-1]["source_id"] if has_more else None
    result_items = [
        {key: value for key, value in item.items() if not key.startswith("_")}
        for item in page_items
    ]

    return {
        "as_of": as_of.isoformat(),
        "currency": "INR",
        "summary": {
            "accounts_payable": {
                "outstanding": str(money(ap_total)),
                "item_count": sum(ap_counts.values()),
                "buckets": ap_counts,
                "bucket_amounts": {name: str(money(ap_amounts[name])) for name in BUCKETS},
            },
            "accounts_receivable": {
                "outstanding": str(money(ar_total)),
                "item_count": sum(ar_counts.values()),
                "buckets": ar_counts,
                "bucket_amounts": {name: str(money(ar_amounts[name])) for name in BUCKETS},
                "verified_receipts": str(money(verified_receipts)),
                "allocated_receipts": str(money(allocated_receipts)),
                "unapplied_receipts": str(money(unapplied_receipts)),
            },
            "total_outstanding": str(money(ap_total + ar_total)),
        },
        "items": result_items,
        "next_cursor": next_cursor,
    }
