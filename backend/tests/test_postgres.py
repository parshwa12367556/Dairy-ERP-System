import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models import Branch, CollectionDraft, Farmer, Organization
from app.modules.auth import Account, SecurityAudit
from app.modules.enterprise import (
    AccountingPeriodCloseRequest,
    ExpenseCategory,
    ExpenseClaim,
    Notification,
    NotificationAttempt,
    NotificationPreference,
)
from app.modules.finance import AccountingPeriod

pytestmark = pytest.mark.postgres


@pytest.fixture()
def postgres():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to an isolated PostgreSQL database")
    database = make_url(url).database or ""
    if not database.endswith("_test"):
        pytest.fail("TEST_DATABASE_URL database name must end with _test")
    app = create_app({"APP_ENV": "testing", "SQLALCHEMY_DATABASE_URI": url})
    path = Path(__file__).resolve().parents[1] / "migrations"
    config = Config(str(path / "alembic.ini"))
    config.set_main_option("script_location", str(path))
    with app.app_context():
        command.upgrade(config, "head")
        yield app
        db.session.rollback()


def test_migrations_and_real_readiness(postgres):
    assert postgres.test_client().get("/health/ready").status_code == 200
    org = Organization(code=uuid4().hex, name="Synthetic")
    db.session.add(org)
    db.session.commit()
    assert db.session.get(Organization, org.id) is not None


def test_unique_constraint_rollback(postgres):
    code = uuid4().hex
    db.session.add_all([Organization(code=code, name="One"), Organization(code=code, name="Two")])
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    assert db.session.scalar(select(Organization).where(Organization.code == code)) is None


def test_scoped_fk_and_quantity_check(postgres):
    org, other = (Organization(code=uuid4().hex, name="Synthetic") for _ in range(2))
    db.session.add_all([org, other])
    db.session.flush()
    branch = Branch(organization_id=org.id, code="BR", name="Synthetic")
    db.session.add(branch)
    db.session.flush()
    fields = {"branch_id": branch.id, "code": uuid4().hex, "name": "Synthetic"}
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.add(Farmer(organization_id=other.id, **fields))
        db.session.flush()
    farmer = Farmer(organization_id=org.id, **fields)
    db.session.add(farmer)
    db.session.flush()
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.add(
            CollectionDraft(
                organization_id=org.id,
                branch_id=branch.id,
                farmer_id=farmer.id,
                business_date=date(2026, 12, 12),
                shift="morning",
                quantity_litres=Decimal(-1),
            )
        )
        db.session.flush()
    db.session.rollback()


def test_enterprise_expense_duplicate_and_positive_guard(postgres):
    org = Organization(code=uuid4().hex, name="Enterprise synthetic")
    db.session.add(org)
    db.session.flush()
    account = Account(
        organization_id=org.id,
        login_id="enterprise-expense",
        password_hash="synthetic",
        role_code="R06",
        active=True,
    )
    category = ExpenseCategory(organization_id=org.id, code="SYN", name="Synthetic expense")
    db.session.add_all((account, category))
    db.session.flush()
    claim = ExpenseClaim(
        organization_id=org.id,
        category_id=category.id,
        reference="EXP-" + uuid4().hex[:8],
        description="Synthetic controlled expense",
        amount=Decimal("12.5000"),
        expense_date=date(2026, 12, 13),
        submitted_by=account.id,
    )
    db.session.add(claim)
    db.session.flush()
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.add(
            ExpenseClaim(
                organization_id=org.id,
                category_id=category.id,
                reference=claim.reference,
                description="Duplicate synthetic expense",
                amount=Decimal("1.0000"),
                expense_date=date(2026, 12, 13),
                submitted_by=account.id,
            )
        )
        db.session.flush()
    db.session.rollback()


def test_enterprise_notification_operation_is_duplicate_safe(postgres):
    org = Organization(code=uuid4().hex, name="Notification synthetic")
    db.session.add(org)
    db.session.flush()
    recipient = Account(
        organization_id=org.id,
        login_id="enterprise-notification",
        password_hash="synthetic",
        role_code="R10",
        active=True,
    )
    db.session.add(recipient)
    db.session.flush()
    operation = uuid4()
    db.session.add(
        Notification(
            organization_id=org.id,
            operation_id=operation,
            recipient_id=recipient.id,
            category="synthetic",
            payload='{"safe":true}',
        )
    )
    db.session.flush()
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.add(
            Notification(
                organization_id=org.id,
                operation_id=operation,
                recipient_id=recipient.id,
                category="synthetic",
                payload='{"duplicate":true}',
            )
        )
        db.session.flush()
    db.session.rollback()


def test_notification_worker_backoff_preference_and_attempts(postgres):
    from app.core.notification_worker import MAX_ATTEMPTS, process_notification

    org = Organization(code=uuid4().hex, name="Notification worker synthetic")
    db.session.add(org)
    db.session.flush()
    recipient = Account(
        organization_id=org.id,
        login_id="notification-worker",
        password_hash="synthetic",
        role_code="R10",
        active=True,
    )
    db.session.add(recipient)
    db.session.flush()
    disabled = Notification(
        organization_id=org.id,
        operation_id=uuid4(),
        recipient_id=recipient.id,
        category="disabled_category",
        payload='{"safe":true}',
    )
    failing = Notification(
        organization_id=org.id,
        operation_id=uuid4(),
        recipient_id=recipient.id,
        category="failing_category",
        payload='{"force_failure":true}',
    )
    db.session.add_all([
        NotificationPreference(
            account_id=recipient.id,
            category="disabled_category",
            enabled=False,
        ),
        disabled,
        failing,
    ])
    db.session.commit()

    assert process_notification(disabled) == "disabled"
    assert db.session.get(Notification, disabled.id).status == "disabled"
    assert db.session.get(Notification, failing.id).status == "queued"

    for _ in range(MAX_ATTEMPTS):
        result = process_notification(failing)
        assert result == "failed"
        db.session.refresh(failing)
        if failing.status == "failed":
            break
    assert failing.status == "failed"
    assert failing.attempt_count == MAX_ATTEMPTS
    assert failing.next_attempt_at is None
    attempts = list(db.session.scalars(
        select(NotificationAttempt).where(
            NotificationAttempt.notification_id == failing.id
        ).order_by(NotificationAttempt.attempt_no)
    ))
    assert len(attempts) == MAX_ATTEMPTS
    assert all(row.outcome == "failed" for row in attempts)


def test_notification_concurrent_claim_and_expired_claim_recovery(postgres):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta
    from uuid import UUID

    from app.core.notification_worker import claim_next_notification

    org = Organization(code=uuid4().hex, name="Concurrent notification synthetic")
    db.session.add(org)
    db.session.flush()
    recipient = Account(
        organization_id=org.id,
        login_id="notification-concurrency",
        password_hash="synthetic",
        role_code="R10",
        active=True,
    )
    db.session.add(recipient)
    db.session.flush()
    notifications = [
        Notification(
            organization_id=org.id,
            operation_id=uuid4(),
            recipient_id=recipient.id,
            category="concurrency",
            payload='{"safe":true}',
        )
        for _ in range(2)
    ]
    db.session.add_all(notifications)
    db.session.commit()

    def claim(_index):
        app = create_app({
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": os.environ["TEST_DATABASE_URL"],
        })
        with app.app_context():
            row = claim_next_notification(owner=f"worker-{uuid4().hex[:8]}")
            return str(row.id) if row is not None else None

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(pool.map(claim, range(2)))
    claimed_ids = [UUID(row) for row in claimed if row is not None]
    assert len(claimed_ids) == 2
    assert len(set(claimed_ids)) == 2

    target = db.session.get(Notification, claimed_ids[0])
    target.status = "delivering"
    target.claim_token = uuid4()
    target.claim_owner = "crashed-worker"
    target.claim_expires_at = db.session.execute(
        select(func.now())
    ).scalar_one() - timedelta(seconds=1)
    db.session.commit()
    from app.core.notification_worker import recover_expired_claims
    assert recover_expired_claims() >= 1
    db.session.refresh(target)
    assert target.status == "queued"
    assert target.claim_token is None
    assert target.claim_owner is None
    assert target.claim_expires_at is None


def test_notification_stale_claim_no_duplicate_and_worker_cli_once(postgres):
    from datetime import timedelta

    from app.core.auth_lifecycle import now
    from app.core.notification_worker import (
        SimulatorNotificationProvider,
        claim_next_notification,
        process_notification,
    )

    org = Organization(code=uuid4().hex, name="Notification stale claim synthetic")
    db.session.add(org)
    db.session.flush()
    recipient = Account(
        organization_id=org.id,
        login_id="notification-stale",
        password_hash="synthetic",
        role_code="R10",
        active=True,
    )
    db.session.add(recipient)
    db.session.flush()
    notification = Notification(
        organization_id=org.id,
        operation_id=uuid4(),
        recipient_id=recipient.id,
        category="stale",
        payload='{"safe":true}',
    )
    db.session.add(notification)
    db.session.commit()

    claimed = claim_next_notification(owner="original-worker", claim_seconds=30)
    original_claim = claimed.claim_token
    claimed.status = "queued"
    claimed.claim_token = uuid4()
    claimed.claim_owner = "recovery-worker"
    claimed.claim_expires_at = now() + timedelta(seconds=30)
    db.session.commit()
    assert process_notification(
        claimed,
        SimulatorNotificationProvider(),
        claim_token=original_claim,
    ) == "skipped_claim_changed"
    db.session.refresh(claimed)
    assert claimed.status == "queued"
    assert len(list(db.session.scalars(
        select(NotificationAttempt).where(
            NotificationAttempt.notification_id == claimed.id
        )
    ))) == 0

    reclaimed = claim_next_notification(owner="recovery-worker")
    assert process_notification(
        reclaimed,
        SimulatorNotificationProvider(),
        claim_token=reclaimed.claim_token,
    ) == "delivered"
    db.session.refresh(reclaimed)
    attempts = list(db.session.scalars(
        select(NotificationAttempt).where(
            NotificationAttempt.notification_id == reclaimed.id
        )
    ))
    assert reclaimed.status == "delivered"
    assert len(attempts) == 1
    assert attempts[0].outcome == "delivered"


def test_security_audit_history_is_immutable(postgres):
    org = Organization(code=uuid4().hex, name="Audit synthetic")
    db.session.add(org)
    db.session.flush()
    account = Account(
        organization_id=org.id,
        login_id="audit-fixture",
        password_hash="synthetic",
        role_code="R12",
        active=True,
    )
    db.session.add(account)
    db.session.flush()
    row = SecurityAudit(
        actor_id=account.id,
        subject_id=account.id,
        action="financial.audit.fixture",
        request_id=uuid4().hex,
        resource_type="financial",
        resource_id=uuid4(),
    )
    db.session.add(row)
    db.session.commit()
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.execute(
            select(SecurityAudit).where(SecurityAudit.id == row.id)
        )
        db.session.execute(
            text("UPDATE security_audit SET action='tampered' WHERE id=:id"),
            {"id": row.id},
        )
    db.session.rollback()
    with pytest.raises(IntegrityError), db.session.begin_nested():
        db.session.execute(
            text("DELETE FROM security_audit WHERE id=:id"),
            {"id": row.id},
        )
    db.session.rollback()
    assert db.session.get(SecurityAudit, row.id) is not None


def test_enterprise_period_close_is_independent(postgres):
    org = Organization(code=uuid4().hex, name="Close synthetic")
    db.session.add(org)
    db.session.flush()
    period = AccountingPeriod(
        organization_id=org.id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        closed=False,
    )
    requester = Account(
        organization_id=org.id,
        login_id="enterprise-close",
        password_hash="synthetic",
        role_code="R06",
        active=True,
    )
    db.session.add_all((period, requester))
    db.session.flush()
    close = AccountingPeriodCloseRequest(
        period_id=period.id,
        requested_by=requester.id,
        evidence="Synthetic close validation",
    )
    db.session.add(close)
    db.session.flush()
    close.approved_by = requester.id
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()
