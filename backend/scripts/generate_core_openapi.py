import json
import os
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.fernet import Fernet

from app import create_app


def openapi_path(rule):
    return re.sub(r"<(?:uuid:)?([^>]+)>", r"{\1}", rule).replace("<", "{").replace(">", "}")


def path_parameters(rule):
    parameters = []
    for name in re.findall(r"<(?:uuid:)?([^>]+)>", rule):
        parameters.append({
            "in": "path",
            "name": name,
            "required": True,
            "schema": {"type": "string", "format": "uuid"} if "id" in name or name == "period_id" else {"type": "string"},
        })
    return parameters


def main():
    test_url = os.environ["TEST_DATABASE_URL"]
    if not test_url or not test_url.rsplit("/", 1)[-1].endswith("_test"):
        raise SystemExit("TEST_DATABASE_URL must target a database ending in _test")
    app = create_app({
        "APP_ENV": "testing",
        "SQLALCHEMY_DATABASE_URI": test_url,
        "AUTH_ENABLED": True,
        "AUTH_TOTP_KEY": Fernet.generate_key().decode(),
        "JWT_SECRET_KEY": secrets.token_hex(32),
        "MILK_DEV_ENABLED": True,
        "AMCS_DEV_ENABLED": True,
        "OFFLINE_DEV_ENABLED": True,
        "FINANCE_DEV_ENABLED": True,
        "SUPPLY_DEV_ENABLED": True,
        "MANUFACTURING_DEV_ENABLED": True,
        "DISTRIBUTION_DEV_ENABLED": True,
        "ENTERPRISE_DEV_ENABLED": True,
        "DISTRIBUTION_DEV_POSTING": True,
    })
    paths = {}
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith("/api/v1/"):
            continue
        path = openapi_path(rule.rule)
        methods = {
            method.lower()
            for method in rule.methods
            if method in {"GET", "POST", "PATCH", "DELETE"}
        }
        for method in methods:
            operation = {
                "operationId": str(rule.endpoint).replace(".", "_") + "_" + method,
                "summary": "Synthetic ERP endpoint; use module-specific contract where available.",
                "security": [{"bearerAuth": []}],
                "parameters": path_parameters(rule.rule),
                "responses": {
                    "400": {"description": "Malformed or missing request"},
                    "401": {"$ref": "#/components/responses/Unauthorized"},
                    "403": {"description": "Forbidden by role or scope"},
                    "404": {"description": "Organization-scoped record unavailable"},
                    "422": {"description": "Invalid business or request data"},
                    "428": {"description": "Fresh authentication or ETag required"},
                },
            }
            if method in {"post", "patch"}:
                operation["requestBody"] = {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "additionalProperties": True,
                            }
                        }
                    },
                }
            operation["responses"]["200"] = {
                "description": "Successful read or mutation",
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/Envelope"}
                    }
                },
            }
            if method == "post":
                operation["responses"]["201"] = {
                    "description": "Created",
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/Envelope"}
                        }
                    },
                }
            paths.setdefault(path, {})[method] = operation

    document = {
        "openapi": "3.1.0",
        "info": {
            "title": "Shree Milk Bank Synthetic API Route Coverage",
            "version": "0041",
            "description": "Route inventory for synthetic development. Detailed schemas are in financial.json and manufacturing.json.",
        },
        "servers": [{"url": "/api/v1"}],
        "security": [{"bearerAuth": []}],
        "paths": dict(sorted(paths.items())),
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
            },
            "responses": {
                "Unauthorized": {
                    "description": "Authentication required",
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/Envelope"}
                        }
                    },
                }
            },
            "schemas": {
                "Envelope": {
                    "type": "object",
                    "required": ["data", "request_id"],
                    "properties": {
                        "data": {},
                        "request_id": {"type": "string"},
                    },
                }
            },
        },
    }
    destination = Path(__file__).resolve().parents[1] / "openapi" / "core.json"
    destination.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(destination)
    print("paths", len(paths))


if __name__ == "__main__":
    main()
