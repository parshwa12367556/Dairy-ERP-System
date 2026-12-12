import re
from uuid import UUID

from flask import abort, request

PLACE_FIELDS = {"address": 240, "village": 120, "taluka": 120, "district": 120, "state": 120}


def body(allowed, required=()):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.keys() - set(allowed) or set(required) - data.keys():
        abort(400)
    return data


def typed_id(value):
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        abort(422)


def text_value(value, length):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > length:
        abort(422)
    return value.strip()


def phone(value):
    if not isinstance(value, str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
        abort(422)
    return value


def contacts(data, allowed):
    return {
        key: (phone(value) if key == "contact" else text_value(value, allowed[key]))
        for key, value in data.items()
        if key in allowed
    }


def precondition(entity):
    header = request.headers.get("If-Match", "")
    if not header:
        abort(428)
    if header != f'"{entity.version}"':
        abort(412)


def search(statement, model):
    query = request.args.get("q", "").strip()
    if len(query) > 100:
        abort(422)
    if query:
        from sqlalchemy import or_

        statement = statement.where(
            or_(
                model.name.icontains(query, autoescape=True),
                model.code.icontains(query, autoescape=True),
            )
        )
    limit = request.args.get("limit", "50")
    if not limit.isdecimal() or len(limit) > 3 or not 1 <= int(limit) <= 100:
        abort(422)
    cursor = request.args.get("after")
    if cursor:
        statement = statement.where(model.id > typed_id(cursor))
    return statement.order_by(model.id).limit(int(limit))
