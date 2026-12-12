from uuid import uuid4
from zoneinfo import ZoneInfo

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select, text

from app.api.farmers import fingerprint
from app.core.auth_lifecycle import now, simulator_enabled
from app.core.credentials import encrypt_totp, hasher
from app.extensions import db
from app.modules.access import ScopeAssignment
from app.modules.auth import Account, SecurityAudit
from app.modules.branches import Branch, BranchShift, ManagerAssignment, Organization, branch_number
from app.modules.farmers import Farmer, farmer_number

SEED_CODE = "SMB-DIRECTORY-SYNTHETIC"


@click.command("seed-local-directory")
@with_appcontext
def seed_local_directory():
    """Create an isolated development directory with hidden credential prompts."""
    if current_app.config["APP_ENV"] != "development" or not simulator_enabled():
        raise click.ClickException(
            "Enable local development authentication and its simulator first"
        )
    db.session.execute(text("SELECT pg_advisory_xact_lock(12013004)"))
    existing = db.session.scalar(select(Organization).where(Organization.code == SEED_CODE))
    if existing:
        expected = {
            "synthetic-admin": "R01",
            "synthetic-manager-1": "R03",
            "synthetic-manager-2": "R03",
            "synthetic-operator-1": "R04",
            "synthetic-operator-2": "R04",
        }
        reserved = dict(
            db.session.execute(
                select(Account.login_id, Account.role_code).where(
                    Account.organization_id == existing.id, Account.login_id.in_(expected)
                )
            ).all()
        )
        if reserved != expected:
            raise click.ClickException("Existing seed organization differs; no records changed")
        click.echo("Synthetic directory already present. No records changed.")
        return

    org = Organization(code=SEED_CODE, name="Synthetic directory for local development")
    db.session.add(org)
    db.session.flush()

    def staff(login, role):
        password = click.prompt(
            f"Set a password for {login}", hide_input=True, confirmation_prompt=True
        )
        if not 14 <= len(password) <= 1024:
            raise click.ClickException("Password length must be 14 through 1024 characters")
        account = Account(
            organization_id=org.id,
            login_id=login,
            role_code=role,
            password_hash=hasher.hash(password),
            active=True,
        )
        db.session.add(account)
        db.session.flush()
        return account

    admin = staff("synthetic-admin", "R01")
    db.session.add(ScopeAssignment(account_id=admin.id, scope_code="L02", resource_id=org.id))
    for i in (1, 2):
        branch = Branch(
            organization_id=org.id,
            name=f"Synthetic branch {i}",
            code=f"BR{db.session.scalar(select(branch_number.next_value())):03d}",
            active=True,
            contact=f"+1555010234{i}",
            address=f"Synthetic property {i}",
            village="Fixture",
            district="Fixture",
            state="Maharashtra",
        )
        db.session.add(branch)
        db.session.flush()
        manager = staff(f"synthetic-manager-{i}", "R03")
        operator = staff(f"synthetic-operator-{i}", "R04")
        db.session.add(
            ManagerAssignment(organization_id=org.id, branch_id=branch.id, account_id=manager.id)
        )
        db.session.add_all(
            ScopeAssignment(account_id=principal.id, scope_code="L03", resource_id=branch.id)
            for principal in (manager, operator)
        )
        db.session.add_all(
            BranchShift(branch_id=branch.id, name=label) for label in ("morning", "evening")
        )
        code = f"F{db.session.scalar(select(farmer_number.next_value())):06d}"
        phone = f"+1555010245{i}"
        account = Account(
            organization_id=org.id,
            login_id=code,
            active=False,
            role_code="R11",
            password_hash=hasher.hash(phone),
            temporary_password=True,
            phone_ciphertext=encrypt_totp(phone),
        )
        db.session.add(account)
        db.session.flush()
        farmer = Farmer(
            organization_id=org.id,
            branch_id=branch.id,
            account_id=account.id,
            code=code,
            name=f"Synthetic farmer {i}",
            address="Synthetic property",
            village="Fixture",
            state="Maharashtra",
            cow=True,
            status="pending",
            active=False,
            registered_by=admin.id,
            registration_date=now().astimezone(ZoneInfo("Asia/Kolkata")).date(),
        )
        farmer.duplicate_key = fingerprint(farmer, phone)
        db.session.add(farmer)
    db.session.add(
        SecurityAudit(
            actor_id=admin.id,
            subject_id=admin.id,
            action="development.directory.seed",
            request_id=uuid4().hex,
        )
    )
    db.session.commit()
    click.echo(
        "Created two synthetic branches and seven synthetic accounts. Enroll staff MFA before use."
    )
