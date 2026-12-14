from datetime import UTC, datetime, timedelta
from functools import wraps

from flask import abort, current_app, g, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.credentials import digest, encrypt_totp, new_secret
from app.extensions import db
from app.modules.auth import Account, AuthChallenge, AuthSession, AuthThrottle, SecurityAudit


def now():
    return datetime.now(UTC)


def rate_limit(operation, limit=25):
    clock = now()
    bucket = digest(f"{operation}:{request.remote_addr or '-'}")
    stmt = insert(AuthThrottle).values(
        bucket=bucket, attempts=1, expires_at=clock + timedelta(minutes=1)
    )
    from sqlalchemy import case

    expired = AuthThrottle.expires_at <= clock
    attempts = db.session.scalar(
        stmt.on_conflict_do_update(
            index_elements=[AuthThrottle.bucket],
            set_={
                "attempts": case((expired, 1), else_=AuthThrottle.attempts + 1),
                "expires_at": case(
                    (expired, stmt.excluded.expires_at), else_=AuthThrottle.expires_at
                ),
            },
        ).returning(AuthThrottle.attempts)
    )
    db.session.commit()
    if attempts > limit:
        abort(429)


def simulator_enabled():
    return (
        current_app.config["APP_ENV"] in {"development", "testing"}
        and current_app.config["AUTH_DEV_SIMULATOR"]
    )


def challenge(account, purpose, lifetime, *, deliver=False, payload=None):
    secret = new_secret()
    encrypted = encrypt_totp(secret if deliver else payload) if deliver or payload else None
    db.session.add(
        AuthChallenge(
            account_id=account.id,
            purpose=purpose,
            secret_hash=digest(secret),
            delivery_ciphertext=encrypted,
            expires_at=now() + lifetime,
        )
    )
    return secret


def consume(token, purpose, *, expected_account=None):
    if not isinstance(token, str) or len(token) != 43 or not token.isascii():
        return None
    condition = (
        AuthChallenge.secret_hash == digest(token),
        AuthChallenge.purpose == purpose,
    )
    if expected_account is not None:
        condition += (AuthChallenge.account_id == expected_account,)
    account_id = db.session.scalar(select(AuthChallenge.account_id).where(*condition))
    if account_id is None:
        return None
    db.session.scalar(select(Account.id).where(Account.id == account_id).with_for_update())
    item = db.session.scalar(select(AuthChallenge).where(*condition).with_for_update())
    if not item or item.used_at or item.expires_at <= now():
        return None
    item.used_at = now()
    return item


def revoke_all(account_id):
    from app.modules.offline import OfflineDevice, OfflineGrant

    db.session.execute(
        update(OfflineGrant)
        .where(
            OfflineGrant.device_id.in_(
                select(OfflineDevice.id).where(OfflineDevice.operator_id == account_id)
            ),
            OfflineGrant.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    db.session.execute(
        update(AuthSession)
        .where(AuthSession.account_id == account_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )


def invalidate_challenges(account_id, *purposes):
    db.session.execute(
        update(AuthChallenge)
        .where(
            AuthChallenge.account_id == account_id,
            AuthChallenge.used_at.is_(None),
            AuthChallenge.purpose.in_(purposes),
        )
        .values(used_at=now(), delivery_ciphertext=None)
    )


def audit(actor_id, subject_id, action, *, resource_type=None, resource_id=None):
    db.session.add(
        SecurityAudit(
            actor_id=actor_id,
            subject_id=subject_id,
            action=action,
            request_id=g.request_id,
            resource_type=resource_type,
            resource_id=resource_id,
        )
    )


def authenticated(*, fresh=False):
    def decorate(fn):
        @wraps(fn)
        @jwt_required()
        def wrapped(*args, **kwargs):
            from app.api.auth import active_session

            principal = active_session(get_jwt(), get_jwt_identity())
            if not principal:
                abort(401)
            session, account = principal
            if fresh and (not session.fresh_at or now() - session.fresh_at > timedelta(minutes=5)):
                abort(403, description="Fresh authentication required")
            return fn(session, account, *args, **kwargs)

        return wrapped

    return decorate
