import os
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def settings(overrides=None):
    config = {
        "APP_ENV": os.getenv("APP_ENV", "development"),
        "SQLALCHEMY_DATABASE_URI": os.getenv("DATABASE_URL"),
        "SECRET_KEY": os.getenv("SECRET_KEY"),
        "JWT_SECRET_KEY": os.getenv("JWT_SECRET_KEY"),
        "CORS_ALLOWED_ORIGINS": tuple(
            origin.strip()
            for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        ),
        "TESTING": False,
        "AUTH_DEV_SIMULATOR": os.getenv("AUTH_DEV_SIMULATOR", "0") == "1",
        "FINANCE_DEV_ENABLED": os.getenv("FINANCE_DEV_ENABLED", "0") == "1",
        "MILK_DEV_ENABLED": os.getenv("MILK_DEV_ENABLED", "0") == "1",
        "AMCS_MANUAL_FALLBACK": os.getenv("AMCS_MANUAL_FALLBACK", "0") == "1",
        "OFFLINE_DEV_ENABLED": os.getenv("OFFLINE_DEV_ENABLED", "0") == "1",
        "DISTRIBUTION_DEV_ENABLED": os.getenv("DISTRIBUTION_DEV_ENABLED", "0") == "1",
        "DISTRIBUTION_DEV_POSTING": os.getenv("DISTRIBUTION_DEV_POSTING", "0") == "1",
        "ENTERPRISE_DEV_ENABLED": os.getenv("ENTERPRISE_DEV_ENABLED", "0") == "1",
        "MANUFACTURING_DEV_ENABLED": os.getenv("MANUFACTURING_DEV_ENABLED", "0") == "1",
        "AMCS_DEV_ENABLED": os.getenv("AMCS_DEV_ENABLED", "0") == "1",
        "SUPPLY_DEV_ENABLED": os.getenv("SUPPLY_DEV_ENABLED", "0") == "1",
        "AUTH_ENABLED": os.getenv("AUTH_ENABLED", "0") == "1",
        "AUTH_TOTP_KEY": os.getenv("AUTH_TOTP_KEY"),
        "AUTH_MATRIX_PATH": Path(__file__).resolve().parents[2]
        / "docs/requirements/T002_Permission_Matrix_V4.csv",
        "JWT_ACCESS_TOKEN_EXPIRES": timedelta(minutes=15),
        "JWT_TOKEN_LOCATION": ["headers"],
        "JWT_ENCODE_ISSUER": "shree-milk-bank",
        "JWT_DECODE_ISSUER": "shree-milk-bank",
        "JWT_ENCODE_AUDIENCE": "shree-milk-bank-api",
        "JWT_DECODE_AUDIENCE": "shree-milk-bank-api",
        "SQLALCHEMY_ENGINE_OPTIONS": {
            "pool_pre_ping": True,
            "pool_size": 4,
            "max_overflow": 2,
            "hide_parameters": True,
            "connect_args": {"connect_timeout": 3, "options": "-c timezone=UTC"},
        },
        "MAX_CONTENT_LENGTH": 1024 * 1024,
    }
    config.update(overrides or {})
    env = config["APP_ENV"]
    if env not in {"development", "testing", "production"}:
        raise ValueError("APP_ENV must be development, testing or production")
    try:
        url = make_url(config["SQLALCHEMY_DATABASE_URI"] or "")
    except ArgumentError:
        raise ValueError("DATABASE_URL must be a valid PostgreSQL URL") from None
    if url.drivername != "postgresql+psycopg" or not url.database or not url.username:
        raise ValueError("DATABASE_URL must use postgresql+psycopg and name a user and database")
    config["TESTING"] = env == "testing"
    if env == "production":
        secret = config["SECRET_KEY"]
        jwt_secret = config["JWT_SECRET_KEY"]
        if not all(isinstance(value, str) and len(value) >= 32 for value in (secret, jwt_secret)):
            raise ValueError(
                "Production requires separate strong SECRET_KEY and JWT_SECRET_KEY values"
            )
        if secret == jwt_secret:
            raise ValueError("Production secrets must differ")
        config.update(
            SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax"
        )
    if config["OFFLINE_DEV_ENABLED"] and (env == "production" or not config["MILK_DEV_ENABLED"]):
        raise ValueError("Offline replay requires development milk workflows")
    if config["DISTRIBUTION_DEV_ENABLED"] and (
        env == "production" or not config["MANUFACTURING_DEV_ENABLED"]
    ):
        raise ValueError("Synthetic distribution requires development manufacturing")
    if config["DISTRIBUTION_DEV_POSTING"] and not config["DISTRIBUTION_DEV_ENABLED"]:
        raise ValueError("Synthetic sales posting requires development distribution")
    if config["ENTERPRISE_DEV_ENABLED"] and (
        env == "production" or not config["AUTH_ENABLED"] or not config["SUPPLY_DEV_ENABLED"]
    ):
        raise ValueError("Synthetic enterprise workflows require development authentication and supply")
    if config["MANUFACTURING_DEV_ENABLED"] and (
        env == "production" or not config["MILK_DEV_ENABLED"] or not config["SUPPLY_DEV_ENABLED"]
    ):
        raise ValueError("Synthetic manufacturing requires development milk and supply workflows")
    if config["AMCS_DEV_ENABLED"] and (env == "production" or not config["MILK_DEV_ENABLED"]):
        raise ValueError("Simulated AMCS requires development milk workflows")
    if config["SUPPLY_DEV_ENABLED"] and (env == "production" or not config["AUTH_ENABLED"]):
        raise ValueError("Synthetic supply workflows require development authentication")
    if config["FINANCE_DEV_ENABLED"] and (env == "production" or not config["MILK_DEV_ENABLED"]):
        raise ValueError("Synthetic finance requires development milk workflows")
    if config["MILK_DEV_ENABLED"] and (env == "production" or not config["AUTH_ENABLED"]):
        raise ValueError("Synthetic milk workflows require development authentication")
    if config["AUTH_ENABLED"]:
        if env == "production":
            raise ValueError("Authentication rollout remains disabled in production")
        jwt_secret = config["JWT_SECRET_KEY"]
        if not isinstance(jwt_secret, str) or len(jwt_secret) < 32:
            raise ValueError("Authentication requires a strong JWT_SECRET_KEY")
        try:
            Fernet((config["AUTH_TOTP_KEY"] or "").encode("ascii"))
        except (ValueError, UnicodeError) as exc:
            raise ValueError("Authentication requires a valid AUTH_TOTP_KEY") from exc
    return config
