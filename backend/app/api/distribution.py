import json
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from flask import Blueprint, abort, current_app, request
from sqlalchemy import func, select

from app.api.directory_validation import body, phone, precondition, text_value, typed_id
from app.api.manufacturing_common import (
    commit,
    eligible,
    location_for,
    move,
    outbox,
    permit,
    position_for,
    stock_lock,
)
from app.api.milk_common import business_date, decimal_value, event, serialized
from app.api.operations import gate
from app.api.supply_common import has, idempotent, owned, page
from app.core.auth_lifecycle import authenticated, now
from app.core.credentials import encrypt_totp
from app.core.directory_policy import policy
from app.core.finance_posting import (
    add_journal,
    customer_allocated_amount,
    invoice_allocated_amount,
    open_period,
)
from app.core.settlement_policy import business_today
from app.extensions import db
from app.modules.auth import Account
from app.modules.chilling import Facility
from app.modules.distribution import (
    CreditRequest,
    Customer,
    CustomerRequest,
    SalesAllocation,
    SalesInvoice,
    SalesOrder,
    SalesRate,
    Subscription,
    SubscriptionChange,
)
from app.modules.finance import LedgerAccount
from app.modules.intake_ledger import JournalEntry, SourceBatch
from app.modules.supply import StockItem, StockPosition, StockReservation
from app.modules.transport import TransportRoute

customers = Blueprint("customers", __name__, url_prefix="/api/v1/customers")
sales = Blueprint("sales", __name__, url_prefix="/api/v1/sales")
distributors = Blueprint("distributors", __name__, url_prefix="/api/v1/distributors")
subscriptions = Blueprint("subscriptions", __name__, url_prefix="/api/v1/subscriptions")
deliveries = Blueprint("deliveries", __name__, url_prefix="/api/v1/deliveries")


def role(actor, module, action, roles, scope, target):
    gate(actor)
    if not has(actor, module, action, roles) or not policy().assigned(actor.id, scope, target):
        abort(403)


def organization(actor, module, action, roles):
    role(actor, module, action, roles, "L02", actor.organization_id)


def own(actor, customer, module, action):
    gate(actor)
    if customer.owner_id != actor.id or customer.state != "active":
        abort(403)
    if actor.role_code == "R19" and customer.kind in {"distributor", "retailer"}:
        role(actor, module, action, {"R19"}, "L10", customer.id)
    elif actor.role_code == "R21" and customer.kind == "household":
        role(actor, module, action, {"R21"}, "L05", actor.id)
    else:
        abort(403)


def customer_for(actor, id, lock=False):
    return owned(Customer, id, actor, lock)


def project_customer(row):
    return {
        "id": str(row.id),
        "code": row.code,
        "name": row.name,
        "kind": row.kind,
        "state": row.state,
        "territory": row.territory,
        "version": row.version,
    }


@customers.post("")
@authenticated(fresh=True)
def register(_session, actor):
    fields = {"name", "kind", "phone", "billing_address", "delivery_address"}
    values = body(fields | {"owner_id", "territory"}, fields)
    kind = values["kind"]
    if kind not in ("direct", "distributor", "retailer", "household"):
        abort(422)
    organization(
        actor, "M31" if kind in ("distributor", "retailer") else "M22", "create", {"R01", "R18"}
    )
    owner = None
    if kind != "direct":
        owner = db.session.get(Account, typed_id(values.get("owner_id")))
        if (
            not owner
            or not owner.active
            or owner.organization_id != actor.organization_id
            or owner.role_code != ("R21" if kind == "household" else "R19")
        ):
            abort(422)
        if db.session.scalar(select(Customer.id).where(Customer.owner_id == owner.id)):
            abort(409)
    elif "owner_id" in values:
        abort(422)
    protected = {
        "phone": phone(values["phone"]),
        "billing_address": text_value(values["billing_address"], 240),
        "delivery_address": text_value(values["delivery_address"], 240),
    }
    row = Customer(
        organization_id=actor.organization_id,
        code="C-" + uuid4().hex[:22],
        name=text_value(values["name"], 160),
        kind=kind,
        owner_id=owner.id if owner else None,
        territory=text_value(values["territory"], 120) if "territory" in values else None,
        contact_ciphertext=encrypt_totp(json.dumps(protected, ensure_ascii=True)),
        registered_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "customers.register", "customer", row.id)
    commit()
    return serialized(project_customer(row), 201, row)


@customers.post("/<uuid:id>/activate")
@authenticated(fresh=True)
def activate_customer(_session, actor, id):
    row = customer_for(actor, id, True)
    business = row.kind in {"distributor", "retailer"}
    if business:
        role(actor, "M31", "approve", {"R01"}, "L10", id)
    else:
        organization(actor, "M22", "approve", {"R02", "R01"})
    precondition(row)
    if row.registered_by == actor.id:
        abort(403)
    if row.state != "pending":
        abort(409)
    if row.owner_id:
        guard = policy()
        expected = "L10" if business else "L05"
        if not guard.assigned(row.owner_id, expected, id if business else row.owner_id):
            abort(409, description="The customer's trusted account scope has not been assigned")
    row.activated_by, row.state = actor.id, "active"
    event(
        actor, "distributors.account.activate" if business else "customers.activate", "customer", id
    )
    commit()
    return serialized(project_customer(row), entity=row)


@customers.get("/<uuid:id>")
@authenticated()
def customer_detail(_session, actor, id):
    row = customer_for(actor, id)
    if actor.role_code in {"R19", "R21"}:
        own(actor, row, "M22", "read")
    else:
        organization(actor, "M22", "read", {"R01", "R02", "R18"})
    return serialized(project_customer(row), entity=row)


def money(value):
    amount = decimal_value(value)
    if amount != amount.quantize(Decimal("0.0001")) or amount < 0:
        abort(422)
    return amount


@distributors.post("/<uuid:id>/credit-requests")
@authenticated(fresh=True)
def credit_request(_session, actor, id):
    customer = customer_for(actor, id, True)
    role(actor, "M31", "update", {"R18"}, "L10", id)
    if customer.kind not in {"distributor", "retailer"} or customer.state != "active":
        abort(409)
    values = body({"amount", "evidence"}, {"amount", "evidence"})
    row = CreditRequest(
        customer_id=id,
        amount=money(values["amount"]),
        evidence=text_value(values["evidence"], 240),
        requested_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "distributors.credit_limit.request", "distributor_credit", row.id)
    commit()
    return serialized({"id": str(row.id), "amount": str(row.amount)}, 201, row)


@distributors.post("/<uuid:id>/credit-requests/<uuid:credit_id>/approve")
@authenticated(fresh=True)
def credit_approve(_session, actor, id, credit_id):
    customer_for(actor, id, True)
    role(actor, "M31", "approve", {"R02"}, "L10", id)
    row = db.session.get(CreditRequest, credit_id)
    if not row or row.customer_id != id:
        abort(404)
    precondition(row)
    if row.requested_by == actor.id:
        abort(403)
    if row.approved_by:
        abort(409)
    row.approved_by, row.approved_at = actor.id, now()
    event(actor, "distributors.credit_limit.approve", "distributor_credit", row.id)
    commit()
    return serialized({"id": str(row.id), "amount": str(row.amount)}, entity=row)


def rate_scope(actor, rate, action, roles):
    gate(actor)
    _, warehouse = location_for(actor, rate.location_id)
    permit(actor, "M12", action, roles, warehouse.facility_id)
    return warehouse.facility_id


@sales.post("/rates")
@authenticated(fresh=True)
def rate_create(_session, actor):
    gate(actor)
    keys = {"product_id", "location_id", "effective_on", "price"}
    values = body(keys, keys)
    location, warehouse = location_for(actor, typed_id(values["location_id"]))
    permit(actor, "M12", "create", {"R01", "R18"}, warehouse.facility_id)
    product = owned(StockItem, typed_id(values["product_id"]), actor)
    price = money(values["price"])
    if product.kind != "finished" or price <= 0:
        abort(422)
    row = SalesRate(
        organization_id=actor.organization_id,
        product_id=product.id,
        location_id=location.id,
        price=price,
        effective_on=business_date(values["effective_on"]),
        created_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "sales.rate.create", "sales_rate", row.id)
    commit()
    return serialized({"id": str(row.id), "price": str(row.price)}, 201, row)


@sales.post("/rates/<uuid:id>/approve")
@authenticated(fresh=True)
def approve_rate(_session, actor, id):
    row = owned(SalesRate, id, actor, lock=True)
    rate_scope(actor, row, "approve", {"R01", "R02"})
    precondition(row)
    if row.created_by == actor.id:
        abort(403)
    if row.approved_by:
        abort(409)
    row.approved_by = actor.id
    event(actor, "sales.rate.approve", "sales_rate", id)
    commit()
    return serialized({"id": str(id), "price": str(row.price)}, entity=row)


def applicable(actor, location, product, day):
    rate = db.session.scalar(
        select(SalesRate)
        .where(
            SalesRate.organization_id == actor.organization_id,
            SalesRate.location_id == location,
            SalesRate.product_id == product,
            SalesRate.approved_by.is_not(None),
            SalesRate.effective_on <= day,
        )
        .order_by(SalesRate.effective_on.desc())
        .limit(1)
    )
    if not rate:
        abort(409, description="No approved synthetic rate")
    return rate


def verified_route(actor, id, rate):
    route = owned(TransportRoute, id, actor)
    _, warehouse = location_for(actor, rate.location_id)
    if route.origin_facility_id != warehouse.facility_id:
        abort(403)
    return route


def customer_exposure(customer_id):
    orders = (
        select(func.coalesce(func.sum(SalesOrder.total), 0))
        .where(
            SalesOrder.customer_id == customer_id,
            SalesOrder.status.in_(("placed", "reserved", "sent", "confirmed")),
        )
        .scalar_subquery()
    )
    return db.session.scalar(select(orders - customer_allocated_amount(customer_id)))


def credit_available(customer, total):
    if customer.kind not in ("distributor", "retailer"):
        return
    credit = db.session.scalar(
        select(CreditRequest.amount)
        .where(
            CreditRequest.customer_id == customer.id,
            CreditRequest.approved_at.is_not(None),
        )
        .order_by(CreditRequest.approved_at.desc(), CreditRequest.id.desc())
        .limit(1)
    )
    if credit is None or customer_exposure(customer.id) + total > credit:
        abort(409, description="Approved credit is insufficient")


def order_row(actor, customer, rate, route, quantity, day, reference, subscription=None):
    amount = (rate.price * quantity).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if not Decimal(0) < amount < Decimal("1e15"):
        abort(422)
    credit_available(customer, amount)
    row = SalesOrder(
        organization_id=actor.organization_id,
        customer_id=customer.id,
        rate_id=rate.id,
        route_id=route.id,
        quantity=quantity,
        unit_price=rate.price,
        total=amount,
        subscription_id=subscription.id if subscription else None,
        delivery_on=day,
        reference=reference,
    )
    db.session.add(row)
    return row


def order_data(row):
    return {
        "id": str(row.id),
        "customer_id": str(row.customer_id),
        "reference": row.reference,
        "quantity": str(row.quantity),
        "unit_price": str(row.unit_price),
        "total": str(row.total),
        "status": row.status,
        "delivery_on": row.delivery_on.isoformat(),
        "version": row.version,
        "mode": "synthetic",
    }


@idempotent("sales.order.create")
def place(actor, values, customer, rate, route, day):
    return order_row(
        actor,
        customer,
        rate,
        route,
        decimal_value(values["quantity"], positive=True),
        day,
        text_value(values["reference"], 80),
    )


@sales.post("/orders")
@subscriptions.post("/orders")
@authenticated(fresh=True)
def create_order(_session, actor):
    gate(actor)
    keys = {
        "customer_id",
        "location_id",
        "product_id",
        "route_id",
        "quantity",
        "delivery_on",
        "reference",
    }
    values = body(keys, keys)
    customer = customer_for(actor, typed_id(values["customer_id"]), True)
    if request.blueprint == "subscriptions":
        own(actor, customer, "M32", "create")
        if actor.role_code != "R21":
            abort(403)
    elif actor.role_code == "R19":
        own(actor, customer, "M31", "create")
    elif actor.role_code == "R21":
        abort(403)
    if customer.state != "active":
        abort(409)
    day = business_date(values["delivery_on"])
    if day < business_today():
        abort(422)
    rate = applicable(
        actor, typed_id(values["location_id"]), typed_id(values["product_id"]), business_today()
    )
    if actor.role_code in {"R19", "R21"}:
        route = owned(TransportRoute, typed_id(values["route_id"]), actor)
        # External parties do not get warehouse access; compare the stored location's facility.
        from app.modules.supply import StorageLocation, Warehouse

        location = db.session.get(StorageLocation, rate.location_id)
        warehouse = db.session.get(Warehouse, location.warehouse_id)
        if route.origin_facility_id != warehouse.facility_id:
            abort(403)
    else:
        rate_scope(actor, rate, "create", {"R01", "R18"})
        route = verified_route(actor, typed_id(values["route_id"]), rate)
    return place(actor, values, customer, rate, route, day)


def order_for(actor, id, lock=False):
    gate(actor)
    row = owned(SalesOrder, id, actor, lock)
    return row, db.session.get(SalesRate, row.rate_id)


def sale_read(actor, order, rate):
    if actor.role_code in {"R19", "R21"}:
        own(
            actor,
            customer_for(actor, order.customer_id),
            "M31" if actor.role_code == "R19" else "M32",
            "read",
        )
    else:
        rate_scope(actor, rate, "read", {"R01", "R02", "R18"})


@sales.get("/orders/<uuid:id>")
@authenticated()
def detail(_session, actor, id):
    row, rate = order_for(actor, id)
    sale_read(actor, row, rate)
    invoice = db.session.scalar(select(SalesInvoice).where(SalesInvoice.order_id == id))
    return serialized(
        {**order_data(row), "invoice_id": str(invoice.id) if invoice else None}, entity=row
    )


def linked_reservations(id):
    return db.session.scalars(
        select(StockReservation)
        .join(SalesAllocation)
        .where(SalesAllocation.order_id == id)
        .order_by(StockReservation.position_id)
        .with_for_update(of=StockReservation)
    ).all()


@sales.post("/orders/<uuid:id>/reserve")
@authenticated(fresh=True)
def reserve(_session, actor, id):
    stock_lock(actor)
    row, rate = order_for(actor, id, True)
    rate_scope(actor, rate, "update", {"R01", "R18"})
    precondition(row)
    if row.status != "placed" or customer_for(actor, row.customer_id).state != "active":
        abort(409)
    candidates = db.session.scalars(
        select(StockPosition)
        .join(SourceBatch)
        .where(
            StockPosition.location_id == rate.location_id,
            SourceBatch.item_id == rate.product_id,
            SourceBatch.state == "released",
            SourceBatch.expires_on >= business_today(),
            StockPosition.on_hand > StockPosition.reserved,
        )
        .order_by(SourceBatch.expires_on, StockPosition.id)
        .with_for_update(of=StockPosition)
    ).all()
    remaining = row.quantity
    for pos in candidates:
        if not remaining:
            break
        batch = db.session.scalar(
            select(SourceBatch).where(SourceBatch.id == pos.batch_id).with_for_update()
        )
        if not eligible(batch):
            continue
        take = min(remaining, pos.on_hand - pos.reserved)
        pos.reserved += take
        reservation = StockReservation(
            position_id=pos.id, requested_by=actor.id, quantity=take, status="reserved"
        )
        db.session.add(reservation)
        db.session.flush()
        db.session.add(SalesAllocation(order_id=id, reservation_id=reservation.id))
        remaining -= take
    if remaining:
        abort(409, description="Insufficient eligible stock")
    row.status = "reserved"
    event(actor, "sales.inventory.reserve", "sales_order", id)
    commit()
    return serialized(order_data(row), entity=row)


@sales.post("/orders/<uuid:id>/dispatch")
@authenticated(fresh=True)
def dispatch(_session, actor, id):
    stock_lock(actor)
    row, rate = order_for(actor, id, True)
    rate_scope(actor, rate, "post", {"R01"})
    precondition(row)
    if row.status != "reserved" or customer_for(actor, row.customer_id).state != "active":
        abort(409)
    agent = db.session.get(Account, typed_id(body({"agent_id"}, {"agent_id"})["agent_id"]))
    if (
        not agent
        or not agent.active
        or agent.organization_id != actor.organization_id
        or agent.role_code != "R20"
        or not policy().assigned(agent.id, "L11", row.route_id)
    ):
        abort(403)
    if row.subscription_id and db.session.get(Subscription, row.subscription_id).state != "active":
        abort(409)
    allocations = linked_reservations(id)
    if sum((entry.quantity for entry in allocations), Decimal(0)) != row.quantity:
        abort(409)
    for entry in allocations:
        pos, _, batch = position_for(actor, entry.position_id)
        if entry.status != "reserved" or pos.reserved < entry.quantity or not eligible(batch):
            abort(409, description="Reserved batch is no longer eligible")
        pos.reserved -= entry.quantity
        entry.status = "issued"
        move(pos, batch, entry.quantity, "out", "sales:" + str(id))
    row.assigned_to, row.status = agent.id, "sent"
    outbox(actor, "sales.dispatched", id, {"route_id": str(row.route_id)})
    event(actor, "sales.order.dispatch", "sales_order", id)
    commit()
    return serialized(order_data(row), entity=row)


def order_branch_id(actor, order):
    route = db.session.get(TransportRoute, order.route_id)
    if not route or route.organization_id != actor.organization_id:
        abort(409, description="Sales route organization is invalid")
    facility = db.session.get(Facility, route.origin_facility_id)
    if not facility:
        abort(409, description="Sales origin facility is missing")
    return facility.branch_id


def invoice(actor, order, due_date=None):
    if not current_app.config["DISTRIBUTION_DEV_POSTING"]:
        abort(409, description="Synthetic revenue recognition is disabled")
    accounts = set(
        db.session.scalars(
            select(LedgerAccount.code).where(
                LedgerAccount.organization_id == actor.organization_id,
                LedgerAccount.code.in_(("customer_receivable", "sales_revenue")),
            )
        )
    )
    if accounts != {"customer_receivable", "sales_revenue"}:
        abort(409, description="Synthetic sales chart is not configured")
    period = open_period(actor.organization_id)
    journal = add_journal(
        JournalEntry(
            organization_id=actor.organization_id,
            branch_id=order_branch_id(actor, order),
            period_id=period.id,
            source_key="sales:" + str(order.id),
            debit_account="customer_receivable",
            credit_account="sales_revenue",
            debit=order.total,
            credit=order.total,
        )
    )
    db.session.add(
        SalesInvoice(
            order_id=order.id, journal_id=journal.id, amount=order.total, due_date=due_date
        )
    )


def assigned_delivery(actor, row, action):
    role(actor, "M32", action, {"R20"}, "L11", row.route_id)
    if row.assigned_to != actor.id:
        abort(403)


@deliveries.get("/<uuid:id>")
@authenticated()
def delivery_detail(_session, actor, id):
    row, _ = order_for(actor, id)
    assigned_delivery(actor, row, "read")
    return serialized(
        {
            "id": str(id),
            "route_id": str(row.route_id),
            "quantity": str(row.quantity),
            "delivery_on": row.delivery_on.isoformat(),
            "status": row.status,
        },
        entity=row,
    )


@deliveries.post("/<uuid:id>/result")
@authenticated(fresh=True)
def delivery_result(_session, actor, id):
    stock_lock(actor)
    row, _ = order_for(actor, id, True)
    assigned_delivery(actor, row, "update")
    precondition(row)
    if row.status != "sent" or row.delivery_on > business_today():
        abort(409)
    values = body({"outcome", "evidence", "due_date"}, {"outcome", "evidence"})
    outcome = values["outcome"]
    if outcome not in ("confirmed", "failed", "skipped"):
        abort(422)
    due_date = business_date(values["due_date"]) if "due_date" in values else None
    if outcome == "confirmed":
        customer = customer_for(actor, row.customer_id)
        subscription = (
            db.session.get(Subscription, row.subscription_id) if row.subscription_id else None
        )
        if customer.state != "active" or (subscription and subscription.state != "active"):
            abort(409)
        for entry in linked_reservations(id):
            batch_id = db.session.get(StockPosition, entry.position_id).batch_id
            batch = db.session.scalar(
                select(SourceBatch).where(SourceBatch.id == batch_id).with_for_update()
            )
            if not eligible(batch):
                abort(409, description="Delivery stock is on hold or expired")
        invoice(actor, row, due_date)
    row.status, row.delivered_at, row.evidence = outcome, now(), text_value(values["evidence"], 240)
    event(actor, "subscriptions.delivery." + outcome, "sales_order", id)
    commit()
    return serialized(
        {"id": str(id), "status": outcome, "billable": outcome == "confirmed"}, entity=row
    )


@distributors.get("/<uuid:id>/statement")
@subscriptions.get("/customers/<uuid:id>/statement")
@authenticated()
def statement(_session, actor, id):
    customer = customer_for(actor, id)
    module = "M31" if request.blueprint == "distributors" else "M32"
    own(actor, customer, module, "read")
    if (request.blueprint == "distributors") != (actor.role_code == "R19"):
        abort(403)
    query = select(SalesInvoice).join(SalesOrder).where(SalesOrder.customer_id == id)
    invoiced = (
        select(func.coalesce(func.sum(SalesInvoice.amount), 0))
        .join(SalesOrder)
        .where(SalesOrder.customer_id == id)
        .scalar_subquery()
    )
    total, allocated = db.session.execute(select(invoiced, customer_allocated_amount(id))).one()
    invoices = page(query, SalesInvoice)
    balances = dict(db.session.execute(
        select(SalesInvoice.id, invoice_allocated_amount(SalesInvoice.id))
        .where(SalesInvoice.id.in_([invoice.id for invoice in invoices]))
    ).all())
    event(
        actor,
        "subscriptions.statement.download_own"
        if actor.role_code == "R21"
        else "distributors.statement.read_own",
        "customer",
        id,
    )
    commit()
    return serialized(
        {
            "invoices": [
                {"id": str(i.id), "order_id": str(i.order_id), "amount": str(i.amount),
                 "allocated": str(balances[i.id]), "outstanding": str(i.amount - balances[i.id])}
                for i in invoices
            ],
            "outstanding": str(total - allocated),
            "allocated": str(allocated),
            "mode": "synthetic",
        }
    )


@distributors.post("/orders/<uuid:id>/refund-requests")
@sales.post("/orders/<uuid:id>/refund-requests")
@authenticated(fresh=True)
def request_refund(_session, actor, id):
    row, _ = order_for(actor, id, True)
    own(actor, customer_for(actor, row.customer_id), "M31", "create")
    if row.status != "confirmed":
        abort(409)
    if db.session.scalar(
        select(CustomerRequest.id).where(
            CustomerRequest.order_id == id, CustomerRequest.kind == "refund"
        )
    ):
        abort(409)
    reason = text_value(body({"reason"}, {"reason"})["reason"], 240)
    record = CustomerRequest(order_id=id, requested_by=actor.id, kind="refund", reason=reason)
    db.session.add(record)
    db.session.flush()
    event(actor, "distributors.refund.request_own", "customer_request", record.id)
    commit()
    return serialized({"id": str(record.id), "status": "requested"}, 201)


@subscriptions.post("")
@authenticated(fresh=True)
def subscribe(_session, actor):
    keys = {
        "customer_id",
        "rate_id",
        "route_id",
        "quantity",
        "frequency",
        "starts_on",
        "ends_on",
        "shift",
    }
    values = body(keys, keys)
    customer = customer_for(actor, typed_id(values["customer_id"]), True)
    own(actor, customer, "M32", "create")
    if actor.role_code != "R21":
        abort(403)
    rate = owned(SalesRate, typed_id(values["rate_id"]), actor)
    route = owned(TransportRoute, typed_id(values["route_id"]), actor)
    from app.modules.supply import StorageLocation, Warehouse

    location = db.session.get(StorageLocation, rate.location_id)
    warehouse = db.session.get(Warehouse, location.warehouse_id)
    if (
        route.origin_facility_id != warehouse.facility_id
        or not rate.approved_by
        or rate.effective_on > business_today()
    ):
        abort(409)
    start, end = business_date(values["starts_on"]), business_date(values["ends_on"])
    frequency = values["frequency"]
    if (
        not business_today() <= start <= end
        or type(frequency) is not int
        or not 1 <= frequency <= 30
        or values["shift"] not in ("morning", "evening")
    ):
        abort(422)
    row = Subscription(
        customer_id=customer.id,
        rate_id=rate.id,
        route_id=route.id,
        quantity=decimal_value(values["quantity"], positive=True),
        frequency=frequency,
        starts_on=start,
        ends_on=end,
        shift=values["shift"],
    )
    db.session.add(row)
    db.session.flush()
    db.session.add(
        SubscriptionChange(
            subscription_id=row.id, actor_id=actor.id, state="active", effective_on=start
        )
    )
    event(actor, "subscriptions.create", "subscription", row.id)
    commit()
    return serialized(sub_data(row), 201, row)


def sub_for(actor, id):
    gate(actor)
    row = db.session.scalar(
        select(Subscription)
        .join(Customer)
        .where(
            Subscription.id == id,
            Customer.organization_id == actor.organization_id,
        )
        .with_for_update(of=Subscription)
    )
    if not row:
        abort(404)
    return row, customer_for(actor, row.customer_id)


def sub_data(row):
    return {
        "id": str(row.id),
        "state": row.state,
        "starts_on": row.starts_on.isoformat(),
        "ends_on": row.ends_on.isoformat(),
        "shift": row.shift,
        "quantity": str(row.quantity),
        "frequency": row.frequency,
        "version": row.version,
    }


@subscriptions.get("/<uuid:id>")
@authenticated()
def sub_detail(_session, actor, id):
    row, customer = sub_for(actor, id)
    own(actor, customer, "M32", "read")
    return serialized(sub_data(row), entity=row)


@subscriptions.post("/<uuid:id>/<any(pause,resume,cancel):action>")
@authenticated(fresh=True)
def sub_state(_session, actor, id, action):
    row, customer = sub_for(actor, id)
    own(actor, customer, "M32", "update")
    precondition(row)
    expected, target = {
        "pause": ("active", "paused"),
        "resume": ("paused", "active"),
        "cancel": (row.state, "cancelled"),
    }[action]
    if row.state != expected or row.state == "cancelled" or row.ends_on < business_today():
        abort(409)
    row.state = target
    db.session.add(
        SubscriptionChange(
            subscription_id=id, actor_id=actor.id, state=target, effective_on=business_today()
        )
    )
    event(actor, "subscriptions." + action, "subscription", id)
    commit()
    return serialized(sub_data(row), entity=row)


@subscriptions.post("/<uuid:id>/generate")
@authenticated(fresh=True)
def generate(_session, actor, id):
    row, customer = sub_for(actor, id)
    organization(actor, "M32", "create", {"R01", "R18"})
    customer_for(actor, customer.id, True)
    values = body({"date"}, {"date"})
    day = business_date(values["date"])
    if (
        row.state != "active"
        or customer.state != "active"
        or not max(row.starts_on, business_today()) <= day <= row.ends_on
        or ((day - row.starts_on).days % row.frequency)
    ):
        abort(409)
    found = db.session.scalar(
        select(SalesOrder).where(SalesOrder.subscription_id == id, SalesOrder.delivery_on == day)
    )
    if found:
        return serialized(order_data(found), entity=found)
    rate = db.session.get(SalesRate, row.rate_id)
    route = verified_route(actor, row.route_id, rate)
    sale = order_row(actor, customer, rate, route, row.quantity, day, f"sub:{id}:{day}", row)
    db.session.flush()
    event(actor, "subscriptions.delivery.generate", "sales_order", sale.id)
    commit()
    return serialized(order_data(sale), 201, sale)
