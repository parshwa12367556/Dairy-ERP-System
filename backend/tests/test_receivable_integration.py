from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from test_enterprise_api import (
    enterprise_app,
    post,
    principal_headers,
    reconcile_in_new_process,
    record_incoming_event,
    validate_financial_success,
)
from test_postgres import postgres  # noqa: F401

from app.core.auth_lifecycle import now
from app.core.settlement_policy import business_today
from app.extensions import db
from app.models import Branch, Facility, Organization, ScopeAssignment
from app.modules.distribution import (
    CreditRequest,
    Customer,
    SalesInvoice,
    SalesOrder,
    SalesRate,
    Subscription,
)
from app.modules.enterprise import CustomerReceipt, IncomingProviderEvent, ReceivableAllocation
from app.modules.finance import AccountingPeriod, LedgerAccount
from app.modules.intake_ledger import JournalEntry
from app.modules.supply import ItemCategory, StockItem, StockUnit, StorageLocation, Warehouse
from app.modules.transport import TransportRoute

pytestmark = pytest.mark.postgres
pytest_plugins = ["test_auth"]


@pytest.fixture
def receivables(auth_app):
    app = enterprise_app(auth_app)
    app.config["DISTRIBUTION_DEV_POSTING"] = True
    admin_token, admin = principal_headers(app)
    agent_token, agent = principal_headers(app, "R20", admin.organization_id, fresh=True)
    org = admin.organization_id
    db.session.get(Organization, org).code = "SMB-MILK-TEST-" + uuid4().hex[:12]
    day = business_today()
    branch = Branch(organization_id=org, code="AR", name="Receivables fixture")
    category = ItemCategory(organization_id=org, code="AR", name="Test finished goods")
    unit = StockUnit(organization_id=org, code="AR", name="Test unit")
    db.session.add_all((branch, category, unit))
    db.session.flush()
    facility = Facility(branch_id=branch.id, code="AR", name="Test facility")
    item = StockItem(organization_id=org, code="AR", name="Test product",
                     category_id=category.id, unit_id=unit.id, kind="finished")
    db.session.add_all((facility, item))
    db.session.flush()
    warehouse = Warehouse(organization_id=org, facility_id=facility.id, code="AR", name="Test warehouse")
    route = TransportRoute(organization_id=org, code="AR", name="Test route",
                           origin_facility_id=facility.id, destination_facility_id=facility.id)
    db.session.add_all((warehouse, route))
    db.session.flush()
    location = StorageLocation(warehouse_id=warehouse.id, code="AR", name="Test location")
    db.session.add(location)
    db.session.flush()
    rate = SalesRate(organization_id=org, product_id=item.id, location_id=location.id,
                     created_by=admin.id, effective_on=day, price=Decimal(1))
    db.session.add_all((rate, ScopeAssignment(account_id=agent.id, scope_code="L11", resource_id=route.id)))
    db.session.add(AccountingPeriod(organization_id=org, start_date=day, end_date=day + timedelta(days=1), closed=False))
    db.session.add_all([
        LedgerAccount(organization_id=org, code="customer_receivable", name="Receivable", category="asset"),
        LedgerAccount(organization_id=org, code="sales_revenue", name="Revenue", category="income"),
    ])
    db.session.commit()
    return app, admin_token, admin, agent_token, agent, rate.id, route.id


def customer_for_test(system, kind="direct", owner=None):
    _, _, admin, *_ = system
    customer = Customer(organization_id=admin.organization_id, code=uuid4().hex,
                        name="Synthetic customer", kind=kind, state="active",
                        contact_ciphertext="synthetic", registered_by=admin.id,
                        owner_id=owner.id if owner else None)
    db.session.add(customer)
    db.session.commit()
    return customer


def invoice_for_test(system, customer, amount, *, subscription=False, outcome="confirmed", status=200):
    app, _, admin, agent_token, agent, rate_id, route_id = system
    day = business_today()
    subscription_id = None
    if subscription:
        schedule = Subscription(
            customer_id=customer.id,
            rate_id=rate_id, route_id=route_id, quantity=Decimal(1), frequency=1,
            starts_on=day, ends_on=day, shift="morning",
        )
        db.session.add(schedule)
        db.session.flush()
        subscription_id = schedule.id
    order = SalesOrder(
        organization_id=admin.organization_id, customer_id=customer.id, rate_id=rate_id,
        route_id=route_id, assigned_to=agent.id, delivery_on=day, reference=uuid4().hex,
        quantity=Decimal(1), unit_price=Decimal(amount), total=Decimal(amount),
        status="sent", subscription_id=subscription_id,
    )
    db.session.add(order)
    db.session.commit()
    confirmed = post(app.test_client(), f"/deliveries/{order.id}/result", agent_token,
                     {"outcome": outcome, "evidence": "Synthetic delivery fixture"}, etag='"1"', status=status)
    invoice = db.session.scalar(select(SalesInvoice).filter_by(order_id=order.id))
    if status == 200:
        assert confirmed.json["data"]["billable"] == (invoice is not None)
    else:
        assert invoice is None
        db.session.refresh(order)
        assert order.status == "sent"
    return invoice


def receipt_for_test(system, customer, amount, *, verify=True, reference=None):
    app, token, *_ = system
    client = app.test_client()
    reference = reference or "SIM-RCPT-" + uuid4().hex
    if verify:
        record_incoming_event(customer, reference, amount)
    payload = {"customer_id": str(customer.id), "reference": reference,
               "operation_id": str(uuid4()), "amount": amount, "evidence": "Client assertion only"}
    created = post(client, "/accounting/receipts", token, payload, status=201)
    receipt_id = created.json["data"]["id"]
    if verify:
        post(client, f"/accounting/receipts/{receipt_id}/verify", token, etag=created.headers["ETag"])
        row = db.session.get(CustomerReceipt, receipt_id)
        assert row.evidence == reference and row.provider_event_id is not None
    return receipt_id


def allocate(system, receipt, invoice, amount, *, status=201, operation=None, token=None):
    app, admin_token, *_ = system
    result = post(
        app.test_client(), f"/accounting/receipts/{receipt}/allocate", token or admin_token,
        {"invoice_id": str(invoice.id), "amount": amount, "operation_id": str(operation or uuid4())},
        status=status,
    )
    return result.json.get("data")


def get_data(system, route, token=None, status=200):
    app, admin_token, *_ = system
    result = app.test_client().get("/api/v1" + route, base_url="https://localhost",
                                   headers={"Authorization": "Bearer " + (token or admin_token)})
    assert result.status_code == status
    if status == 200:
        validate_financial_success(route.split("?", 1)[0], result, "GET")
    return result.json.get("data")


def test_customer_receipts_reconcile_partial_and_complete_invoice(receivables):
    customer = customer_for_test(receivables)
    invoice = invoice_for_test(receivables, customer, 1000)
    statement = f"/accounting/receivables/{customer.id}"
    original = get_data(receivables, statement)
    assert original["outstanding"] == original["invoices"][0]["outstanding"] == "1000.0000"
    first = receipt_for_test(receivables, customer, "400")
    assert allocate(receivables, first, invoice, "400")["invoice_remaining"] == "600.0000"
    partial = get_data(receivables, statement)
    assert partial["outstanding"] == partial["invoices"][0]["outstanding"] == "600.0000"
    second = receipt_for_test(receivables, customer, "600")
    operation = uuid4()
    paid = allocate(receivables, second, invoice, "600", operation=operation)
    assert paid["invoice_remaining"] == "0.0000"
    assert allocate(receivables, second, invoice, "600", operation=operation, status=200)["id"] == paid["id"]
    allocate(receivables, second, invoice, "599", operation=operation, status=409)
    data = get_data(receivables, statement)
    assert (data["verified_receipts"], data["allocated"], data["outstanding"]) == (
        "1000.0000", "1000.0000", "0.0000"
    )
    assert len(db.session.scalars(select(ReceivableAllocation).filter_by(invoice_id=invoice.id)).all()) == 2
    entries = db.session.scalars(select(JournalEntry).filter_by(organization_id=customer.organization_id)).all()
    assert len(entries) == 1
    assert entries[0].debit == entries[0].credit == Decimal(1000)


def test_receipt_allocates_across_two_invoices(receivables):
    customer = customer_for_test(receivables)
    one = invoice_for_test(receivables, customer, 300)
    two = invoice_for_test(receivables, customer, 700)
    outsider_invoice = invoice_for_test(receivables, customer_for_test(receivables), 100)
    receipt = receipt_for_test(receivables, customer, "1000")
    allocate(receivables, receipt, outsider_invoice, "100", status=404)
    assert allocate(receivables, receipt, one, "300")["receipt_remaining"] == "700.0000"
    assert allocate(receivables, receipt, two, "700")["invoice_remaining"] == "0.0000"
    history = get_data(receivables, f"/accounting/receipts/{receipt}/allocations?limit=1")
    assert history["unallocated"] == "0.0000"
    assert history["allocations"][0]["allocated_at"]
    later = get_data(receivables, f"/accounting/receipts/{receipt}/allocations?after={history['next_cursor']}")
    assert len(later["allocations"]) == 1
    assert get_data(receivables, f"/accounting/receivables/{customer.id}")["outstanding"] == "0.0000"


@pytest.mark.parametrize("kind", ["distributor", "retailer", "household"])
def test_allocated_receipts_update_authorized_own_statements(receivables, kind):
    app, _, admin, *_ = receivables
    role = "R21" if kind == "household" else "R19"
    owner_token, owner = principal_headers(app, role, admin.organization_id, fresh=True)
    customer = customer_for_test(receivables, kind, owner)
    scope, resource = ("L05", owner.id) if kind == "household" else ("L10", customer.id)
    db.session.add(ScopeAssignment(account_id=owner.id, scope_code=scope, resource_id=resource))
    db.session.commit()
    household = kind == "household"
    invoice = invoice_for_test(receivables, customer, 100, subscription=household)
    assert invoice_for_test(receivables, customer, 20, outcome="skipped") is None
    route = f"/subscriptions/customers/{customer.id}/statement" if household else f"/distributors/{customer.id}/statement"
    assert get_data(receivables, route, owner_token)["outstanding"] == "100.0000"
    receipt = receipt_for_test(receivables, customer, "100")
    allocate(receivables, receipt, invoice, "100", status=403, token=owner_token)
    allocate(receivables, receipt, invoice, "100")
    statement = get_data(receivables, route, owner_token)
    assert statement["outstanding"] == statement["invoices"][0]["outstanding"] == "0.0000"


@pytest.mark.parametrize("race", ["same_receipt", "same_invoice", "same_operation"])
def test_concurrent_receipt_allocation_conserves_funds(receivables, race):
    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    invoice = invoice_for_test(receivables, customer, 100)
    other = invoice_for_test(receivables, customer, 100) if race == "same_receipt" else invoice
    receipt = receipt_for_test(receivables, customer, "100")
    other_receipt = receipt_for_test(receivables, customer, "100") if race == "same_invoice" else receipt
    operation = uuid4()
    barrier = Barrier(2)

    def request_allocation(args):
        ref, target, operation_id = args
        with app.test_client() as client:
            barrier.wait(timeout=10)
            return client.post(
                f"/api/v1/accounting/receipts/{ref}/allocate", base_url="https://localhost",
                headers={"Authorization": f"Bearer {token}"},
                json={"invoice_id": target, "amount": "100", "operation_id": str(operation_id)},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(request_allocation, [
            (receipt, str(invoice.id), operation),
            (other_receipt, str(other.id), operation if race == "same_operation" else uuid4()),
        ]))
    assert statuses == ([200, 201] if race == "same_operation" else [201, 409])
    assert get_data(receivables, f"/accounting/receivables/{customer.id}")["allocated"] == "100.0000"


def test_receipt_allocation_failures_and_atomic_rollback(receivables, monkeypatch):
    from app.api import enterprise

    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    invoice = invoice_for_test(receivables, customer, 100)
    draft = receipt_for_test(receivables, customer, "100", verify=False)
    allocate(receivables, draft, invoice, "100", status=409)
    receipt = receipt_for_test(receivables, customer, "150")
    outsider, _ = principal_headers(app)
    allocate(receivables, receipt, invoice, "100", status=409, token=outsider)
    for amount, expected in (("0", 422), ("-1", 422), ("151", 409), ("101", 409)):
        allocate(receivables, receipt, invoice, amount, status=expected)
    post(app.test_client(), "/accounting/receipts", token,
         {"customer_id": str(customer.id), "amount": "1", "reference": "WRONG-CURRENCY",
          "operation_id": str(uuid4()), "currency": "USD", "evidence": "Untrusted"}, status=422)

    def fail_audit(*args):
        raise RuntimeError("Synthetic failure after allocation flush")

    with monkeypatch.context() as patch:
        patch.setattr(enterprise, "event", fail_audit)
        allocate(receivables, receipt, invoice, "100", status=500)
    assert get_data(receivables, f"/accounting/receipts/{receipt}/allocations")["unallocated"] == "150.0000"
    assert get_data(receivables, f"/accounting/receivables/{customer.id}")["outstanding"] == "100.0000"
    allocate(receivables, receipt, invoice, "100")



def test_receipt_rejects_invalid_synthetic_provider_proof(receivables):

    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    receipt = receipt_for_test(receivables, customer, "100", verify=False)
    row = db.session.get(CustomerReceipt, receipt)
    etag = f'"{row.version}"'
    post(app.test_client(), f"/accounting/receipts/{receipt}/verify", token, etag=etag, status=409)
    assert row.status == "draft"
    record_incoming_event(customer, row.reference, "100")
    post(app.test_client(), f"/accounting/receipts/{receipt}/verify", token, etag=etag)
    assert row.status == "verified"



def test_invoice_posting_failure_and_closed_period_preserve_receivables(receivables, monkeypatch):
    from app.api import distribution

    customer = customer_for_test(receivables)
    add = distribution.add_journal

    def fail_after_journal(entry):
        add(entry)
        db.session.flush()
        raise RuntimeError("Synthetic invoice journal failure")

    with monkeypatch.context() as patch:
        patch.setattr(distribution, "add_journal", fail_after_journal)
        assert invoice_for_test(receivables, customer, 100, status=500) is None
    period = db.session.scalar(select(AccountingPeriod).filter_by(organization_id=customer.organization_id))
    period.closed = True
    db.session.commit()
    assert invoice_for_test(receivables, customer, 100, status=409) is None
    assert db.session.scalar(
        select(JournalEntry).filter_by(organization_id=customer.organization_id)
    ) is None


def test_distributor_credit_released_by_verified_allocation(receivables):
    app, _, admin, _, _, rate_id, route_id = receivables
    owner_token, owner = principal_headers(app, "R19", admin.organization_id, fresh=True)
    _, reviewer = principal_headers(app, "R02", admin.organization_id)
    customer = customer_for_test(receivables, "distributor", owner)
    db.session.add(ScopeAssignment(account_id=owner.id, scope_code="L10", resource_id=customer.id))
    db.session.add(CreditRequest(
        customer_id=customer.id, amount=Decimal(100), evidence="Approved synthetic credit fixture",
        requested_by=owner.id, approved_by=reviewer.id, approved_at=now(),
    ))
    rate = db.session.get(SalesRate, rate_id)
    rate.approved_by = reviewer.id
    db.session.commit()
    invoice = invoice_for_test(receivables, customer, 100)

    def place():
        return app.test_client().post(
            "/api/v1/sales/orders", base_url="https://localhost",
            headers={"Authorization": f"Bearer {owner_token}", "Idempotency-Key": uuid4().hex},
            json={"customer_id": str(customer.id), "location_id": str(rate.location_id),
                  "product_id": str(rate.product_id), "route_id": str(route_id), "quantity": "1",
                  "delivery_on": business_today().isoformat(), "reference": "Credit utilization check"},
        )

    denied = place()
    assert denied.status_code == 409
    receipt = receipt_for_test(receivables, customer, "100")
    assert place().status_code == 409
    allocate(receivables, receipt, invoice, "100")
    allowed = place()
    assert allowed.status_code == 201, allowed.json



def verify_incoming(system, receipt, *, status=200, etag='"1"'):
    app, token, *_ = system
    return post(app.test_client(), f"/accounting/receipts/{receipt}/verify", token, status=status, etag=etag)


def test_independently_recorded_incoming_success(receivables):
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    provider_id = record_incoming_event(customer, reference, "100")
    assert db.session.scalar(select(CustomerReceipt.id).filter_by(reference=reference)) is None
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    result = verify_incoming(receivables, receipt)
    assert result.json["data"]["provider_event_reference"] == f"SIM-EVENT-{provider_id}"
    assert result.json["data"]["provider_reference"] == reference
    assert db.session.get(CustomerReceipt, receipt).provider_event_id == provider_id


def test_unrecorded_incoming_reference_rejected(receivables):
    customer = customer_for_test(receivables)
    receipt = receipt_for_test(receivables, customer, "100", verify=False)
    verify_incoming(receivables, receipt, status=409)
    assert db.session.get(CustomerReceipt, receipt).provider_event_id is None


@pytest.mark.parametrize("mismatch", ["amount", "currency", "customer", "organization", "failed"])
def test_incoming_provider_mismatch_rejected(receivables, mismatch):
    app, *_ = receivables
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    details = {}
    if mismatch == "currency":
        details["currency"] = "USD"
    elif mismatch == "customer":
        details["customer_id"] = customer_for_test(receivables).id
    elif mismatch == "organization":
        _, outsider = principal_headers(app)
        details["organization_id"] = outsider.organization_id
    elif mismatch == "failed":
        details["outcome"] = "failed"
    record_incoming_event(customer, reference, "99" if mismatch == "amount" else "100", **details)
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    verify_incoming(receivables, receipt, status=409)
    row = db.session.get(CustomerReceipt, receipt)
    assert row.status == "draft" and row.provider_event_id is None


def test_duplicate_incoming_evidence_and_verification_rejected(receivables):
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    provider_id = record_incoming_event(customer, reference, "100")
    with pytest.raises(IntegrityError):
        record_incoming_event(customer, reference, "100")
    with pytest.raises(IntegrityError):
        record_incoming_event(customer, uuid4().hex, "100", event_id=provider_id)
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    verified = verify_incoming(receivables, receipt)
    verify_incoming(receivables, receipt, status=409, etag=verified.headers["ETag"])
    assert db.session.scalars(
        select(CustomerReceipt.id).filter_by(provider_event_id=provider_id)
    ).all() == [db.session.get(CustomerReceipt, receipt).id]


def test_incoming_provider_success_recovers_after_restart(receivables):
    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    provider_id = record_incoming_event(customer, reference, "100")
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    data, _ = reconcile_in_new_process(
        app, f"/accounting/receipts/{receipt}", token, '"1"', action="verify"
    )
    assert data["data"]["provider_event_reference"] == f"SIM-EVENT-{provider_id}"
    assert db.session.get(CustomerReceipt, receipt).provider_event_id == provider_id


def test_concurrent_receipt_verification_consumes_event_once(receivables):
    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    provider_id = record_incoming_event(customer, reference, "100")
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    route = f"/accounting/receipts/{receipt}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(reconcile_in_new_process, app, route, token, '"1"', (200, 412), action="verify")
            for _ in range(2)
        ]
        results = [job.result() for job in futures]
    [(payload, etag)] = [result for result in results if "data" in result[0]]
    assert payload["data"]["provider_event_reference"] == f"SIM-EVENT-{provider_id}"
    reconcile_in_new_process(app, route, token, etag, 409, action="verify")
    assert db.session.scalars(
        select(CustomerReceipt.id).filter_by(provider_event_id=provider_id)
    ).all() == [db.session.get(CustomerReceipt, receipt).id]


@pytest.mark.parametrize("failed_operation", ["prepare", "verify"])
def test_incoming_provider_recovery_after_local_rollback(receivables, monkeypatch, failed_operation):
    from app.api import enterprise

    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    provider_id = record_incoming_event(customer, reference, "100")
    payload = {"customer_id": str(customer.id), "reference": reference, "amount": "100",
               "operation_id": str(uuid4()), "evidence": "Synthetic client note"}

    def reject(*args):
        db.session.flush()
        raise RuntimeError("Synthetic local transaction failure")

    if failed_operation == "prepare":
        with monkeypatch.context() as patch:
            patch.setattr(enterprise, "event", reject)
            post(app.test_client(), "/accounting/receipts", token, payload, status=500)
        assert db.session.scalar(select(CustomerReceipt.id).filter_by(reference=reference)) is None
    created = post(app.test_client(), "/accounting/receipts", token, payload, status=201)
    receipt = created.json["data"]["id"]
    if failed_operation == "verify":
        with monkeypatch.context() as patch:
            patch.setattr(enterprise, "event", reject)
            verify_incoming(receivables, receipt, status=500)
        assert db.session.get(CustomerReceipt, receipt).status == "draft"
    assert db.session.get(IncomingProviderEvent, provider_id).outcome == "success"
    assert verify_incoming(receivables, receipt).json["data"]["status"] == "verified"


def test_incoming_uncertain_event_preserved_after_restart(receivables):
    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    unknown = record_incoming_event(customer, reference, "100", outcome="unknown")
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    route = f"/accounting/receipts/{receipt}"
    reconcile_in_new_process(app, route, token, '"1"', 409, action="verify")
    assert db.session.get(CustomerReceipt, receipt).status == "draft"
    assert db.session.get(IncomingProviderEvent, unknown).outcome == "unknown"
    success = record_incoming_event(customer, reference, "100")
    data, _ = reconcile_in_new_process(app, route, token, '"1"', action="verify")
    assert data["data"]["provider_event_reference"] == f"SIM-EVENT-{success}"


def test_incoming_provider_event_is_immutable(receivables):
    customer = customer_for_test(receivables)
    provider_id = record_incoming_event(customer, uuid4().hex, "100")
    row = db.session.get(IncomingProviderEvent, provider_id)
    with pytest.raises(IntegrityError), db.session.begin_nested():
        row.amount = Decimal(101)
        db.session.flush()
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.delete(row)
        db.session.flush()
    assert row.amount == Decimal(100)



def test_incoming_verification_survives_lost_http_response(receivables, monkeypatch):
    from app.api import enterprise

    app, token, *_ = receivables
    customer = customer_for_test(receivables)
    reference = uuid4().hex
    provider_id = record_incoming_event(customer, reference, "100")
    receipt = receipt_for_test(receivables, customer, "100", verify=False, reference=reference)
    original = enterprise.serialized

    def lose_reply(data, *args, **kwargs):
        if data.get("provider_event_reference"):
            raise RuntimeError("Synthetic interruption after verification commit")
        return original(data, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(enterprise, "serialized", lose_reply)
        verify_incoming(receivables, receipt, status=500)
    row = db.session.get(CustomerReceipt, receipt)
    assert row.status == "verified" and row.provider_event_id == provider_id
    reconcile_in_new_process(
        app, f"/accounting/receipts/{receipt}", token, f'"{row.version}"', 409, action="verify"
    )
