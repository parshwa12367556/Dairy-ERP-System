from uuid import UUID

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select, text

from app.core.directory_seed import SEED_CODE
from app.core.settlement_policy import business_today, period_bounds
from app.extensions import db
from app.modules.auth import Account
from app.modules.branches import Organization
from app.modules.finance import AccountingPeriod, LedgerAccount
from app.modules.settlements import SettlementDutyGrant

ACCOUNTS = (
    ("raw_milk_inventory", "Raw milk inventory", "asset"),
    ("farmer_payable", "Farmer payable", "liability"),
    ("bank", "Synthetic bank", "asset"),
    ("cash", "Synthetic cash", "asset"),
)


def seed_chart(organization_id):
    existing = set(
        db.session.scalars(
            select(LedgerAccount.code).where(LedgerAccount.organization_id == organization_id)
        )
    )
    db.session.add_all(
        LedgerAccount(organization_id=organization_id, code=code, name=name, category=category)
        for code, name, category in ACCOUNTS
        if code not in existing
    )
    start, end = period_bounds(business_today())
    period = db.session.scalar(
        select(AccountingPeriod).where(
            AccountingPeriod.organization_id == organization_id,
            AccountingPeriod.start_date == start,
        )
    )
    if not period:
        db.session.add(
            AccountingPeriod(
                organization_id=organization_id, start_date=start, end_date=end, closed=False
            )
        )


@click.command("seed-local-finance")
@click.option("--first", type=click.UUID, required=True)
@click.option("--second", type=click.UUID, required=True)
@with_appcontext
def seed_local_finance(first: UUID, second: UUID):
    """Prepare the synthetic chart and explicitly nominate two separate reviewers."""
    if (
        current_app.config["APP_ENV"] != "development"
        or not current_app.config["FINANCE_DEV_ENABLED"]
    ):
        raise click.ClickException("Enable isolated development finance first")
    if first == second:
        raise click.ClickException("The first and second reviewers must be distinct")
    db.session.execute(text("SELECT pg_advisory_xact_lock(16016006)"))
    org = db.session.scalar(select(Organization).where(Organization.code == SEED_CODE))
    if not org:
        raise click.ClickException("Create the isolated synthetic directory first")
    for account_id, duty in ((first, "first"), (second, "second"), (first, "reverse")):
        user = db.session.get(Account, account_id)
        if not user or user.organization_id != org.id or user.role_code != "R02" or not user.active:
            raise click.ClickException(
                "Reviewers must be active Dairy Managers in the synthetic directory"
            )
        if not db.session.get(SettlementDutyGrant, (account_id, duty)):
            db.session.add(SettlementDutyGrant(account_id=account_id, duty=duty))
    seed_chart(org.id)
    db.session.commit()
    click.echo("Synthetic accounts, period and explicitly nominated reviewer duties are present.")
