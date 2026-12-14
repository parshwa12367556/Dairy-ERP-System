from decimal import Decimal
from uuid import uuid4

from flask import Blueprint, abort
from sqlalchemy import func, select

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.manufacturing_common import commit, outbox, permit, stock_lock
from app.api.milk_common import decimal_value, event, serialized
from app.api.production import qualified
from app.api.supply_common import owned, page
from app.api.transport import batch_organization
from app.core.auth_lifecycle import authenticated
from app.extensions import db
from app.modules.chilling import Facility
from app.modules.collections import CollectionDraft
from app.modules.distribution import SalesAllocation, SalesOrder
from app.modules.intake_ledger import SourceBatch
from app.modules.manufacturing import BatchLineage, RecallAffected, RecallIncident, TankReceipt
from app.modules.supply import StockPosition, StockReservation, StorageLocation, Warehouse
from app.modules.transport import TransportTrip

traceability = Blueprint("traceability", __name__, url_prefix="/api/v1/traceability")
recalls = Blueprint("recalls", __name__, url_prefix="/api/v1/recalls")


def batch_for(actor, id):
    batch = db.session.get(SourceBatch, id)
    if not batch or batch_organization(batch) != actor.organization_id:
        abort(404)
    return batch


def facility_ids(batch):
    ids = set(
        db.session.scalars(
            select(Warehouse.facility_id)
            .join(StorageLocation)
            .join(StockPosition)
            .where(StockPosition.batch_id == batch.id)
        )
    )
    if not ids and batch.collection_id:
        collection = db.session.get(CollectionDraft, batch.collection_id)
        ids.update(
            db.session.scalars(
                select(Facility.id).where(
                    Facility.branch_id == collection.branch_id, Facility.active.is_(True)
                )
            )
        )
    return ids


def authorize_batch(actor, batch, action, roles):
    facilities = facility_ids(batch)
    if not facilities:
        abort(409, description="Batch has no facility provenance")
    for facility in sorted(facilities):
        permit(actor, "M26", action, roles, facility)
    return facilities


def graph(root, direction):
    start, end = (
        (BatchLineage.parent_id, BatchLineage.child_id)
        if direction == "forward"
        else (BatchLineage.child_id, BatchLineage.parent_id)
    )
    walk = (
        select(SourceBatch.id.label("batch_id")).where(SourceBatch.id == root).cte(recursive=True)
    )
    walk = walk.union(select(end).join(walk, start == walk.c.batch_id))
    found = set(db.session.scalars(select(walk.c.batch_id).limit(1001)))
    if len(found) > 1000:
        abort(409, description="Graph exceeds the synchronous review limit")
    return found


def distributed_batches(ids):
    return (
        select(SalesOrder, StockPosition.batch_id, StockReservation.quantity)
        .join(SalesAllocation, SalesAllocation.order_id == SalesOrder.id)
        .join(StockReservation, StockReservation.id == SalesAllocation.reservation_id)
        .join(StockPosition, StockPosition.id == StockReservation.position_id)
        .where(
            StockPosition.batch_id.in_(ids),
            StockReservation.status == "issued",
            SalesOrder.status.in_(("sent", "confirmed", "failed", "skipped")),
        )
    )


@traceability.get("/batches/<uuid:id>/<any(forward,backward):direction>")
@authenticated()
def trace(_session, actor, id, direction):
    batch = batch_for(actor, id)
    authorize_batch(actor, batch, "read", {"R01"})
    ids = graph(id, direction)
    links = db.session.scalars(
        select(BatchLineage)
        .where(BatchLineage.parent_id.in_(ids), BatchLineage.child_id.in_(ids))
        .order_by(BatchLineage.created_at, BatchLineage.id)
        .limit(1001)
    ).all()
    if len(links) > 1000:
        abort(409)
    batches = db.session.scalars(
        select(SourceBatch).where(SourceBatch.id.in_(ids)).order_by(SourceBatch.id)
    )
    trips = db.session.scalars(
        select(TransportTrip)
        .where(
            TransportTrip.organization_id == actor.organization_id,
            TransportTrip.source_batch_id.in_(ids),
        )
        .order_by(TransportTrip.created_at)
        .limit(1000)
    )
    receipts = db.session.scalars(
        select(TankReceipt)
        .where(TankReceipt.batch_id.in_(ids))
        .order_by(TankReceipt.created_at, TankReceipt.id)
        .limit(1000)
    )
    positions = db.session.scalars(
        select(StockPosition)
        .where(StockPosition.batch_id.in_(ids))
        .order_by(StockPosition.id)
        .limit(1000)
    )
    shipments = db.session.execute(
        distributed_batches(ids)
        .where(SalesOrder.organization_id == actor.organization_id)
        .order_by(SalesOrder.id)
        .limit(1000)
    )
    return serialized(
        {
            "root_id": str(id),
            "direction": direction,
            "batches": [
                {
                    "id": str(row.id),
                    "lot_code": row.lot_code,
                    "state": row.state,
                    "collection_id": str(row.collection_id) if row.collection_id else None,
                    "farmer_id": str(db.session.get(CollectionDraft, row.collection_id).farmer_id)
                    if row.collection_id
                    else None,
                    "supplier_id": str(row.supplier_id) if row.supplier_id else None,
                }
                for row in batches
            ],
            "links": [
                {
                    "parent_id": str(row.parent_id),
                    "child_id": str(row.child_id),
                    "quantity": str(row.quantity),
                    "unit": row.unit,
                    "kind": row.kind,
                }
                for row in links
            ],
            "tank_receipts": [
                {
                    "id": str(row.id),
                    "tank_id": str(row.tank_id),
                    "batch_id": str(row.batch_id),
                    "trip_id": str(row.trip_id) if row.trip_id else None,
                    "quantity": str(row.quantity),
                }
                for row in receipts
            ],
            "positions": [
                {
                    "id": str(row.id),
                    "location_id": str(row.location_id),
                    "batch_id": str(row.batch_id),
                    "on_hand": str(row.on_hand),
                    "reserved": str(row.reserved),
                }
                for row in positions
            ],
            "shipments": [
                {
                    "order_id": str(order.id),
                    "customer_id": str(order.customer_id),
                    "subscription_id": str(order.subscription_id)
                    if order.subscription_id
                    else None,
                    "batch_id": str(batch_id),
                    "quantity": str(quantity),
                    "status": order.status,
                }
                for order, batch_id, quantity in shipments
            ],
            "trips": [
                {
                    "id": str(trip.id),
                    "batch_id": str(trip.source_batch_id),
                    "status": trip.status,
                    "origin_id": str(trip.origin_location_id),
                    "destination_id": str(trip.destination_location_id)
                    if trip.destination_location_id
                    else None,
                }
                for trip in trips
            ],
        }
    )


@recalls.post("")
@authenticated(fresh=True)
def initiate(_session, actor):
    stock_lock(actor)
    values = body({"batch_id", "reason"}, {"batch_id", "reason"})
    root = batch_for(actor, typed_id(values["batch_id"]))
    authorize_batch(actor, root, "create", {"R01", "R02", "R05"})
    ids = graph(root.id, "forward")
    batches = db.session.scalars(
        select(SourceBatch)
        .where(SourceBatch.id.in_(ids))
        .order_by(SourceBatch.id)
        .with_for_update()
    ).all()
    active = db.session.scalar(
        select(RecallAffected.id)
        .join(RecallIncident)
        .where(RecallAffected.batch_id.in_(ids), RecallIncident.closed_by.is_(None))
        .limit(1)
    )
    if active:
        abort(409, description="An existing open recall already affects this inventory")
    incident = RecallIncident(
        organization_id=actor.organization_id,
        root_id=root.id,
        reason=text_value(values["reason"], 240),
        opened_by=actor.id,
    )
    db.session.add(incident)
    db.session.flush()
    shipped = {}
    for shipment, batch_id, quantity in db.session.execute(
        distributed_batches(ids).where(SalesOrder.organization_id == actor.organization_id)
    ):
        shipped[batch_id] = shipped.get(batch_id, Decimal(0)) + quantity
        outbox(
            actor,
            "traceability.recall.shipment",
            uuid4(),
            {
                "recall_id": str(incident.id),
                "customer_id": str(shipment.customer_id),
                "order_id": str(shipment.id),
                "batch_id": str(batch_id),
                "quantity": str(quantity),
            },
        )
    for batch in batches:
        batch_for(actor, batch.id)
        if batch.state == "released":
            batch.state = "held"
        on_hand = db.session.scalar(
            select(func.coalesce(func.sum(StockPosition.on_hand), 0)).where(
                StockPosition.batch_id == batch.id
            )
        )
        in_transit = db.session.scalar(
            select(func.coalesce(func.sum(TransportTrip.loaded_quantity), 0)).where(
                TransportTrip.source_batch_id == batch.id,
                TransportTrip.status == "in_transit",
            )
        )
        db.session.add(
            RecallAffected(
                incident_id=incident.id,
                batch_id=batch.id,
                quantity=on_hand + in_transit + shipped.get(batch.id, Decimal(0)),
            )
        )
    outbox(
        actor,
        "traceability.recall.opened",
        incident.id,
        {"root_id": str(root.id), "affected_count": len(ids)},
    )
    event(actor, "traceability.recall.open", "recall_incident", incident.id)
    commit()
    return serialized(
        {"id": str(incident.id), "affected_count": len(ids), "version": incident.version},
        201,
        incident,
    )


@recalls.get("/<uuid:id>")
@authenticated()
def detail(_session, actor, id):
    incident = owned(RecallIncident, id, actor)
    authorize_batch(actor, batch_for(actor, incident.root_id), "read", {"R01", "R02", "R05"})
    rows = page(select(RecallAffected).where(RecallAffected.incident_id == id), RecallAffected)
    return serialized(
        {
            "id": str(id),
            "root_id": str(incident.root_id),
            "reason": incident.reason,
            "closed": incident.closed_by is not None,
            "version": incident.version,
            "affected": [
                {
                    "id": str(row.id),
                    "batch_id": str(row.batch_id),
                    "quantity": str(row.quantity),
                    "recovered": str(row.recovered),
                    "outstanding": str(row.quantity - row.recovered),
                }
                for row in rows
            ],
        },
        entity=incident,
    )


@recalls.post("/<uuid:id>/reconcile")
@authenticated(fresh=True)
def reconcile(_session, actor, id):
    incident = owned(RecallIncident, id, actor, lock=True)
    authorize_batch(actor, batch_for(actor, incident.root_id), "update", {"R01"})
    precondition(incident)
    if incident.closed_by:
        abort(409)
    keys = {"affected_id", "recovered", "evidence"}
    values = body(keys, keys)
    row = db.session.get(RecallAffected, typed_id(values["affected_id"]))
    if not row or row.incident_id != id:
        abort(404)
    recovered = decimal_value(values["recovered"])
    if not Decimal(0) <= row.recovered <= recovered <= row.quantity:
        abort(422)
    row.recovered = recovered
    row.evidence = text_value(values["evidence"], 240)
    incident.version += 1
    event(actor, "traceability.recall.reconcile", "recall_affected_batch", row.id)
    commit()
    return serialized(
        {"id": str(row.id), "outstanding": str(row.quantity - row.recovered)}, entity=incident
    )


@recalls.post("/<uuid:id>/close")
@authenticated(fresh=True)
def close(_session, actor, id):
    incident = owned(RecallIncident, id, actor, lock=True)
    precondition(incident)
    if incident.closed_by or incident.opened_by == actor.id:
        abort(403)
    keys = {"evidence"}
    values = body(keys, keys)
    affected = db.session.scalars(
        select(RecallAffected).where(RecallAffected.incident_id == id)
    ).all()
    facilities = set()
    for row in affected:
        facilities.update(facility_ids(batch_for(actor, row.batch_id)))
    if not facilities:
        abort(409)
    for facility in sorted(facilities):
        qualified(actor, facility, "traceability.batch.release")
    if any(
        row.recovered != row.quantity or (row.quantity and not row.evidence) for row in affected
    ):
        abort(409, description="Affected quantities are still outstanding")
    incident.closed_by = actor.id
    incident.closure_evidence = text_value(values["evidence"], 240)
    event(actor, "traceability.recall.close", "recall_incident", id)
    commit()
    return serialized({"id": str(id), "closed": True, "quarantine_retained": True}, entity=incident)
