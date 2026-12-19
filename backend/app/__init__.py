import json
import logging
from uuid import uuid4

from flask import Flask, g, has_request_context, jsonify, request
from werkzeug.exceptions import HTTPException

from app import models
from app.api.account_security import security
from app.api.amcs import amcs
from app.api.auth import active_session, auth, rejected
from app.api.bmc import bmc
from app.api.branches import branches
from app.api.distribution import customers, deliveries, distributors, sales, subscriptions
from app.api.enterprise import (
    accounting_enterprise,
    attendance,
    configuration,
    employees,
    expenses,
    leave,
    notifications,
    payroll,
    reports,
)
from app.api.farmers import farmers
from app.api.finance import accounting, financial_views
from app.api.health import health
from app.api.milk_collections import collections
from app.api.milk_quality import quality
from app.api.milk_rates import rates
from app.api.offline import offline
from app.api.operations import assets, cold_chain, maintenance
from app.api.portal import portal
from app.api.production import packaging, processing, production, recipes
from app.api.settlements import payments
from app.api.supply import inventory, procurement, suppliers
from app.api.traceability import recalls, traceability
from app.api.transport import transport
from app.config import settings
from app.core.access_policy import AccessPolicy
from app.core.auth_commands import (
    create_local_account,
    read_simulated_delivery,
    seed_local_identities,
    seed_permission_matrix,
)
from app.core.credentials import hasher, new_secret
from app.core.directory_seed import seed_local_directory
from app.core.finance_seed import seed_local_finance
from app.core.milk_seed import seed_local_milk
from app.core.notification_worker import run_notification_worker_command
from app.extensions import db, jwt, migrate


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "level": record.levelname,
                "event": record.getMessage(),
                "request_id": g.get("request_id") if has_request_context() else None,
            }
        )


def create_app(overrides=None):
    app = Flask(__name__, static_folder=None)
    app.config.update(settings(overrides))
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    app.logger.handlers = [handler]
    app.logger.propagate = False
    app.logger.setLevel(logging.INFO)

    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)
    app.extensions["foundation_models"] = models
    app.register_blueprint(health)
    if app.config["AUTH_ENABLED"]:
        app.extensions["access_policy"] = AccessPolicy(app.config["AUTH_MATRIX_PATH"])
        app.extensions["dummy_auth_hash"] = hasher.hash(new_secret())
        app.register_blueprint(auth)
        app.register_blueprint(security)
        app.register_blueprint(branches)
        app.register_blueprint(farmers)
        app.register_blueprint(portal)
        if app.config["MILK_DEV_ENABLED"]:
            app.register_blueprint(collections)
            if app.config["AMCS_DEV_ENABLED"]:
                app.register_blueprint(amcs)
            if app.config["OFFLINE_DEV_ENABLED"]:
                app.register_blueprint(offline)
            app.register_blueprint(quality)
            app.register_blueprint(rates)
            app.cli.add_command(seed_local_milk)
            if app.config["FINANCE_DEV_ENABLED"]:
                app.register_blueprint(payments)
                app.register_blueprint(accounting)
                app.register_blueprint(financial_views)
                app.cli.add_command(seed_local_finance)
        if app.config["SUPPLY_DEV_ENABLED"]:
            app.register_blueprint(inventory)
            app.register_blueprint(suppliers)
            app.register_blueprint(procurement)
            app.register_blueprint(transport)
        if app.config["MANUFACTURING_DEV_ENABLED"]:
            for blueprint in (
                bmc,
                processing,
                recipes,
                production,
                packaging,
                traceability,
                recalls,
            ):
                app.register_blueprint(blueprint)
        if app.config["DISTRIBUTION_DEV_ENABLED"]:
            for blueprint in (
                cold_chain,
                assets,
                maintenance,
                customers,
                sales,
                distributors,
                subscriptions,
                deliveries,
            ):
                app.register_blueprint(blueprint)
        if app.config["ENTERPRISE_DEV_ENABLED"]:
            for blueprint in (
                employees,
                attendance,
                leave,
                payroll,
                expenses,
                accounting_enterprise,
                reports,
                notifications,
                configuration,
            ):
                app.register_blueprint(blueprint)
        app.cli.add_command(create_local_account)
        app.cli.add_command(read_simulated_delivery)
        app.cli.add_command(seed_local_identities)
        app.cli.add_command(seed_permission_matrix)
        app.cli.add_command(seed_local_directory)
    app.cli.add_command(run_notification_worker_command)

    @app.before_request
    def assign_request_id():
        g.request_id = uuid4().hex

    @app.before_request
    def reject_cors_preflight():
        origin = request.headers.get("Origin")
        allowed = app.config["CORS_ALLOWED_ORIGINS"]
        if origin and request.method == "OPTIONS" and origin in allowed:
            return "", 204

    @app.after_request
    def cors_headers(response):
        origin = request.headers.get("Origin")
        allowed = app.config["CORS_ALLOWED_ORIGINS"]
        if origin and origin in allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Headers"] = (
                "Authorization, Content-Type, X-CSRF-Token, If-Match"
            )
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PATCH, DELETE, OPTIONS"
            )
        return response

    @app.after_request
    def response_headers(response):
        response.headers["X-Request-ID"] = g.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        db.session.rollback()
        response = error.get_response()
        response.set_data(
            app.json.dumps(
                {
                    "error": {"code": error.name.lower().replace(" ", "_"), "message": error.name},
                    "request_id": g.request_id,
                }
            )
        )
        response.content_type = "application/json"
        return response

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        db.session.rollback()
        app.logger.error(
            "Unexpected request failure (%s): %s",
            type(error).__name__,
            str(error),
        )
        return jsonify(
            error={"code": "internal_error", "message": "Internal server error"},
            request_id=g.request_id,
        ), 500

    return app


@jwt.token_in_blocklist_loader
def revoked_token(_header, claims):
    return active_session(claims, claims.get("sub")) is None


@jwt.revoked_token_loader
def revoked_response(_header, _claims):
    return rejected()


@jwt.expired_token_loader
def expired_response(_header, _claims):
    return rejected()


@jwt.invalid_token_loader
def invalid_response(_reason):
    return rejected()


@jwt.unauthorized_loader
def missing_response(_reason):
    return rejected()
