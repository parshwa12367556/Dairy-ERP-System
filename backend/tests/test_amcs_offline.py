import base64
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from test_milk_intake import data, draft, open_shift
from test_milk_intake import intake as intake_fixture  # noqa: F401
from test_postgres import postgres  # noqa: F401

from app.core.auth_lifecycle import now, revoke_all
from app.extensions import db
from app.models import Account, Branch, CollectionDraft, Facility
from app.modules.amcs import AmcsMeasurement

pytestmark = pytest.mark.postgres


def operator_id(ctx):
    branch = db.session.get(Branch, ctx.branch)
    return db.session.scalar(
        select(Account.id).where(
            Account.organization_id == branch.organization_id,
            Account.role_code == "R04",
        )
    )


def test_amcs_calibration_capture_manual_and_immutable_history(request):
    ctx = request.getfixturevalue("intake_fixture")
    operator = operator_id(ctx)
    facility = Facility(
        branch_id=ctx.branch, code="AMCS", name="Synthetic collection facility", active=True
    )
    db.session.add(facility)
    db.session.commit()
    root = "/api/v1/amcs/devices"
    open_shift(ctx)
    collection = draft(ctx).json["data"]["id"]
    registered = ctx.client.post(
        root,
        headers=ctx.admin,
        json={
            "facility_id": str(facility.id),
            "identifier": "SYN-ANALYZER",
            "equipment_reference": "Bench 1",
            "category": "analyzer",
            "transport": "serial",
        },
    )
    assert registered.status_code == 201
    device = registered.json["data"]
    path = root + "/" + device["id"]
    assert ctx.client.get(path, headers=ctx.operator).status_code == 403
    assert (
        ctx.client.post(
            path + "/assign", headers=ctx.admin, json={"account_id": str(operator)}
        ).status_code
        == 200
    )
    assert (
        ctx.client.post(
            path + "/activate",
            headers={
                **ctx.admin,
                "If-Match": registered.headers["ETag"],
            },
        ).status_code
        == 200
    )
    hardware = {**ctx.operator, "X-AMCS-Device-Token": device["device_token"]}
    values = {
        "collection_id": collection,
        "type": "fat",
        "value": "4.25",
        "unit": "%",
        "device_at": now().isoformat(),
        "correlation_id": str(uuid4()),
    }
    assert (
        ctx.client.post(path + "/measurements", headers=ctx.operator, json=values).status_code
        == 403
    )
    assert ctx.client.post(path + "/measurements", headers=hardware, json=values).status_code == 409
    calibration = ctx.client.post(
        path + "/calibrations",
        headers=ctx.operator,
        json={
            "evidence": "Synthetic standard check",
            "expires_at": (now() + timedelta(hours=1)).isoformat(),
        },
    )
    assert calibration.status_code == 201
    approval = path + "/calibrations/" + calibration.json["data"]["id"] + "/approve"
    assert (
        ctx.client.post(
            approval,
            headers={
                **ctx.admin,
                "If-Match": calibration.headers["ETag"],
            },
        ).status_code
        == 200
    )
    values["device_at"] = now().isoformat()
    measured = ctx.client.post(path + "/measurements", headers=hardware, json=values)
    assert measured.status_code == 201, measured.json
    row = measured.json["data"]
    assert row["normalized_value"] == "4.250000"
    assert row["validation"] == "pending_quality"
    assert row["source"] == "simulator"
    assert (
        ctx.client.post(path + "/measurements", headers=hardware, json=values).json["data"]["id"]
        == row["id"]
    )
    assert (
        ctx.client.post(
            path + "/measurements", headers=hardware, json={**values, "value": "8"}
        ).status_code
        == 409
    )
    failure = ctx.client.post(
        path + "/events",
        headers=ctx.operator,
        json={"kind": "failure", "detail": "Simulated disconnect"},
    )
    manual = ctx.client.post(
        path + "/measurements",
        headers=ctx.operator,
        json={
            **values,
            "fallback_reason": "Simulator disconnected",
            "failure_id": failure.json["data"]["id"],
            "correlation_id": str(uuid4()),
        },
    )
    assert manual.status_code == 201
    assert manual.json["data"]["source"] == "manual"
    assert db.session.get(CollectionDraft, collection).status == "draft"
    measurement = db.session.get(AmcsMeasurement, row["id"])
    with pytest.raises(IntegrityError), db.session.begin_nested():
        measurement.original_value = "0"
        db.session.flush()


def test_signed_offline_replay_revocation_tamper_and_expiry(request, monkeypatch):
    ctx = request.getfixturevalue("intake_fixture")
    root = "/api/v1/offline/devices"
    key = Ed25519PrivateKey.generate()
    operator = operator_id(ctx)
    open_shift(ctx)
    registered = ctx.client.post(
        root,
        headers=ctx.admin,
        json={
            "branch_id": ctx.branch,
            "operator_id": str(operator),
            "identifier": "Test device",
            "public_key": base64.b64encode(key.public_key().public_bytes_raw()).decode(),
        },
    )
    assert registered.status_code == 201, registered.json
    device = registered.json["data"]["id"]
    path = root + "/" + device
    grant = ctx.client.post(
        path + "/grants",
        headers=ctx.admin,
        json={
            "operation": "milk.collection.create",
            "expires_at": (now() + timedelta(minutes=30)).isoformat(),
        },
    )
    assert grant.status_code == 201
    values = {
        "grant_id": grant.json["data"]["id"],
        "operation_id": str(uuid4()),
        "operation": "milk.collection.create",
        "captured_at": now().isoformat(),
        "payload": data(ctx),
    }
    message = json.dumps(
        {"device_id": device, **values}, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    values["signature"] = base64.b64encode(key.sign(message)).decode()
    url = path + "/replay"
    tampered = {**values, "payload": {**values["payload"], "quantity": "99"}}
    assert ctx.client.post(url, headers=ctx.operator, json=tampered).status_code == 403
    assert ctx.client.post(url, headers=ctx.admin, json=values).status_code == 403
    accepted = ctx.client.post(url, headers=ctx.operator, json=values)
    assert accepted.status_code == 201, accepted.json
    repeated = ctx.client.post(url, headers=ctx.operator, json=values)
    assert repeated.status_code == 200 and repeated.json["data"] == accepted.json["data"]
    assert db.session.get(CollectionDraft, accepted.json["data"]["collection_id"]).status == "draft"
    invalid = {key: value for key, value in values.items() if key != "signature"}
    invalid.update(
        operation_id=str(uuid4()),
        payload={**invalid["payload"], "quantity": "0"},
    )
    invalid_message = json.dumps(
        {"device_id": device, **invalid}, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    invalid["signature"] = base64.b64encode(key.sign(invalid_message)).decode()
    conflict = ctx.client.post(url, headers=ctx.operator, json=invalid)
    assert conflict.status_code == 409
    assert conflict.json["data"]["conflict_code"] == 422
    repeated_conflict = ctx.client.post(url, headers=ctx.operator, json=invalid)
    assert repeated_conflict.status_code == 409
    assert repeated_conflict.json["data"] == conflict.json["data"]
    from app.api import offline as offline_api

    later = now() + timedelta(hours=1)
    with monkeypatch.context() as clock:
        clock.setattr(offline_api, "now", lambda: later)
        assert ctx.client.post(url, headers=ctx.operator, json=values).status_code == 403

    revoke_all(operator)
    db.session.commit()
    assert ctx.client.post(url, headers=ctx.operator, json=values).status_code == 401
