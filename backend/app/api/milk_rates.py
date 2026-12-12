from zoneinfo import ZoneInfo

from flask import Blueprint, abort, request
from sqlalchemy import or_, select

from app.api.directory_validation import body, precondition, typed_id
from app.api.milk_common import (
    branch_for,
    business_date,
    decimal_value,
    event,
    optional_money,
    require,
    serialized,
)
from app.core.auth_lifecycle import authenticated, now
from app.core.milk_pricing import ROUNDING, calculate
from app.extensions import db
from app.modules.branches import Organization
from app.modules.pricing import MilkRateChart

rates = Blueprint("milk_rates", __name__, url_prefix="/api/v1/pricing")
FIELDS = {
    "branch_id",
    "milk_type",
    "method",
    "basis",
    "start_date",
    "end_date",
    "fat_rate",
    "snf_rate",
    "precision",
    "rounding",
    "allow_density",
    "clr_formula",
}
REQUIRED = FIELDS - {"branch_id", "end_date", "clr_formula"}


def chart_for(actor, id, action, lock=False):
    query = select(MilkRateChart).where(
        MilkRateChart.id == id, MilkRateChart.organization_id == actor.organization_id
    )
    chart = db.session.scalar(query.with_for_update() if lock else query)
    if not chart:
        abort(404)
    require(actor, action, chart.branch_id)
    return chart


def projection(chart):
    today = now().astimezone(ZoneInfo("Asia/Kolkata")).date()
    active = (
        chart.status == "approved"
        and chart.start_date <= today
        and (not chart.end_date or today < chart.end_date)
    )
    return {
        "id": str(chart.id),
        "version": chart.version,
        "status": "active" if active else chart.status,
        "branch_id": str(chart.branch_id) if chart.branch_id else None,
        "milk_type": chart.milk_type,
        "method": chart.method,
        "basis": chart.basis,
        "start_date": chart.start_date.isoformat(),
        "end_date": chart.end_date.isoformat() if chart.end_date else None,
        "fat_rate": str(chart.fat_rate),
        "snf_rate": str(chart.snf_rate),
        "precision": chart.precision,
        "rounding": chart.rounding,
        "mode": chart.mode,
    }


def applicable(organization_id, branch_id, milk_type, day):
    charts = list(
        db.session.scalars(
            select(MilkRateChart).where(
                MilkRateChart.organization_id == organization_id,
                or_(MilkRateChart.branch_id == branch_id, MilkRateChart.branch_id.is_(None)),
                MilkRateChart.milk_type == milk_type,
                MilkRateChart.status == "approved",
                MilkRateChart.mode == "synthetic",
                MilkRateChart.approved_version == MilkRateChart.version,
                MilkRateChart.start_date <= day,
                or_(MilkRateChart.end_date.is_(None), MilkRateChart.end_date > day),
            )
        )
    )
    selected = [c for c in charts if c.branch_id == branch_id] or [
        c for c in charts if c.branch_id is None
    ]
    if len(selected) != 1:
        abort(409, description="No uniquely applicable approved rate")
    return selected[0]


@rates.get("/rate-charts")
@authenticated()
def list_charts(_session, actor):
    require(actor, "pricing.read")
    query = (
        select(MilkRateChart)
        .where(MilkRateChart.organization_id == actor.organization_id)
        .order_by(MilkRateChart.created_at.desc())
        .limit(100)
    )
    return serialized([projection(c) for c in db.session.scalars(query)])


@rates.get("/rate-charts/<uuid:id>")
@authenticated()
def detail(_session, actor, id):
    # Operational users use the applicable-rate route, not draft administration.
    require(actor, "pricing.read")
    chart = chart_for(actor, id, "pricing.read")
    return serialized(projection(chart), entity=chart)


@rates.post("/rate-charts")
@authenticated(fresh=True)
def create(_session, actor):
    require(actor, "pricing.rate.create")
    data = body(FIELDS, REQUIRED)
    branch_id = typed_id(data["branch_id"]) if data.get("branch_id") else None
    if branch_id:
        branch_for(actor, branch_id, "pricing.rate.create")
    milk_type, method, basis = (data[key] for key in ("milk_type", "method", "basis"))
    if (
        milk_type not in ("cow", "buffalo")
        or method not in ("fat_only", "fat_snf")
        or basis not in ("L", "kg")
    ):
        abort(422)
    start = business_date(data["start_date"])
    end = business_date(data["end_date"]) if data.get("end_date") else None
    precision, rounding = data["precision"], data["rounding"]
    if (
        (end is not None and end <= start)
        or type(precision) is not int
        or not 0 <= precision <= 4
        or not isinstance(rounding, str)
        or rounding not in ROUNDING
        or type(data["allow_density"]) is not bool
    ):
        abort(422)
    fat, snf = decimal_value(data["fat_rate"]), decimal_value(data["snf_rate"])
    if fat < 0 or snf < 0 or (method == "fat_only" and snf):
        abort(422)
    formula = data.get("clr_formula")
    if formula is not None:
        if not isinstance(formula, dict) or formula.keys() != {"divisor", "fat_factor", "offset"}:
            abort(422)
        decimal_value(formula["divisor"], positive=True)
        decimal_value(formula["fat_factor"])
        decimal_value(formula["offset"])
    chart = MilkRateChart(
        organization_id=actor.organization_id,
        branch_id=branch_id,
        created_by=actor.id,
        milk_type=milk_type,
        method=method,
        basis=basis,
        mode="synthetic",
        status="draft",
        start_date=start,
        end_date=end,
        fat_rate=fat,
        snf_rate=snf,
        precision=precision,
        rounding=rounding,
        allow_density=data["allow_density"],
        clr_formula=formula,
    )
    db.session.add(chart)
    db.session.flush()
    event(actor, "pricing.rate.create", "rate_chart", chart.id)
    db.session.commit()
    return serialized(projection(chart), 201, chart)


@rates.post("/rate-charts/<uuid:id>/submit")
@authenticated(fresh=True)
def submit(_session, actor, id):
    chart = chart_for(actor, id, "pricing.rate.create", lock=True)
    precondition(chart)
    if chart.status != "draft" or chart.created_by != actor.id:
        abort(409)
    chart.status = "submitted"
    event(actor, "pricing.rate.submit", "rate_chart", id)
    db.session.commit()
    return serialized(projection(chart), entity=chart)


def review(actor, id, approve):
    action = "pricing.rate.approve" if approve else "pricing.rate.reject"
    # Serialize decisions in one organization before checking intersecting periods.
    db.session.scalar(
        select(Organization.id).where(Organization.id == actor.organization_id).with_for_update()
    )
    chart = chart_for(actor, id, action, lock=True)
    precondition(chart)
    if chart.created_by == actor.id:
        abort(403)
    if chart.status != "submitted":
        abort(409)
    if approve:
        query = select(MilkRateChart.id).where(
            MilkRateChart.id != chart.id,
            MilkRateChart.organization_id == chart.organization_id,
            MilkRateChart.branch_id == chart.branch_id,
            MilkRateChart.milk_type == chart.milk_type,
            MilkRateChart.method == chart.method,
            MilkRateChart.status == "approved",
            or_(MilkRateChart.end_date.is_(None), MilkRateChart.end_date > chart.start_date),
        )
        if chart.end_date:
            query = query.where(MilkRateChart.start_date < chart.end_date)
        if db.session.scalar(query.limit(1)):
            abort(409, description="Overlapping approved rate")
        chart.approved_at = now()
        chart.approved_by = actor.id
        chart.approved_version = chart.version + 1
    chart.status = "approved" if approve else "rejected"
    event(actor, action, "rate_chart", id)
    db.session.commit()
    return serialized(projection(chart), entity=chart)


@rates.post("/rate-charts/<uuid:id>/approve")
@authenticated(fresh=True)
def approve(_session, actor, id):
    return review(actor, id, True)


@rates.post("/rate-charts/<uuid:id>/reject")
@authenticated(fresh=True)
def reject(_session, actor, id):
    return review(actor, id, False)


def requested_chart(actor, branch_id, milk_type, day):
    if milk_type not in ("cow", "buffalo"):
        abort(422)
    branch = branch_for(actor, typed_id(branch_id), "pricing.read")
    return applicable(branch.organization_id, branch.id, milk_type, business_date(day))


@rates.get("/applicable-rates")
@authenticated()
def current(_session, actor):
    chart = requested_chart(
        actor,
        request.args.get("branch_id"),
        request.args.get("milk_type"),
        request.args.get("date"),
    )
    return serialized(projection(chart))


@rates.post("/calculate")
@authenticated()
def demo_calculate(_session, actor):
    fixed = {"branch_id", "milk_type", "date", "quantity", "unit", "fat"}
    values = body(fixed | {"snf", "clr", "density"}, fixed)
    chart = requested_chart(actor, values["branch_id"], values["milk_type"], values["date"])
    kwargs = {
        name: decimal_value(values[name]) for name in ("snf", "clr", "density") if name in values
    }
    try:
        result = calculate(
            chart,
            decimal_value(values["quantity"], positive=True),
            values["unit"],
            decimal_value(values["fat"]),
            **kwargs,
        )
    except ValueError:
        abort(422)
    return serialized(
        {
            "status": "provisional",
            "amount": str(result.amount),
            "rate": str(result.rate),
            "snf": optional_money(result.snf),
            "chart_id": str(chart.id),
        }
    )
