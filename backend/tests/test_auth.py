import base64
import os
import time
from ipaddress import IPv6Address
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from flask.testing import FlaskClient
from test_postgres import postgres  # noqa: F401

from app import create_app
from app.core.access_policy import ResourceScope
from app.core.credentials import encrypt_totp, hasher, totp_code
from app.extensions import db
from app.models import Account, Organization, ScopeAssignment

pytestmark = pytest.mark.postgres
PASSWORD = "synthetic-test-password"


@pytest.fixture()
def auth_app(request):
    request.getfixturevalue("postgres")
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"],
            "AUTH_ENABLED": True,
            "JWT_SECRET_KEY": "synthetic-key-only-used-in-tests-that-is-long",
            "AUTH_TOTP_KEY": Fernet.generate_key().decode(),
            "ENTERPRISE_DEV_ENABLED": True,
            "MILK_DEV_ENABLED": True,
            "FINANCE_DEV_ENABLED": True,
            "SUPPLY_DEV_ENABLED": True,
            "DISTRIBUTION_DEV_ENABLED": True,
            "MANUFACTURING_DEV_ENABLED": True,
        }
    )
    test_ip = str(IPv6Address(uuid4().int))

    class IsolatedClient(FlaskClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.environ_base["REMOTE_ADDR"] = test_ip

    app.test_client_class = IsolatedClient
    with app.app_context():
        yield app


def account(role, enrolled=False):
    org = Organization(code=uuid4().hex, name="Synthetic")
    db.session.add(org)
    db.session.flush()
    secret = base64.b32encode(os.urandom(20)).decode()
    account = Account(
        organization_id=org.id,
        login_id="fixture",
        role_code=role,
        active=True,
        password_hash=hasher.hash(PASSWORD),
        totp_ciphertext=encrypt_totp(secret) if enrolled else None,
    )
    db.session.add(account)
    db.session.commit()
    return account, secret


def login(client, principal, code=None):
    fields = {
        "organization_id": str(principal.organization_id),
        "login_id": principal.login_id,
        "password": PASSWORD,
    }
    if code:
        fields["totp"] = code
    return client.post("/api/v1/auth/login", json=fields, base_url="https://localhost")


def test_privileged_mfa_and_totp_cannot_replay(auth_app):
    principal, secret = account("R01", enrolled=True)
    client = auth_app.test_client()
    assert login(client, principal).status_code == 401
    code = totp_code(secret, int(time.time()) // 30)
    accepted = login(client, principal, code)
    assert accepted.status_code == 200
    cookie = accepted.headers["Set-Cookie"]
    assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Strict"))
    assert login(client, principal, code).status_code == 401


def test_refresh_csrf_rotation_and_replay_revoke_session(auth_app):
    principal, _ = account("R11")
    client = auth_app.test_client()
    first = login(client, principal).json["data"]
    original = client.get_cookie("smb_refresh", domain="localhost", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh", base_url="https://localhost").status_code == 401
    rotated = client.post(
        "/api/v1/auth/refresh",
        base_url="https://localhost",
        headers={"X-CSRF-Token": first["csrf_token"]},
    )
    assert rotated.status_code == 200
    assert (
        client.get_cookie("smb_refresh", domain="localhost", path="/api/v1/auth").value
        != original.value
    )
    client.set_cookie("smb_refresh", original.value, path="/api/v1/auth", secure=True)
    replayed = client.post(
        "/api/v1/auth/refresh",
        base_url="https://localhost",
        headers={"X-CSRF-Token": first["csrf_token"]},
    )
    assert replayed.status_code == 401
    token = rotated.json["data"]["access_token"]
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )


def test_logout_revokes_access_token(auth_app):
    principal, _ = account("R11")
    client = auth_app.test_client()
    response = login(client, principal)
    assert response.status_code == 200
    headers = {"Authorization": "Bearer " + response.json["data"]["access_token"]}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_exact_origin_cors_and_preflight(auth_app):
    auth_app.config["CORS_ALLOWED_ORIGINS"] = ("https://127.0.0.1:5173",)
    client = auth_app.test_client()
    allowed = client.open(
        "/api/v1/auth/me",
        method="OPTIONS",
        headers={"Origin": "https://127.0.0.1:5173"},
        base_url="https://localhost",
    )
    assert allowed.status_code == 204
    assert allowed.headers["Access-Control-Allow-Origin"] == "https://127.0.0.1:5173"
    assert allowed.headers["Access-Control-Allow-Credentials"] == "true"

    denied = client.open(
        "/api/v1/auth/me",
        method="GET",
        headers={"Origin": "https://evil.example"},
        base_url="https://localhost",
    )
    assert denied.status_code == 401
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_canonical_read_requires_scope_and_owner(auth_app):
    principal, _ = account("R11")
    policy = auth_app.extensions["access_policy"]
    assert len(policy.grants) == 672
    owned = ResourceScope(principal.organization_id, owner_account_id=principal.id)
    assert not policy.permits_read(principal, "M04", owned, {"L05"})
    db.session.add(
        ScopeAssignment(account_id=principal.id, scope_code="L05", resource_id=principal.id)
    )
    db.session.commit()
    assert policy.permits_read(principal, "M04", owned, {"L05"})
    assert not policy.permits_read(principal, "M04", owned, {"L05", "L07"})
    assert not policy.permits_read(
        principal,
        "M04",
        ResourceScope(principal.organization_id, owner_account_id=uuid4()),
        {"L05"},
    )
    assert not policy.permits_read(
        principal, "M04", ResourceScope(uuid4(), owner_account_id=principal.id), {"L05"}
    )
