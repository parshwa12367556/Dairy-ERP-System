import pytest
from sqlalchemy.exc import OperationalError

from app import create_app
from app.extensions import db


def fixture_url():
    return "postgresql+psycopg://synthetic:example-secret@127.0.0.1:1/smb_test"


@pytest.fixture()
def app():
    return create_app({"APP_ENV": "testing", "SQLALCHEMY_DATABASE_URI": fixture_url()})


def test_requires_postgresql():
    with pytest.raises(ValueError, match="DATABASE_URL"):
        create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://"})


def test_production_requires_secrets():
    with pytest.raises(ValueError, match="strong"):
        create_app(
            {
                "APP_ENV": "production",
                "SQLALCHEMY_DATABASE_URI": fixture_url(),
                "SECRET_KEY": None,
                "JWT_SECRET_KEY": None,
            }
        )


@pytest.mark.parametrize("path", ["/", "/health/live"])
def test_public_routes(app, path):
    response = app.test_client().get(path)
    assert response.status_code == 200
    assert response.json["request_id"] == response.headers["X-Request-ID"]
    assert "example-secret" not in response.get_data(as_text=True)


def test_readiness_failure_sanitizes_error(app, monkeypatch):
    with app.app_context():

        def failed():
            raise OperationalError("SELECT 1", {}, Exception("example-secret"))

        monkeypatch.setattr(db.engine, "connect", failed)
        response = app.test_client().get("/health/ready")
    assert response.status_code == 503
    assert response.json["error"]["code"] == "database_unavailable"
    assert "example-secret" not in response.get_data(as_text=True)


def test_protected_routes_are_unimplemented(app):
    response = app.test_client().get("/api/v1/farmers")
    assert response.status_code == 404
    assert response.json["error"]["code"] == "not_found"


def test_method_error_preserves_allow_header(app):
    response = app.test_client().post("/health/live")
    assert response.status_code == 405
    assert "GET" in response.headers["Allow"]
