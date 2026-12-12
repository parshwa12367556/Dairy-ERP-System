import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from test_auth import PASSWORD, account, auth_app, login  # noqa: F401
from test_postgres import postgres  # noqa: F401

from app.core.credentials import decrypt_secret, encrypt_totp, totp_code
from app.extensions import db
from app.models import AuthChallenge, ScopeAssignment, SecurityAudit

pytestmark = pytest.mark.postgres
NEW_PASSWORD = "synthetic-replacement-password"


def post(client, route, fields=None, token=None):
    return client.post(
        "/api/v1" + route,
        json=fields,
        headers={"Authorization": "Bearer " + token} if token else {},
        base_url="https://localhost",
    )


def delivery(principal, purpose):
    item = db.session.scalar(
        select(AuthChallenge).where(
            AuthChallenge.account_id == principal.id,
            AuthChallenge.purpose == purpose,
            AuthChallenge.used_at.is_(None),
        )
    )
    return item, decrypt_secret(item.delivery_ciphertext)


def test_first_login_and_expiring_recovery(request):
    app = request.getfixturevalue("auth_app")
    app.config["AUTH_DEV_SIMULATOR"] = True
    principal, _ = account("R11")
    principal.temporary_password = True
    principal.phone_ciphertext = encrypt_totp("+15550102345")
    db.session.commit()
    client = app.test_client()
    identity = {"organization_id": str(principal.organization_id), "login_id": principal.login_id}
    replacement = dict(identity, temporary_password=PASSWORD, new_password=NEW_PASSWORD)
    assert login(client, principal).status_code == 401
    assert post(client, "/auth/first-login/password", replacement).status_code == 401
    sent = post(client, "/auth/phone/request", identity)
    assert sent.status_code == 202 and sent.json["data"] == {"accepted": True}
    _, token = delivery(principal, "phone")
    assert post(client, "/auth/phone/verify", {"token": token}).status_code == 200
    assert post(client, "/auth/phone/verify", {"token": token}).status_code == 401
    assert post(client, "/auth/first-login/password", replacement).status_code == 200
    assert post(client, "/auth/recovery/request", identity).status_code == 202
    item, token = delivery(principal, "reset")
    item.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.session.commit()
    payload = {"token": token, "new_password": PASSWORD}
    assert post(client, "/auth/recovery/reset", payload).status_code == 401
    assert post(client, "/auth/recovery/request", identity).status_code == 202
    _, token = delivery(principal, "reset")
    payload["token"] = token
    assert post(client, "/auth/recovery/reset", payload).status_code == 200
    assert post(client, "/auth/recovery/reset", payload).status_code == 401
    assert login(client, principal).status_code == 200


def test_mfa_enrollment_and_single_use_recovery(request):
    app = request.getfixturevalue("auth_app")
    principal, _ = account("R03")
    client = app.test_client()
    identity = {
        "organization_id": str(principal.organization_id),
        "login_id": principal.login_id,
        "password": PASSWORD,
    }
    assert post(client, "/auth/login", identity).status_code == 401
    enrollment = post(client, "/auth/mfa/enroll", identity).json["data"]
    challenge = {
        "challenge": enrollment["challenge"],
        "totp": totp_code(enrollment["enrollment_secret"], int(time.time()) // 30),
    }
    verified = post(client, "/auth/mfa/verify", challenge)
    assert verified.status_code == 200
    assert post(client, "/auth/mfa/verify", challenge).status_code == 401
    identity["recovery_code"] = verified.json["data"]["recovery_codes"][0]
    assert post(client, "/auth/login", identity).status_code == 200
    assert post(client, "/auth/login", identity).status_code == 401


def test_admin_scope_freshness_and_audit(request):
    app = request.getfixturevalue("auth_app")
    app.config["AUTH_DEV_SIMULATOR"] = True
    principal, secret = account("R01", enrolled=True)
    client = app.test_client()
    step = int(time.time()) // 30
    auth = login(client, principal, totp_code(secret, step - 1))
    assert auth.status_code == 200
    token = auth.json["data"]["access_token"]
    provision = {
        "login_id": "new-fixture",
        "role_code": "R11",
        "temporary_password": NEW_PASSWORD,
        "phone": "+15550102345",
    }
    assert post(client, "/admin/accounts", provision, token).status_code == 403
    assert (
        post(
            client,
            "/auth/reauthenticate",
            {"password": PASSWORD, "totp": totp_code(secret, step)},
            token,
        ).status_code
        == 200
    )
    assert post(client, "/admin/accounts", provision, token).status_code == 403
    db.session.add(
        ScopeAssignment(
            account_id=principal.id, scope_code="L02", resource_id=principal.organization_id
        )
    )
    db.session.commit()
    assert (
        post(client, "/admin/accounts", dict(provision, role_code="CUSTOM"), token).status_code
        == 422
    )
    created = post(client, "/admin/accounts", provision, token)
    assert created.status_code == 201
    subject = created.json["data"]["account_id"]
    assert post(client, f"/admin/accounts/{subject}/deactivate", token=token).status_code == 200
    actions = set(
        db.session.scalars(
            select(SecurityAudit.action).where(SecurityAudit.actor_id == principal.id)
        )
    )
    assert {"users.account.create", "users.account.deactivate"} <= actions
    assert post(client, "/auth/logout-all", token=token).status_code == 200
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )


def test_permission_seed_is_repeatable(request):
    app = request.getfixturevalue("auth_app")
    runner = app.test_cli_runner()
    for _ in range(2):
        result = runner.invoke(args=["seed-permission-matrix"])
        assert result.exit_code == 0, result.exception
        assert "672 rows and 7392 values" in result.output


def test_expired_tampered_and_disabled_token(request):
    import base64

    from flask_jwt_extended import create_access_token, decode_token

    app = request.getfixturevalue("auth_app")
    principal, _ = account("R11")
    client = app.test_client()
    token = login(client, principal).json["data"]["access_token"]
    claims = decode_token(token)
    expired = create_access_token(
        claims["sub"], expires_delta=timedelta(seconds=-1), additional_claims={"sid": claims["sid"]}
    )
    header, payload, signature = token.split(".")
    bits = bytearray(base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)))
    bits[0] ^= 1
    tampered = ".".join((header, payload, base64.urlsafe_b64encode(bits).decode().rstrip("=")))
    for invalid in (expired, tampered):
        assert (
            client.get(
                "/api/v1/auth/me", headers={"Authorization": "Bearer " + invalid}
            ).status_code
            == 401
        )
    principal.active = False
    db.session.commit()
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token}).status_code
        == 401
    )


def test_branch_and_facility_scopes_and_unknown_action(request):
    from uuid import uuid4

    from app.core.access_policy import ResourceScope

    app = request.getfixturevalue("auth_app")
    principal, _ = account("R03")
    branch, facility = uuid4(), uuid4()
    db.session.add_all(
        [
            ScopeAssignment(account_id=principal.id, scope_code="L03", resource_id=branch),
            ScopeAssignment(account_id=principal.id, scope_code="L07", resource_id=facility),
        ]
    )
    db.session.commit()
    policy = app.extensions["access_policy"]
    assert policy.permits_read(
        principal, "M04", ResourceScope(principal.organization_id, branch, facility), {"L03", "L07"}
    )
    assert not policy.permits_read(
        principal,
        "M04",
        ResourceScope(principal.organization_id, uuid4(), facility),
        {"L03", "L07"},
    )
    assert not policy.permits_read(
        principal, "M04", ResourceScope(principal.organization_id, branch, uuid4()), {"L03", "L07"}
    )
    assert not policy.permits_read(
        principal, "M04", ResourceScope(principal.organization_id, branch, facility), {"L11"}
    )
    assert not policy.permits_action(
        principal, "unverified.action", ResourceScope(principal.organization_id)
    )
