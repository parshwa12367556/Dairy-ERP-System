"""PostgreSQL coverage for WF09–WF11 scopes and controlled purchase returns."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from ipaddress import IPv6Address
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from flask.testing import FlaskClient
from test_auth import account
from test_branch_farmer import headers, user
from test_postgres import postgres  # noqa: F401

from app import create_app
from app.extensions import db
from app.models import Branch, Facility, Organization, ScopeAssignment
from app.modules.supply import (
    ItemCategory,
    StockItem,
    StockPosition,
    StockUnit,
    StorageLocation,
    Warehouse,
)


@pytest.mark.postgres
def test_purchase_to_stock_and_scoped_return(request):
    exercise_purchase_to_stock(request, settle=False)


@pytest.mark.postgres
def test_supplier_payable_partial_settlement(request):
    exercise_purchase_to_stock(request, settle=True)


@pytest.mark.postgres
def test_supplier_payment_concurrent_execution(request):
    exercise_purchase_to_stock(request, settle=True, concurrent=True)


def exercise_purchase_to_stock(request, *, settle, concurrent=False):
    request.getfixturevalue("postgres")
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"],
            "AUTH_ENABLED": True,
            "SUPPLY_DEV_ENABLED": True,
            "ENTERPRISE_DEV_ENABLED": settle,
            "JWT_SECRET_KEY": "synthetic-supply-test-key-32-characters",
            "AUTH_TOTP_KEY": Fernet.generate_key().decode(),
        }
    )
    fixture_ip = str(IPv6Address(uuid4().int))

    class SupplierTestClient(FlaskClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.environ_base["REMOTE_ADDR"] = fixture_ip

    app.test_client_class = SupplierTestClient
    with app.app_context():
        maker, _ = account("R01")
        checker, _ = user(maker, "R02")
        branch_manager, _ = user(maker, "R03")
        outsider, _ = account("R01")
        for principal in (maker, outsider):
            organization = db.session.get(Organization, principal.organization_id)
            organization.code = "SMB-MILK-TEST-" + uuid4().hex[:12]
        org = maker.organization_id
        for principal in (maker, checker, outsider):
            db.session.add(
                ScopeAssignment(
                    account_id=principal.id, scope_code="L02", resource_id=principal.organization_id
                )
            )
        branch = Branch(organization_id=org, code="A", name="Receiving branch", active=True)
        other_branch = Branch(organization_id=org, code="B", name="Other branch", active=True)
        category = ItemCategory(organization_id=org, code="PK", name="Packaging")
        unit = StockUnit(organization_id=org, code="EA", name="Each")
        db.session.add_all([branch, other_branch, category, unit])
        db.session.flush()
        db.session.add(
            ScopeAssignment(
                account_id=branch_manager.id, scope_code="L03", resource_id=other_branch.id
            )
        )
        facility = Facility(branch_id=branch.id, code="A", name="Receiving facility", active=True)
        item = StockItem(
            organization_id=org,
            code="BOTTLE",
            name="Bottle",
            category_id=category.id,
            unit_id=unit.id,
            kind="packaging",
        )
        db.session.add_all([facility, item])
        db.session.flush()
        warehouse = Warehouse(
            organization_id=org, facility_id=facility.id, code="A", name="Receiving"
        )
        db.session.add(warehouse)
        db.session.flush()
        location = StorageLocation(warehouse_id=warehouse.id, code="R", name="Receiving bay")
        db.session.add(location)
        db.session.commit()
        client = app.test_client()
        make, check, foreign, other = (
            headers(actor) for actor in (maker, checker, outsider, branch_manager)
        )

        def send(path, auth=make, data=None, *, version=None, method="POST"):
            metadata = {**auth, **({"If-Match": version} if version else {})}
            return client.open("/api/v1" + path, method=method, json=data, headers=metadata)

        requisition_data = {
            "branch_id": str(branch.id),
            "item_id": str(item.id),
            "quantity": "10",
            "reason": "Fixture",
        }
        assert send("/procurement/requisitions", other, requisition_data).status_code == 403
        created = send("/procurement/requisitions", data=requisition_data)
        assert created.status_code == 201, created.json
        requisition = created.json["data"]["id"]
        assert send("/procurement/requisitions", other, method="GET").json["data"] == []
        approval = f"/procurement/requisitions/{requisition}/approve"
        assert send(approval, version=created.headers["ETag"]).status_code == 403
        assert send(approval, check, version=created.headers["ETag"]).status_code == 200

        supplier = send(
            "/suppliers",
            data={
                "name": "Synthetic supplier",
                "category": "Packaging",
                "address": "Fixture",
                "contact": "+15550102340",
            },
        )
        assert supplier.status_code == 201, supplier.json
        supplier_id = supplier.json["data"]["id"]
        supplier_path = "/suppliers/" + supplier_id
        assert (
            send(
                supplier_path,
                data={"status": "active"},
                version=supplier.headers["ETag"],
                method="PATCH",
            ).status_code
            == 409
        )
        verified = send(supplier_path + "/verify", check, version=supplier.headers["ETag"])
        assert verified.status_code == 200, verified.json
        assert (
            send(
                supplier_path,
                data={"status": "active"},
                version=verified.headers["ETag"],
                method="PATCH",
            ).status_code
            == 200
        )

        quote = send(
            "/procurement/quotations",
            data={
                "requisition_id": requisition,
                "supplier_id": supplier_id,
                "reference": "QUOTE-A",
                "unit_price": "250" if settle else "2.25",
                "valid_through": (date.today() + timedelta(days=10)).isoformat(),
            },
        )
        assert quote.status_code == 201, quote.json
        order = send(
            "/procurement/orders",
            data={
                "requisition_id": requisition,
                "quotation_id": quote.json["data"]["id"],
                "quantity": "10",
            },
        )
        assert order.status_code == 201, order.json
        order_id = order.json["data"]["id"]
        approval = f"/procurement/orders/{order_id}/approve"
        assert send(approval, foreign, version=order.headers["ETag"]).status_code == 404
        assert send(approval, check, version=order.headers["ETag"]).status_code == 200

        goods = {
            "order_id": order_id,
            "location_id": str(location.id),
            "reference": "GRN-A",
            "evidence": "Fixture",
            "lot_code": "LOT-A",
            "received": "5",
            "accepted": "4",
            "held": "0",
            "rejected": "1",
        }
        receipt = send("/procurement/receipts", data=goods)
        assert receipt.status_code == 201, receipt.json
        assert send("/procurement/receipts", data=goods).status_code == 409
        receipt_id = receipt.json["data"]["id"]
        invoice = {
            "receipt_id": receipt_id,
            "supplier_id": supplier_id,
            "reference": "INV-A",
            "amount": "1000" if settle else "9",
        }
        assert send("/procurement/invoices", data={**invoice, "amount": "10"}).status_code == 422
        invoiced = send("/procurement/invoices", data=invoice)
        assert invoiced.status_code == 201, invoiced.json
        assert send("/procurement/invoices", data=invoice).status_code == 409

        if settle:
            exercise_supplier_payment(
                app, org, supplier_id, invoiced.json["data"]["id"], concurrent=concurrent
            )
            return

        position_id = send("/inventory", method="GET").json["data"]["positions"][0]["id"]
        values = {
            "receipt_id": receipt_id,
            "quantity": "1",
            "reference": "RET-A",
            "reason": "Fixture",
        }
        assert send("/procurement/returns", foreign, values).status_code == 404
        returned = send("/procurement/returns", data=values)
        assert returned.status_code == 201, returned.json
        assert db.session.get(StockPosition, position_id).on_hand == 4
        approval = "/procurement/returns/" + returned.json["data"]["id"] + "/approve"
        assert send(approval, foreign).status_code == 404
        assert send(approval).status_code == 403
        assert send(approval, check).status_code == 200
        assert db.session.get(StockPosition, position_id).on_hand == 3



def exercise_supplier_payment(app, organization_id, supplier_id, invoice_id, *, concurrent):
    from test_enterprise_api import post, principal_headers

    from app.modules.enterprise import LiabilitySettlement
    from app.modules.finance import AccountingPeriod, LedgerAccount
    from app.modules.intake_ledger import JournalEntry

    prepare, preparer = principal_headers(app, "R01", organization_id)
    approve, approver = principal_headers(app, "R02", organization_id)
    authorize, authorizer = principal_headers(app, "R02", organization_id)
    execute, executor = principal_headers(app, "R01", organization_id)
    outsider, _ = principal_headers(app)
    db.session.add(AccountingPeriod(
        organization_id=organization_id,
        start_date=date(2026, 12, 1), end_date=date(2026, 12, 31), closed=False,
    ))
    db.session.add_all([
        LedgerAccount(organization_id=organization_id, code="supplier_payable", name="Supplier", category="liability"),
        LedgerAccount(organization_id=organization_id, code="bank", name="Bank", category="asset"),
    ])
    db.session.commit()
    client = app.test_client()
    route = "/accounting/payables/suppliers/" + invoice_id

    def outstanding(token, expected, status=200):
        response = client.get(
            "/api/v1" + route, headers={"Authorization": "Bearer " + token},
            base_url="https://localhost",
        )
        assert response.status_code == status
        if status == 200:
            assert response.json["data"]["outstanding"] == expected

    outstanding(prepare, "1000.0000")
    outstanding(outsider, None, 404)
    post(client, route + "/payment-requests", prepare,
         {"operation_id": str(uuid4()), "amount": "1000.0001"}, status=422)
    if concurrent:
        def approved_payment(amount):
            prepared = post(
                client, route + "/payment-requests", prepare,
                {"operation_id": str(uuid4()), "amount": amount}, status=201,
            )
            payment = "/accounting/liability-settlements/" + prepared.json["data"]["id"]
            first = post(client, payment + "/first-approve", approve, etag=prepared.headers["ETag"])
            second = post(client, payment + "/second-authorize", authorize, etag=first.headers["ETag"])
            return payment, second.headers["ETag"]

        def race(*payments):
            barrier = Barrier(len(payments))

            def call(payment):
                path, etag = payment
                barrier.wait(timeout=10)
                with app.test_client() as worker:
                    return worker.post(
                        "/api/v1" + path + "/execute",
                        headers={"Authorization": "Bearer " + execute, "If-Match": etag},
                        base_url="https://localhost",
                    ).status_code

            with ThreadPoolExecutor(max_workers=len(payments)) as pool:
                return sorted(pool.map(call, payments))

        first_payment = approved_payment("400.0000")
        assert race(first_payment, first_payment) == [200, 412]
        outstanding(prepare, "600.0000")
        assert race(approved_payment("600.0000"), approved_payment("600.0000")) == [200, 409]
        outstanding(prepare, "0.0000")
        entries = db.session.query(JournalEntry).filter_by(
            organization_id=organization_id, debit_account="supplier_payable", credit_account="bank"
        ).all()
        assert sorted(entry.debit for entry in entries) == [Decimal("400.0000"), Decimal("600.0000")]
        assert all(entry.debit == entry.credit for entry in entries)
        return

    for amount, balance in (("400.0000", "600.0000"), ("600.0000", "0.0000")):
        payload = {"operation_id": str(uuid4()), "amount": amount}
        prepared = post(client, route + "/payment-requests", prepare, payload, status=201)
        same = post(client, route + "/payment-requests", prepare, payload)
        payment_id = prepared.json["data"]["id"]
        assert same.json["data"]["id"] == payment_id
        payment = "/accounting/liability-settlements/" + payment_id
        post(client, payment + "/first-approve", prepare, status=403, etag=prepared.headers["ETag"])
        first = post(client, payment + "/first-approve", approve, etag=prepared.headers["ETag"])
        post(client, payment + "/second-authorize", approve, status=403, etag=first.headers["ETag"])
        post(client, payment + "/second-authorize", authorize, status=412, etag=prepared.headers["ETag"])
        second = post(client, payment + "/second-authorize", authorize, etag=first.headers["ETag"])
        for denied in (approve, outsider):
            post(client, payment + "/execute", denied, status=403, etag=second.headers["ETag"])
        paid = post(client, payment + "/execute", execute, etag=second.headers["ETag"])
        assert paid.json["data"]["verified"]
        post(client, payment + "/execute", execute, status=409, etag=paid.headers["ETag"])
        outstanding(prepare, balance)
        history = client.get(
            "/api/v1" + route + "/settlements",
            headers={"Authorization": "Bearer " + prepare}, base_url="https://localhost",
        )
        assert history.status_code == 200
        assert history.json["data"]["outstanding"] == balance
        assert history.json["data"]["supplier_id"] == supplier_id
        assert "recipient" not in history.json["data"]["items"][0]
        assert "bank_account" not in history.json["data"]["items"][0]
        settlement = db.session.get(LiabilitySettlement, payment_id)
        assert (settlement.prepared_by, settlement.first_approved_by,
                settlement.second_authorized_by, settlement.executed_by) == (
                    preparer.id, approver.id, authorizer.id, executor.id
                )
        assert json.loads(settlement.evidence)[2:6] == [supplier_id, "INR", amount, "success"]
        journal = db.session.query(JournalEntry).filter_by(source_key="liability-settlement:" + payment_id).one()
        assert journal.debit == journal.credit == Decimal(amount)
        assert (journal.debit_account, journal.credit_account) == ("supplier_payable", "bank")
    headers = {"Authorization": "Bearer " + prepare}
    first_page = client.get(
        "/api/v1" + route + "/settlements?limit=1&status=settled",
        headers=headers, base_url="https://localhost",
    )
    assert first_page.status_code == 200
    first_data = first_page.json["data"]
    assert first_data["outstanding"] == "0.0000"
    assert len(first_data["items"]) == 1
    second_page = client.get(
        "/api/v1" + route + "/settlements?limit=1&after=" + first_data["next_cursor"],
        headers=headers, base_url="https://localhost",
    )
    assert second_page.status_code == 200
    items = first_data["items"] + second_page.json["data"]["items"]
    assert {row["settled_amount"] for row in items} == {"400.0000", "600.0000"}
    assert all(row["journal_reference"] and row["evidence_reference"] for row in items)
    hidden = client.get(
        "/api/v1" + route + "/settlements",
        headers={"Authorization": "Bearer " + outsider}, base_url="https://localhost",
    )
    assert hidden.status_code == 404
    branch_id = first_data["branch_id"]
    for target, expected in ((branch_id, 200), (str(uuid4()), 404), ("invalid", 422)):
        branch_history = client.get(
            "/api/v1" + route + "/settlements?branch_id=" + target,
            headers=headers, base_url="https://localhost",
        )
        assert branch_history.status_code == expected
    assert second_page.json["data"]["next_cursor"] is None
    settled_day = datetime.fromisoformat(items[0]["settled_at"]).astimezone(
        ZoneInfo("Asia/Kolkata")
    ).date().isoformat()
    for query, status, count in (
        (f"from_date={settled_day}&to_date={settled_day}", 200, 2),
        ("to_date=2000-01-01", 200, 0),
        ("from_date=2026-12-13&to_date=2026-12-12", 422, None),
        ("from_date=invalid", 422, None),
    ):
        filtered = client.get(
            "/api/v1" + route + "/settlements?" + query, headers=headers,
            base_url="https://localhost",
        )
        assert filtered.status_code == status
        if count is not None:
            assert len(filtered.json["data"]["items"]) == count
    exercise_allocation_contract(client, prepare, preparer, organization_id)
    exercise_authenticated_financial_contract(client, headers, invoice_id, payment_id)


def exercise_allocation_contract(client, token, principal, organization_id):
    from sqlalchemy import select
    from test_enterprise_api import post, record_incoming_event

    from app.core.finance_posting import add_journal
    from app.modules.distribution import Customer, SalesInvoice, SalesOrder, SalesRate
    from app.modules.finance import AccountingPeriod
    from app.modules.intake_ledger import JournalEntry
    from app.modules.transport import TransportRoute

    warehouse = db.session.scalar(select(Warehouse).filter_by(organization_id=organization_id))
    location = db.session.scalar(select(StorageLocation).filter_by(warehouse_id=warehouse.id))
    item = db.session.scalar(select(StockItem).filter_by(organization_id=organization_id))
    period = db.session.scalar(select(AccountingPeriod).filter_by(organization_id=organization_id))
    day = period.start_date
    customer = Customer(
        organization_id=organization_id, code="CONTRACT-CUSTOMER",
        name="Synthetic invoice customer", kind="direct", contact_ciphertext="synthetic",
        registered_by=principal.id, state="active",
    )
    route = TransportRoute(
        organization_id=organization_id, code="CONTRACT-ROUTE", name="Synthetic route",
        origin_facility_id=warehouse.facility_id, destination_facility_id=warehouse.facility_id,
    )
    rate = SalesRate(
        organization_id=organization_id, product_id=item.id, location_id=location.id,
        effective_on=day, price=Decimal(100), created_by=principal.id,
    )
    db.session.add_all((customer, route, rate))
    db.session.flush()
    order = SalesOrder(
        organization_id=organization_id, customer_id=customer.id, route_id=route.id,
        rate_id=rate.id, delivery_on=day, reference="CONTRACT-SALE",
        quantity=Decimal(1), unit_price=Decimal(100), total=Decimal(100), status="confirmed",
    )
    journal = JournalEntry(
        organization_id=organization_id, period_id=period.id, source_key="contract-invoice:" + uuid4().hex,
        debit_account="accounts_receivable", credit_account="sales_revenue",
        debit=Decimal(100), credit=Decimal(100),
    )
    db.session.add(order)
    add_journal(journal)
    invoice = SalesInvoice(order_id=order.id, journal_id=journal.id, amount=Decimal(100))
    db.session.add(invoice)
    db.session.commit()
    reference = "CONTRACT-RECEIPT-" + uuid4().hex
    record_incoming_event(customer, reference, "40.0000")
    created = post(
        client, "/accounting/receipts", token,
        {"customer_id": str(customer.id), "reference": reference, "operation_id": str(uuid4()),
         "amount": "40.0000", "evidence": "Synthetic contract fixture"}, status=201,
    )
    receipt = "/accounting/receipts/" + created.json["data"]["id"]
    post(client, receipt + "/verify", token, etag=created.headers["ETag"])
    payload = {"invoice_id": str(invoice.id), "operation_id": str(uuid4()), "amount": "40.0000"}
    result = post(client, receipt + "/allocate", token, payload, status=201)
    assert result.json["data"]["invoice_remaining"] == "60.0000"
    assert result.json["data"]["receipt_remaining"] == "0.0000"
    replay = post(client, receipt + "/allocate", token, payload, status=200)
    assert replay.json["data"]["id"] == result.json["data"]["id"]


def exercise_authenticated_financial_contract(client, headers, invoice_id, payment_id):
    import schemathesis
    from hypothesis import given, settings
    from schemathesis.core.transport import Response
    from schemathesis.specs.openapi.checks import (
        content_type_conformance,
        response_schema_conformance,
        status_code_conformance,
    )

    schema = schemathesis.openapi.from_path("openapi/financial.json")
    schema.validate()
    history_path = "/accounting/payables/suppliers/{invoice_id}/settlements"
    execute_path = "/accounting/liability-settlements/{id}/execute"
    contracts = (
        (schema[history_path]["GET"], "invoice_id", invoice_id, {200, 404, 422}),
        (schema[execute_path]["POST"], "id", payment_id, {409, 412}),
    )
    def run_contract(operation, key, resource_id, authenticated_statuses):
        @settings(max_examples=5, database=None, derandomize=True, deadline=None)
        @given(operation.as_strategy())
        def run(case):
            route = "/api/v1" + case.path.replace("{" + key + "}", resource_id)
            for auth, expected in ((headers, authenticated_statuses), ({}, {401})):
                case.headers = {**(case.headers or {}), **auth}
                if not auth:
                    case.headers.pop("Authorization", None)
                actual = client.open(
                    route, method=case.method, headers=case.headers,
                    query_string=case.query, base_url="https://localhost",
                )
                assert actual.status_code in expected
                case.validate_response(
                    Response.from_wsgi(actual),
                    checks=[status_code_conformance, content_type_conformance, response_schema_conformance],
                )

        run()

    for contract in contracts:
        run_contract(*contract)

