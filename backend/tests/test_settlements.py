import base64
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from test_auth import PASSWORD
from test_branch_farmer import user
from test_milk_intake import draft, intake, open_shift, post, rate, review  # noqa: F401
from test_postgres import postgres  # noqa: F401

from app.core.credentials import encrypt_totp, totp_code
from app.core.finance_seed import seed_chart
from app.core.settlement_policy import cycle_start, settlement_amount, upcoming_cycles
from app.extensions import db
from app.models import (
    Account,
    AccountingPeriod,
    Farmer,
    FarmerPayable,
    JournalEntry,
    JournalLine,
    PaymentExecutionIntent,
    PaymentProviderEvent,
    ScopeAssignment,
    SettlementDutyGrant,
)

PAY = "/api/v1/payments"


def test_cycle_dates_and_exact_settlement_amount():
    assert cycle_start(date(2027, 1, 3)) == date(2026, 12, 23)
    assert upcoming_cycles(date(2026, 12, 12), 1) == [date(2026, 12, 13), date(2026, 12, 23)]
    assert settlement_amount(
        Decimal("392.50"), Decimal("7.50"), Decimal(20), Decimal(30)
    ) == Decimal(350)
    assert settlement_amount(Decimal(10), advances=Decimal(10)) == 0
    with pytest.raises(ValueError):
        settlement_amount(Decimal(10), deductions=Decimal(11))
    with pytest.raises(ValueError):
        cycle_start(date(2026, 12, 12))


def genuine_login(ctx, account, secret, *, fresh=True):
    step = int(time.time()) // 30
    data = {
        "organization_id": str(account.organization_id),
        "login_id": account.login_id,
        "password": PASSWORD,
        "totp": totp_code(secret, step - 1),
    }
    client = ctx.app.test_client()
    logged = client.post("/api/v1/auth/login", json=data)
    assert logged.status_code == 200, logged.json
    headers = {"Authorization": "Bearer " + logged.json["data"]["access_token"]}
    if fresh:
        refreshed = client.post(
            "/api/v1/auth/reauthenticate",
            json={"password": PASSWORD, "totp": totp_code(secret, step)},
            headers=headers,
        )
        assert refreshed.status_code == 200, refreshed.json
    return headers


@pytest.fixture()
def finance(request):
    ctx = request.getfixturevalue("intake")
    farmer = db.session.get(Farmer, UUID(ctx.farmer))
    org = farmer.organization_id
    admin = db.session.scalar(
        select(Account).where(Account.organization_id == org, Account.role_code == "R01")
    )
    secret = base64.b32encode(os.urandom(20)).decode()
    admin.totp_ciphertext = encrypt_totp(secret)
    maker, maker_otp = user(admin, "R06", enrolled=True)
    first, first_otp = user(admin, "R02", enrolled=True)
    second, second_otp = user(admin, "R02", enrolled=True)
    assert len({admin.id, maker.id, first.id, second.id}) == 4
    for principal in (maker, first, second):
        db.session.add(ScopeAssignment(account_id=principal.id, scope_code="L02", resource_id=org))
    for reviewer, duty in ((first, "first"), (first, "reverse"), (second, "second")):
        db.session.add(SettlementDutyGrant(account_id=reviewer.id, duty=duty))
    seed_chart(org)
    db.session.commit()
    ctx.executor = genuine_login(ctx, admin, secret)
    ctx.maker = genuine_login(ctx, maker, maker_otp)
    ctx.first = genuine_login(ctx, first, first_otp)
    ctx.second = genuine_login(ctx, second, second_otp)
    ctx.organization_id = org
    ctx.account_admin = admin
    return ctx


def milk(ctx):
    rate(ctx)
    open_shift(ctx)
    created = draft(ctx)
    path, version = review(ctx, created)
    result = post(ctx, path + "/finalize", "operator", version=version)
    assert result.status_code == 200, result.json
    return created.json["data"]["id"]


def settlement_payload(ctx):
    cycle = upcoming_cycles(ctx.day + timedelta(days=1))[0]
    return {"farmer_id": ctx.farmer, "cycle_date": cycle.isoformat(), "include_overdue": True}


def prepared_payment(ctx, *, concurrent=False, branch=False):
    payload = settlement_payload(ctx)
    assert post(ctx, PAY + "/settlements", "executor", payload).status_code == 403
    if concurrent:

        def prepare(_):
            return ctx.app.test_client().post(PAY + "/settlements", headers=ctx.maker, json=payload)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(prepare, range(2)))
        assert sorted(x.status_code for x in responses) == [201, 409]
        made = next(x for x in responses if x.status_code == 201)
    elif branch:
        payload.pop("farmer_id")
        payload["branch_id"] = ctx.branch
        response = post(ctx, PAY + "/settlements", "maker", payload)
        assert response.status_code == 201 and len(response.json["data"]) == 1
        made = ctx.client.get(
            PAY + "/settlements/" + response.json["data"][0]["id"], headers=ctx.maker
        )
    else:
        made = post(ctx, PAY + "/settlements", "maker", payload)
    assert made.status_code == (200 if branch else 201), made.json
    assert made.json["data"]["amount"] == "392.5000"
    uri = PAY + "/settlements/" + made.json["data"]["id"]
    submitted = post(ctx, uri + "/submit", "maker", version=made.headers["ETag"])
    assert submitted.status_code == 200, submitted.json
    assert (
        post(ctx, uri + "/approve", "maker", version=submitted.headers["ETag"]).status_code == 403
    )
    first = post(ctx, uri + "/approve", "first", version=submitted.headers["ETag"])
    assert first.status_code == 200, first.json
    requested = post(ctx, PAY + "/requests", "maker", {"settlement_id": made.json["data"]["id"]})
    assert requested.status_code == 201, requested.json
    path = PAY + "/requests/" + requested.json["data"]["id"]
    assert (
        post(
            ctx,
            path + "/execute",
            "executor",
            {"scenario": "success"},
            version=requested.headers["ETag"],
            key="early",
        ).status_code
        == 403
    )
    assert (
        post(
            ctx, path + "/second-authorize", "first", version=requested.headers["ETag"]
        ).status_code
        == 403
    )
    second = post(ctx, path + "/second-authorize", "second", version=requested.headers["ETag"])
    assert second.status_code == 200, second.json
    return path, second.headers["ETag"]


def test_four_people_settlement_concurrent_execute_and_trial_balance(finance):
    ctx = finance
    collection_id = milk(ctx)
    path, version = prepared_payment(ctx, concurrent=True)
    payment_id = UUID(path.rsplit("/", 1)[1])
    for actor in ("maker", "first", "second", "operator"):
        assert (
            post(
                ctx,
                path + "/execute",
                actor,
                {"scenario": "success"},
                version=version,
                key="unauthorized",
            ).status_code
            == 403
        )

    admin, otp = user(ctx.account_admin, "R01", enrolled=True)
    db.session.add(
        ScopeAssignment(account_id=admin.id, scope_code="L02", resource_id=ctx.organization_id)
    )
    db.session.commit()
    stale = genuine_login(ctx, admin, otp, fresh=False)
    denied = ctx.client.post(
        path + "/execute",
        json={"scenario": "success"},
        headers={**stale, "If-Match": version, "Idempotency-Key": "stale"},
    )
    assert denied.status_code == 403

    def execute(_):
        return post_on_fork(ctx, path, version, "duplicate", "same-key")

    with ThreadPoolExecutor(max_workers=2) as pool:
        received = list(pool.map(execute, range(2)))
    assert all(r.status_code == 200 for r in received), [r.json for r in received]
    assert (
        db.session.scalar(
            select(func.count())
            .select_from(PaymentExecutionIntent)
            .where(PaymentExecutionIntent.payment_id == payment_id)
        )
        == 1
    )
    intent_id = db.session.scalar(
        select(PaymentExecutionIntent.id).where(PaymentExecutionIntent.payment_id == payment_id)
    )
    from app.models import PaymentAttempt

    attempt = db.session.scalar(select(PaymentAttempt).where(PaymentAttempt.intent_id == intent_id))
    assert (
        db.session.scalar(
            select(func.count())
            .select_from(PaymentProviderEvent)
            .where(PaymentProviderEvent.attempt_id == attempt.id)
        )
        == 1
    )
    receipt = ctx.client.get(path + "/receipt", headers=ctx.executor)
    assert receipt.status_code == 200, receipt.json
    assert receipt.json["data"]["status"] == "posted"
    journal = db.session.scalar(select(JournalEntry).where(JournalEntry.payment_id == payment_id))
    assert journal.debit == journal.credit == Decimal("392.50")
    assert journal.debit_account == "farmer_payable" and journal.credit_account == "bank"
    legs = list(db.session.scalars(select(JournalLine).where(JournalLine.journal_id == journal.id)))
    assert len(legs) == 2 and legs[0].amount == legs[1].amount == journal.debit
    assert (
        db.session.scalar(
            select(func.count())
            .select_from(FarmerPayable)
            .where(FarmerPayable.collection_id == UUID(collection_id))
        )
        == 1
    )
    trial = ctx.client.get("/api/v1/accounting/trial-balance", headers=ctx.maker).json["data"]
    assert trial["balanced"] and Decimal(trial["debit"]) == Decimal(785)
    statement = ctx.client.get(f"/api/v1/farmers/{ctx.farmer}/statement", headers=ctx.maker).json[
        "data"
    ]
    assert Decimal(statement["outstanding"]) == 0
    from test_branch_farmer import headers

    owner, _ = user(ctx.account_admin, "R11")
    outsider, _ = user(ctx.account_admin, "R11")
    foreign_manager, _ = user(ctx.account_admin, "R03")
    farmer = db.session.get(Farmer, UUID(ctx.farmer))
    farmer.account_id = owner.id
    db.session.add_all(
        [
            ScopeAssignment(account_id=owner.id, scope_code="L05", resource_id=owner.id),
            ScopeAssignment(account_id=outsider.id, scope_code="L05", resource_id=outsider.id),
            ScopeAssignment(
                account_id=foreign_manager.id, scope_code="L03", resource_id=UUID(ctx.other)
            ),
        ]
    )
    db.session.commit()
    passbook = f"/api/v1/farmers/{ctx.farmer}/passbook"
    assert ctx.client.get(passbook, headers=headers(owner)).status_code == 200
    assert ctx.client.get(passbook, headers=headers(outsider)).status_code == 403
    assert ctx.client.get(passbook, headers=headers(foreign_manager)).status_code == 403

    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.execute(
            text("UPDATE journal_entries SET debit = debit WHERE id = :id"), {"id": journal.id}
        )


def post_on_fork(ctx, path, version, scenario, key):
    return ctx.app.test_client().post(
        path + "/execute",
        json={"scenario": scenario},
        headers={**ctx.executor, "If-Match": version, "Idempotency-Key": key},
    )


def test_unknown_and_failed_attempts_reconcile_or_retry(finance, monkeypatch):
    ctx = finance
    milk(ctx)
    path, version = prepared_payment(ctx)
    unknown = post(
        ctx, path + "/execute", "executor", {"scenario": "timeout"}, version=version, key="timeout"
    )
    assert unknown.status_code == 200, unknown.json
    assert unknown.json["data"]["status"] == "reconciliation_required"
    assert (
        post(
            ctx,
            path + "/retry-request",
            "executor",
            {"scenario": "success"},
            version=unknown.headers["ETag"],
            key="unsafe-retry",
        ).status_code
        == 409
    )
    from app.api import settlements

    original = settlements.payment_journal

    def fail_after_journal(payment, row):
        original(payment, row)
        db.session.flush()
        raise RuntimeError("synthetic failure after writing the local journal")

    payment_id = UUID(path.rsplit("/", 1)[1])
    with monkeypatch.context() as patch:
        patch.setattr(settlements, "payment_journal", fail_after_journal)
        assert post(ctx, path + "/reconcile", "executor").status_code == 500
    assert (
        db.session.scalar(select(JournalEntry).where(JournalEntry.payment_id == payment_id)) is None
    )
    assert (
        db.session.scalar(
            select(func.count())
            .select_from(PaymentExecutionIntent)
            .where(PaymentExecutionIntent.payment_id == payment_id)
        )
        == 1
    )
    posted = post(ctx, path + "/reconcile", "executor")
    assert posted.status_code == 200 and posted.json["data"]["status"] == "posted"


def test_failed_retry_mismatch_closed_period_and_reversal(finance):
    ctx = finance
    milk(ctx)
    path, version = prepared_payment(ctx, branch=True)
    payment_id = UUID(path.rsplit("/", 1)[1])
    failed = post(
        ctx, path + "/execute", "executor", {"scenario": "failed"}, version=version, key="failed"
    )
    assert failed.status_code == 200 and failed.json["data"]["status"] == "failed"
    recovered = post(
        ctx,
        path + "/retry-request",
        "executor",
        {"scenario": "mismatch"},
        version=failed.headers["ETag"],
        key="new-attempt",
    )
    assert (
        recovered.status_code == 200
        and recovered.json["data"]["status"] == "reconciliation_required"
    )
    period = db.session.scalar(
        select(AccountingPeriod).where(AccountingPeriod.organization_id == ctx.organization_id)
    )
    period.closed = True
    db.session.commit()
    assert post(ctx, path + "/reconcile", "executor").status_code == 409
    db.session.expire_all()
    assert (
        db.session.scalar(select(JournalEntry).where(JournalEntry.payment_id == payment_id)) is None
    )
    assert (
        db.session.scalar(
            select(func.count())
            .select_from(PaymentExecutionIntent)
            .where(PaymentExecutionIntent.payment_id == payment_id)
        )
        == 2
    )
    period.closed = False
    db.session.commit()
    posted = post(ctx, path + "/reconcile", "executor")
    assert posted.status_code == 200 and posted.json["data"]["status"] == "posted"
    receipt = ctx.client.get(path + "/receipt", headers=ctx.executor)
    reversal_path = (
        "/api/v1/accounting/journals/" + receipt.json["data"]["journal_id"] + "/reversal-requests"
    )
    asked = post(ctx, reversal_path, "maker", {"reason": "Synthetic adjustment"})
    assert asked.status_code == 201, asked.json
    target = reversal_path + "/" + asked.json["data"]["id"] + "/approve"
    assert post(ctx, target, "maker").status_code == 403
    reversed_result = post(ctx, target, "first")
    assert reversed_result.status_code == 201, reversed_result.json
    assert reversed_result.json["data"]["external_payment_changed"] is False
    assert post(ctx, target, "first").status_code == 409
    trial = ctx.client.get("/api/v1/accounting/trial-balance", headers=ctx.maker).json["data"]
    assert trial["balanced"]
    assert (
        ctx.client.get(path + "/receipt", headers=ctx.executor).json["data"]["status"] == "posted"
    )
