from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import abort, current_app

from app.core.auth_lifecycle import now
from app.core.directory_policy import policy
from app.extensions import db
from app.modules.branches import Organization
from app.modules.settlements import SettlementDutyGrant

# R02 first/second assignments are independent and separately provisioned.
ACTIONS = {
    "prepare": ("M08", "create", "R06", None),
    "payments.settlement.approve": ("M08", "approve", "R02", "first"),
    "settlement.reject": ("M08", "reject", "R02", "first"),
    "payment.second_authorize": ("M08", "approve", "R02", "second"),
    "payments.transaction.execute": ("M08", "update", "R01", None),
    "payment.reconcile": ("M08", "update", "R01", None),
    "journal.reverse.request": ("M14", "create", "R06", None),
    "accounting.journal.reverse": ("M14", "approve", "R02", "reverse"),
}


def synthetic(actor):
    if not current_app.config["FINANCE_DEV_ENABLED"]:
        abort(404)
    org = db.session.get(Organization, actor.organization_id)
    test = current_app.testing and org and org.code.startswith("SMB-MILK-TEST-")
    if not org or (org.code != "SMB-DIRECTORY-SYNTHETIC" and not test):
        abort(403)


def can_act(actor, organization_id, action):
    rule = ACTIONS.get(action)
    if not actor or not actor.active or actor.organization_id != organization_id or not rule:
        return False
    module, category, role, duty = rule
    p = policy()
    return (
        actor.role_code == role
        and category in p.grants.get((role, module), ())
        and p.assigned(actor.id, "L02", organization_id)
        and (duty is None or db.session.get(SettlementDutyGrant, (actor.id, duty)) is not None)
    )


def financial_action(actor, organization_id, action):
    synthetic(actor)
    if not can_act(actor, organization_id, action):
        abort(403)


def scope_read(actor, settlement, farmer):
    synthetic(actor)
    if actor.organization_id != settlement.organization_id:
        abort(404)
    if not can_read(actor, farmer, settlement.branch_id):
        abort(403)


def can_read(actor, farmer, branch_id):
    p = policy()
    if (
        not actor.active
        or actor.organization_id != farmer.organization_id
        or "read" not in p.grants.get((actor.role_code, "M08"), ())
    ):
        return False
    if actor.role_code in {"R01", "R02", "R06"}:
        return p.assigned(actor.id, "L02", actor.organization_id)
    if actor.role_code == "R03":
        return p.assigned(actor.id, "L03", branch_id)
    return (
        actor.role_code == "R11"
        and farmer.active
        and farmer.account_id == actor.id
        and p.assigned(actor.id, "L05", actor.id)
    )


def business_today():
    return now().astimezone(ZoneInfo("Asia/Kolkata")).date()


def cycle_start(day):
    if day.day == 13:
        return day.replace(day=3)
    if day.day == 23:
        return day.replace(day=13)
    if day.day == 3:
        prior = day.replace(day=1) - timedelta(days=1)
        return prior.replace(day=23)
    raise ValueError("Settlement dates must be the 3rd, 13th or 23rd")


def upcoming_cycles(day, months=2):
    start = day.year * 12 + day.month - 1
    return [
        cycle
        for month in range(start, start + months)
        for cycle in (date(month // 12, month % 12 + 1, n) for n in (3, 13, 23))
        if cycle >= day
    ]


def period_bounds(day):
    return day.replace(day=1), day.replace(day=monthrange(day.year, day.month)[1]) + timedelta(
        days=1
    )


def settlement_amount(earnings, positive=Decimal(0), deductions=Decimal(0), advances=Decimal(0)):
    parts = (earnings, positive, deductions, advances)
    if any(not isinstance(value, Decimal) or not value.is_finite() or value < 0 for value in parts):
        raise ValueError("Settlement inputs must be nonnegative finite decimals")
    if deductions + advances > earnings + positive:
        raise ValueError("Deduction and recovery exceed the eligible balance")
    return earnings + positive - deductions - advances
