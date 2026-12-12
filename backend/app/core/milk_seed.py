from zoneinfo import ZoneInfo

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select, text

from app.core.auth_lifecycle import now
from app.core.directory_seed import SEED_CODE
from app.extensions import db
from app.modules.auth import Account
from app.modules.branches import Organization
from app.modules.pricing import MilkRateChart
from app.modules.quality import MilkQualityPolicy


@click.command("seed-local-milk")
@with_appcontext
def seed_local_milk():
    """Seed isolated illustrative quality policies and unapproved rate drafts."""
    if current_app.config["APP_ENV"] != "development" or not current_app.config["MILK_DEV_ENABLED"]:
        raise click.ClickException("Enable the synthetic development milk feature first")
    db.session.execute(text("SELECT pg_advisory_xact_lock(14015005)"))
    org = db.session.scalar(select(Organization).where(Organization.code == SEED_CODE))
    if not org:
        raise click.ClickException("Create the isolated synthetic directory first")
    maker = db.session.scalar(
        select(Account).where(
            Account.organization_id == org.id,
            Account.login_id == "synthetic-admin",
            Account.role_code == "R01",
            Account.active.is_(True),
        )
    )
    if not maker:
        raise click.ClickException("Synthetic directory maker is unavailable")
    counts = [0, 0]
    for milk in ("cow", "buffalo"):
        policy = db.session.scalar(
            select(MilkQualityPolicy.id).where(
                MilkQualityPolicy.organization_id == org.id,
                MilkQualityPolicy.milk_type == milk,
                MilkQualityPolicy.revision == 1,
            )
        )
        if not policy:
            db.session.add(
                MilkQualityPolicy(
                    organization_id=org.id,
                    milk_type=milk,
                    revision=1,
                    mode="synthetic",
                    rules={"required": ["temperature"], "bounds": {"temperature": ["0", "12"]}},
                )
            )
            counts[0] += 1
        draft = db.session.scalar(
            select(MilkRateChart.id)
            .where(
                MilkRateChart.organization_id == org.id,
                MilkRateChart.branch_id.is_(None),
                MilkRateChart.milk_type == milk,
                MilkRateChart.method == "fat_snf",
                MilkRateChart.created_by == maker.id,
                MilkRateChart.fat_rate == 450,
                MilkRateChart.snf_rate == 250,
            )
            .limit(1)
        )
        if not draft:
            db.session.add(
                MilkRateChart(
                    organization_id=org.id,
                    created_by=maker.id,
                    milk_type=milk,
                    method="fat_snf",
                    basis="L",
                    mode="synthetic",
                    status="draft",
                    start_date=now().astimezone(ZoneInfo("Asia/Kolkata")).date(),
                    fat_rate=450,
                    snf_rate=250,
                    precision=2,
                    rounding="half_up",
                    allow_density=False,
                    clr_formula={"divisor": "4", "fat_factor": "0.25", "offset": "0.44"},
                )
            )
            counts[1] += 1
    db.session.commit()
    click.echo(f"Added {counts[0]} synthetic policies and {counts[1]} unapproved draft rates.")
