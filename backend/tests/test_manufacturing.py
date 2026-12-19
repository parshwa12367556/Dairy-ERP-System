from concurrent.futures import ThreadPoolExecutor

"""PostgreSQL integration for synthetic WF25/WF21/WF27/WF30 and genealogy."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from test_branch_farmer import farmer_data, headers, user
from test_milk_intake import draft, open_shift, post, rate, review
from test_milk_intake import intake as intake_fixture  # noqa: F401
from test_postgres import postgres  # noqa: F401

from app.core.auth_lifecycle import now
from app.extensions import db
from app.models import Account, Branch, Facility, RawMilkMovement, ScopeAssignment, SourceBatch
from app.modules.manufacturing import BatchLineage, RecipeVersion
from app.modules.supply import (
    ItemCategory,
    StockItem,
    StockPosition,
    StockUnit,
    StorageLocation,
    Warehouse,
)


@pytest.fixture()
def manufacturing(request):
    ctx = request.getfixturevalue("intake_fixture")
    ctx.app.config["AUTH_DEV_SIMULATOR"] = True
    branch = db.session.get(Branch, ctx.branch)
    org = branch.organization_id
    admin = db.session.scalar(
        select(Account).where(Account.organization_id == org, Account.role_code == "R01")
    )
    ids = {}
    actors = {}
    for role in ("R02", "R05"):
        actors[role] = db.session.scalar(
            select(Account).where(Account.organization_id == org, Account.role_code == role)
        )
    for role in ("R03", "R13", "R16", "R17"):
        actors[role], _ = user(admin, role)
    facility = Facility(
        branch_id=branch.id, code="PROCESS", name="Synthetic production facility", active=True
    )
    other = Facility(branch_id=branch.id, code="OUT", name="Other facility", active=True)
    db.session.add_all([facility, other])
    db.session.flush()
    warehouse = Warehouse(
        organization_id=org, facility_id=facility.id, code="PROC", name="Synthetic stock"
    )
    db.session.add(warehouse)
    db.session.flush()
    for code in ("T1", "T2", "PACK", "FIN", "MAT"):
        location = StorageLocation(warehouse_id=warehouse.id, code=code, name=code)
        db.session.add(location)
        db.session.flush()
        ids[code] = str(location.id)
    for role in ("R02", "R05", "R13", "R16"):
        db.session.add_all(
            [
                ScopeAssignment(
                    account_id=actors[role].id, scope_code="L07", resource_id=facility.id
                ),
                ScopeAssignment(
                    account_id=actors[role].id, scope_code="L12", resource_id=warehouse.id
                ),
            ]
        )
    db.session.add_all(
        [
            ScopeAssignment(account_id=actors["R05"].id, scope_code="L08", resource_id=facility.id),
            ScopeAssignment(account_id=actors["R17"].id, scope_code="L07", resource_id=other.id),
            ScopeAssignment(
                account_id=actors["R17"].id, scope_code="L12", resource_id=warehouse.id
            ),
        ]
    )
    db.session.add(
        ScopeAssignment(account_id=actors["R03"].id, scope_code="L03", resource_id=branch.id)
    )
    category = ItemCategory(organization_id=org, code="TEST", name="Synthetic products")
    litres = StockUnit(organization_id=org, code="L", name="Litre")
    pieces = StockUnit(organization_id=org, code="EA", name="Each")
    db.session.add_all([category, litres, pieces])
    db.session.flush()
    for code, kind, unit in (
        ("MILK", "finished", litres),
        ("PACKED", "finished", litres),
        ("BOTTLE", "packaging", pieces),
    ):
        item = StockItem(
            organization_id=org,
            category_id=category.id,
            unit_id=unit.id,
            code=code,
            name=code,
            kind=kind,
        )
        db.session.add(item)
        db.session.flush()
        ids[code] = str(item.id)
    origin = Warehouse(
        organization_id=org, facility_id=other.id, code="ORIGIN", name="Origin stock"
    )
    db.session.add(origin)
    db.session.flush()
    staging = StorageLocation(warehouse_id=origin.id, code="MILK", name="Milk staging")
    db.session.add(staging)
    db.session.flush()
    ids["ORIGIN"] = str(staging.id)
    ids["ORIGIN_FACILITY"] = str(other.id)
    db.session.commit()
    identities = {"R01": ctx.admin, **{role: headers(actor) for role, actor in actors.items()}}
    return ctx, facility, actors, ids, identities


def call(ctx, auth, path, data=None, *, etag=None, key=None, method="POST", status=201):
    headers = {**auth}
    if etag:
        headers["If-Match"] = etag.headers["ETag"]
    if key:
        headers["Idempotency-Key"] = key
    result = ctx.client.open("/api/v1" + path, method=method, headers=headers, json=data)
    assert result.status_code == status, (path, result.status_code, result.json)
    return result


def value(result):
    return result.json["data"]


def setup_tanks(system, capacity="20"):
    ctx, facility, _actors, ids, auth = system
    policy = call(
        ctx,
        auth["R01"],
        "/bmc/policies",
        {
            "facility_id": str(facility.id),
            "minimum": "1",
            "maximum": "8",
        },
    )
    tank_ids = {}
    for code in ("T1", "T2"):
        tank = call(
            ctx,
            auth["R01"],
            "/bmc/tanks",
            {
                "location_id": ids[code],
                "policy_id": value(policy)["id"],
                "code": code,
                "capacity": capacity,
                "unit": "L",
                "milk": "cow",
            },
        )
        tank_ids[code] = value(tank)["id"]
    rate(ctx)
    open_shift(ctx)
    original = draft(ctx)
    path, etag = review(ctx, original)
    result = post(ctx, path + "/finalize", "operator", version=etag)
    assert result.status_code == 200
    source = db.session.scalar(
        select(SourceBatch).where(SourceBatch.collection_id == value(original)["id"])
    )
    movement = db.session.scalar(
        select(RawMilkMovement).where(
            RawMilkMovement.batch_id == source.id, RawMilkMovement.position_id.is_(None)
        )
    )
    return tank_ids, source, movement


def position(location, batch):
    return db.session.scalar(
        select(StockPosition).where(
            StockPosition.location_id == location, StockPosition.batch_id == batch
        )
    )


def intake(ctx, auth, tank, movement, status=201):
    return call(
        ctx,
        auth,
        "/bmc/tanks/" + tank + "/receipts",
        {
            "intake_movement_id": str(movement.id),
            "reference": "TEST-GRN",
            "evidence": "Synthetic inspection",
        },
        key="intake-" + tank,
        status=status,
    )


@pytest.mark.postgres
def test_bmc_scope_capacity_idempotency_transfer_and_temperature(manufacturing):
    ctx, _, _, ids, auth = manufacturing
    tanks, source, movement = setup_tanks(manufacturing)
    path = "/bmc/tanks/" + tanks["T1"]
    call(ctx, auth["R17"], path, method="GET", status=403)
    first = intake(ctx, auth["R01"], tanks["T1"], movement)
    assert value(intake(ctx, auth["R01"], tanks["T1"], movement, 200)) == value(first)
    intake(ctx, auth["R01"], tanks["T2"], movement, 409)
    pos = position(ids["T1"], source.id)
    payload = {
        "source_id": tanks["T1"],
        "destination_id": tanks["T2"],
        "position_id": str(pos.id),
        "quantity": "6",
        "reference": "Tank transfer",
    }
    call(
        ctx,
        auth["R01"],
        "/bmc/transfers",
        {**payload, "quantity": "30"},
        key="overflow-123",
        status=409,
    )

    def attempt(index):
        with ctx.app.test_client() as client:
            return client.post(
                "/api/v1/bmc/transfers",
                json=payload,
                headers={
                    **auth["R01"],
                    "Idempotency-Key": f"competing-transfer-{index}",
                },
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, (1, 2)))
    assert sorted(result.status_code for result in outcomes) == [201, 409]

    assert position(ids["T1"], source.id).on_hand == Decimal(4)
    assert position(ids["T2"], source.id).on_hand == Decimal(6)
    temperature = call(
        ctx,
        auth["R01"],
        path + "/temperatures",
        {
            "temperature": "12",
            "measured_at": now().isoformat(),
            "evidence": "Synthetic excursion",
        },
    )
    assert value(temperature)["out_of_range"]
    assert db.session.get(SourceBatch, source.id).state == "held"
    call(ctx, auth["R01"], "/bmc/transfers", payload, key="held-transfer", status=409)
    assert position(ids["T1"], source.id).on_hand == Decimal(4)


@pytest.mark.postgres
def test_production_packaging_lineage_and_recall(manufacturing):
    ctx, facility, actors, ids, auth = manufacturing
    registered = call(
        ctx, auth["R01"], "/farmers", farmer_data({"id": ctx.branch}, "Synthetic production farmer")
    )
    farmer_path = "/farmers/" + value(registered)["id"]
    call(
        ctx,
        auth["R03"],
        farmer_path + "/verify",
        {"reference": "Synthetic farm verification"},
        status=200,
    )
    activated = call(ctx, auth["R03"], farmer_path + "/activate", status=200)
    assert value(activated)["status"] == "active"
    ctx.farmer = value(registered)["id"]
    tanks, source, movement = setup_tanks(manufacturing)
    admin = auth["R01"]
    policy_id = value(
        call(
            ctx,
            admin,
            "/bmc/policies",
            {
                "facility_id": ids["ORIGIN_FACILITY"],
                "minimum": "1",
                "maximum": "8",
            },
        )
    )["id"]
    origin_tank = value(
        call(
            ctx,
            admin,
            "/bmc/tanks",
            {
                "location_id": ids["ORIGIN"],
                "policy_id": policy_id,
                "code": "ORIGIN",
                "milk": "cow",
                "unit": "L",
                "capacity": "20",
            },
        )
    )["id"]
    intake(ctx, admin, origin_tank, movement)
    vehicle = value(
        call(ctx, admin, "/transport/vehicles", {"registration": "SYN-MILK", "capacity": "20"})
    )
    driver = value(
        call(
            ctx,
            admin,
            "/transport/drivers",
            {"name": "Synthetic driver", "phone": "+15550102021", "license_number": "SYN-MILK"},
        )
    )
    route = value(
        call(
            ctx,
            admin,
            "/transport/routes",
            {
                "code": "SYN-MILK",
                "name": "Synthetic milk route",
                "origin_facility_id": ids["ORIGIN_FACILITY"],
                "destination_facility_id": str(facility.id),
            },
        )
    )
    trip = call(
        ctx,
        admin,
        "/transport/trips",
        {
            "reference": "SYN-MILK",
            "vehicle_id": vehicle["id"],
            "driver_id": driver["id"],
            "route_id": route["id"],
            "source_batch_id": str(source.id),
            "origin_location_id": ids["ORIGIN"],
            "destination_location_id": ids["T1"],
            "loaded_quantity": "10",
        },
    )
    trip_id = value(trip)["id"]
    trip_path = "/transport/trips/" + trip_id
    dispatched = call(ctx, admin, trip_path + "/dispatch", etag=trip, status=200)
    call(
        ctx,
        admin,
        trip_path + "/receive",
        {"received_quantity": "10", "loss_quantity": "0"},
        etag=dispatched,
        status=200,
    )
    receipt_path = "/bmc/tanks/" + tanks["T1"] + "/receipts"
    call(
        ctx,
        admin,
        receipt_path,
        {"trip_id": trip_id, "reference": "TANKER", "evidence": "Synthetic tanker intake"},
        key="tanker-receipt-1",
    )
    assert position(ids["T1"], source.id).on_hand == 10
    call(
        ctx,
        admin,
        "/bmc/tanks/" + tanks["T1"] + "/temperatures",
        {
            "temperature": "4",
            "measured_at": now().isoformat(),
            "evidence": "Synthetic chilling observation",
        },
    )
    db.session.add_all(
        [
            ScopeAssignment(
                account_id=actors["R05"].id,
                scope_code="L07",
                resource_id=UUID(ids["ORIGIN_FACILITY"]),
            ),
        ]
    )
    db.session.commit()
    call(
        ctx,
        admin,
        "/processing/quality-authorities",
        {
            "account_id": str(actors["R05"].id),
            "facility_id": ids["ORIGIN_FACILITY"],
            "laboratory_id": str(facility.id),
            "action": "traceability.batch.release",
            "evidence": "Synthetic recall qualification",
            "expires_at": (now() + timedelta(hours=2)).isoformat(),
        },
    )
    for action in ("quality.batch.release", "traceability.batch.release"):
        call(
            ctx,
            auth["R01"],
            "/processing/quality-authorities",
            {
                "account_id": str(actors["R05"].id),
                "facility_id": str(facility.id),
                "laboratory_id": str(facility.id),
                "action": action,
                "evidence": "Synthetic qualification",
                "expires_at": (now() + timedelta(hours=2)).isoformat(),
            },
        )

    def recipe(kind, product, ingredients, count):
        line = value(
            call(
                ctx,
                auth["R01"],
                "/processing/lines",
                {
                    "facility_id": str(facility.id),
                    "kind": kind,
                    "code": kind,
                },
            )
        )["id"]
        start = call(
            ctx,
            auth["R13"],
            "/recipes",
            {
                "line_id": line,
                "product_id": ids[product],
                "code": "SYN",
                "revision": 1,
                "ingredients": ingredients,
                "output_quantity": count,
                "effective_on": ctx.day.isoformat(),
            },
        )
        link = "/recipes/" + value(start)["id"] + "/approve"
        call(ctx, auth["R13"], link, etag=start, status=403)
        call(ctx, auth["R02"], link, etag=start, status=200)
        stored = db.session.get(RecipeVersion, UUID(value(start)["id"]))
        with pytest.raises(IntegrityError), db.session.begin_nested():
            stored.code = "edited"
            db.session.flush()
        return value(start)["id"]

    def run(prefix, role, recipe_id, destination, allocations, planned, output, loss):
        created = call(
            ctx,
            auth[role],
            prefix + "/orders",
            {
                "recipe_id": recipe_id,
                "destination_id": ids[destination],
                "reference": uuid4().hex,
                "planned_date": ctx.day.isoformat(),
                "quantity": planned,
            },
        )
        url = prefix + "/orders/" + value(created)["id"]
        approved = call(ctx, auth["R02"], url + "/approve", etag=created, status=200)
        reserved = call(
            ctx,
            auth[role],
            url + "/reserve",
            {"allocations": allocations},
            etag=approved,
            status=200,
        )
        progress = call(ctx, auth[role], url + "/start", etag=reserved, status=200)
        call(
            ctx,
            auth[role],
            url + "/stages",
            {
                "kind": "packing" if role == "R16" else "pasteurization",
                "seconds": 120,
                "reference": "STAGE-1",
                "evidence": "Synthetic stage evidence",
            },
        )
        metadata = {
            "lot_code": "SYN-" + role,
            "output_quantity": output,
            "loss_quantity": loss,
            "manufactured_on": ctx.day.isoformat(),
            "expires_on": (ctx.day + timedelta(days=2)).isoformat(),
        }
        if role == "R16":
            metadata.update(package_amount="1", package_count=9, label_reference="Synthetic label")
        if role == "R13":
            metadata.update(
                byproducts=[{
                    "item_id": ids["MILK"],
                    "lot_code": "SYN-BYPRODUCT",
                    "quantity": "1",
                    "manufactured_on": ctx.day.isoformat(),
                    "expires_on": (ctx.day + timedelta(days=2)).isoformat(),
                    "destination_id": ids["FIN"],
                }]
            )
        call(
            ctx,
            auth[role],
            url + "/submit",
            {**metadata, "output_quantity": "99"},
            etag=progress,
            status=422,
        )
        submitted = call(ctx, auth[role], url + "/submit", metadata, etag=progress, status=200)
        call(
            ctx,
            auth[role],
            url + "/review",
            {"decision": "release", "evidence": "Unauthorized"},
            etag=submitted,
            status=403,
        )
        result = call(
            ctx,
            auth["R05"],
            url + "/review",
            {"decision": "release", "evidence": "Synthetic quality review"},
            etag=submitted,
            status=200,
        )
        complete = call(ctx, auth[role], url + "/complete", etag=result, status=200)
        assert value(complete)["status"] == "completed"
        return value(complete)["output_batch_id"]

    raw = position(ids["T1"], source.id)
    manufactured = run(
        "/production",
        "R13",
        recipe(
            "processing",
            "MILK",
            [
                {"material": "raw_cow", "unit": "L", "quantity": "10"},
            ],
            "9",
        ),
        "FIN",
        [{"position_id": str(raw.id), "quantity": "10"}],
        "9",
        "9",
        "0",
    )
    raw_material = call(
        ctx,
        auth["R01"],
        "/inventory/receipts",
        {
            "location_id": ids["MAT"],
            "item_id": ids["BOTTLE"],
            "lot_code": "BOTTLES",
            "quantity": "9",
        },
    )
    package_pos = position(ids["MAT"], value(raw_material)["batch_id"])
    packaged = run(
        "/packaging",
        "R16",
        recipe(
            "packaging",
            "PACKED",
            [
                {"material": ids["MILK"], "unit": "L", "quantity": "9"},
                {"material": ids["BOTTLE"], "unit": "EA", "quantity": "9"},
            ],
            "9",
        ),
        "PACK",
        [
            {"position_id": str(position(ids["FIN"], manufactured).id), "quantity": "9"},
            {"position_id": str(package_pos.id), "quantity": "9"},
        ],
        "9",
        "9",
        "0",
    )
    graph = value(
        call(
            ctx,
            auth["R01"],
            "/traceability/batches/" + packaged + "/backward",
            method="GET",
            status=200,
        )
    )
    assert {row["id"] for row in graph["batches"]} == {
        str(source.id),
        manufactured,
        packaged,
        value(raw_material)["batch_id"],
    }
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.add(
            BatchLineage(
                parent_id=UUID(packaged),
                child_id=source.id,
                kind="consumption",
                quantity=1,
                unit="L",
            )
        )
        db.session.flush()
    _, shipment_ids, _ = exercise_commerce(manufacturing, packaged)
    forward = value(
        call(
            ctx,
            auth["R01"],
            "/traceability/batches/" + str(source.id) + "/forward",
            method="GET",
            status=200,
        )
    )
    assert set(shipment_ids) <= {row["order_id"] for row in forward["shipments"]}
    assert packaged in {row["id"] for row in forward["batches"]}
    assert trip_id in {row["id"] for row in forward["trips"]}
    assert tanks["T1"] in {row["tank_id"] for row in forward["tank_receipts"]}
    assert ids["PACK"] in {
        row["location_id"] for row in forward["positions"] if row["batch_id"] == packaged
    }

    recall = call(
        ctx, auth["R01"], "/recalls", {"batch_id": str(source.id), "reason": "Synthetic incident"}
    )
    path = "/recalls/" + value(recall)["id"]
    call(ctx, auth["R05"], path + "/close", {"evidence": "Early closure"}, etag=recall, status=409)
    call(
        ctx,
        auth["R01"],
        "/inventory/reservations",
        {
            "position_id": str(position(ids["PACK"], packaged).id),
            "quantity": "1",
        },
        status=409,
    )
    detail = call(ctx, auth["R01"], path, method="GET", status=200)
    rows = value(detail)["affected"]
    reconciled = detail
    for row in rows:
        reconciled = call(
            ctx,
            auth["R01"],
            path + "/reconcile",
            {
                "affected_id": row["id"],
                "recovered": row["outstanding"],
                "evidence": "Synthetic stock counted in quarantine",
            },
            etag=reconciled,
            status=200,
        )
    call(
        ctx,
        auth["R05"],
        path + "/close",
        {"evidence": "Synthetic closure"},
        etag=reconciled,
        status=200,
    )
    assert db.session.get(SourceBatch, packaged).state == "held"


def exercise_commerce(system, packed_id):
    from app.core.finance_seed import seed_chart
    from app.models import JournalEntry, JournalLine, LedgerAccount

    ctx, facility, actors, ids, auth = system
    admin = auth["R01"]
    org = facility_id_org(facility)
    principal = db.session.scalar(
        select(Account).where(Account.organization_id == org, Account.role_code == "R01")
    )
    people = {}
    for name, role in (
        ("sales", "R18"),
        ("buyer", "R19"),
        ("other", "R19"),
        ("house", "R21"),
        ("agent", "R20"),
        ("engineer", "R15"),
        ("employee", "R10"),
    ):
        people[name], _ = user(principal, role)
    identity = {key: headers(row) for key, row in people.items()}
    packing = db.session.get(StorageLocation, ids["PACK"])
    warehouse = db.session.get(Warehouse, packing.warehouse_id)
    db.session.add(
        ScopeAssignment(account_id=people["sales"].id, scope_code="L02", resource_id=org)
    )
    for who in ("sales", "engineer"):
        db.session.add(
            ScopeAssignment(account_id=people[who].id, scope_code="L07", resource_id=facility.id)
        )
    db.session.add(
        ScopeAssignment(account_id=people["sales"].id, scope_code="L12", resource_id=warehouse.id)
    )
    db.session.add(
        ScopeAssignment(
            account_id=people["house"].id, scope_code="L05", resource_id=people["house"].id
        )
    )
    seed_chart(org)
    for code, name, category in (
        ("customer_receivable", "Synthetic receivable", "asset"),
        ("sales_revenue", "Synthetic revenue", "income"),
    ):
        db.session.add(LedgerAccount(organization_id=org, code=code, name=name, category=category))
    cooler = StorageLocation(warehouse_id=warehouse.id, code="COLD", name="Synthetic refrigeration")
    db.session.add(cooler)
    db.session.commit()

    equipment = call(
        ctx,
        admin,
        "/amcs/devices",
        {
            "identifier": "COLD-KIT",
            "category": "analyzer",
            "facility_id": str(facility.id),
            "transport": "network",
            "equipment_reference": "Cold sensor",
        },
    )
    device_id = value(equipment)["id"]
    call(ctx, admin, "/amcs/devices/" + device_id + "/activate", etag=equipment, status=200)
    for who in ("engineer", "employee"):
        db.session.add(
            ScopeAssignment(
                account_id=people[who].id, scope_code="L09", resource_id=UUID(device_id)
            )
        )
    db.session.commit()
    room = value(
        call(
            ctx,
            admin,
            "/cold-chain/rooms",
            {
                "location_id": str(cooler.id),
                "equipment_id": device_id,
                "capacity": "20",
                "unit": "L",
            },
        )
    )["id"]
    path = "/cold-chain/rooms/" + room
    call(ctx, admin, path + "/policies", {"minimum": "1", "maximum": "8"})
    call(
        ctx,
        admin,
        "/inventory/transfers",
        {
            "source_location_id": ids["PACK"],
            "destination_location_id": str(cooler.id),
            "batch_id": packed_id,
            "quantity": "3",
            "reference": "Cold distribution transfer",
        },
    )
    reading = {
        "operation_id": str(uuid4()),
        "temperature": "4",
        "measured_at": now().isoformat(),
        "evidence": "Synthetic cold monitoring",
    }
    observed = call(ctx, admin, path + "/readings", reading)
    assert value(call(ctx, admin, path + "/readings", reading, status=200)) == value(observed)

    asset = value(
        call(
            ctx,
            admin,
            "/assets",
            {
                "facility_id": str(facility.id),
                "kind": "device",
                "equipment_id": device_id,
                "installed_on": ctx.day.isoformat(),
            },
        )
    )["id"]
    work = call(
        ctx,
        identity["employee"],
        "/maintenance/requests",
        {"asset_id": asset, "kind": "corrective", "reason": "Synthetic cooling inspection"},
    )
    workpath = "/maintenance/requests/" + value(work)["id"]
    call(ctx, identity["employee"], "/assets/" + asset, method="GET", status=403)
    call(
        ctx,
        identity["engineer"],
        workpath + "/approve",
        {"technician_id": str(people["engineer"].id)},
        etag=work,
        status=403,
    )
    work_ok = call(
        ctx,
        admin,
        workpath + "/approve",
        {"technician_id": str(people["engineer"].id)},
        etag=work,
        status=200,
    )
    assert (
        value(call(ctx, admin, "/assets/" + asset, method="GET", status=200))["state"] == "unsafe"
    )
    call(
        ctx,
        admin,
        workpath + "/complete",
        {"evidence": "Synthetic inspection complete"},
        etag=work_ok,
        status=200,
    )

    def make_customer(who, kind, maker):
        added = call(
            ctx,
            maker,
            "/customers",
            {
                "owner_id": str(people[who].id),
                "name": "Synthetic " + who,
                "kind": kind,
                "phone": "+15550104201",
                "billing_address": "Synthetic billing address",
                "delivery_address": "Synthetic delivery address",
            },
        )
        customer_id = value(added)["id"]
        if kind == "distributor":
            for actor in (principal, actors["R02"], people["sales"], people[who]):
                db.session.add(
                    ScopeAssignment(
                        account_id=actor.id, scope_code="L10", resource_id=UUID(customer_id)
                    )
                )
            db.session.commit()
        activate = call(
            ctx, admin, "/customers/" + customer_id + "/activate", etag=added, status=200
        )
        assert "phone" not in value(activate)
        return customer_id

    buyer = make_customer("buyer", "distributor", identity["sales"])
    make_customer("other", "distributor", identity["sales"])
    household = make_customer("house", "household", identity["sales"])
    credit = call(
        ctx,
        identity["sales"],
        "/distributors/" + buyer + "/credit-requests",
        {"amount": "5", "evidence": "Synthetic credit"},
    )
    credit_path = "/distributors/" + buyer + "/credit-requests/" + value(credit)["id"] + "/approve"
    call(ctx, identity["sales"], credit_path, etag=credit, status=403)
    call(ctx, auth["R02"], credit_path, etag=credit, status=200)

    route = value(
        call(
            ctx,
            admin,
            "/transport/routes",
            {
                "code": "SYN-DEL",
                "name": "Synthetic delivery",
                "origin_facility_id": str(facility.id),
                "destination_facility_id": ids["ORIGIN_FACILITY"],
            },
        )
    )["id"]
    db.session.add(
        ScopeAssignment(account_id=people["agent"].id, scope_code="L11", resource_id=UUID(route))
    )
    db.session.commit()
    rate = call(
        ctx,
        identity["sales"],
        "/sales/rates",
        {
            "location_id": str(cooler.id),
            "product_id": ids["PACKED"],
            "effective_on": ctx.day.isoformat(),
            "price": "2",
        },
    )
    call(ctx, auth["R02"], "/sales/rates/" + value(rate)["id"] + "/approve", etag=rate, status=200)
    purchase = {
        "customer_id": buyer,
        "location_id": str(cooler.id),
        "product_id": ids["PACKED"],
        "route_id": route,
        "quantity": "1",
        "delivery_on": ctx.day.isoformat(),
        "reference": "Synthetic order",
    }
    call(ctx, identity["other"], "/sales/orders", purchase, key="other-buyer-key", status=403)
    order = call(ctx, identity["buyer"], "/sales/orders", purchase, key="verified-buyer")
    call(
        ctx,
        identity["buyer"],
        "/sales/orders",
        {**purchase, "reference": "Credit exceeded", "quantity": "2"},
        key="credit-exceeded",
        status=409,
    )
    orderpath = "/sales/orders/" + value(order)["id"]
    call(ctx, identity["other"], orderpath, method="GET", status=403)
    view = call(ctx, identity["buyer"], orderpath, method="GET", status=200)

    def deliver(order_data):
        sales_path = "/sales/orders/" + value(order_data)["id"]
        reserved = call(ctx, admin, sales_path + "/reserve", etag=order_data, status=200)
        assigned = call(
            ctx,
            admin,
            sales_path + "/dispatch",
            {"agent_id": str(people["agent"].id)},
            etag=reserved,
            status=200,
        )
        path = "/deliveries/" + value(assigned)["id"]
        minimal = call(ctx, identity["agent"], path, method="GET", status=200)
        assert "total" not in value(minimal) and "customer_id" not in value(minimal)
        result = call(
            ctx,
            identity["agent"],
            path + "/result",
            {"outcome": "confirmed", "evidence": "Synthetic handoff"},
            etag=minimal,
            status=200,
        )
        assert value(result)["billable"]
        call(
            ctx,
            identity["agent"],
            path + "/result",
            {"outcome": "confirmed", "evidence": "Replay"},
            etag=minimal,
            status=412,
        )
        return value(assigned)["id"]

    distributor_order = deliver(view)
    statement = value(
        call(
            ctx,
            identity["buyer"],
            "/distributors/" + buyer + "/statement",
            method="GET",
            status=200,
        )
    )
    assert statement["outstanding"] == "2.0000"
    call(ctx, identity["other"], "/distributors/" + buyer + "/statement", method="GET", status=403)
    call(ctx, identity["buyer"], orderpath + "/refund-requests", {"reason": "Synthetic request"})

    subscription = call(
        ctx,
        identity["house"],
        "/subscriptions",
        {
            "customer_id": household,
            "rate_id": value(rate)["id"],
            "route_id": route,
            "quantity": "1",
            "frequency": 1,
            "shift": "morning",
            "starts_on": ctx.day.isoformat(),
            "ends_on": (ctx.day + timedelta(days=1)).isoformat(),
        },
    )
    subpath = "/subscriptions/" + value(subscription)["id"]
    call(ctx, identity["buyer"], subpath, method="GET", status=403)
    paused = call(ctx, identity["house"], subpath + "/pause", etag=subscription, status=200)
    call(ctx, admin, subpath + "/generate", {"date": ctx.day.isoformat()}, status=409)
    call(ctx, identity["house"], subpath + "/resume", etag=paused, status=200)
    scheduled = call(ctx, admin, subpath + "/generate", {"date": ctx.day.isoformat()})
    duplicate = call(ctx, admin, subpath + "/generate", {"date": ctx.day.isoformat()}, status=200)
    assert value(duplicate) == value(scheduled)
    household_order = deliver(scheduled)
    assert (
        value(
            call(
                ctx,
                identity["house"],
                "/subscriptions/customers/" + household + "/statement",
                method="GET",
                status=200,
            )
        )["outstanding"]
        == "2.0000"
    )
    for order_id in (distributor_order, household_order):
        journal = db.session.scalar(
            select(JournalEntry).where(JournalEntry.source_key == "sales:" + order_id)
        )
        assert journal.debit == journal.credit == Decimal(2)
        assert {
            row.side
            for row in db.session.scalars(
                select(JournalLine).where(JournalLine.journal_id == journal.id)
            )
        } == {"debit", "credit"}
    return cooler.id, (distributor_order, household_order), path


def facility_id_org(facility):
    return db.session.get(Branch, facility.branch_id).organization_id
