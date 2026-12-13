from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from werkzeug.exceptions import UnprocessableEntity

from app import create_app
from app.api.supply import decimal_value


def test_supply_routes_register_with_development_gate():
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://test:test@127.0.0.1:5432/smb_test",
            "AUTH_ENABLED": True,
            "SUPPLY_DEV_ENABLED": True,
            "JWT_SECRET_KEY": "test-jwt-secret-key-which-is-at-least-32-chars",
            "AUTH_TOTP_KEY": Fernet.generate_key().decode(),
        }
    )
    rules = {rule.rule for rule in app.url_map.iter_rules()}
    assert "/api/v1/inventory/reservations/fefo" in rules
    assert "/api/v1/suppliers" in rules
    assert "/api/v1/procurement/receipts" in rules
    assert "/api/v1/transport/trips/<uuid:id>/dispatch" in rules
    assert "/api/v1/inventory/issues" in rules
    assert "/api/v1/procurement/returns/<uuid:id>/approve" in rules


def test_supply_decimal_values_are_exact_and_positive_only():
    app = create_app(
        {
            "APP_ENV": "testing",
            "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://test:test@127.0.0.1:5432/smb_test",
        }
    )
    with app.test_request_context():
        assert decimal_value("12.345600", positive=True) == Decimal("12.345600")
        with pytest.raises(UnprocessableEntity):
            decimal_value("0", positive=True)
