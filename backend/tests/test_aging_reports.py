"""PostgreSQL integration coverage for payable and receivable aging reports."""

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from test_enterprise_api import enterprise_app, principal_headers
from test_postgres import postgres  # noqa: F401

from app.extensions import db
from app.models import Branch, Facility, Organization
from app.modules.distribution import Customer, SalesInvoice, SalesOrder, SalesRate
from app.modules.enterprise import (
    CustomerReceipt,
    ExpenseCategory,
    ExpenseClaim,
    ExpensePayable,
    IncomingProviderEvent,
    LiabilitySettlement,
    ReceivableAllocation,
)
from app.modules.finance import LedgerAccount
from app.modules.intake_ledger import JournalEntry, SourceBatch
from app.modules.supply import (
    GoodsReceipt,
    ItemCategory,
    PurchaseInvoice,
    PurchaseOrder,
    PurchaseRequest,
    StockItem,
    StockUnit,
    StorageLocation,
    Supplier,
    SupplierPayable,
    SupplierQuotation,
    Warehouse,
)
from app.modules.transport import TransportRoute

pytestmark = pytest.mark.postgres
pytest_plugins = ["test_auth"]

IST = ZoneInfo("Asia/Kolkata")


def at(day, hour=12):
    return datetime(day.year, day.month, day.day, hour, tzinfo=IST)


def get_aging(system, query="", *, token=None, status=200):
    client = system["app"].test_client()
    response = client.get(
        "/api/v1/accounting/aging" + (("?" + query) if query else ""),
        headers={"Authorization": "Bearer " + (token or system["admin_token"])},
        base_url="https://localhost",
    )
    assert response.status_code == status, (response.status_code, response.get_json())
    payload = response.get_json()
    if status == 200:
        assert payload is not None and "data" in payload, response.get_data(as_text=True)
        return payload["data"]
    return payload


def add_supplier_invoice(system, *, supplier, branch, amount, due_date, created_at=None,
                         reference=None, invoice_created_at=None):
    """Create the existing purchase chain and invoice/payable rows for aging."""
    stamp = reference or uuid4().hex[:8]
    requisition = PurchaseRequest(
        organization_id=system["org"].id,
        branch_id=branch.id,
        item_id=system["item"].id,
        requested_by=system["admin"].id,
        quantity=Decimal(1),
        reason="Synthetic aging fixture",
    )
    db.session.add(requisition)
    db.session.flush()
    quotation = SupplierQuotation(
        requisition_id=requisition.id,
        supplier_id=supplier.id,
        reference="Q-" + stamp,
        unit_price=Decimal(amount),
        valid_through=date(2030, 1, 1),
    )
    db.session.add(quotation)
    db.session.flush()
    order = PurchaseOrder(
        requisition_id=requisition.id,
        quotation_id=quotation.id,
        created_by=system["admin"].id,
        quantity=Decimal(1),
    )
    db.session.add(order)
    db.session.flush()
    batch = SourceBatch(
        item_id=system["item"].id,
        supplier_id=supplier.id,
        lot_code="L-" + stamp,
        state="released",
    )
    db.session.add(batch)
    db.session.flush()
    receipt = GoodsReceipt(
        order_id=order.id,
        location_id=system["location"].id,
        batch_id=batch.id,
        received_by=system["admin"].id,
        reference="GR-" + stamp,
        evidence="Synthetic aging fixture",
        received=Decimal(1),
        accepted=Decimal(1),
        held=Decimal(0),
        rejected=Decimal(0),
    )
    db.session.add(receipt)
    db.session.flush()
    invoice = PurchaseInvoice(
        supplier_id=supplier.id,
        receipt_id=receipt.id,
        reference="INV-" + stamp,
        amount=Decimal(amount),
        due_date=due_date,
    )
    if created_at is not None:
        invoice.created_at = created_at
    db.session.add(invoice)
    db.session.flush()
    payable = SupplierPayable(invoice_id=invoice.id, amount=Decimal(amount))
    if created_at is not None:
        payable.created_at = created_at
    db.session.add(payable)
    db.session.flush()
    return invoice, payable


def add_supplier_settlement(system, invoice, amount, paid_at):
    row = LiabilitySettlement(
        source_kind="supplier",
        source_id=invoice.id,
        operation_id=uuid4(),
        amount=Decimal(amount),
        currency="INR",
        prepared_by=system["admin"].id,
        status="settled",
        evidence="Synthetic settled payment",
        created_at=paid_at,
    )
    db.session.add(row)
    db.session.flush()
    return row


def add_customer_invoice(system, *, customer=None, branch_key="a", amount, due_date,
                         created_at=None, reference=None, order_created_at=None):
    customer = customer or system["customer"]
    stamp = reference or uuid4().hex[:8]
    order = SalesOrder(
        organization_id=system["org"].id,
        customer_id=customer.id,
        rate_id=system["rate"].id,
        route_id=system["routes"][branch_key].id,
        delivery_on=date(2026, 1, 1),
        reference="SO-" + stamp,
        quantity=Decimal(1),
        unit_price=Decimal(amount),
        total=Decimal(amount),
        status="confirmed",
    )
    if order_created_at is not None:
        order.created_at = order_created_at
    db.session.add(order)
    db.session.flush()
    journal = JournalEntry(
        organization_id=system["org"].id,
        source_key="aging-sales:" + stamp,
        debit_account="customer_receivable",
        credit_account="sales_revenue",
        debit=Decimal(amount),
        credit=Decimal(amount),
    )
    if created_at is not None:
        journal.created_at = created_at
    db.session.add(journal)
    db.session.flush()
    invoice = SalesInvoice(
        order_id=order.id,
        journal_id=journal.id,
        amount=Decimal(amount),
        due_date=due_date,
    )
    if created_at is not None:
        invoice.created_at = created_at
    db.session.add(invoice)
    db.session.flush()
    return invoice, order


def add_verified_receipt(system, amount, *, verified_at, reference=None, customer=None):
    customer = customer or system["customer"]
    reference = reference or "RCPT-" + uuid4().hex
    event = IncomingProviderEvent(
        organization_id=system["org"].id,
        customer_id=customer.id,
        transaction_reference=reference,
        event_reference="EVT-" + uuid4().hex,
        operation_id=uuid4(),
        amount=Decimal(amount),
        currency="INR",
        outcome="success",
        provenance="incoming-simulator-v1",
        processed_at=verified_at,
    )
    db.session.add(event)
    db.session.flush()
    receipt = CustomerReceipt(
        organization_id=system["org"].id,
        customer_id=customer.id,
        operation_id=uuid4(),
        reference=reference,
        amount=Decimal(amount),
        currency="INR",
        evidence="Client assertion only",
        status="draft",
        created_at=verified_at,
    )
    db.session.add(receipt)
    db.session.flush()
    receipt.status = "verified"
    receipt.evidence = reference
    receipt.provider_event_id = event.id
    db.session.flush()
    return receipt


def add_allocation(system, receipt, invoice, amount, allocated_at):
    row = ReceivableAllocation(
        receipt_id=receipt.id,
        invoice_id=invoice.id,
        operation_id=uuid4(),
        amount=Decimal(amount),
        created_at=allocated_at,
    )
    db.session.add(row)
    db.session.flush()
    return row


@pytest.fixture
def aging(auth_app):
    app = enterprise_app(auth_app)
    app.config["DISTRIBUTION_DEV_POSTING"] = True
    admin_token, admin = principal_headers(app)
    org = db.session.get(Organization, admin.organization_id)
    org.code = "SMB-MILK-TEST-" + uuid4().hex[:12]
    branch_a = Branch(organization_id=org.id, code="A", name="Aging branch A")
    branch_b = Branch(organization_id=org.id, code="B", name="Aging branch B")
    category = ItemCategory(organization_id=org.id, code="AG", name="Aging category")
    unit = StockUnit(organization_id=org.id, code="AG", name="Aging unit")
    db.session.add_all((branch_a, branch_b, category, unit))
    db.session.flush()
    facility_a = Facility(branch_id=branch_a.id, code="A", name="Aging facility A")
    facility_b = Facility(branch_id=branch_b.id, code="B", name="Aging facility B")
    item = StockItem(
        organization_id=org.id,
        code="AG-" + uuid4().hex[:6],
        name="Aging item",
        category_id=category.id,
        unit_id=unit.id,
        kind="packaging",
    )
    db.session.add_all((facility_a, facility_b, item))
    db.session.flush()
    warehouse = Warehouse(
        organization_id=org.id, facility_id=facility_a.id, code="AG", name="Aging warehouse"
    )
    db.session.add(warehouse)
    db.session.flush()
    location = StorageLocation(warehouse_id=warehouse.id, code="AG", name="Aging location")
    route_a = TransportRoute(
        organization_id=org.id,
        code="RA",
        name="Aging route A",
        origin_facility_id=facility_a.id,
        destination_facility_id=facility_a.id,
    )
    route_b = TransportRoute(
        organization_id=org.id,
        code="RB",
        name="Aging route B",
        origin_facility_id=facility_b.id,
        destination_facility_id=facility_b.id,
    )
    db.session.add_all((location, route_a, route_b))
    db.session.flush()
    rate = SalesRate(
        organization_id=org.id,
        product_id=item.id,
        location_id=location.id,
        created_by=admin.id,
        effective_on=date(2020, 1, 1),
        price=Decimal(1),
    )
    supplier_a = Supplier(
        organization_id=org.id,
        code="SA-" + uuid4().hex[:6],
        name="Aging supplier A",
        category="Packaging",
        contact="+15550102001",
        address="Synthetic address",
        registered_by=admin.id,
        status="active",
    )
    supplier_b = Supplier(
        organization_id=org.id,
        code="SB-" + uuid4().hex[:6],
        name="Aging supplier B",
        category="Packaging",
        contact="+15550102002",
        address="Synthetic address",
        registered_by=admin.id,
        status="active",
    )
    customer = Customer(
        organization_id=org.id,
        code="C-" + uuid4().hex[:8],
        name="Aging customer",
        kind="direct",
        contact_ciphertext="synthetic",
        registered_by=admin.id,
        state="active",
    )
    db.session.add_all((rate, supplier_a, supplier_b, customer))
    db.session.add_all(
        LedgerAccount(
            organization_id=org.id,
            code=code,
            name=code,
            category="asset" if "receivable" in code else "income",
        )
        for code in ("customer_receivable", "sales_revenue")
    )
    db.session.commit()

    other_org = Organization(code="SMB-MILK-TEST-" + uuid4().hex[:12], name="Other org")
    db.session.add(other_org)
    db.session.commit()
    outsider_token, outsider = principal_headers(app, "R01", other_org.id)

    system = {
        "app": app,
        "admin_token": admin_token,
        "admin": admin,
        "org": org,
        "branches": {"a": branch_a, "b": branch_b},
        "facilities": {"a": facility_a, "b": facility_b},
        "suppliers": {"a": supplier_a, "b": supplier_b},
        "customer": customer,
        "item": item,
        "location": location,
        "rate": rate,
        "routes": {"a": route_a, "b": route_b},
        "outsider_token": outsider_token,
        "outsider": outsider,
        "other_org": other_org,
    }
    yield system
    db.session.rollback()


def test_aging_buckets_boundaries_and_missing_due_date(aging):
    supplier = aging["suppliers"]["a"]
    cases = [
        ("not_yet_due", date(2026, 4, 5), -5),
        ("not_yet_due", date(2026, 3, 31), 0),
        ("1-30", date(2026, 3, 1), 30),
        ("31-60", date(2026, 2, 28), 31),
        ("31-60", date(2026, 1, 30), 60),
        ("61-90", date(2026, 1, 29), 61),
        ("61-90", date(2025, 12, 31), 90),
        ("over_90", date(2025, 12, 30), 91),
        ("no_due_date", None, None),
    ]
    created = date(2026, 1, 1)
    for _bucket, due_date, _days in cases:
        add_supplier_invoice(
            aging,
            supplier=supplier,
            branch=aging["branches"]["a"],
            amount="100",
            due_date=due_date,
            created_at=at(created),
        )
    db.session.commit()

    data = get_aging(aging, f"as_of=2026-03-31&supplier_id={supplier.id}&limit=100")
    assert data["as_of"] == "2026-03-31"
    assert data["currency"] == "INR"
    assert len(data["items"]) == len(cases)
    by_due = {item["due_date"]: item for item in data["items"]}
    for bucket, due_date, days in cases:
        item = by_due[due_date.isoformat() if due_date else None]
        assert item["aging_bucket"] == bucket
        assert item["aging_days"] == days
        assert item["currency"] == "INR"
        assert item["outstanding"] == "100.0000"
    counts = data["summary"]["accounts_payable"]["buckets"]
    assert counts["not_yet_due"] == 2
    assert counts["1-30"] == 1
    assert counts["31-60"] == 2
    assert counts["61-90"] == 2
    assert counts["over_90"] == 1
    assert counts["no_due_date"] == 1
    amounts = data["summary"]["accounts_payable"]["bucket_amounts"]
    assert amounts["not_yet_due"] == "200.0000"
    assert amounts["over_90"] == "100.0000"
    assert data["summary"]["accounts_payable"]["outstanding"] == "900.0000"
    assert data["summary"]["accounts_receivable"]["outstanding"] == "0.0000"
    db.session.rollback()


def test_partial_full_multiple_supplier_payments_and_as_of(aging):
    supplier = aging["suppliers"]["a"]
    future_invoice, _ = add_supplier_invoice(
        aging,
        supplier=supplier,
        branch=aging["branches"]["a"],
        amount="999",
        due_date=date(2026, 2, 1),
        created_at=at(date(2026, 4, 15)),
    )
    invoice, _ = add_supplier_invoice(
        aging,
        supplier=supplier,
        branch=aging["branches"]["a"],
        amount="1000",
        due_date=date(2026, 3, 1),
        created_at=at(date(2026, 1, 10)),
    )
    add_supplier_settlement(aging, invoice, "300", at(date(2026, 3, 10)))
    add_supplier_settlement(aging, invoice, "200", at(date(2026, 3, 20)))
    db.session.commit()

    early = get_aging(aging, "as_of=2026-02-28&supplier_id=" + str(supplier.id))
    assert len(early["items"]) == 1
    assert early["items"][0]["invoice_id"] == str(invoice.id)
    assert early["items"][0]["aging_bucket"] == "not_yet_due"
    assert early["items"][0]["settled"] == "0.0000"
    assert early["items"][0]["outstanding"] == "1000.0000"

    mid = get_aging(aging, "as_of=2026-03-15&supplier_id=" + str(supplier.id))
    assert mid["items"][0]["settled"] == "300.0000"
    assert mid["items"][0]["outstanding"] == "700.0000"

    later = get_aging(aging, "as_of=2026-03-31&supplier_id=" + str(supplier.id))
    assert len(later["items"]) == 1
    assert later["items"][0]["invoice_id"] == str(invoice.id)
    assert later["items"][0]["aging_bucket"] == "1-30"
    assert later["items"][0]["settled"] == "500.0000"
    assert later["items"][0]["outstanding"] == "500.0000"
    assert str(future_invoice.id) != later["items"][0]["invoice_id"]

    add_supplier_settlement(aging, invoice, "500", at(date(2026, 3, 25)))
    db.session.commit()

    settled = get_aging(aging, "as_of=2026-03-31&supplier_id=" + str(supplier.id))
    assert settled["items"] == []
    assert settled["summary"]["accounts_payable"]["outstanding"] == "0.0000"

    all_rows = get_aging(
        aging, "as_of=2026-03-31&status=all&supplier_id=" + str(supplier.id)
    )
    assert len(all_rows["items"]) == 1
    paid_item = next(i for i in all_rows["items"] if i["invoice_id"] == str(invoice.id))
    assert paid_item["settled"] == "1000.0000"
    assert paid_item["outstanding"] == "0.0000"

    closed = get_aging(
        aging, "as_of=2026-03-31&status=settled&supplier_id=" + str(supplier.id)
    )
    assert len(closed["items"]) == 1
    assert closed["items"][0]["outstanding"] == "0.0000"
    assert closed["summary"]["accounts_payable"]["outstanding"] == "0.0000"
    db.session.rollback()


def test_receivable_allocations_unapplied_receipts_and_as_of(aging):
    invoice, _ = add_customer_invoice(
        aging, amount="1000", due_date=date(2026, 3, 1), created_at=at(date(2026, 1, 10))
    )
    first = add_verified_receipt(aging, "500", verified_at=at(date(2026, 3, 5)))
    second = add_verified_receipt(aging, "250", verified_at=at(date(2026, 3, 6)))
    add_allocation(aging, first, invoice, "300", at(date(2026, 3, 10)))
    db.session.commit()

    partial = get_aging(
        aging, f"as_of=2026-03-15&customer_id={aging['customer'].id}"
    )
    assert len(partial["items"]) == 1
    assert partial["items"][0]["aging_bucket"] == "1-30"
    assert partial["items"][0]["settled"] == "300.0000"
    assert partial["items"][0]["outstanding"] == "700.0000"
    summary = partial["summary"]["accounts_receivable"]
    assert summary["verified_receipts"] == "750.0000"
    assert summary["allocated_receipts"] == "300.0000"
    assert summary["unapplied_receipts"] == "450.0000"

    add_allocation(aging, second, invoice, "200", at(date(2026, 3, 20)))
    db.session.commit()

    before_second = get_aging(
        aging, f"as_of=2026-03-18&customer_id={aging['customer'].id}"
    )
    assert before_second["items"][0]["settled"] == "300.0000"
    assert before_second["items"][0]["outstanding"] == "700.0000"
    assert before_second["summary"]["accounts_receivable"]["unapplied_receipts"] == "450.0000"

    after_second = get_aging(
        aging, f"as_of=2026-03-31&customer_id={aging['customer'].id}"
    )
    assert after_second["items"][0]["settled"] == "500.0000"
    assert after_second["items"][0]["outstanding"] == "500.0000"
    assert after_second["summary"]["accounts_receivable"]["allocated_receipts"] == "500.0000"
    assert after_second["summary"]["accounts_receivable"]["unapplied_receipts"] == "250.0000"

    third = add_verified_receipt(aging, "500", verified_at=at(date(2026, 3, 7)))
    add_allocation(aging, third, invoice, "500", at(date(2026, 3, 25)))
    db.session.commit()
    paid = get_aging(aging, f"as_of=2026-03-31&customer_id={aging['customer'].id}")
    assert paid["items"] == []
    assert paid["summary"]["accounts_receivable"]["outstanding"] == "0.0000"
    assert paid["summary"]["accounts_receivable"]["verified_receipts"] == "1250.0000"
    assert paid["summary"]["accounts_receivable"]["unapplied_receipts"] == "250.0000"
    paid_all = get_aging(
        aging,
        f"as_of=2026-03-31&status=all&customer_id={aging['customer'].id}",
    )
    assert paid_all["items"][0]["settled"] == "1000.0000"
    assert paid_all["items"][0]["outstanding"] == "0.0000"
    db.session.rollback()


def test_supplier_customer_branch_organization_filters_and_authorization(aging):
    supplier_a = aging["suppliers"]["a"]
    supplier_b = aging["suppliers"]["b"]
    supplier_a_invoice, _ = add_supplier_invoice(
        aging,
        supplier=supplier_a,
        branch=aging["branches"]["a"],
        amount="100",
        due_date=date(2026, 3, 1),
        created_at=at(date(2026, 1, 10)),
    )
    supplier_b_invoice, _ = add_supplier_invoice(
        aging,
        supplier=supplier_b,
        branch=aging["branches"]["b"],
        amount="200",
        due_date=date(2026, 3, 1),
        created_at=at(date(2026, 1, 10)),
    )
    invoice_a, _ = add_customer_invoice(
        aging,
        branch_key="a",
        amount="300",
        due_date=date(2026, 3, 1),
        created_at=at(date(2026, 1, 10)),
    )
    invoice_b, _ = add_customer_invoice(
        aging,
        branch_key="b",
        amount="400",
        due_date=date(2026, 3, 1),
        created_at=at(date(2026, 1, 10)),
    )

    other_supplier = Supplier(
        organization_id=aging["other_org"].id,
        code="OS-" + uuid4().hex[:6],
        name="Other org supplier",
        category="Packaging",
        contact="+15550102003",
        address="Other address",
        registered_by=aging["outsider"].id,
        status="active",
    )
    other_branch = Branch(
        organization_id=aging["other_org"].id, code="OA", name="Other branch"
    )
    other_category = ItemCategory(
        organization_id=aging["other_org"].id, code="OC", name="Other category"
    )
    other_unit = StockUnit(
        organization_id=aging["other_org"].id, code="OU", name="Other unit"
    )
    db.session.add_all((other_supplier, other_branch, other_category, other_unit))
    db.session.flush()
    other_customer = Customer(
        organization_id=aging["other_org"].id,
        code="OC-" + uuid4().hex[:6],
        name="Other customer",
        kind="direct",
        contact_ciphertext="synthetic",
        registered_by=aging["outsider"].id,
        state="active",
    )
    db.session.add(other_customer)
    db.session.flush()
    other_facility = Facility(
        branch_id=other_branch.id, code="O", name="Other facility"
    )
    db.session.add(other_facility)
    db.session.flush()
    other_warehouse = Warehouse(
        organization_id=aging["other_org"].id,
        facility_id=other_facility.id,
        code="OW",
        name="Other warehouse",
    )
    other_item = StockItem(
        organization_id=aging["other_org"].id,
        code="OI-" + uuid4().hex[:6],
        name="Other item",
        category_id=other_category.id,
        unit_id=other_unit.id,
        kind="packaging",
    )
    db.session.add_all((other_facility, other_warehouse, other_item))
    db.session.flush()
    other_location = StorageLocation(
        warehouse_id=other_warehouse.id, code="OL", name="Other location"
    )
    db.session.add(other_location)
    db.session.flush()
    other_system = {
        **aging,
        "org": aging["other_org"],
        "admin": aging["outsider"],
        "item": other_item,
        "location": other_location,
        "branches": {"a": other_branch, "b": other_branch},
    }
    add_supplier_invoice(
        other_system,
        supplier=other_supplier,
        branch=other_branch,
        amount="500",
        due_date=date(2026, 3, 1),
        created_at=at(date(2026, 1, 10)),
    )
    other_journal = JournalEntry(
        organization_id=aging["other_org"].id,
        source_key="other:" + uuid4().hex,
        debit_account="customer_receivable",
        credit_account="sales_revenue",
        debit=Decimal(600),
        credit=Decimal(600),
    )
    db.session.add(other_journal)
    db.session.commit()

    by_supplier = get_aging(aging, f"as_of=2026-03-31&supplier_id={supplier_a.id}")
    assert [item["source"] for item in by_supplier["items"]] == ["supplier"]
    assert by_supplier["items"][0]["supplier_id"] == str(supplier_a.id)
    assert by_supplier["items"][0]["outstanding"] == "100.0000"
    assert by_supplier["summary"]["accounts_receivable"]["outstanding"] == "0.0000"

    by_customer = get_aging(
        aging, f"as_of=2026-03-31&customer_id={aging['customer'].id}"
    )
    assert {item["invoice_id"] for item in by_customer["items"]} == {
        str(invoice_a.id),
        str(invoice_b.id),
    }
    assert by_customer["summary"]["accounts_payable"]["outstanding"] == "0.0000"

    branch_a = get_aging(
        aging, f"as_of=2026-03-31&branch_id={aging['branches']['a'].id}"
    )
    assert {item["source_id"] for item in branch_a["items"]} == {
        str(supplier_a_invoice.id),
        str(invoice_a.id),
    }
    assert {
        item["invoice_id"]: item["outstanding"] for item in branch_a["items"]
    } == {
        str(supplier_a_invoice.id): "100.0000",
        str(invoice_a.id): "300.0000",
    }
    assert branch_a["summary"]["accounts_payable"]["item_count"] == 1
    assert branch_a["summary"]["accounts_receivable"]["item_count"] == 1

    branch_b = get_aging(
        aging, f"as_of=2026-03-31&branch_id={aging['branches']['b'].id}"
    )
    assert {item["source_id"] for item in branch_b["items"]} == {
        str(supplier_b_invoice.id),
        str(invoice_b.id),
    }
    assert branch_b["summary"]["accounts_payable"]["outstanding"] == "200.0000"
    assert branch_b["summary"]["accounts_receivable"]["outstanding"] == "400.0000"

    cross_org = get_aging(
        aging, f"as_of=2026-03-31&branch_id={other_branch.id}", status=404
    )
    assert cross_org["error"]["code"] == "not_found"

    outsider_view = get_aging(aging, "as_of=2026-03-31", token=aging["outsider_token"])
    assert all(
        item.get("supplier_id") != str(supplier_a.id)
        and item.get("customer_id") != str(aging["customer"].id)
        for item in outsider_view["items"]
    )
    assert outsider_view["summary"]["accounts_payable"]["outstanding"] == "500.0000"
    assert outsider_view["summary"]["accounts_receivable"]["outstanding"] == "0.0000"

    cross_supplier_filter = get_aging(
        aging, f"as_of=2026-03-31&supplier_id={other_supplier.id}"
    )
    assert cross_supplier_filter["items"] == []
    assert cross_supplier_filter["summary"]["accounts_payable"]["outstanding"] == "0.0000"

    manager_token, _ = principal_headers(aging["app"], "R03", aging["org"].id)
    employee_token, _ = principal_headers(aging["app"], "R10", aging["org"].id)
    for token in (manager_token, employee_token):
        get_aging(aging, "as_of=2026-03-31", token=token, status=403)

    for query in (
        "as_of=not-a-date",
        "as_of=2026-03-31&status=invalid",
        "as_of=2026-03-31&aging_bucket=invalid",
        "as_of=2026-03-31&limit=0",
        "as_of=2026-03-31&after=invalid",
    ):
        get_aging(aging, query, status=422)
    db.session.rollback()


def test_empty_result_stable_pagination_and_read_only_behavior(aging):
    supplier = aging["suppliers"]["a"]
    created = date(2026, 1, 10)
    for index in range(5):
        add_supplier_invoice(
            aging,
            supplier=supplier,
            branch=aging["branches"]["a"],
            amount=str(100 + index),
            due_date=date(2026, 3, 1),
            created_at=at(created),
            reference="PAGE-" + str(index),
        )
    for index in range(3):
        add_customer_invoice(
            aging,
            amount=str(200 + index),
            due_date=date(2026, 3, 1),
            created_at=at(created),
            reference="PAGEC-" + uuid4().hex[:6] + "-" + str(index),
        )
    db.session.commit()
    before_counts = {
        model.__tablename__: db.session.scalar(select(func.count()).select_from(model))
        for model in (PurchaseInvoice, SupplierPayable, SalesInvoice, JournalEntry,
                      ReceivableAllocation, LiabilitySettlement)
    }

    full = get_aging(aging, "as_of=2026-03-31&limit=100")
    assert len(full["items"]) == 8
    assert full["next_cursor"] is None

    collected = []
    cursor = None
    while True:
        query = "as_of=2026-03-31&limit=2" + (f"&after={cursor}" if cursor else "")
        page = get_aging(aging, query)
        collected.extend(page["items"])
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert [item["source_id"] for item in collected] == [
        item["source_id"] for item in full["items"]
    ]
    assert get_aging(aging, "as_of=2026-03-31&limit=100") == full

    summary_before = full["summary"]
    missing = get_aging(
        aging,
        "as_of=2026-03-31&supplier_id=" + str(uuid4()),
    )
    assert missing["items"] == []
    assert missing["summary"]["accounts_payable"]["outstanding"] == "0.0000"
    assert missing["summary"]["accounts_receivable"]["outstanding"] == "0.0000"
    assert missing["next_cursor"] is None
    responses = [get_aging(aging, "as_of=2026-03-31&limit=100") for _ in range(2)]
    assert responses[0] == responses[1] == full
    after_counts = {
        model.__tablename__: db.session.scalar(select(func.count()).select_from(model))
        for model in (PurchaseInvoice, SupplierPayable, SalesInvoice, JournalEntry,
                      ReceivableAllocation, LiabilitySettlement)
    }
    assert after_counts == before_counts
    assert full["summary"] == summary_before
    db.session.rollback()


def test_negative_and_zero_balances_are_not_reported_as_negative(aging):
    invoice, _ = add_customer_invoice(
        aging, amount="1000", due_date=date(2026, 3, 1), created_at=at(date(2026, 1, 10))
    )
    receipt = add_verified_receipt(
        aging, "1200", verified_at=at(date(2026, 3, 5)), reference="OVER-" + uuid4().hex
    )
    add_allocation(aging, receipt, invoice, "1200", at(date(2026, 3, 10)))
    category = ExpenseCategory(
        organization_id=aging["org"].id,
        code="Z2" + uuid4().hex[:5],
        name="Zero category 2",
    )
    db.session.add(category)
    db.session.flush()
    zero_claim = ExpenseClaim(
        organization_id=aging["org"].id,
        category_id=category.id,
        reference="ZERO-" + uuid4().hex[:8],
        description="Zero payable fixture",
        amount=Decimal(10),
        expense_date=date(2026, 2, 1),
        submitted_by=aging["admin"].id,
        state="approved",
    )
    db.session.add(zero_claim)
    db.session.flush()
    zero_payable = ExpensePayable(
        organization_id=aging["org"].id,
        expense_id=zero_claim.id,
        amount=Decimal(0),
        paid_amount=Decimal(0),
        created_at=at(date(2026, 1, 10)),
    )
    db.session.add(zero_payable)
    db.session.commit()

    data = get_aging(aging, "as_of=2026-03-31&status=all&limit=100")
    customer_item = next(
        item for item in data["items"]
        if item["source"] == "customer" and item["invoice_id"] == str(invoice.id)
    )
    assert customer_item["settled"] == "1200.0000"
    assert customer_item["outstanding"] == "0.0000"
    for key in ("accounts_payable", "accounts_receivable"):
        assert Decimal(data["summary"][key]["outstanding"]) >= 0
        for amount in data["summary"][key]["bucket_amounts"].values():
            assert Decimal(amount) >= 0
    assert Decimal(data["summary"]["total_outstanding"]) >= 0
    zero_item = next(
        (item for item in data["items"] if item["source"] == "expense"), None
    )
    if zero_item is not None:
        assert zero_item["outstanding"] == "0.0000"
        assert zero_item["due_date"] is None
        assert zero_item["aging_days"] is None
        assert zero_item["aging_bucket"] == "no_due_date"
    default = get_aging(aging, "as_of=2026-03-31")
    assert default["summary"]["accounts_receivable"]["outstanding"] == "0.0000"
    assert all(item["outstanding"] != "0.0000" for item in default["items"])
    db.session.rollback()
