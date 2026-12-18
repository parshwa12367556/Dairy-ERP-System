import json
from datetime import timedelta
from os import getpid
from socket import gethostname
from uuid import uuid4

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from app.core.auth_lifecycle import now
from app.extensions import db
from app.modules.enterprise import (
    Notification,
    NotificationAttempt,
    NotificationPreference,
)

MAX_ATTEMPTS = 5
DEFAULT_CLAIM_SECONDS = 300


def backoff(attempt_count):
    return timedelta(seconds=min(900, 30 * (2 ** max(0, attempt_count - 1))))


class SimulatorNotificationProvider:
    name = "notification-simulator-v1"

    def send(self, notification):
        payload = json.loads(notification.payload)
        if payload.get("simulate") == "timeout":
            raise TimeoutError("simulated provider timeout")
        if payload.get("simulate") == "unknown":
            return {"provider": self.name, "outcome": "unknown", "idempotency_key": str(notification.operation_id)}
        if payload.get("force_failure") is True:
            raise RuntimeError("simulated delivery failure")
        return {
            "provider": self.name,
            "recipient_id": str(notification.recipient_id),
            "category": notification.category,
        }


def preference_disabled(notification):
    preference = db.session.scalar(
        select(NotificationPreference).where(
            NotificationPreference.account_id == notification.recipient_id,
            NotificationPreference.category == notification.category,
        )
    )
    return preference is not None and not preference.enabled


def resolve_template(notification):
    payload = json.loads(notification.payload)
    template_code = payload.get("template_code")
    if template_code is not None:
        from app.modules.enterprise import NotificationTemplate
        template = db.session.scalar(
            select(NotificationTemplate).where(
                NotificationTemplate.organization_id == notification.organization_id,
                NotificationTemplate.code == template_code,
            ).order_by(NotificationTemplate.revision.desc())
        )
        if template is None:
            raise ValueError("notification template missing")
        variables = payload.get("template_variables")
        if not isinstance(variables, dict):
            raise ValueError("notification template variables invalid")
        try:
            template.subject.format(**variables)
            template.body.format(**variables)
        except (KeyError, ValueError, AttributeError):
            raise ValueError("notification template variables invalid") from None


def recover_expired_claims(now_time=None):
    now_time = now_time or now()
    recovered = db.session.execute(
        select(Notification)
        .where(
            Notification.status == "delivering",
            Notification.claim_expires_at.is_not(None),
            Notification.claim_expires_at <= now_time,
        )
        .with_for_update(skip_locked=True)
    )
    count = 0
    for notification in recovered.scalars():
        notification.status = "queued"
        notification.next_attempt_at = now_time
        notification.last_error = "processing claim expired; recovered for retry"
        notification.claim_token = None
        notification.claim_owner = None
        notification.claim_expires_at = None
        count += 1
    if count:
        db.session.commit()
    return count


def claim_next_notification(owner=None, claim_seconds=DEFAULT_CLAIM_SECONDS):
    recover_expired_claims()
    owner = owner or f"{gethostname()}:{getpid()}"
    claim_token = uuid4()
    expires = now() + timedelta(seconds=max(30, min(claim_seconds, 3600)))
    notification = db.session.scalar(
        select(Notification)
        .where(
            Notification.status == "queued",
            (Notification.next_attempt_at.is_(None))
            | (Notification.next_attempt_at <= now()),
        )
        .order_by(Notification.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not notification:
        return None
    notification.status = "delivering"
    notification.claim_token = claim_token
    notification.claim_owner = owner[:80]
    notification.claim_expires_at = expires
    db.session.commit()
    return notification


def process_notification(notification, provider=None, claim_token=None):
    provider = provider or SimulatorNotificationProvider()
    if claim_token is not None:
        db.session.refresh(notification)
        if notification.status != "delivering" or notification.claim_token != claim_token:
            return "skipped_claim_changed"
    if preference_disabled(notification):
        notification.status = "disabled"
        notification.last_error = None
        notification.claim_token = None
        notification.claim_owner = None
        notification.claim_expires_at = None
        db.session.commit()
        return "disabled"
    try:
        resolve_template(notification)
    except (ValueError, json.JSONDecodeError) as exc:
        notification.attempt_count += 1
        attempt_no = notification.attempt_count
        evidence = str(exc)[:240]
        db.session.add(NotificationAttempt(
            notification_id=notification.id,
            attempt_no=attempt_no,
            outcome="failed",
            evidence=evidence,
        ))
        if attempt_no >= MAX_ATTEMPTS:
            notification.status = "failed"
            notification.next_attempt_at = None
        else:
            notification.status = "queued"
            notification.next_attempt_at = now() + backoff(attempt_no)
        notification.last_error = evidence
        notification.claim_token = None
        notification.claim_owner = None
        notification.claim_expires_at = None
        db.session.commit()
        return "failed"
    notification.attempt_count += 1
    attempt_no = notification.attempt_count
    try:
        evidence = provider.send(notification)
    except TimeoutError:
        outcome = "unknown"
        evidence = "simulated provider timeout"
    except (RuntimeError, ValueError, TypeError) as exc:
        outcome = "failed"
        evidence = "simulated delivery failure" if isinstance(exc, RuntimeError) else "delivery failure"
    else:
        evidence_text = json.dumps(evidence, sort_keys=True, separators=(",", ":"))
        db.session.add(NotificationAttempt(
            notification_id=notification.id,
            attempt_no=attempt_no,
            outcome="delivered",
            evidence=evidence_text[:240],
        ))
        notification.status = "delivered"
        notification.delivered_at = now()
        notification.next_attempt_at = None
        notification.last_error = None
        notification.claim_token = None
        notification.claim_owner = None
        notification.claim_expires_at = None
        db.session.commit()
        return "delivered"

    db.session.add(NotificationAttempt(
        notification_id=notification.id,
        attempt_no=attempt_no,
        outcome=outcome,
        evidence=evidence[:240],
    ))
    if attempt_no >= MAX_ATTEMPTS:
        notification.status = "failed"
        notification.next_attempt_at = None
    else:
        notification.status = "queued"
        notification.next_attempt_at = now() + backoff(attempt_no)
    notification.last_error = evidence[:240]
    notification.claim_token = None
    notification.claim_owner = None
    notification.claim_expires_at = None
    db.session.commit()
    return outcome


def run_notification_worker(limit=25, provider=None):
    processed = []
    for _ in range(max(1, min(limit, 100))):
        notification = claim_next_notification()
        if not notification:
            break
        claim_token = notification.claim_token
        processed.append(process_notification(notification, provider, claim_token=claim_token))
    return processed


@click.command("run-notification-worker")
@click.option("--batch", type=click.IntRange(1, 100), default=25)
@click.option("--interval", type=click.FloatRange(0.1, 3600), default=5.0)
@click.option("--once", is_flag=True)
@with_appcontext
def run_notification_worker_command(batch, interval, once):
    import signal
    import time

    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        while not stopping:
            processed = run_notification_worker(batch)
            if processed:
                current_app.logger.info(
                    "notification worker batch processed=%s delivered=%s failed_or_unknown=%s",
                    len(processed),
                    processed.count("delivered"),
                    processed.count("failed") + processed.count("unknown"),
                )
            if once:
                break
            time.sleep(interval)
    finally:
        db.session.remove()
