import base64
import os
import secrets
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select
from test_postgres import postgres  # noqa: F401

from app import create_app
from app.core.credentials import encrypt_totp, hasher, totp_code
from app.extensions import db
from app.models import (
    Account,
    Branch,
    Facility,
    GoodsReceipt,
    Organization,
    RawMilkMovement,
    ScopeAssignment,
    SourceBatch,
    StockPosition,
    Supplier,
    SupplierPayable,
    SupplyOutbox,
)

pytestmark = pytest.mark.postgres

PASSWORD = "synthetic-t021-t023-password"


@pytest.fixture
def t021_t023_system(request):
    request.getfixturevalue("postgres")
    totp_key = Fernet.generate_key().decode()
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"],
            "AUTH_ENABLED": True,
            "AUTH_DEV_SIMULATOR": True,
            "AUTH_TOTP_KEY": totp_key,
            "JWT_SECRET_KEY": secrets.token_hex(32),
            "SUPPLY_DEV_ENABLED": True,
        }
    )
    with app.app_context():
        organization = Organization(
            code=f"SMB-MILK-TEST-{uuid4().hex[:12]}",
            name="Synthetic T021-T023 Operations",
        )
        db.session.add(organization)
        db.session.flush()
        branch = Branch(
            organization_id=organization.id,
            code="T021-BR",
            name="Synthetic T021 Branch",
        )
        db.session.add(branch)
        db.session.flush()
        facilities = [
            Facility(
                branch_id=branch.id,
                code=f"T021-F{index}",
                name=f"Synthetic T021 Facility {index}",
                active=True,
            )
            for index in (1, 2)
        ]
        db.session.add_all(facilities)
        actors = {}
        for role in ("R01", "R02", "R03", "R07"):
            secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
            actor = Account(
                organization_id=organization.id,
                login_id=f"t021-{role.lower()}",
                role_code=role,
                active=True,
                password_hash=hasher.hash(PASSWORD),
                totp_ciphertext=encrypt_totp(secret),
            )
            db.session.add(actor)
            actors[role] = (actor, secret)
        db.session.flush()
        for role, scope, resource in (
            ("R01", "L02", organization.id),
            ("R02", "L02", organization.id),
            ("R03", "L03", branch.id),
        ):
            db.session.add(ScopeAssignment(account_id=actors[role][0].id, scope_code=scope, resource_id=resource))
        db.session.commit()

        tokens = {}
        reauthentication_ip = f"192.0.2.{uuid4().int % 254 + 1}"
        for role, (actor, secret) in actors.items():
            response = app.test_client().post(
                "/api/v1/auth/login",
                json={
                    "organization_id": str(organization.id),
                    "login_id": actor.login_id,
                    "password": PASSWORD,
                    "totp": totp_code(secret, int(time.time()) // 30),
                },
                base_url="https://localhost",
            )
            assert response.status_code == 200, response.get_data(as_text=True)
            token = response.json["data"]["access_token"]
            reauthenticated = app.test_client().post(
                "/api/v1/auth/reauthenticate",
                json={
                    "password": PASSWORD,
                    "totp": totp_code(secret, int(time.time()) // 30 + 1),
                },
                headers={"Authorization": f"Bearer {token}"},
                base_url="https://localhost",
                environ_overrides={"REMOTE_ADDR": reauthentication_ip},
            )
            assert reauthenticated.status_code == 200, reauthenticated.get_data(as_text=True)
            tokens[role] = token

        yield {
            "app": app,
            "organization": organization,
            "branch": branch,
            "facilities": facilities,
            "actors": {role: actor for role, (actor, _) in actors.items()},
            "tokens": tokens,
        }
        db.session.rollback()


def call(system, role, method, path, payload=None, etag=None):
    headers = {"Authorization": f"Bearer {system['tokens'][role]}"}
    if etag:
        headers["If-Match"] = etag
    return (
        system["app"]
        .test_client()
        .open(
            path,
            method=method,
            json=payload,
            headers=headers,
            base_url="https://localhost",
        )
    )


def create_item(system, code, unit_code="EA"):
    category = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/categories",
        {"code": f"CAT-{code}", "name": f"Synthetic {code} category"},
    )
    unit = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/units",
        {"code": unit_code, "name": f"Synthetic {unit_code}"},
    )
    assert category.status_code == 201
    assert unit.status_code == 201
    item = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/items",
        {
            "code": code,
            "name": f"Synthetic {code}",
            "category_id": category.json["data"]["id"],
            "unit_id": unit.json["data"]["id"],
            "kind": "consumable",
        },
    )
    assert item.status_code == 201
    return item.json["data"]["id"]


def create_warehouse(system, code, facility):
    warehouse = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/warehouses",
        {
            "code": code,
            "name": f"Synthetic {code}",
            "facility_id": str(facility.id),
        },
    )
    assert warehouse.status_code == 201
    warehouse_id = warehouse.json["data"]["id"]
    location = call(
        system,
        "R01",
        "POST",
        f"/api/v1/inventory/{warehouse_id}/locations",
        {"code": f"LOC-{code}", "name": f"Synthetic {code} location"},
    )
    assert location.status_code == 201
    return warehouse_id, location.json["data"]["id"]


def receive_stock(system, item_id, location_id, lot_code, quantity, expiry=None):
    payload = {
        "location_id": location_id,
        "item_id": item_id,
        "lot_code": lot_code,
        "quantity": quantity,
    }
    if expiry is not None:
        payload["expires_on"] = expiry.isoformat()
    response = call(system, "R01", "POST", "/api/v1/inventory/receipts", payload)
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.json["data"]


def test_inventory_fefo_scope_expiry_and_quarantine(t021_t023_system):
    system = t021_t023_system
    item_id = create_item(system, f"FEFO-{uuid4().hex[:8]}")
    warehouse_a, location_a = create_warehouse(
        system, f"A-{uuid4().hex[:6]}", system["facilities"][0]
    )
    _warehouse_b, location_b = create_warehouse(
        system, f"B-{uuid4().hex[:6]}", system["facilities"][1]
    )
    db.session.add(
        ScopeAssignment(
            account_id=system["actors"]["R03"].id,
            scope_code="L12",
            resource_id=UUID(warehouse_a),
        )
    )
    db.session.commit()

    earliest = receive_stock(
        system, item_id, location_a, "LOT-EARLY", "5", date.today() + timedelta(days=2)
    )
    later = receive_stock(
        system, item_id, location_a, "LOT-LATER", "10", date.today() + timedelta(days=5)
    )
    expired = receive_stock(
        system, item_id, location_a, "LOT-EXPIRED", "3", date.today() - timedelta(days=1)
    )
    other_warehouse = receive_stock(
        system, item_id, location_b, "LOT-OTHER", "7", date.today() + timedelta(days=4)
    )

    overview = call(system, "R03", "GET", "/api/v1/inventory")
    assert overview.status_code == 200
    assert {row["id"] for row in overview.json["data"]["warehouses"]} == {warehouse_a}
    visible_positions = {row["id"] for row in overview.json["data"]["positions"]}
    assert visible_positions == {
        earliest["position_id"],
        later["position_id"],
        expired["position_id"],
    }
    assert other_warehouse["position_id"] not in visible_positions
    forbidden_item = call(system, "R03", "POST", "/api/v1/inventory/items", {})
    assert forbidden_item.status_code == 403

    allocation = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/reservations/fefo",
        {"warehouse_id": warehouse_a, "item_id": item_id, "quantity": "8"},
    )
    assert allocation.status_code == 201
    assert [(row["position_id"], Decimal(row["quantity"])) for row in allocation.json["data"]] == [
        (earliest["position_id"], Decimal(5)),
        (later["position_id"], Decimal(3)),
    ]

    expired_attempt = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/reservations",
        {"position_id": expired["position_id"], "quantity": "1"},
    )
    assert expired_attempt.status_code == 409
    held_batch = db.session.get(SourceBatch, UUID(other_warehouse["batch_id"]))
    held_batch.state = "held"
    db.session.commit()
    held_attempt = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/reservations",
        {"position_id": other_warehouse["position_id"], "quantity": "1"},
    )
    assert held_attempt.status_code == 409

    insufficient = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/reservations/fefo",
        {"warehouse_id": warehouse_a, "item_id": item_id, "quantity": "100"},
    )
    assert insufficient.status_code == 409
    assert db.session.get(StockPosition, UUID(earliest["position_id"])).reserved == Decimal(5)
    assert db.session.get(StockPosition, UUID(later["position_id"])).reserved == Decimal(3)


def test_inventory_concurrent_reservations_cannot_overallocate(t021_t023_system):
    system = t021_t023_system
    item_id = create_item(system, f"RACE-{uuid4().hex[:8]}")
    _warehouse_id, location_id = create_warehouse(
        system, f"RACE-{uuid4().hex[:6]}", system["facilities"][0]
    )
    stock = receive_stock(system, item_id, location_id, "LOT-RACE", "10")
    barrier = threading.Barrier(2)

    def reserve():
        barrier.wait(timeout=10)
        return call(
            system,
            "R01",
            "POST",
            "/api/v1/inventory/reservations",
            {"position_id": stock["position_id"], "quantity": "7"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: reserve(), range(2)))
    assert statuses == [201, 409]
    db.session.expire_all()
    position = db.session.get(StockPosition, UUID(stock["position_id"]))
    assert position.on_hand == Decimal(10)
    assert position.reserved == Decimal(7)
    negative_issue = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/issues",
        {
            "position_id": stock["position_id"],
            "quantity": "4",
            "reference": "synthetic-overissue",
        },
    )
    assert negative_issue.status_code == 409
    assert position.on_hand >= position.reserved


def test_inventory_transfer_adjustment_and_wastage_keep_movement_history(t021_t023_system):
    system = t021_t023_system
    item_id = create_item(system, f"MOVE-{uuid4().hex[:8]}")
    warehouse_a, location_a = create_warehouse(
        system, f"MOVE-A-{uuid4().hex[:5]}", system["facilities"][0]
    )
    _warehouse_b, location_b = create_warehouse(
        system, f"MOVE-B-{uuid4().hex[:5]}", system["facilities"][1]
    )
    stock = receive_stock(system, item_id, location_a, "LOT-MOVE", "10")

    transfer = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/transfers",
        {
            "source_location_id": location_a,
            "destination_location_id": location_b,
            "batch_id": stock["batch_id"],
            "quantity": "4",
            "reference": f"TRANSFER-{uuid4().hex[:8]}",
        },
    )
    assert transfer.status_code == 201
    source_position = db.session.get(StockPosition, UUID(stock["position_id"]))
    destination_position = db.session.get(
        StockPosition, UUID(transfer.json["data"]["destination_position_id"])
    )
    assert source_position.on_hand == Decimal(6)
    assert destination_position.on_hand == Decimal(4)

    db.session.add(
        ScopeAssignment(
            account_id=system["actors"]["R02"].id,
            scope_code="L12",
            resource_id=UUID(warehouse_a),
        )
    )
    db.session.commit()
    adjustment = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/adjustments",
        {
            "position_id": stock["position_id"],
            "counted": "5",
            "reason": "Synthetic physical count",
        },
    )
    assert adjustment.status_code == 201
    adjustment_path = f"/api/v1/inventory/adjustments/{adjustment.json['data']['id']}/approve"
    assert (
        call(system, "R01", "POST", adjustment_path, etag=adjustment.headers["ETag"]).status_code
        == 403
    )
    approved_adjustment = call(
        system, "R02", "POST", adjustment_path, etag=adjustment.headers["ETag"]
    )
    assert approved_adjustment.status_code == 200
    assert db.session.get(StockPosition, UUID(stock["position_id"])).on_hand == Decimal(5)

    wastage = call(
        system,
        "R01",
        "POST",
        "/api/v1/inventory/wastage",
        {
            "position_id": stock["position_id"],
            "quantity": "1",
            "kind": "damage",
            "reason": "Synthetic damage record",
        },
    )
    assert wastage.status_code == 201
    wastage_path = f"/api/v1/inventory/wastage/{wastage.json['data']['id']}/approve"
    assert call(system, "R01", "POST", wastage_path).status_code == 403
    assert call(system, "R02", "POST", wastage_path).status_code == 200
    assert db.session.get(StockPosition, UUID(stock["position_id"])).on_hand == Decimal(4)

    movements = db.session.scalars(
        select(RawMilkMovement).where(
            RawMilkMovement.batch_id == UUID(stock["batch_id"]),
            RawMilkMovement.position_id.is_not(None),
        )
    ).all()
    assert Counter((row.direction, row.quantity) for row in movements) == Counter(
        (
            ("in", Decimal(10)),
            ("out", Decimal(4)),
            ("in", Decimal(4)),
            ("out", Decimal(1)),
            ("out", Decimal(1)),
        )
    )


def test_supplier_approval_partial_receipt_and_duplicate_payable(t021_t023_system):
    system = t021_t023_system
    item_id = create_item(system, f"PROC-{uuid4().hex[:8]}")
    _warehouse_id, location_id = create_warehouse(
        system, f"PROC-{uuid4().hex[:6]}", system["facilities"][0]
    )
    supplier = call(
        system,
        "R01",
        "POST",
        "/api/v1/suppliers",
        {
            "name": "Synthetic Verified Supplier",
            "category": "packaging",
            "contact": "+15550101010",
            "address": "Synthetic test address",
        },
    )
    assert supplier.status_code == 201
    supplier_id = supplier.json["data"]["id"]

    self_approval = call(
        system,
        "R01",
        "POST",
        f"/api/v1/suppliers/{supplier_id}/verify",
        etag=supplier.headers["ETag"],
    )
    assert self_approval.status_code == 403
    verification = call(
        system,
        "R02",
        "POST",
        f"/api/v1/suppliers/{supplier_id}/verify",
        etag=supplier.headers["ETag"],
    )
    assert verification.status_code == 200
    bank_update = call(
        system,
        "R01",
        "PATCH",
        f"/api/v1/suppliers/{supplier_id}",
        {
            "status": "active",
            "bank_reference": "synthetic-bank-reference-1234",
            "bank_details": {"account_number": "0000000001234", "routing_code": "TEST001"},
        },
        etag=verification.headers["ETag"],
    )
    assert bank_update.status_code == 409
    activation = call(
        system, "R01", "PATCH", f"/api/v1/suppliers/{supplier_id}",
        {"status":"active"}, etag=verification.headers["ETag"],
    )
    assert activation.status_code == 200
    assert "bank_reference" not in activation.json["data"]
    assert "bank_details" not in activation.json["data"]
    stored_supplier = db.session.get(Supplier, UUID(supplier_id))
    assert stored_supplier.bank_reference is None
    assert stored_supplier.bank_ciphertext is None

    catalogue = call(
        system,
        "R01",
        "POST",
        f"/api/v1/suppliers/{supplier_id}/items",
        {"item_id": item_id},
    )
    assert catalogue.status_code == 201
    requisition = call(
        system,
        "R03",
        "POST",
        "/api/v1/procurement/requisitions",
        {
            "branch_id": str(system["branch"].id),
            "item_id": item_id,
            "quantity": "10",
            "reason": "Synthetic procurement test",
        },
    )
    assert requisition.status_code == 201
    approved_requisition = call(
        system,
        "R02",
        "POST",
        f"/api/v1/procurement/requisitions/{requisition.json['data']['id']}/approve",
        etag=requisition.headers["ETag"],
    )
    assert approved_requisition.status_code == 200
    quotation = call(
        system,
        "R03",
        "POST",
        "/api/v1/procurement/quotations",
        {
            "requisition_id": requisition.json["data"]["id"],
            "supplier_id": supplier_id,
            "reference": f"QUOTE-{uuid4().hex[:8]}",
            "unit_price": "2.5000",
            "valid_through": (date.today() + timedelta(days=7)).isoformat(),
        },
    )
    assert quotation.status_code == 201
    order = call(
        system,
        "R01",
        "POST",
        "/api/v1/procurement/orders",
        {
            "requisition_id": requisition.json["data"]["id"],
            "quotation_id": quotation.json["data"]["id"],
            "quantity": "10",
        },
    )
    assert order.status_code == 201
    order_id = order.json["data"]["id"]
    self_order_approval = call(
        system,
        "R01",
        "POST",
        f"/api/v1/procurement/orders/{order_id}/approve",
        etag=order.headers["ETag"],
    )
    assert self_order_approval.status_code == 403
    order_approval = call(
        system,
        "R02",
        "POST",
        f"/api/v1/procurement/orders/{order_id}/approve",
        etag=order.headers["ETag"],
    )
    assert order_approval.status_code == 200

    receipt = call(
        system,
        "R01",
        "POST",
        "/api/v1/procurement/receipts",
        {
            "order_id": order_id,
            "location_id": location_id,
            "reference": f"GRN-{uuid4().hex[:8]}",
            "evidence": "Synthetic receipt evidence",
            "received": "6",
            "accepted": "5",
            "held": "1",
            "rejected": "0",
            "lot_code": "SYNTHETIC-PARTIAL",
        },
    )
    assert receipt.status_code == 201
    invoice = call(
        system,
        "R01",
        "POST",
        "/api/v1/procurement/invoices",
        {
            "receipt_id": receipt.json["data"]["id"],
            "supplier_id": supplier_id,
            "reference": f"INV-{uuid4().hex[:8]}",
            "amount": "12.5000",
        },
    )
    assert invoice.status_code == 201
    duplicate_invoice = call(
        system,
        "R01",
        "POST",
        "/api/v1/procurement/invoices",
        {
            "receipt_id": receipt.json["data"]["id"],
            "supplier_id": supplier_id,
            "reference": f"INV-{uuid4().hex[:8]}",
            "amount": "12.5000",
        },
    )
    assert duplicate_invoice.status_code == 409
    payables = db.session.scalars(
        select(SupplierPayable).where(
            SupplierPayable.invoice_id == UUID(invoice.json["data"]["id"])
        )
    ).all()
    assert len(payables) == 1
    assert payables[0].amount == Decimal("12.5000")
    assert db.session.scalar(
        select(SupplyOutbox.id).where(
            SupplyOutbox.event_type == "procurement.synthetic_payable",
            SupplyOutbox.resource_id == payables[0].id,
        )
    )
    assert db.session.get(GoodsReceipt, UUID(receipt.json["data"]["id"])).accepted == Decimal(5)
    statement = call(system, "R01", "GET", f"/api/v1/suppliers/{supplier_id}/statement")
    assert statement.status_code == 200
    assert statement.json["data"]["outstanding"] == "12.5000"

    purchase_return = call(
        system,
        "R01",
        "POST",
        "/api/v1/procurement/returns",
        {
            "receipt_id": receipt.json["data"]["id"],
            "quantity": "1",
            "reference": f"RET-{uuid4().hex[:8]}",
            "reason": "Synthetic return test",
        },
    )
    assert purchase_return.status_code == 201
    return_path = (
        f"/api/v1/procurement/returns/{purchase_return.json['data']['id']}/approve"
    )
    assert call(system, "R01", "POST", return_path).status_code == 403
    assert call(system, "R02", "POST", return_path).status_code == 200


def test_transport_capacity_reconciliation_traceability_and_scopes(t021_t023_system):
    system = t021_t023_system
    item_id = create_item(system, f"MILK-{uuid4().hex[:8]}", "L")
    _origin_warehouse, origin_location = create_warehouse(
        system, f"ORG-{uuid4().hex[:6]}", system["facilities"][0]
    )
    _destination_warehouse, destination_location = create_warehouse(
        system, f"DEST-{uuid4().hex[:6]}", system["facilities"][1]
    )
    stock = receive_stock(system, item_id, origin_location, "SYNTHETIC-LIQUID-LOT", "50")
    vehicle = call(
        system,
        "R01",
        "POST",
        "/api/v1/transport/vehicles",
        {"registration": f"SYN-{uuid4().hex[:8]}", "capacity": "40"},
    )
    driver = call(
        system,
        "R01",
        "POST",
        "/api/v1/transport/drivers",
        {
            "name": "Synthetic Driver",
            "phone": "+15550102020",
            "license_number": f"TEST-{uuid4().hex[:8]}",
        },
    )
    route = call(
        system,
        "R01",
        "POST",
        "/api/v1/transport/routes",
        {
            "code": f"ROUTE-{uuid4().hex[:6]}",
            "name": "Synthetic Route",
            "origin_facility_id": str(system["facilities"][0].id),
            "destination_facility_id": str(system["facilities"][1].id),
        },
    )
    assert vehicle.status_code == driver.status_code == route.status_code == 201
    trip_payload = {
        "reference": f"TRIP-{uuid4().hex[:8]}",
        "vehicle_id": vehicle.json["data"]["id"],
        "driver_id": driver.json["data"]["id"],
        "route_id": route.json["data"]["id"],
        "source_batch_id": stock["batch_id"],
        "origin_location_id": origin_location,
        "destination_location_id": destination_location,
        "loaded_quantity": "41",
    }
    over_capacity = call(system, "R01", "POST", "/api/v1/transport/trips", trip_payload)
    assert over_capacity.status_code == 409
    wrong_facility = dict(
        trip_payload,
        origin_location_id=destination_location,
        loaded_quantity="1",
    )
    mismatched_route = call(system, "R01", "POST", "/api/v1/transport/trips", wrong_facility)
    assert mismatched_route.status_code == 409

    trip_payload["loaded_quantity"] = "40"
    scheduled = call(system, "R01", "POST", "/api/v1/transport/trips", trip_payload)
    assert scheduled.status_code == 201
    trip_path = f"/api/v1/transport/trips/{scheduled.json['data']['id']}"
    unauthorized_dispatch = call(
        system,
        "R07",
        "POST",
        f"{trip_path}/dispatch",
        etag=scheduled.headers["ETag"],
    )
    assert unauthorized_dispatch.status_code == 403
    dispatched = call(
        system, "R01", "POST", f"{trip_path}/dispatch", etag=scheduled.headers["ETag"]
    )
    assert dispatched.status_code == 200
    assert db.session.get(StockPosition, UUID(stock["position_id"])).on_hand == Decimal(10)
    duplicate_dispatch = call(
        system, "R01", "POST", f"{trip_path}/dispatch", etag=dispatched.headers["ETag"]
    )
    assert duplicate_dispatch.status_code == 409

    invalid_reception = call(
        system,
        "R01",
        "POST",
        f"{trip_path}/receive",
        {"received_quantity": "37", "loss_quantity": "2"},
        etag=dispatched.headers["ETag"],
    )
    assert invalid_reception.status_code == 422
    received = call(
        system,
        "R01",
        "POST",
        f"{trip_path}/receive",
        {"received_quantity": "37", "loss_quantity": "3"},
        etag=dispatched.headers["ETag"],
    )
    assert received.status_code == 200
    assert received.json["data"]["discrepancy_quantity"] == "3"
    destination_position = db.session.scalar(
        select(StockPosition).where(
            StockPosition.location_id == UUID(destination_location),
            StockPosition.batch_id == UUID(stock["batch_id"]),
        )
    )
    assert destination_position.on_hand == Decimal(37)
    movements = db.session.scalars(
        select(RawMilkMovement).where(
            RawMilkMovement.batch_id == UUID(stock["batch_id"]),
            RawMilkMovement.position_id.is_not(None),
        )
    ).all()
    assert Counter((row.direction, row.quantity) for row in movements) == Counter(
        (("in", Decimal(50)), ("out", Decimal(40)), ("in", Decimal(37)))
    )
    duplicate_reception = call(
        system,
        "R01",
        "POST",
        f"{trip_path}/receive",
        {"received_quantity": "37", "loss_quantity": "3"},
        etag=received.headers["ETag"],
    )
    assert duplicate_reception.status_code == 409
    closed = call(system, "R01", "POST", f"{trip_path}/close", etag=received.headers["ETag"])
    assert closed.status_code == 200
