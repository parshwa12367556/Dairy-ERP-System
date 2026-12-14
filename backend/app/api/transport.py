from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, g, jsonify
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.core.auth_lifecycle import audit, authenticated, now
from app.core.directory_policy import policy
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.branches import Branch
from app.modules.chilling import Facility
from app.modules.collections import CollectionDraft
from app.modules.intake_ledger import RawMilkMovement, SourceBatch
from app.modules.supply import StockItem, StockPosition, StorageLocation, Warehouse
from app.modules.transport import (
    TransportDriver,
    TransportRoute,
    TransportTrip,
    TransportVehicle,
)

transport = Blueprint("transport", __name__, url_prefix="/api/v1/transport")


def response(data, code=200, entity=None):
    output = jsonify(data=data, request_id=g.request_id)
    if entity is not None:
        output.set_etag(str(entity.version))
    return output, code


def require_transport(actor, category):
    if category not in policy().grants.get((actor.role_code, "M16"), ()):
        abort(403)


def decimal_value(value, positive=False):
    if not isinstance(value, str):
        abort(422)
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        abort(422)
    if not amount.is_finite() or positive and amount <= 0:
        abort(422)
    return amount


def record(actor, action, kind, resource_id):
    audit(actor.id, actor.id, action, resource_type=kind, resource_id=resource_id)


def facility_assigned(actor, facility_id):
    if actor.role_code == "R01":
        return True
    return bool(db.session.scalar(
        select(ScopeAssignment.id).where(
            ScopeAssignment.account_id == actor.id,
            ScopeAssignment.scope_code == "L07",
            ScopeAssignment.resource_id == facility_id,
            ScopeAssignment.revoked_at.is_(None),
        )
    ))


def require_route_scope(actor, route):
    if route.organization_id != actor.organization_id:
        abort(404)
    facilities = set(
        db.session.scalars(
            select(Facility.id)
            .join(Branch, Branch.id == Facility.branch_id)
            .where(
                Facility.id.in_((route.origin_facility_id, route.destination_facility_id)),
                Facility.active.is_(True),
                Branch.organization_id == actor.organization_id,
            )
        )
    )
    if facilities != {route.origin_facility_id, route.destination_facility_id}:
        abort(404)
    if not facility_assigned(actor, route.origin_facility_id) or not facility_assigned(
        actor, route.destination_facility_id
    ):
        abort(403)


def require_trip_scope(actor, trip):
    route = db.session.get(TransportRoute, trip.route_id)
    if not route:
        abort(404)
    require_route_scope(actor, route)
    origin = db.session.get(StorageLocation, trip.origin_location_id)
    if not origin:
        abort(404)
    origin_warehouse = db.session.get(Warehouse, origin.warehouse_id)
    if origin_warehouse.facility_id != route.origin_facility_id:
        abort(409, description="Trip origin does not match the delivery route")
    if trip.destination_location_id:
        destination = db.session.get(StorageLocation, trip.destination_location_id)
        if not destination:
            abort(404)
        destination_warehouse = db.session.get(Warehouse, destination.warehouse_id)
        if destination_warehouse.facility_id != route.destination_facility_id:
            abort(409, description="Trip destination does not match the delivery route")


def batch_organization(batch):
    if batch.item_id:
        item = db.session.get(StockItem, batch.item_id)
        return item.organization_id if item else None
    collection = db.session.get(CollectionDraft, batch.collection_id)
    return collection.organization_id if collection else None


@transport.get("/vehicles")
@authenticated()
def vehicle_list(_session, actor):
    require_transport(actor, "read")
    rows = db.session.scalars(select(TransportVehicle).where(TransportVehicle.organization_id == actor.organization_id).limit(100))
    return response([{"id": str(row.id), "registration": row.registration, "capacity": str(row.capacity), "status": row.status, "version": row.version} for row in rows])


@transport.get("/trips")
@authenticated()
def trip_list(_session, actor):
    require_transport(actor, "read")
    rows = db.session.scalars(
        select(TransportTrip)
        .where(TransportTrip.organization_id == actor.organization_id)
        .order_by(TransportTrip.created_at.desc())
        .limit(100)
    )
    return response([{
        "id": str(row.id),
        "reference": row.reference,
        "status": row.status,
        "loaded_quantity": str(row.loaded_quantity),
        "received_quantity": str(row.received_quantity),
        "discrepancy_quantity": str(row.discrepancy_quantity),
        "source_batch_id": str(row.source_batch_id),
        "vehicle_id": str(row.vehicle_id),
        "destination_location_id": str(row.destination_location_id) if row.destination_location_id else None,
        "fuel_expense_reference": row.fuel_expense_reference,
        "maintenance_reference": row.maintenance_reference,
    } for row in rows])


@transport.post("/vehicles")
@authenticated(fresh=True)
def vehicle_create(_session, actor):
    require_transport(actor, "create")
    values = body({"registration", "capacity"}, {"registration", "capacity"})
    row = TransportVehicle(
        organization_id=actor.organization_id,
        registration=text_value(values["registration"], 24),
        capacity=decimal_value(values["capacity"]),
    )
    if row.capacity < 0:
        abort(422)
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "transport.vehicle.create", "transport_vehicle", row.id)
    db.session.commit()
    return response({"id": str(row.id), "registration": row.registration, "capacity": str(row.capacity)}, 201, row)


@transport.post("/drivers")
@authenticated(fresh=True)
def driver_create(_session, actor):
    require_transport(actor, "create")
    values = body({"name", "phone", "license_number"}, {"name", "phone", "license_number"})
    row = TransportDriver(
        organization_id=actor.organization_id,
        name=text_value(values["name"], 160),
        phone=text_value(values["phone"], 24),
        license_number=text_value(values["license_number"], 40),
        active=True,
    )
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "transport.driver.create", "transport_driver", row.id)
    db.session.commit()
    return response({"id": str(row.id), "name": row.name, "license_number": row.license_number}, 201)


@transport.post("/routes")
@authenticated(fresh=True)
def route_create(_session, actor):
    require_transport(actor, "create")
    values = body(
        {"code", "name", "origin_facility_id", "destination_facility_id"},
        {"code", "name", "origin_facility_id", "destination_facility_id"},
    )
    row = TransportRoute(
        organization_id=actor.organization_id,
        code=text_value(values["code"], 32),
        name=text_value(values["name"], 160),
        origin_facility_id=typed_id(values["origin_facility_id"]),
        destination_facility_id=typed_id(values["destination_facility_id"]),
    )
    require_route_scope(actor, row)
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "transport.route.create", "transport_route", row.id)
    db.session.commit()
    return response({"id": str(row.id), "code": row.code, "name": row.name}, 201)


@transport.post("/trips")
@authenticated(fresh=True)
def trip_create(_session, actor):
    require_transport(actor, "create")
    values = body(
        {"reference", "vehicle_id", "driver_id", "route_id", "source_batch_id", "origin_location_id", "destination_location_id", "loaded_quantity"},
        {"reference", "vehicle_id", "driver_id", "route_id", "source_batch_id", "origin_location_id", "loaded_quantity"},
    )
    vehicle = db.session.get(TransportVehicle, typed_id(values["vehicle_id"]))
    driver = db.session.get(TransportDriver, typed_id(values["driver_id"]))
    route = db.session.get(TransportRoute, typed_id(values["route_id"]))
    batch = db.session.get(SourceBatch, typed_id(values["source_batch_id"]))
    origin = db.session.get(StorageLocation, typed_id(values["origin_location_id"]))
    if not vehicle or vehicle.organization_id != actor.organization_id or vehicle.status != "active":
        abort(404)
    if not driver or driver.organization_id != actor.organization_id or not driver.active:
        abort(404)
    if not route:
        abort(404)
    require_route_scope(actor, route)
    if (
        not batch
        or batch_organization(batch) != actor.organization_id
        or batch.state != "released"
        or batch.expires_on is not None
        and batch.expires_on < date.today()
    ):
        abort(409)
    if not origin:
        abort(404)
    origin_warehouse = db.session.get(Warehouse, origin.warehouse_id)
    if origin_warehouse.organization_id != actor.organization_id:
        abort(403)
    if origin_warehouse.facility_id != route.origin_facility_id:
        abort(409, description="Trip origin does not match the delivery route")
    destination = None
    if values.get("destination_location_id"):
        destination = db.session.get(StorageLocation, typed_id(values["destination_location_id"]))
        if not destination:
            abort(404)
        destination_warehouse = db.session.get(Warehouse, destination.warehouse_id)
        if destination_warehouse.organization_id != actor.organization_id:
            abort(403)
        if destination_warehouse.facility_id != route.destination_facility_id:
            abort(409, description="Trip destination does not match the delivery route")
    loaded = decimal_value(values["loaded_quantity"], positive=True)
    if loaded > vehicle.capacity:
        abort(409, description="Loaded quantity exceeds tanker capacity")
    position = db.session.scalar(
        select(StockPosition).where(
            StockPosition.location_id == origin.id,
            StockPosition.batch_id == batch.id,
        ).with_for_update()
    )
    if not position or loaded > position.on_hand - position.reserved:
        abort(409, description="Insufficient eligible stock")
    trip = TransportTrip(
        organization_id=actor.organization_id,
        reference=text_value(values["reference"], 80),
        vehicle_id=vehicle.id,
        driver_id=driver.id,
        route_id=route.id,
        source_batch_id=batch.id,
        origin_location_id=origin.id,
        destination_location_id=destination.id if destination else None,
        loaded_quantity=loaded,
        received_quantity=Decimal(0),
        discrepancy_quantity=Decimal(0),
        status="scheduled",
    )
    db.session.add(trip)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    record(actor, "transport.trip.schedule", "transport_trip", trip.id)
    db.session.commit()
    return response({"id": str(trip.id), "reference": trip.reference, "status": trip.status}, 201, trip)


@transport.post("/trips/<uuid:id>/dispatch")
@authenticated(fresh=True)
def trip_dispatch(_session, actor, id):
    require_transport(actor, "update")
    trip = db.session.scalar(select(TransportTrip).where(TransportTrip.id == id, TransportTrip.organization_id == actor.organization_id).with_for_update())
    if not trip:
        abort(404)
    precondition(trip)
    require_trip_scope(actor, trip)
    if trip.status != "scheduled":
        abort(409)
    batch = db.session.get(SourceBatch, trip.source_batch_id)
    if (
        not batch
        or batch_organization(batch) != actor.organization_id
        or batch.state != "released"
        or batch.expires_on is not None
        and batch.expires_on < date.today()
    ):
        abort(409, description="Batch is unavailable for dispatch")
    position = db.session.scalar(
        select(StockPosition).where(
            StockPosition.location_id == trip.origin_location_id,
            StockPosition.batch_id == trip.source_batch_id,
        ).with_for_update()
    )
    if not position or trip.loaded_quantity > position.on_hand - position.reserved:
        abort(409, description="Insufficient stock for dispatch")
    position.on_hand -= trip.loaded_quantity
    trip.status = "in_transit"
    trip.departed_at = now()
    db.session.add(RawMilkMovement(
        batch_id=trip.source_batch_id,
        position_id=position.id,
        direction="out",
        reference=trip.reference,
        quantity=trip.loaded_quantity,
        unit="L",
    ))
    record(actor, "transport.trip.dispatch", "transport_trip", trip.id)
    db.session.commit()
    return response({"id": str(trip.id), "status": trip.status}, entity=trip)


@transport.post("/trips/<uuid:id>/receive")
@authenticated(fresh=True)
def trip_receive(_session, actor, id):
    require_transport(actor, "update")
    trip = db.session.scalar(select(TransportTrip).where(TransportTrip.id == id, TransportTrip.organization_id == actor.organization_id).with_for_update())
    if not trip:
        abort(404)
    precondition(trip)
    require_trip_scope(actor, trip)
    if trip.status != "in_transit" or not trip.destination_location_id:
        abort(409)
    values = body({"received_quantity", "loss_quantity"}, {"received_quantity", "loss_quantity"})
    received = decimal_value(values["received_quantity"])
    loss = decimal_value(values["loss_quantity"])
    if received < 0 or loss < 0:
        abort(422)
    reconciled = received + loss
    if reconciled != trip.loaded_quantity:
        abort(422, description="Received quantity plus loss must equal loaded quantity")
    position = db.session.scalar(
        select(StockPosition).where(
            StockPosition.location_id == trip.destination_location_id,
            StockPosition.batch_id == trip.source_batch_id,
        ).with_for_update()
    )
    if position is None:
        position = StockPosition(
            location_id=trip.destination_location_id,
            batch_id=trip.source_batch_id,
            on_hand=received,
            reserved=Decimal(0),
        )
        db.session.add(position)
        db.session.flush()
    else:
        position.on_hand += received
    trip.received_quantity = received
    trip.discrepancy_quantity = loss
    trip.status = "received"
    trip.arrived_at = now()
    if received > 0:
        db.session.add(RawMilkMovement(
        batch_id=trip.source_batch_id,
        position_id=position.id,
        direction="in",
        reference=trip.reference,
        quantity=received,
        unit="L",
    ))
    record(actor, "transport.trip.receive", "transport_trip", trip.id)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description="Destination stock rejected this receipt")
    return response({
        "id": str(trip.id),
        "status": trip.status,
        "received_quantity": str(received),
        "discrepancy_quantity": str(loss),
    }, entity=trip)


@transport.patch("/trips/<uuid:id>/references")
@authenticated(fresh=True)
def trip_references(_session, actor, id):
    require_transport(actor, "update")
    trip = db.session.scalar(
        select(TransportTrip).where(
            TransportTrip.id == id,
            TransportTrip.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not trip:
        abort(404)
    precondition(trip)
    require_trip_scope(actor, trip)
    values = body({"fuel_expense_reference", "maintenance_reference"})
    if "fuel_expense_reference" in values:
        trip.fuel_expense_reference = text_value(values["fuel_expense_reference"], 80)
    if "maintenance_reference" in values:
        trip.maintenance_reference = text_value(values["maintenance_reference"], 80)
    record(actor, "transport.trip.references", "transport_trip", trip.id)
    db.session.commit()
    return response({
        "id": str(trip.id),
        "fuel_expense_reference": trip.fuel_expense_reference,
        "maintenance_reference": trip.maintenance_reference,
    }, entity=trip)


@transport.post("/trips/<uuid:id>/close")
@authenticated(fresh=True)
def trip_close(_session, actor, id):
    require_transport(actor, "update")
    trip = db.session.scalar(select(TransportTrip).where(TransportTrip.id == id, TransportTrip.organization_id == actor.organization_id).with_for_update())
    if not trip:
        abort(404)
    precondition(trip)
    require_trip_scope(actor, trip)
    if trip.status != "received":
        abort(409)
    trip.status = "closed"
    record(actor, "transport.trip.close", "transport_trip", trip.id)
    db.session.commit()
    return response({"id": str(trip.id), "status": trip.status}, entity=trip)
