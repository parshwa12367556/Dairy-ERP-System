"""Start a loopback Flask instance with fresh data in the isolated E2E database."""

import base64
import json
import os
import secrets
import sys
from pathlib import Path
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
from flask import request
from sqlalchemy import select
from sqlalchemy.engine import make_url
from werkzeug.serving import run_simple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app import create_app
from app.core.auth_lifecycle import now
from app.core.credentials import decrypt_secret, encrypt_totp, hasher
from app.core.finance_seed import seed_chart
from app.core.settlement_policy import business_today
from app.extensions import db
from app.models import (
    Account,
    AuthChallenge,
    Branch,
    BranchShift,
    Farmer,
    MilkQualityPolicy,
    MilkRateChart,
    Organization,
    ScopeAssignment,
    SettlementDutyGrant,
)


def seed():
    org = Organization(code="SMB-MILK-TEST-" + uuid4().hex[:12], name="Synthetic Dairy Operations")
    db.session.add(org)
    db.session.flush()
    branch = Branch(
        code="BR101", name="Sangli Collection Centre", active=True, organization_id=org.id
    )
    other = Branch(
        code="BR102", name="Kolhapur Collection Centre", active=True, organization_id=org.id
    )
    db.session.add_all([branch, other])
    db.session.flush()
    db.session.add_all(
        BranchShift(branch_id=branch.id, name=name) for name in ("morning", "evening")
    )
    fixture = {"organization": str(org.id), "branch": str(branch.id), "otherBranch": str(other.id)}
    users = (
        ("admin", "R01", "L02", org.id, True),
        ("manager", "R03", "L03", branch.id, True),
        ("farmer", "R11", "L05", None, False),
        ("executor", "R01", "L02", org.id, True),
        ("newmanager", "R03", "L03", other.id, True),
        ("inspector", "R05", "L03", branch.id, True),
        ("accountant", "R06", "L02", org.id, True),
        ("first", "R02", "L02", org.id, True),
        ("second", "R02", "L02", org.id, True),
        ("reverse", "R02", "L02", org.id, True),
    )
    for login, role, scope, target, mfa in users:
        password = secrets.token_urlsafe(26)
        secret = base64.b32encode(secrets.token_bytes(20)).decode() if mfa else None
        account = Account(
            organization_id=org.id,
            login_id=login,
            role_code=role,
            active=True,
            password_hash=hasher.hash(password),
            totp_ciphertext=encrypt_totp(secret) if secret else None,
        )
        db.session.add(account)
        db.session.flush()
        db.session.add(
            ScopeAssignment(
                account_id=account.id, scope_code=scope, resource_id=target or account.id
            )
        )
        if login == "admin":
            db.session.add(
                MilkRateChart(
                    organization_id=org.id,
                    created_by=account.id,
                    milk_type="cow",
                    method="fat_snf",
                    basis="L",
                    mode="synthetic",
                    status="approved",
                    start_date=business_today(),
                    fat_rate=450,
                    snf_rate=250,
                    precision=2,
                    rounding="half_up",
                    allow_density=False,
                    approved_version=1,
                    approved_at=now(),
                )
            )
        if role == "R11":
            db.session.add(
                Farmer(
                    organization_id=org.id,
                    branch_id=branch.id,
                    account_id=account.id,
                    code="E2E-01",
                    name="Synthetic Farmer",
                    status="active",
                    active=True,
                    cow=True,
                )
            )
        if login in {"first", "second", "reverse"}:
            db.session.add(SettlementDutyGrant(account_id=account.id, duty=login))
        fixture[login] = {"id": str(account.id), "password": password, "secret": secret}
    other_farmer = Farmer(
        organization_id=org.id,
        branch_id=other.id,
        code="E2E-02",
        name="Other Synthetic Farmer",
        status="active",
        active=True,
        cow=True,
    )
    db.session.add(other_farmer)
    db.session.flush()
    fixture["otherFarmer"] = str(other_farmer.id)
    db.session.add(
        MilkQualityPolicy(
            organization_id=org.id,
            milk_type="cow",
            revision=1,
            mode="synthetic",
            rules={"required": ["temperature"], "bounds": {"temperature": ["0", "12"]}},
        )
    )
    seed_chart(org.id)
    db.session.commit()
    return fixture


def main():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or not (make_url(url).database or "").endswith("_test"):
        raise SystemExit("An isolated, migrated TEST_DATABASE_URL ending in _test is required.")
    output = os.environ.get("ERP_E2E_FIXTURE")
    if not output:
        raise SystemExit("Set ERP_E2E_FIXTURE to a private path outside the checkout.")
    destination = Path(output).resolve()
    if destination.is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit("The private fixture must be outside the checkout.")
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": url,
            "AUTH_ENABLED": True,
            "AUTH_TOTP_KEY": Fernet.generate_key().decode(),
            "JWT_SECRET_KEY": secrets.token_hex(32),
            "AUTH_DEV_SIMULATOR": True,
            "MILK_DEV_ENABLED": True,
            "FINANCE_DEV_ENABLED": True,
            "SUPPLY_DEV_ENABLED": True,
            "ENTERPRISE_DEV_ENABLED": True,
            "CORS_ALLOWED_ORIGINS": ("https://127.0.0.1:5173",),
        }
    )
    with app.app_context():
        fixture = seed()
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(fixture, stream)

    @app.after_request
    def save_test_delivery(response):
        if request.path != "/api/v1/auth/phone/request" or response.status_code != 202:
            return response
        payload = request.get_json(silent=True) or {}
        if payload.get("organization_id") != fixture["organization"]:
            return response
        challenge = db.session.scalar(
            select(AuthChallenge)
            .join(Account, Account.id == AuthChallenge.account_id)
            .where(
                Account.organization_id == UUID(fixture["organization"]),
                Account.login_id == payload.get("login_id"),
                AuthChallenge.purpose == "phone",
                AuthChallenge.used_at.is_(None),
                AuthChallenge.expires_at > now(),
            )
            .order_by(AuthChallenge.created_at.desc())
            .limit(1)
        )
        if challenge and challenge.delivery_ciphertext:
            mailbox = destination.with_suffix(".delivery")
            fd = os.open(mailbox, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(decrypt_secret(challenge.delivery_ciphertext))
        return response

    run_simple("127.0.0.1", 55017, app, threaded=True)


if __name__ == "__main__":
    main()


