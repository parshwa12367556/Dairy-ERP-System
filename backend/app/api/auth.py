import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID

from flask import Blueprint, current_app, g, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt, get_jwt_identity, jwt_required
from sqlalchemy import select

from app.core.auth_lifecycle import audit, consume, rate_limit
from app.core.credentials import consume_totp, digest, hasher, new_secret, password_valid
from app.extensions import db
from app.modules.auth import Account, AuthSession, UsedRefresh
from app.modules.branches import Branch, ManagerAssignment

auth = Blueprint("auth", __name__, url_prefix="/api/v1/auth")
COOKIE = "smb_refresh"
COOKIE_PATH = "/api/v1/auth"


def _now():
    return datetime.now(UTC)


def rejected():
    return jsonify(
        error={"code": "invalid_credentials", "message": "Authentication failed"},
        request_id=g.request_id,
    ), 401


def _issue(account, session, refresh, csrf, now):
    token = create_access_token(str(account.id), additional_claims={"sid": str(session.id)})
    response = jsonify(data={"access_token": token, "csrf_token": csrf}, request_id=g.request_id)
    response.set_cookie(
        COOKIE,
        f"{session.id}.{refresh}",
        secure=True,
        httponly=True,
        samesite="Strict",
        path=COOKIE_PATH,
        max_age=max(0, int((session.expires_at - now).total_seconds())),
    )
    return response


def _record_failure(account, now):
    account.failed_attempts += 1
    if account.failed_attempts >= 5:
        account.locked_until = now + timedelta(minutes=15)
    db.session.commit()


def branch_alias(org_id, login_id):
    if not login_id.startswith("BR"):
        return None, True
    branch = db.session.scalar(
        select(Branch)
        .where(
            Branch.organization_id == org_id,
            Branch.code == login_id,
        )
        .with_for_update(read=True)
    )
    return (branch.id, branch.active) if branch else (None, True)


@auth.post("/login")
def login():
    rate_limit("login", 25)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - {
        "organization_id",
        "login_id",
        "password",
        "totp",
        "recovery_code",
    }:
        return rejected()
    try:
        org_id = UUID(str(data.get("organization_id")))
    except ValueError:
        return rejected()
    login_id, password, otp = data.get("login_id"), data.get("password"), data.get("totp", "")
    recovery = data.get("recovery_code", "")
    if not all(isinstance(value, str) for value in (login_id, password, otp, recovery)):
        return rejected()
    if not 1 <= len(login_id) <= 100 or not 1 <= len(password) <= 1024 or len(otp) > 6:
        return rejected()
    branch_id, branch_active = branch_alias(org_id, login_id)
    account_query = select(Account).where(Account.organization_id == org_id)
    if branch_id:
        account_query = account_query.join(
            ManagerAssignment, ManagerAssignment.account_id == Account.id
        ).where(
            ManagerAssignment.branch_id == branch_id,
            ManagerAssignment.ended_at.is_(None),
            Account.role_code == "R03",
        )
    else:
        account_query = account_query.where(Account.login_id == login_id)
    account = (
        db.session.scalar(account_query.with_for_update(of=Account)) if branch_active else None
    )
    now = _now()
    password_hash = account.password_hash if account else current_app.extensions["dummy_auth_hash"]
    valid = password_valid(password_hash, password)
    policy = current_app.extensions["access_policy"]
    if (
        not account
        or not account.active
        or account.temporary_password
        or account.role_code not in policy.role_codes
    ):
        return rejected()
    if account.locked_until and account.locked_until > now:
        return rejected()
    if account.locked_until:
        account.locked_until = None
        account.failed_attempts = 0
    requires_mfa = account.role_code in policy.privileged or bool(account.totp_ciphertext)
    checked_mfa = False
    if valid and requires_mfa and account.totp_ciphertext:
        if recovery and not otp:
            recovered = consume(recovery, "recovery_code", expected_account=account.id)
            checked_mfa = bool(recovered and recovered.account_id == account.id)
            if checked_mfa:
                audit(account.id, account.id, "auth.mfa.recovery_used")
        else:
            checked_mfa = consume_totp(account, otp, now)
    if not valid or (requires_mfa and not checked_mfa):
        _record_failure(account, now)
        return rejected()
    if hasher.check_needs_rehash(account.password_hash):
        account.password_hash = hasher.hash(password)
    refresh, csrf = new_secret(), new_secret()
    session = AuthSession(
        account_id=account.id,
        refresh_digest=digest(refresh),
        csrf_digest=digest(csrf),
        expires_at=now + timedelta(days=7),
        mfa_verified_at=now if requires_mfa else None,
    )
    account.failed_attempts = 0
    db.session.add(session)
    db.session.commit()
    return _issue(account, session, refresh, csrf, now)


def _presented_refresh():
    cookie = request.cookies.get(COOKIE, "")
    key, sep, secret = cookie.partition(".")
    csrf = request.headers.get("X-CSRF-Token", "")
    if (
        not sep
        or len(secret) != 43
        or len(csrf) != 43
        or not secret.isascii()
        or not csrf.isascii()
    ):
        return None
    try:
        return UUID(key), digest(secret), digest(csrf)
    except ValueError:
        return None


@auth.post("/refresh")
def refresh_session():
    rate_limit("refresh", 40)
    presented = _presented_refresh()
    if not presented:
        return rejected()
    sid, token_hash, csrf_hash = presented
    session = db.session.scalar(select(AuthSession).where(AuthSession.id == sid).with_for_update())
    now = _now()
    if not session or session.revoked_at or session.expires_at <= now:
        return rejected()
    account = db.session.get(Account, session.account_id)
    if not _valid_account(account, session):
        return rejected()
    if not hmac.compare_digest(session.refresh_digest, token_hash):
        used = db.session.scalar(
            select(UsedRefresh).where(
                UsedRefresh.session_id == session.id, UsedRefresh.refresh_digest == token_hash
            )
        )
        if used and hmac.compare_digest(used.csrf_digest, csrf_hash):
            session.revoked_at = now
            db.session.commit()
        return rejected()
    if not hmac.compare_digest(session.csrf_digest, csrf_hash):
        return rejected()
    db.session.add(
        UsedRefresh(
            session_id=sid, refresh_digest=session.refresh_digest, csrf_digest=session.csrf_digest
        )
    )
    new_refresh, new_csrf = new_secret(), new_secret()
    session.refresh_digest, session.csrf_digest = digest(new_refresh), digest(new_csrf)
    db.session.commit()
    return _issue(account, session, new_refresh, new_csrf, now)


def _valid_account(account, session):
    policy = current_app.extensions["access_policy"]
    return (
        account is not None
        and account.active
        and not account.temporary_password
        and account.role_code in policy.role_codes
        and (account.role_code not in policy.privileged or session.mfa_verified_at is not None)
    )


def active_session(claims, identity):
    try:
        sid, account_id = UUID(claims["sid"]), UUID(identity)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    session = db.session.get(AuthSession, sid)
    if not session or session.account_id != account_id or session.revoked_at:
        return None
    account = db.session.get(Account, account_id)
    if session.expires_at <= _now() or not _valid_account(account, session):
        return None
    return session, account


@auth.get("/me")
@jwt_required()
def me():
    principal = active_session(get_jwt(), get_jwt_identity())
    if principal is None:
        return rejected()
    _, account = principal
    return jsonify(
        data={"account_id": str(account.id), "role_code": account.role_code},
        request_id=g.request_id,
    )


@auth.post("/logout")
@jwt_required()
def logout():
    principal = active_session(get_jwt(), get_jwt_identity())
    if principal is None:
        return rejected()
    session, _ = principal
    db.session.refresh(session, with_for_update=True)
    session.revoked_at = _now()
    db.session.commit()
    response = jsonify(data={"status": "logged_out"}, request_id=g.request_id)
    response.delete_cookie(COOKIE, path=COOKIE_PATH, secure=True, httponly=True, samesite="Strict")
    return response
