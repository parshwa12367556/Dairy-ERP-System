import base64
import os
from datetime import UTC, datetime
from uuid import UUID

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from app.core.credentials import consume_totp, encrypt_totp, hasher
from app.extensions import db
from app.modules.auth import Account
from app.modules.branches import Organization


@click.command("create-local-account")
@click.argument("organization_id", type=click.UUID)
@click.argument("login_id")
@click.argument("role_code")
@with_appcontext
def create_local_account(organization_id: UUID, login_id: str, role_code: str):
    """Provision a single development identity without assigning business scope."""
    if current_app.config["APP_ENV"] != "development":
        raise click.ClickException("Available only in development")
    policy = current_app.extensions["access_policy"]
    if role_code not in policy.role_codes or not 1 <= len(login_id) <= 100:
        raise click.ClickException("Invalid role or login ID")
    if db.session.get(Organization, organization_id) is None:
        raise click.ClickException("Organization does not exist")
    existing = db.session.scalar(
        select(Account.id).where(
            Account.organization_id == organization_id, Account.login_id == login_id
        )
    )
    if existing:
        raise click.ClickException("Account already exists")
    password = click.prompt("New password", hide_input=True, confirmation_prompt=True)
    if not 14 <= len(password) <= 1024:
        raise click.ClickException("Password length must be 14 through 1024 characters")
    account = Account(
        organization_id=organization_id,
        login_id=login_id,
        role_code=role_code,
        password_hash=hasher.hash(password),
        active=True,
    )
    if role_code in policy.privileged:
        secret = base64.b32encode(os.urandom(20)).decode("ascii")
        click.echo(f"Enroll in your authenticator locally, then clear this terminal: {secret}")
        account.totp_ciphertext = encrypt_totp(secret)
        otp = click.prompt("Authenticator code", hide_input=True)
        if not consume_totp(account, otp, datetime.now(UTC)):
            raise click.ClickException("Verification failed; account was not created")
    db.session.add(account)
    db.session.commit()
    click.echo("Development account created without assigned business scope.")


@click.command("seed-permission-matrix")
@with_appcontext
def seed_permission_matrix():
    """Snapshot the canonical coarse permission values; invent no action grants."""
    from sqlalchemy.dialects.postgresql import insert

    from app.modules.access import PermissionSnapshot

    policy = current_app.extensions["access_policy"]
    expected = {key: ",".join(sorted(value)) for key, value in policy.grants.items()}
    existing = {
        (row.role_code, row.module_code): row.allowed
        for row in db.session.scalars(select(PermissionSnapshot))
    }
    if any(key not in expected or expected[key] != value for key, value in existing.items()):
        raise click.ClickException("Existing snapshot differs from the approved matrix")
    payload = [
        {"role_code": key[0], "module_code": key[1], "allowed": value}
        for key, value in expected.items()
        if key not in existing
    ]
    if payload:
        db.session.execute(insert(PermissionSnapshot).values(payload).on_conflict_do_nothing())
    actual = {
        (row.role_code, row.module_code): row.allowed
        for row in db.session.scalars(select(PermissionSnapshot))
    }
    if actual != expected:
        raise click.ClickException("Snapshot verification failed")
    db.session.commit()
    click.echo(f"Verified {len(actual)} rows and {len(actual) * 11} values.")


@click.command("read-simulated-auth-delivery")
@click.argument("organization_id", type=click.UUID)
@click.argument("login_id")
@click.argument("purpose", type=click.Choice(["phone", "reset"]))
@with_appcontext
def read_simulated_delivery(organization_id, login_id, purpose):
    """Retrieve a simulated delivery locally, never through a public endpoint."""
    from app.core.auth_lifecycle import now, simulator_enabled
    from app.core.credentials import decrypt_secret
    from app.modules.auth import AuthChallenge

    if not simulator_enabled() or current_app.config["APP_ENV"] != "development":
        raise click.ClickException("Local development simulator is disabled")
    delivery = db.session.scalar(
        select(AuthChallenge)
        .join(Account, Account.id == AuthChallenge.account_id)
        .where(
            Account.organization_id == organization_id,
            Account.login_id == login_id,
            AuthChallenge.purpose == purpose,
            AuthChallenge.used_at.is_(None),
            AuthChallenge.expires_at > now(),
        )
        .order_by(AuthChallenge.created_at.desc())
        .limit(1)
    )
    if not delivery or not delivery.delivery_ciphertext:
        raise click.ClickException("No pending simulated delivery")
    click.echo(decrypt_secret(delivery.delivery_ciphertext))


@click.command("seed-local-identities")
@click.argument("organization_id", type=click.UUID)
@with_appcontext
def seed_local_identities(organization_id):
    """Create inactive synthetic identities without credentials, scopes or grants."""
    if current_app.config["APP_ENV"] != "development":
        raise click.ClickException("Available only in development")
    if db.session.get(Organization, organization_id) is None:
        raise click.ClickException("Synthetic organization does not exist")
    for role in ("R01", "R02", "R03", "R04", "R05", "R06", "R11", "R12"):
        login = f"synthetic-{role.lower()}"
        if db.session.scalar(
            select(Account.id).where(
                Account.organization_id == organization_id, Account.login_id == login
            )
        ):
            continue
        from app.core.credentials import new_secret

        db.session.add(
            Account(
                organization_id=organization_id,
                login_id=login,
                role_code=role,
                password_hash=hasher.hash(new_secret()),
                active=False,
            )
        )
    db.session.commit()
    click.echo("Synthetic identities present. No credentials or access were issued.")
