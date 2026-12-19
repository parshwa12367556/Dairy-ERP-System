from collections import defaultdict
from decimal import Decimal

from flask import Blueprint, abort, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.amcs import timestamp
from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.manufacturing_common import (
    batch_unit,
    commit,
    credit,
    eligible,
    facility_for,
    location_for,
    move,
    outbox,
    permit,
    position_for,
    recorded_temperature,
    stock_lock,
)
from app.api.milk_common import business_date, decimal_value, event, serialized
from app.api.supply_common import owned, page
from app.core.auth_lifecycle import authenticated, now
from app.core.directory_policy import policy
from app.core.settlement_policy import business_today
from app.extensions import db
from app.modules.auth import Account
from app.modules.collections import CollectionDraft
from app.modules.enterprise import ProductionOutput
from app.modules.intake_ledger import SourceBatch
from app.modules.manufacturing import (
    BatchLineage,
    ProcessingLine,
    ProductionInput,
    ProductionOrder,
    ProductionReview,
    ProductionStage,
    QualityAuthority,
    RecallAffected,
    RecipeVersion,
)
from app.modules.supply import StockItem, StockReservation, StockUnit

processing = Blueprint("processing", __name__, url_prefix="/api/v1/processing")
recipes = Blueprint("recipes", __name__, url_prefix="/api/v1/recipes")
production = Blueprint("production", __name__, url_prefix="/api/v1/production")
packaging = Blueprint("packaging", __name__, url_prefix="/api/v1/packaging")
RECIPE_MAKERS = {"R13"}
PROCESS = {"R01", "R13"}
PACK = {"R01", "R16"}
READ = {"R01", "R02", "R05", "R07", "R13", "R14", "R16"}


def module(line):
    return "M30" if line.kind == "packaging" else "M21"


def operators(line):
    return PACK if line.kind == "packaging" else PROCESS


def flush():
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)


@processing.post("/lines")
@authenticated(fresh=True)
def line_create(_session, actor):
    keys = {"facility_id", "code", "kind"}
    values = body(keys, keys)
    if values["kind"] not in ("processing", "packaging"):
        abort(422)
    facility = typed_id(values["facility_id"])
    permit(actor, "M30" if values["kind"] == "packaging" else "M21", "manage", {"R01"}, facility)
    row = ProcessingLine(
        organization_id=actor.organization_id,
        facility_id=facility,
        code=text_value(values["code"], 40),
        kind=values["kind"],
    )
    db.session.add(row)
    flush()
    event(actor, "processing.line.create", "processing_line", row.id)
    commit()
    return serialized({"id": str(row.id), "kind": row.kind}, 201)


def item_unit(item):
    return db.session.get(StockUnit, item.unit_id).code


@recipes.post("")
@authenticated(fresh=True)
def create_recipe(_session, actor):
    keys = {
        "line_id",
        "product_id",
        "code",
        "revision",
        "ingredients",
        "output_quantity",
        "effective_on",
    }
    values = body(keys, keys)
    line = owned(ProcessingLine, typed_id(values["line_id"]), actor)
    permit(actor, "M27", "create", RECIPE_MAKERS, line.facility_id)
    item = owned(StockItem, typed_id(values["product_id"]), actor)
    revision = values["revision"]
    raw = values["ingredients"]
    if item.kind != "finished" or type(revision) is not int or not 1 <= revision <= 2147483647:
        abort(422)
    if not isinstance(raw, list) or not 1 <= len(raw) <= 25:
        abort(422)
    out_unit = item_unit(item)
    ingredients = {}
    main_inputs = 0
    for entry in raw:
        if not isinstance(entry, dict) or entry.keys() != {"material", "unit", "quantity"}:
            abort(422)
        material = text_value(entry["material"], 36)
        unit = text_value(entry["unit"], 12)
        qty = decimal_value(entry["quantity"], positive=True)
        if material in ("raw_cow", "raw_buffalo"):
            if line.kind != "processing" or unit not in ("L", "kg") or unit != out_unit:
                abort(422)
            main_inputs += 1
        else:
            ingredient = owned(StockItem, typed_id(material), actor)
            material = str(ingredient.id)
            if unit != item_unit(ingredient):
                abort(422)
            if line.kind == "packaging" and ingredient.kind == "finished" and unit == out_unit:
                main_inputs += 1
            elif (
                line.kind == "packaging"
                and ingredient.kind != "packaging"
                or line.kind == "processing"
                and unit != out_unit
            ):
                abort(422)
        if material in ingredients:
            abort(422)
        ingredients[material] = {"material": material, "unit": unit, "quantity": str(qty)}
    if line.kind == "packaging" and (main_inputs != 1 or len(ingredients) < 2):
        abort(422)
    row = RecipeVersion(
        organization_id=actor.organization_id,
        line_id=line.id,
        product_id=item.id,
        code=text_value(values["code"], 40),
        revision=revision,
        ingredients=list(ingredients.values()),
        output_quantity=decimal_value(values["output_quantity"], positive=True),
        effective_on=business_date(values["effective_on"]),
        created_by=actor.id,
    )
    main = sum(
        (
            Decimal(entry["quantity"])
            for entry in row.ingredients
            if entry["unit"] == out_unit
            and (
                line.kind == "processing"
                or db.session.get(StockItem, typed_id(entry["material"])).kind == "finished"
            )
        ),
        Decimal(0),
    )
    if row.output_quantity > main:
        abort(422, description="Planned output exceeds matching-unit inputs")
    db.session.add(row)
    flush()
    event(actor, "production.recipe.create", "recipe_version", row.id)
    commit()
    return serialized(recipe_data(row), 201, row)


def recipe_data(row):
    return {
        "id": str(row.id),
        "code": row.code,
        "revision": row.revision,
        "version": row.version,
        "approved": row.approved_by is not None,
        "line_id": str(row.line_id),
        "product_id": str(row.product_id),
        "output_quantity": str(row.output_quantity),
        "effective_on": row.effective_on.isoformat(),
        "ingredients": row.ingredients,
        "mode": "synthetic",
    }


@recipes.get("/<uuid:id>")
@authenticated()
def recipe_detail(_session, actor, id):
    row = owned(RecipeVersion, id, actor)
    line = owned(ProcessingLine, row.line_id, actor)
    permit(actor, "M27", "read", READ, line.facility_id)
    return serialized(recipe_data(row), entity=row)


@recipes.post("/<uuid:id>/approve")
@authenticated(fresh=True)
def approve_recipe(_session, actor, id):
    row = owned(RecipeVersion, id, actor, lock=True)
    line = owned(ProcessingLine, row.line_id, actor)
    permit(actor, "M27", "approve", {"R02"}, line.facility_id)
    precondition(row)
    if row.created_by == actor.id:
        abort(403)
    if row.approved_by:
        abort(409)
    row.approved_by = actor.id
    event(actor, "production.recipe.approve", "recipe_version", id)
    commit()
    return serialized(recipe_data(row), entity=row)


def order_data(row):
    planned = row.planned_quantity
    variance = row.actual_quantity - planned if row.actual_quantity is not None else None
    outputs = [
        {
            "id": str(output.output_batch_id),
            "kind": output.kind,
            "quantity": str(output.quantity),
            "unit": output.unit,
        }
        for output in db.session.scalars(
            select(ProductionOutput).where(ProductionOutput.order_id == row.id)
        )
    ]
    return {
        "id": str(row.id),
        "reference": row.reference,
        "line_id": str(row.line_id),
        "recipe_id": str(row.recipe_id),
        "status": row.status,
        "version": row.version,
        "planned_date": row.planned_date.isoformat(),
        "planned_quantity": str(planned),
        "package_count": row.package_count,
        "package_amount": str(row.package_amount) if row.package_amount is not None else None,
        "label_reference": row.label_reference,
        "actual_quantity": str(row.actual_quantity) if row.actual_quantity is not None else None,
        "output_variance": str(variance) if variance is not None else None,
        "loss_quantity": str(row.loss_quantity) if row.loss_quantity is not None else None,
        "output_batch_id": str(row.output_batch_id) if row.output_batch_id else None,
        "additional_outputs": outputs,
        "mode": "synthetic",
    }


def correct_prefix(line):
    if (request.blueprint == "packaging") != (line.kind == "packaging"):
        abort(404)


@production.post("/orders")
@packaging.post("/orders")
@authenticated(fresh=True)
def create_order(_session, actor):
    keys = {"recipe_id", "destination_id", "reference", "planned_date", "quantity"}
    values = body(keys, keys)
    recipe = owned(RecipeVersion, typed_id(values["recipe_id"]), actor)
    line = owned(ProcessingLine, recipe.line_id, actor)
    correct_prefix(line)
    permit(actor, module(line), "create", operators(line), line.facility_id)
    dest, warehouse = location_for(actor, typed_id(values["destination_id"]))
    day = business_date(values["planned_date"])
    if warehouse.facility_id != line.facility_id:
        abort(403)
    if not recipe.approved_by or recipe.effective_on > day:
        abort(409)
    row = ProductionOrder(
        organization_id=actor.organization_id,
        line_id=line.id,
        recipe_id=recipe.id,
        destination_id=dest.id,
        reference=text_value(values["reference"], 80),
        planned_date=day,
        planned_quantity=decimal_value(values["quantity"], positive=True),
        created_by=actor.id,
    )
    db.session.add(row)
    flush()
    event(actor, "production.order.create", "production_order", row.id)
    commit()
    return serialized(order_data(row), 201, row)


def order_for(actor, id, lock=False):
    row = owned(ProductionOrder, id, actor, lock)
    line = owned(ProcessingLine, row.line_id, actor)
    correct_prefix(line)
    return row, line


@production.get("/orders/<uuid:id>")
@packaging.get("/orders/<uuid:id>")
@authenticated()
def order_detail(_session, actor, id):
    row, line = order_for(actor, id)
    permit(actor, module(line), "read", READ, line.facility_id)
    return serialized(order_data(row), entity=row)


@production.get("/orders")
@packaging.get("/orders")
@authenticated()
def orders(_session, actor):
    facility = typed_id(request.args.get("facility_id"))
    kind = "packaging" if request.blueprint == "packaging" else "processing"
    permit(actor, "M30" if kind == "packaging" else "M21", "read", READ, facility)
    query = (
        select(ProductionOrder)
        .join(ProcessingLine)
        .where(
            ProductionOrder.organization_id == actor.organization_id,
            ProcessingLine.facility_id == facility,
            ProcessingLine.kind == kind,
        )
    )
    if status := request.args.get("status"):
        query = query.where(ProductionOrder.status == status)
    return serialized([order_data(row) for row in page(query, ProductionOrder)])


@production.post("/orders/<uuid:id>/approve")
@packaging.post("/orders/<uuid:id>/approve")
@authenticated(fresh=True)
def order_approve(_session, actor, id):
    row, line = order_for(actor, id, True)
    permit(
        actor,
        "M30" if line.kind == "packaging" else "M27",
        "approve",
        {"R02", "R01"},
        line.facility_id,
    )
    precondition(row)
    if row.created_by == actor.id:
        abort(403)
    if row.status != "planned":
        abort(409)
    row.status, row.approved_by = "approved", actor.id
    event(actor, "production.order.approve", "production_order", id)
    commit()
    return serialized(order_data(row), entity=row)


def material_for(batch):
    if batch.collection_id:
        return "raw_" + db.session.get(CollectionDraft, batch.collection_id).milk_type
    return str(batch.item_id)


def input_rows(id):
    return db.session.scalars(
        select(StockReservation)
        .join(ProductionInput)
        .where(ProductionInput.order_id == id)
        .order_by(StockReservation.position_id)
        .with_for_update(of=StockReservation)
    ).all()


@production.post("/orders/<uuid:id>/reserve")
@packaging.post("/orders/<uuid:id>/reserve")
@authenticated(fresh=True)
def reserve(_session, actor, id):
    stock_lock(actor)
    row, line = order_for(actor, id, True)
    permit(actor, module(line), "update", operators(line), line.facility_id)
    precondition(row)
    if row.status != "approved":
        abort(409)
    allocations = body({"allocations"}, {"allocations"})["allocations"]
    if not isinstance(allocations, list) or not 1 <= len(allocations) <= 50:
        abort(422)
    requested = {}
    for allocation in allocations:
        if not isinstance(allocation, dict) or allocation.keys() != {"position_id", "quantity"}:
            abort(422)
        pos = typed_id(allocation["position_id"])
        if pos in requested:
            abort(422)
        requested[pos] = decimal_value(allocation["quantity"], positive=True)
    recipe = db.session.get(RecipeVersion, row.recipe_id)
    totals = defaultdict(Decimal)
    for pos, quantity in sorted(requested.items()):
        position, warehouse, batch = position_for(actor, pos)
        if warehouse.facility_id != line.facility_id or not eligible(batch):
            abort(409)
        if quantity > position.on_hand - position.reserved:
            abort(409)
        totals[(material_for(batch), batch_unit(batch))] += quantity
        position.reserved += quantity
        reservation = StockReservation(
            position_id=pos, requested_by=actor.id, quantity=quantity, status="reserved"
        )
        db.session.add(reservation)
        db.session.flush()
        db.session.add(ProductionInput(order_id=id, reservation_id=reservation.id))
    expected = {
        (entry["material"], entry["unit"]): Decimal(entry["quantity"])
        for entry in recipe.ingredients
    }
    if totals.keys() != expected.keys() or any(
        totals[key] * recipe.output_quantity != amount * row.planned_quantity
        for key, amount in expected.items()
    ):
        abort(422, description="Allocations must match the approved recipe and planned quantity")
    row.status = "reserved"
    event(actor, "production.material.reserve", "production_order", id)
    commit()
    return serialized(order_data(row), entity=row)


@production.post("/orders/<uuid:id>/start")
@packaging.post("/orders/<uuid:id>/start")
@authenticated(fresh=True)
def start(_session, actor, id):
    row, line = order_for(actor, id, True)
    permit(actor, module(line), "update", operators(line), line.facility_id)
    precondition(row)
    if row.status != "reserved" or row.planned_date > business_today():
        abort(409)
    row.status, row.operator_id = "in_progress", actor.id
    event(actor, "production.order.start", "production_order", id)
    commit()
    return serialized(order_data(row), entity=row)


@production.post("/orders/<uuid:id>/stages")
@packaging.post("/orders/<uuid:id>/stages")
@authenticated()
def stage(_session, actor, id):
    row, line = order_for(actor, id, True)
    permit(actor, module(line), "update", operators(line), line.facility_id)
    if row.status != "in_progress":
        abort(409)
    keys = {"kind", "reference", "seconds", "evidence"}
    values = body(keys | {"temperature", "amcs_measurement_id"}, keys)
    kinds = (
        ("standardization", "pasteurization", "homogenization", "processing", "cleaning")
        if line.kind == "processing"
        else ("packing", "label_check", "damage", "wastage")
    )
    if (
        values["kind"] not in kinds
        or type(values["seconds"]) is not int
        or not 0 <= values["seconds"] <= 86400
    ):
        abort(422)
    temp = decimal_value(values["temperature"]) if "temperature" in values else None
    measurement = None
    if "amcs_measurement_id" in values:
        if "temperature" in values:
            abort(422)
        measurement = recorded_temperature(
            typed_id(values["amcs_measurement_id"]), line.facility_id
        )
        temp = measurement.normalized_value
    if temp is not None and abs(temp) >= 1000:
        abort(422)
    record = ProductionStage(
        amcs_measurement_id=measurement.id if measurement else None,
        order_id=id,
        kind=values["kind"],
        reference=text_value(values["reference"], 80),
        seconds=values["seconds"],
        temperature=temp,
        evidence=text_value(values["evidence"], 240),
        recorded_by=actor.id,
    )
    db.session.add(record)
    flush()
    event(actor, "production.stage.record", "production_order", id)
    commit()
    return serialized({"id": str(record.id)}, 201)


@production.post("/orders/<uuid:id>/submit")
@packaging.post("/orders/<uuid:id>/submit")
@authenticated(fresh=True)
def submit(_session, actor, id):
    stock_lock(actor)
    row, line = order_for(actor, id, True)
    permit(actor, module(line), "update", operators(line), line.facility_id)
    precondition(row)
    if row.status != "in_progress" or not db.session.scalar(
        select(ProductionStage.id).where(ProductionStage.order_id == id).limit(1)
    ):
        abort(409)
    allowed = {"lot_code", "output_quantity", "loss_quantity", "manufactured_on", "expires_on", "byproducts"}
    required = {"lot_code", "output_quantity", "loss_quantity", "manufactured_on", "expires_on"}
    if line.kind == "packaging":
        allowed |= {"package_amount", "package_count", "label_reference"}
        required |= {"package_amount", "package_count", "label_reference"}
    values = body(allowed, required)
    output = decimal_value(values["output_quantity"], positive=True)
    if line.kind == "packaging":
        count = values["package_count"]
        size = decimal_value(values["package_amount"], positive=True)
        if type(count) is not int or not 1 <= count <= 2147483647 or size * count != output:
            abort(422, description="Package count and size must equal the output quantity")
        row.package_count, row.package_amount = count, size
        row.label_reference = text_value(values["label_reference"], 120)
    loss = decimal_value(values["loss_quantity"])
    made = business_date(values["manufactured_on"])
    expiry = business_date(values["expires_on"])
    if loss < 0 or not made <= business_today() <= expiry:
        abort(422)
    byproducts = values.get("byproducts", [])
    if line.kind != "processing" and byproducts:
        abort(422, description="Byproducts are supported only for processing orders")
    if not isinstance(byproducts, list) or len(byproducts) > 25:
        abort(422)
    product = owned(StockItem, db.session.get(RecipeVersion, row.recipe_id).product_id, actor)
    code = text_value(values["lot_code"], 80)
    matches = db.session.scalar(
        select(SourceBatch.id)
        .where(SourceBatch.item_id == product.id, SourceBatch.lot_code == code)
        .limit(1)
    )
    if matches:
        abort(409)
    normalized_byproducts = []
    byproduct_total = Decimal(0)
    byproduct_item_ids = set()
    byproduct_lots = set()
    for entry in byproducts:
        if not isinstance(entry, dict) or entry.keys() != {
            "item_id", "lot_code", "quantity", "manufactured_on", "expires_on", "destination_id"
        }:
            abort(422)
        item = owned(StockItem, typed_id(entry["item_id"]), actor)
        if item.kind not in ("finished", "consumable"):
            abort(422)
        quantity = decimal_value(entry["quantity"], positive=True)
        made = business_date(entry["manufactured_on"])
        expires = business_date(entry["expires_on"])
        if not made <= business_today() <= expires:
            abort(422)
        lot = text_value(entry["lot_code"], 80)
        destination, warehouse = location_for(actor, typed_id(entry["destination_id"]))
        if warehouse.facility_id != line.facility_id:
            abort(403)
        if item_unit(item) != item_unit(product):
            abort(422)
        if item.id in byproduct_item_ids:
            abort(422)
        if lot in byproduct_lots:
            abort(422)
        if db.session.scalar(
            select(SourceBatch.id).where(SourceBatch.item_id == item.id, SourceBatch.lot_code == lot).limit(1)
        ):
            abort(409)
        byproduct_item_ids.add(item.id)
        byproduct_lots.add(lot)
        byproduct_total += quantity
        normalized_byproducts.append({
            "item": item,
            "lot": lot,
            "quantity": quantity,
            "made": made,
            "expires": expires,
            "destination": destination,
        })
    dest, warehouse = location_for(actor, row.destination_id)
    if warehouse.facility_id != line.facility_id:
        abort(403)
    child = SourceBatch(
        item_id=product.id, lot_code=code, manufactured_on=made, expires_on=expiry, state="held"
    )
    db.session.add(child)
    db.session.flush()
    conserved = Decimal(0)
    lineage = defaultdict(Decimal)
    for reservation in input_rows(id):
        position, source, batch = position_for(actor, reservation.position_id)
        if (
            source.facility_id != line.facility_id
            or not eligible(batch)
            or reservation.status != "reserved"
            or position.reserved < reservation.quantity
        ):
            abort(409)
        unit = batch_unit(batch)
        ingredient = db.session.get(StockItem, batch.item_id) if batch.item_id else None
        packaging_material = (
            line.kind == "packaging" and ingredient and ingredient.kind == "packaging"
        )
        if not packaging_material:
            if unit != item_unit(product) or (
                line.kind == "packaging" and (not ingredient or ingredient.kind != "finished")
            ):
                abort(422)
            conserved += reservation.quantity
            if line.kind == "packaging" and (batch.expires_on is None or expiry > batch.expires_on):
                abort(422, description="Packaging cannot extend the product expiry")
        position.reserved -= reservation.quantity
        reservation.status = "issued"
        move(position, batch, reservation.quantity, "out", str(id))
        lineage[(batch.id, unit, "packaging" if packaging_material else "consumption")] += (
            reservation.quantity
        )
    if conserved != output + loss + byproduct_total:
        abort(422, description="Actual inputs must equal output plus byproducts plus recorded loss")
    for (parent, unit, kind), quantity in lineage.items():
        db.session.add(
            BatchLineage(
                parent_id=parent, child_id=child.id, kind=kind, quantity=quantity, unit=unit
            )
        )
    credit(dest.id, child, output, str(id))
    db.session.add(
        ProductionOutput(
            order_id=row.id,
            output_batch_id=child.id,
            kind="main",
            quantity=output,
            unit=item_unit(product),
        )
    )
    for byproduct in normalized_byproducts:
        byproduct_batch = SourceBatch(
            item_id=byproduct["item"].id,
            lot_code=byproduct["lot"],
            manufactured_on=byproduct["made"],
            expires_on=byproduct["expires"],
            state="held",
        )
        db.session.add(byproduct_batch)
        db.session.flush()
        for (parent, unit, kind), consumed in lineage.items():
            db.session.add(
                BatchLineage(
                    parent_id=parent,
                    child_id=byproduct_batch.id,
                    kind="byproduct",
                    quantity=consumed,
                    unit=unit,
                )
            )
        credit(byproduct["destination"].id, byproduct_batch, byproduct["quantity"], str(id))
        db.session.add(
            ProductionOutput(
                order_id=row.id,
                output_batch_id=byproduct_batch.id,
                kind="byproduct",
                quantity=byproduct["quantity"],
                unit=item_unit(byproduct["item"]),
            )
        )
    row.output_batch_id, row.actual_quantity, row.loss_quantity, row.status = (
        child.id,
        output,
        loss,
        "quality_review",
    )
    row.operator_id = actor.id
    outbox(actor, "production.quality.request", row.id, {"batch_id": str(child.id)})
    event(actor, "production.output.submit", "production_order", id)
    commit()
    return serialized(order_data(row), entity=row)


@processing.post("/quality-authorities")
@authenticated(fresh=True)
def grant_quality(_session, actor):
    keys = {"account_id", "facility_id", "laboratory_id", "action", "evidence", "expires_at"}
    values = body(keys, keys)
    facility = typed_id(values["facility_id"])
    permit(actor, "M21", "manage", {"R01"}, facility)
    lab = facility_for(actor, typed_id(values["laboratory_id"]))
    reviewer = db.session.get(Account, typed_id(values["account_id"]))
    guard = policy()
    expiry = timestamp(values["expires_at"])
    if (
        not reviewer
        or not reviewer.active
        or reviewer.organization_id != actor.organization_id
        or reviewer.role_code != "R05"
        or not guard.assigned(reviewer.id, "L08", lab.id)
        or not guard.assigned(reviewer.id, "L07", facility)
    ):
        abort(403)
    if (
        values["action"] not in ("quality.batch.release", "traceability.batch.release")
        or expiry <= now()
    ):
        abort(422)
    authority = QualityAuthority(
        account_id=reviewer.id,
        facility_id=facility,
        laboratory_id=lab.id,
        action=values["action"],
        evidence=text_value(values["evidence"], 240),
        expires_at=expiry,
        issued_by=actor.id,
    )
    db.session.add(authority)
    flush()
    event(actor, "production.quality.authority", "quality_authority", authority.id)
    commit()
    return serialized({"id": str(authority.id)}, 201)


def qualified(actor, facility, action):
    permit(actor, "M26", "approve", {"R05"}, facility)
    authority = db.session.scalar(
        select(QualityAuthority).where(
            QualityAuthority.account_id == actor.id,
            QualityAuthority.facility_id == facility,
            QualityAuthority.action == action,
            QualityAuthority.expires_at > now(),
        )
    )
    if not authority or not policy().assigned(actor.id, "L08", authority.laboratory_id):
        abort(403)


@production.post("/orders/<uuid:id>/review")
@packaging.post("/orders/<uuid:id>/review")
@authenticated(fresh=True)
def review(_session, actor, id):
    row, line = order_for(actor, id, True)
    qualified(actor, line.facility_id, "quality.batch.release")
    precondition(row)
    if actor.id in (row.created_by, row.operator_id):
        abort(403)
    if row.status != "quality_review":
        abort(409)
    values = body({"decision", "evidence"}, {"decision", "evidence"})
    if values["decision"] not in ("release", "hold"):
        abort(422)
    release = values["decision"] == "release"
    db.session.add(
        ProductionReview(
            order_id=id,
            reviewed_by=actor.id,
            released=release,
            evidence=text_value(values["evidence"], 240),
        )
    )
    row.status = "released" if release else "held"
    event(
        actor, "quality.batch.release" if release else "quality.batch.hold", "production_order", id
    )
    commit()
    return serialized(order_data(row), entity=row)


@production.post("/orders/<uuid:id>/complete")
@packaging.post("/orders/<uuid:id>/complete")
@authenticated(fresh=True)
def complete(_session, actor, id):
    stock_lock(actor)
    row, line = order_for(actor, id, True)
    permit(
        actor,
        module(line),
        "post" if line.kind == "packaging" else "update",
        operators(line),
        line.facility_id,
    )
    precondition(row)
    if row.status != "released":
        abort(409)
    batch = db.session.scalar(
        select(SourceBatch).where(SourceBatch.id == row.output_batch_id).with_for_update()
    )
    if (
        batch.state != "held"
        or batch.expires_on < business_today()
        or db.session.scalar(
            select(RecallAffected.id).where(RecallAffected.batch_id == batch.id).limit(1)
        )
    ):
        abort(409)
    # A recalled input must invalidate a pending output even if the incident predates output creation.
    if db.session.scalar(
        select(BatchLineage.id)
        .join(RecallAffected, RecallAffected.batch_id == BatchLineage.parent_id)
        .where(BatchLineage.child_id == batch.id)
        .limit(1)
    ):
        abort(409)
    batch.state, row.status = "released", "completed"
    outbox(actor, "production.batch.completed", row.id, {"batch_id": str(batch.id)})
    event(actor, "production.batch.complete", "production_order", id)
    commit()
    return serialized(order_data(row), entity=row)
