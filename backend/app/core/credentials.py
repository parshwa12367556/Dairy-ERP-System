import base64
import hashlib
import hmac
import secrets
import struct

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from flask import current_app

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def password_valid(stored_hash, password):
    try:
        return hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def digest(secret):
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


def new_secret():
    return secrets.token_urlsafe(32)


def encrypt_totp(secret):
    return _fernet().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_secret(ciphertext):
    return _fernet().decrypt(ciphertext.encode("ascii")).decode("ascii")


def _fernet():
    return Fernet(current_app.config["AUTH_TOTP_KEY"].encode("ascii"))


def totp_code(secret, step):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    value = hmac.digest(key, struct.pack(">Q", step), "sha1")
    offset = value[-1] & 15
    number = struct.unpack(">I", value[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1000000:06d}"


def consume_totp(account, supplied, now):
    if not account.totp_ciphertext or len(supplied) != 6 or not supplied.isascii():
        return False
    try:
        secret = _fernet().decrypt(account.totp_ciphertext.encode("ascii")).decode("ascii")
    except InvalidToken:
        return False
    step = int(now.timestamp()) // 30
    for candidate in (step - 1, step, step + 1):
        if account.last_totp_step is not None and candidate <= account.last_totp_step:
            continue
        if hmac.compare_digest(totp_code(secret, candidate), supplied):
            account.last_totp_step = candidate
            return True
    return False
