import hashlib
import json
from functools import wraps

from flask import abort, current_app, request
from sqlalchemy import select, text

from app.api.directory_validation import typed_id
from app.api.milk_common import event, serialized
from app.core.directory_policy import policy
from app.core.directory_seed import SEED_CODE
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.branches import Organization
from app.platform.models import IdempotencyRecord


def synthetic(actor):
    if not current_app.config["SUPPLY_DEV_ENABLED"]:
        abort(404)
    org = db.session.get(Organization, actor.organization_id)
    if not org or (org.code != SEED_CODE and
                   not (current_app.testing and org.code.startswith("SMB-MILK-TEST-"))):
        abort(404)


def has(actor, module, action, roles):
    return actor.role_code in roles and action in policy().grants.get((actor.role_code, module), ())


def authorize(actor, module, action, roles, scope="L02", target=None):
    synthetic(actor)
    resource = target if target is not None else actor.organization_id
    if not has(actor, module, action, roles) or not policy().assigned(actor.id, scope, resource):
        abort(403)


def assignments(actor, scope):
    return select(ScopeAssignment.resource_id).where(
        ScopeAssignment.account_id == actor.id, ScopeAssignment.scope_code == scope,
        ScopeAssignment.revoked_at.is_(None),
    )


def owned(model, id, actor, lock=False):
    statement = select(model).where(model.id == id, model.organization_id == actor.organization_id)
    row = db.session.scalar(statement.with_for_update() if lock else statement)
    if row is None:
        abort(404)
    return row


def page(query, model, *, lookahead=False):
    limit = request.args.get("limit", "50")
    if not limit.isdecimal() or len(limit) > 3 or not 1 <= int(limit) <= 100:
        abort(422)
    if cursor := request.args.get("after"):
        query = query.where(model.id > typed_id(cursor))
    return db.session.scalars(query.order_by(model.id).limit(int(limit) + int(lookahead))).all()


def idempotent(namespace):
    """Replay a committed create only after the endpoint authorizes the caller."""
    def decorate(function):
        @wraps(function)
        def process(actor, values, *args):
            key = request.headers.get("Idempotency-Key", "")
            if not 8 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
                abort(422)
            scope = f"{namespace}:{actor.id}"
            signature = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
            db.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lock, 0))"),
                {"lock": f"{actor.organization_id}:{scope}:{key}"},
            )
            present = db.session.scalar(select(IdempotencyRecord).where(
                IdempotencyRecord.organization_id == actor.organization_id,
                IdempotencyRecord.namespace == scope, IdempotencyRecord.operation_key == key,
            ))
            if present:
                if signature != present.payload_digest:
                    abort(409)
                return serialized({"id": present.outcome_reference}, 200)
            row = function(actor, values, *args)
            db.session.flush()
            db.session.add(IdempotencyRecord(
                organization_id=actor.organization_id, namespace=scope, operation_key=key,
                payload_digest=signature, outcome_reference=str(row.id),
            ))
            event(actor, namespace, row.__tablename__, row.id)
            db.session.commit()
            return serialized({"id": str(row.id)}, 201)
        return process
    return decorate
