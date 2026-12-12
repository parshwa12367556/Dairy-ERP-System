from flask import Blueprint, current_app, g, jsonify
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db

health = Blueprint("foundation_health", __name__)


@health.get("/")
def index():
    return jsonify(
        data={"service": "shree-milk-bank", "status": "available"}, request_id=g.request_id
    )


@health.get("/health/live")
def live():
    return jsonify(data={"status": "live"}, request_id=g.request_id)


@health.get("/health/ready")
def ready():
    try:
        with db.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        current_app.logger.warning("Database readiness check failed")
        return jsonify(
            error={"code": "database_unavailable", "message": "Service not ready"},
            request_id=g.request_id,
        ), 503
    return jsonify(data={"status": "ready"}, request_id=g.request_id)
