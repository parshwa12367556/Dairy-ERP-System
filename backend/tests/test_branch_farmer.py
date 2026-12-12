import base64
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from flask_jwt_extended import create_access_token
from sqlalchemy import func, select
from test_auth import PASSWORD, account, auth_app  # noqa: F401
from test_postgres import postgres  # noqa: F401

from app.core.auth_lifecycle import now
from app.core.credentials import decrypt_secret, digest, encrypt_totp, hasher, new_secret, totp_code
from app.extensions import db
from app.models import (
    Account,
    AuthChallenge,
    AuthSession,
    Branch,
    Farmer,
    ManagerAssignment,
    ScopeAssignment,
    SecurityAudit,
)

pytestmark = pytest.mark.postgres
ADDRESS = {
    "address": "Unit 8",
    "village": "Test Village",
    "district": "Test",
    "state": "Maharashtra",
}
BANK = {
    "account_holder": "Test Farmer",
    "bank_name": "Test Bank",
    "account_number": "1234567890",
    "ifsc": "TEST0123456",
}


def headers(principal):
    stamp = now()
    session = AuthSession(
        account_id=principal.id,
        refresh_digest=digest(new_secret()),
        csrf_digest=digest(new_secret()),
        expires_at=stamp + timedelta(hours=1),
        fresh_at=stamp,
        mfa_verified_at=stamp,
    )
    db.session.add(session)
    db.session.commit()
    token = create_access_token(str(principal.id), additional_claims={"sid": str(session.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def directory(request):
    app = request.getfixturevalue("auth_app")
    app.config["AUTH_DEV_SIMULATOR"] = True
    admin, _ = account("R01")
    db.session.add(
        ScopeAssignment(account_id=admin.id, scope_code="L02", resource_id=admin.organization_id)
    )
    db.session.commit()
    return app, admin, headers(admin)


def user(admin, role, *, enrolled=False):
    otp = base64.b32encode(os.urandom(20)).decode()
    row = Account(
        organization_id=admin.organization_id,
        login_id=uuid4().hex,
        role_code=role,
        active=True,
        password_hash=hasher.hash(PASSWORD),
        totp_ciphertext=encrypt_totp(otp) if enrolled else None,
    )
    db.session.add(row)
    db.session.commit()
    return row, otp


def branch(client, admin_headers, name="Synthetic branch"):
    result = client.post(
        "/api/v1/branches",
        json=dict(ADDRESS, name=name, contact="+15550102345"),
        headers=admin_headers,
    )
    assert result.status_code == 201, result.json
    return result.json["data"]


def ready_branch(client, admin_headers, manager, label="Synthetic branch"):
    row = branch(client, admin_headers, label)
    url = "/api/v1/branches/" + row["id"]
    assert client.post(url + "/activate", headers=admin_headers).status_code == 409
    assigned = client.post(
        url + "/assign-manager", json={"account_id": str(manager.id)}, headers=admin_headers
    )
    assert assigned.status_code == 200, assigned.json
    assert client.post(url + "/activate", headers=admin_headers).status_code == 200
    return row


def test_branch_concurrent_identifiers_and_scoped_listing(directory):
    app, admin, admin_headers = directory
    with ThreadPoolExecutor(max_workers=2) as pool:
        created = list(
            pool.map(
                lambda i: branch(app.test_client(), admin_headers, f"Concurrent {i}"), range(2)
            )
        )
    assert len({r["code"] for r in created}) == 2
    for row in created:
        response = app.test_client().get(
            f"/api/v1/branches/{row['id']}/shifts", headers=admin_headers
        )
        assert {item["name"] for item in response.json["data"]} == {"morning", "evening"}
    employee, _ = user(admin, "R03")
    employee_headers = headers(employee)
    assert app.test_client().get("/api/v1/branches", headers=employee_headers).json["data"] == []
    assert (
        app.test_client()
        .get(f"/api/v1/branches/{created[0]['id']}", headers=employee_headers)
        .status_code
        == 403
    )


def test_branch_manager_alias_replacement_and_revocation(directory):
    app, admin, admin_headers = directory
    client = app.test_client()
    old, old_otp = user(admin, "R03", enrolled=True)
    new, new_otp = user(admin, "R03", enrolled=True)
    row = ready_branch(client, admin_headers, old)
    url = "/api/v1/branches/" + row["id"]
    payload = {
        "organization_id": str(admin.organization_id),
        "login_id": row["code"],
        "password": PASSWORD,
    }
    before = client.post(
        "/api/v1/auth/login", json=dict(payload, totp=totp_code(old_otp, int(time.time()) // 30))
    )
    assert before.status_code == 200, before.json
    old_headers = {"Authorization": "Bearer " + before.json["data"]["access_token"]}
    assert client.get(url, headers=old_headers).status_code == 200
    assert (
        client.post(
            url + "/assign-manager", json={"account_id": str(new.id)}, headers=admin_headers
        ).status_code
        == 409
    )
    assert (
        client.post(
            url + "/replace-manager", json={"account_id": str(new.id)}, headers=admin_headers
        ).status_code
        == 200
    )
    assert client.get(url, headers=old_headers).status_code == 401
    after = client.post(
        "/api/v1/auth/login", json=dict(payload, totp=totp_code(new_otp, int(time.time()) // 30))
    )
    assert after.status_code == 200, after.json
    new_headers = {"Authorization": "Bearer " + after.json["data"]["access_token"]}
    profile = client.get("/api/v1/auth/me", headers=new_headers)
    assert profile.json["data"]["account_id"] == str(new.id)
    history = list(
        db.session.scalars(
            select(ManagerAssignment).where(ManagerAssignment.branch_id == UUID(row["id"]))
        )
    )
    assert len(history) == 2 and {h.account_id for h in history if h.ended_at is None} == {new.id}
    assert client.post(url + "/deactivate", headers=admin_headers).status_code == 200
    assert client.get(url, headers=new_headers).status_code == 401


def farmer_data(row, name="Synthetic Farmer"):
    return dict(
        ADDRESS,
        name=name,
        branch_id=row["id"],
        registered_phone="+15550102345",
        milk_types=["cow", "buffalo"],
        bank=BANK,
    )


def test_farmer_workflow_duplicate_protection_and_ownership(directory):
    app, admin, admin_headers = directory
    client = app.test_client()
    manager, _ = user(admin, "R03")
    row = ready_branch(client, admin_headers, manager)
    mh = headers(manager)
    route = "/api/v1/farmers"
    info = farmer_data(row)
    pending = client.post(route, json=info, headers=admin_headers)
    assert pending.status_code == 201, pending.json
    farmer = pending.json["data"]
    assert farmer["status"] == "pending"
    assert farmer["bank_account_masked"] == "****7890"
    assert "1234567890" not in pending.get_data(as_text=True)
    path = route + "/" + farmer["id"]
    assert client.post(path + "/activate", headers=mh).status_code == 409
    assert (
        client.post(
            path + "/verify", json={"reference": "SYNTHETIC-EVIDENCE"}, headers=admin_headers
        ).status_code
        == 403
    )
    assert client.post(route, json=info, headers=mh).status_code == 409
    second = client.post(route, json=farmer_data(row, "Different Person"), headers=mh)
    assert second.status_code == 201, second.json
    assert (
        client.post(
            path + "/verify", json={"reference": "SYNTHETIC-EVIDENCE"}, headers=mh
        ).status_code
        == 200
    )
    assert client.post(path + "/activate", headers=mh).status_code == 200
    stored = db.session.get(Farmer, UUID(farmer["id"]))
    principal = db.session.get(Account, stored.account_id)
    assert principal.role_code == "R11" and principal.login_id == farmer["code"]
    assert principal.temporary_password
    identity = {"organization_id": str(principal.organization_id), "login_id": farmer["code"]}
    initial = info["registered_phone"]
    assert (
        client.post("/api/v1/auth/login", json=dict(identity, password=initial)).status_code == 401
    )
    started = client.post("/api/v1/auth/phone/request", json=identity)
    assert started.status_code == 202
    delivery = db.session.scalar(
        select(AuthChallenge).where(
            AuthChallenge.account_id == principal.id, AuthChallenge.purpose == "phone"
        )
    )
    verified = client.post(
        "/api/v1/auth/phone/verify", json={"token": decrypt_secret(delivery.delivery_ciphertext)}
    )
    assert verified.status_code == 200
    password = new_secret()
    changed = client.post(
        "/api/v1/auth/first-login/password",
        json=dict(identity, temporary_password=initial, new_password=password),
    )
    assert changed.status_code == 200
    authenticated = client.post("/api/v1/auth/login", json=dict(identity, password=password))
    assert authenticated.status_code == 200
    farmer_headers = {"Authorization": "Bearer " + authenticated.json["data"]["access_token"]}
    assert client.get(route + "/me", headers=farmer_headers).json["data"]["id"] == farmer["id"]
    assert (
        client.get(route + "/" + second.json["data"]["id"], headers=farmer_headers).status_code
        == 403
    )
    assert client.post(path + "/transfer-requests", headers=farmer_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/auth/reauthenticate",
            json={"password": password, "totp": ""},
            headers=farmer_headers,
        ).status_code
        == 200
    )
    request = client.post(
        path + "/bank-change-requests", json={"bank": BANK}, headers=farmer_headers
    )
    assert request.status_code == 201 and request.json["data"]["status"] == "pending"
    assert db.session.get(Farmer, stored.id).bank_last4 == "7890"
    target_manager, _ = user(admin, "R03")
    target = ready_branch(client, admin_headers, target_manager, "Transfer destination")
    transfer = {"target_branch_id": target["id"], "reason": "Synthetic request"}
    assert (
        client.post(path + "/transfer-requests", json=transfer, headers=farmer_headers).status_code
        == 403
    )
    accepted = client.post(path + "/transfer-requests", json=transfer, headers=mh)
    assert accepted.status_code == 201 and accepted.json["data"]["status"] == "pending"
    assert db.session.get(Farmer, stored.id).branch_id == UUID(row["id"])

    assert (
        client.patch(
            path,
            json={"bank_last4": "0000"},
            headers={
                **admin_headers,
                "If-Match": client.get(path, headers=admin_headers).headers["ETag"],
            },
        ).status_code
        == 400
    )
    actions = set(
        db.session.scalars(
            select(SecurityAudit.action).where(
                SecurityAudit.resource_type == "farmer", SecurityAudit.resource_id == stored.id
            )
        )
    )
    assert {"farmer.register", "farmers.profile.approve", "farmer.activate_verified"} <= actions


def test_cross_branch_registration_and_rollback(directory, monkeypatch):
    app, admin, admin_headers = directory
    client = app.test_client()
    first, _ = user(admin, "R03")
    second, _ = user(admin, "R03")
    own = ready_branch(client, admin_headers, first)
    other = ready_branch(client, admin_headers, second)
    manager_headers = headers(first)
    assert (
        client.post("/api/v1/farmers", json=farmer_data(other), headers=manager_headers).status_code
        == 403
    )
    before = db.session.scalar(
        select(func.count())
        .select_from(Account)
        .where(Account.organization_id == admin.organization_id)
    )
    from app.api import farmers

    def fail(*args):
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr(farmers, "record", fail)
    assert (
        client.post("/api/v1/farmers", json=farmer_data(own), headers=manager_headers).status_code
        == 500
    )
    after = db.session.scalar(
        select(func.count())
        .select_from(Account)
        .where(Account.organization_id == admin.organization_id)
    )
    assert after == before
    assert not db.session.scalar(select(Farmer.id).where(Farmer.branch_id == UUID(own["id"])))


def test_development_directory_seed_is_repeatable(directory):
    from app.core.directory_seed import SEED_CODE
    from app.models import Organization

    app, _, _ = directory
    app.config["APP_ENV"] = "development"
    runner = app.test_cli_runner()
    has_seed = db.session.scalar(select(Organization.id).where(Organization.code == SEED_CODE))
    if not has_seed:
        values = "".join(f"{(password := new_secret())}\n{password}\n" for _ in range(5))
        first = runner.invoke(args=["seed-local-directory"], input=values)
        assert first.exit_code == 0, first.exception
    org_id = db.session.scalar(select(Organization.id).where(Organization.code == SEED_CODE))

    def scoped_ids(model):
        return set(db.session.scalars(select(model.id).where(model.organization_id == org_id)))

    branches = scoped_ids(Branch)
    accounts = scoped_ids(Account)
    if not has_seed:
        assert len(branches) == 2
        assert len(accounts) == 7
    repeated = runner.invoke(args=["seed-local-directory"])
    assert repeated.exit_code == 0 and "No records changed" in repeated.output
    assert scoped_ids(Branch) == branches
    assert scoped_ids(Account) == accounts

