import base64
import os
from datetime import timedelta
from uuid import UUID

from flask import Blueprint, abort, current_app, g, jsonify, request
from sqlalchemy import select

from app.core.access_policy import ResourceScope
from app.core.auth_lifecycle import (
    audit,
    authenticated,
    challenge,
    consume,
    invalidate_challenges,
    now,
    rate_limit,
    revoke_all,
    simulator_enabled,
)
from app.core.credentials import consume_totp, encrypt_totp, hasher, password_valid
from app.extensions import db
from app.modules.auth import Account

security = Blueprint("account_security", __name__, url_prefix="/api/v1")


def fields(*keys):
    data = request.get_json(silent=True)
    if (
        not isinstance(data, dict)
        or set(data) != set(keys)
        or not all(isinstance(v, str) and len(v) <= 1024 for v in data.values())
    ):
        abort(400)
    return data


def password_ok(value):
    if not 14 <= len(value) <= 1024:
        abort(422)


def result(data, code=200):
    return jsonify(data=data, request_id=g.request_id), code


def account_for_id(account_id):
    return db.session.scalar(select(Account).where(Account.id == account_id).with_for_update())


def find_account(org, login):
    try:
        org_id = UUID(org)
    except ValueError:
        return None
    return db.session.scalar(
        select(Account)
        .where(Account.organization_id == org_id, Account.login_id == login)
        .with_for_update()
    )


def start_delivery(purpose):
    rate_limit(purpose, 10)
    if not simulator_enabled():
        abort(404)
    data = fields("organization_id", "login_id")
    account = find_account(data["organization_id"], data["login_id"])
    eligible = (
        account
        and account.active
        and account.phone_ciphertext
        and (
            (purpose == "phone" and account.temporary_password and not account.phone_verified)
            or (purpose == "reset" and account.phone_verified and not account.temporary_password)
        )
    )
    if eligible:
        invalidate_challenges(account.id, purpose)
        challenge(account, purpose, timedelta(minutes=10), deliver=True)
    db.session.commit()
    return result({"accepted": True}, 202)


@security.post("/auth/phone/request")
def request_phone():
    return start_delivery("phone")


@security.post("/auth/recovery/request")
def request_recovery():
    return start_delivery("reset")


@security.post("/auth/phone/verify")
def verify_phone():
    rate_limit("verify_phone", 12)
    if not simulator_enabled():
        abort(404)
    item = consume(fields("token")["token"], "phone")
    if not item:
        abort(401)
    account = account_for_id(item.account_id)
    if not account or not account.active or not account.temporary_password:
        abort(401)
    account.phone_verified = True
    item.delivery_ciphertext = None
    audit(account.id, account.id, "auth.phone.verified")
    db.session.commit()
    return result({"status": "verified"})


def replace_password(account, value, action):
    password_ok(value)
    if password_valid(account.password_hash, value):
        abort(422)
    account.password_hash = hasher.hash(value)
    account.failed_attempts = 0
    account.locked_until = None
    account.temporary_password = False
    revoke_all(account.id)
    invalidate_challenges(account.id, "phone", "reset", "enroll", "mfa_login")
    audit(account.id, account.id, action)


@security.post("/auth/first-login/password")
def first_password():
    rate_limit("first_password", 10)
    if not simulator_enabled():
        abort(404)
    data = fields("organization_id", "login_id", "temporary_password", "new_password")
    account = find_account(data["organization_id"], data["login_id"])
    stored = account.password_hash if account else current_app.extensions["dummy_auth_hash"]
    valid = password_valid(stored, data["temporary_password"])
    if (
        not account
        or not account.active
        or not account.temporary_password
        or not account.phone_verified
        or not valid
    ):
        abort(401)
    replace_password(account, data["new_password"], "auth.password.replaced")
    db.session.commit()
    return result({"status": "password_changed"})


@security.post("/auth/recovery/reset")
def reset_password():
    rate_limit("reset_password", 10)
    if not simulator_enabled():
        abort(404)
    data = fields("token", "new_password")
    item = consume(data["token"], "reset")
    if not item:
        abort(401)
    account = account_for_id(item.account_id)
    if (
        not account
        or not account.active
        or not account.phone_verified
        or account.temporary_password
    ):
        abort(401)
    item.delivery_ciphertext = None
    replace_password(account, data["new_password"], "auth.password.reset")
    db.session.commit()
    return result({"status": "password_changed"})


@security.post("/auth/reauthenticate")
@authenticated()
def reauthenticate(session, principal):
    rate_limit("reauthenticate", 10)
    data = fields("password", "totp")
    account = account_for_id(principal.id)
    if (
        not account
        or not account.active
        or not password_valid(account.password_hash, data["password"])
    ):
        abort(401)
    if account.totp_ciphertext and not consume_totp(account, data["totp"], now()):
        abort(401)
    db.session.refresh(session, with_for_update=True)
    if session.revoked_at:
        abort(401)
    session.fresh_at = now()
    db.session.commit()
    return result({"status": "fresh"})


@security.post("/auth/password")
@authenticated(fresh=True)
def change_password(_session, principal):
    rate_limit("change_password", 10)
    data = fields("current_password", "new_password")
    account = account_for_id(principal.id)
    if not account.active or not password_valid(account.password_hash, data["current_password"]):
        abort(401)
    replace_password(account, data["new_password"], "auth.password.changed")
    db.session.commit()
    return result({"status": "password_changed"})


@security.post("/auth/logout-all")
@authenticated(fresh=True)
def logout_all(_session, account):
    revoke_all(account.id)
    audit(account.id, account.id, "auth.sessions.revoked")
    db.session.commit()
    from app.api.auth import COOKIE, COOKIE_PATH

    response = jsonify(data={"status": "logged_out"}, request_id=g.request_id)
    response.delete_cookie(COOKIE, path=COOKIE_PATH, secure=True, httponly=True, samesite="Strict")
    return response


@security.post("/auth/mfa/enroll")
def begin_mfa():
    rate_limit("mfa_enroll", 10)
    data = fields("organization_id", "login_id", "password")
    account = find_account(data["organization_id"], data["login_id"])
    stored = account.password_hash if account else current_app.extensions["dummy_auth_hash"]
    valid = password_valid(stored, data["password"])
    if (
        not account
        or not account.active
        or account.temporary_password
        or account.totp_ciphertext
        or not valid
        or (account.locked_until and account.locked_until > now())
    ):
        abort(401)
    invalidate_challenges(account.id, "enroll")
    secret = base64.b32encode(os.urandom(20)).decode("ascii")
    token = challenge(account, "enroll", timedelta(minutes=5), payload=secret)
    db.session.commit()
    # Only a development credential holder receives the one-time enrollment material.
    return result({"challenge": token, "enrollment_secret": secret})


@security.post("/auth/mfa/verify")
def verify_mfa():
    rate_limit("mfa_verify", 12)
    data = fields("challenge", "totp")
    item = consume(data["challenge"], "enroll")
    if not item:
        abort(401)
    account = account_for_id(item.account_id)
    if not account or not account.active or account.temporary_password or account.totp_ciphertext:
        abort(401)
    account.totp_ciphertext = item.delivery_ciphertext
    if not consume_totp(account, data["totp"], now()):
        abort(401)
    item.delivery_ciphertext = None
    revoke_all(account.id)
    invalidate_challenges(account.id, "enroll")
    codes = [challenge(account, "recovery_code", timedelta(days=365)) for _ in range(8)]
    audit(account.id, account.id, "auth.mfa.enrolled")
    db.session.commit()
    return result({"recovery_codes": codes})


@security.get("/auth/permissions")
@authenticated()
def effective_permissions(_session, account):
    policy = current_app.extensions["access_policy"]
    return result(
        {
            "role_code": account.role_code,
            "module_categories": {
                module: sorted(grants)
                for (role, module), grants in policy.grants.items()
                if role == account.role_code
            },
            "note": "Categories require scope and explicit action checks.",
        }
    )


def administration(action):
    def decorator(fn):
        @authenticated(fresh=True)
        def wrapped(session, actor, *args, **kwargs):
            policy = current_app.extensions["access_policy"]
            if not policy.permits_action(actor, action, ResourceScope(actor.organization_id)):
                abort(403)
            return fn(session, actor, *args, **kwargs)

        return wrapped

    return decorator


@security.get("/admin/roles")
@authenticated()
def roles(_session, actor):
    policy = current_app.extensions["access_policy"]
    if actor.role_code != "R01" or not policy.assigned(actor.id, "L02", actor.organization_id):
        abort(403)
    return result(
        [{"code": code, "name": name} for code, name in sorted(policy.role_names.items())]
    )


@security.post("/admin/accounts", endpoint="provision_account")
@administration("users.account.create")
def provision(_session, actor):
    rate_limit("provision_account", 10)
    if not simulator_enabled():
        abort(404)
    data = fields("login_id", "role_code", "temporary_password", "phone")
    policy = current_app.extensions["access_policy"]
    if data["role_code"] not in policy.role_codes or not 1 <= len(data["login_id"]) <= 100:
        abort(422)
    from re import fullmatch

    if not fullmatch(r"\+[1-9][0-9]{7,14}", data["phone"]):
        abort(422)
    password_ok(data["temporary_password"])
    if find_account(str(actor.organization_id), data["login_id"]):
        abort(409)
    target = Account(
        organization_id=actor.organization_id,
        login_id=data["login_id"],
        role_code=data["role_code"],
        password_hash=hasher.hash(data["temporary_password"]),
        active=True,
        temporary_password=True,
        phone_ciphertext=encrypt_totp(data["phone"]),
    )
    db.session.add(target)
    from sqlalchemy.exc import IntegrityError

    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        abort(409)
    audit(actor.id, target.id, "users.account.create")
    db.session.commit()
    return result({"account_id": str(target.id), "status": "pending_first_login"}, 201)


@security.post("/admin/accounts/<uuid:account_id>/deactivate", endpoint="deactivate_account")
@administration("users.account.deactivate")
def deactivate(_session, actor, account_id):
    target = account_for_id(account_id)
    if not target or target.organization_id != actor.organization_id:
        abort(404)
    if target.id == actor.id:
        abort(409)
    target.active = False
    revoke_all(target.id)
    invalidate_challenges(target.id, "phone", "reset", "enroll", "mfa_login", "recovery_code")
    audit(actor.id, target.id, "users.account.deactivate")
    db.session.commit()
    return result({"status": "deactivated"})
