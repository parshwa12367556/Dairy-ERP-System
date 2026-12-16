import json
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "openapi" / "financial.json"
d = json.loads(p.read_text(encoding="utf-8"))

bucket_props = {
    "not_yet_due": {"type": "integer"},
    "1-30": {"type": "integer"},
    "31-60": {"type": "integer"},
    "61-90": {"type": "integer"},
    "over_90": {"type": "integer"},
    "no_due_date": {"type": "integer"},
}
amount_props = {
    k: {"type": "string"}
    for k in ["not_yet_due", "1-30", "31-60", "61-90", "over_90", "no_due_date"]
}
summary_pay = {
    "type": "object",
    "required": ["outstanding", "item_count", "buckets", "bucket_amounts"],
    "properties": {
        "outstanding": {"type": "string"},
        "item_count": {"type": "integer"},
        "buckets": {"type": "object", "properties": bucket_props, "additionalProperties": False},
        "bucket_amounts": {"type": "object", "properties": amount_props, "additionalProperties": False},
    },
}
summary_rec = {
    "type": "object",
    "required": ["outstanding", "item_count", "buckets", "bucket_amounts", "verified_receipts", "allocated_receipts", "unapplied_receipts"],
    "properties": {
        "outstanding": {"type": "string"},
        "item_count": {"type": "integer"},
        "buckets": {"type": "object", "properties": bucket_props, "additionalProperties": False},
        "bucket_amounts": {"type": "object", "properties": amount_props, "additionalProperties": False},
        "verified_receipts": {"type": "string"},
        "allocated_receipts": {"type": "string"},
        "unapplied_receipts": {"type": "string"},
    },
}
item_schema = {
    "type": "object",
    "required": ["source", "source_id", "original", "settled", "outstanding", "due_date", "aging_days", "aging_bucket", "currency", "as_of"],
    "properties": {
        "source": {"type": "string"},
        "source_id": {"type": "string"},
        "invoice_id": {"type": "string"},
        "expense_id": {"type": "string"},
        "payroll_id": {"type": "string"},
        "collection_id": {"type": "string"},
        "supplier_id": {"type": "string"},
        "supplier_name": {"type": "string"},
        "supplier_code": {"type": "string"},
        "customer_id": {"type": "string"},
        "customer_name": {"type": "string"},
        "customer_code": {"type": "string"},
        "order_id": {"type": "string"},
        "employee_id": {"type": "string"},
        "employee_name": {"type": "string"},
        "employee_code": {"type": "string"},
        "farmer_id": {"type": "string"},
        "farmer_name": {"type": "string"},
        "farmer_code": {"type": "string"},
        "reference": {"type": ["string", "null"]},
        "original": {"type": "string"},
        "settled": {"type": "string"},
        "outstanding": {"type": "string"},
        "due_date": {"type": ["string", "null"]},
        "aging_days": {"type": ["integer", "null"]},
        "aging_bucket": {"type": "string"},
        "currency": {"type": "string"},
        "as_of": {"type": "string", "format": "date"},
    },
}
# due_date for expense/payroll/farmer may be date object isoformat string - serialized as string, ok.
# reference for payroll missing? Actually items vary; reference may be absent for payroll. Keep not required beyond core.
# Adjust: payroll items have no reference key. So reference not in required. Good.

d["paths"]["/accounting/aging"] = {
    "get": {
        "summary": "Read payable and receivable aging",
        "parameters": [
            {"name": "as_of", "in": "query", "schema": {"type": "string", "format": "date"}},
            {"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": 1, "maximum": 100}},
            {"name": "after", "in": "query", "schema": {"type": "string", "format": "uuid"}},
            {"name": "branch_id", "in": "query", "schema": {"type": "string", "format": "uuid"}},
            {"name": "supplier_id", "in": "query", "schema": {"type": "string", "format": "uuid"}},
            {"name": "customer_id", "in": "query", "schema": {"type": "string", "format": "uuid"}},
            {"name": "status", "in": "query", "schema": {"type": "string", "enum": ["outstanding", "settled", "all"]}},
            {"name": "aging_bucket", "in": "query", "schema": {"type": "string", "enum": ["not_yet_due", "1-30", "31-60", "61-90", "over_90", "no_due_date"]}},
        ],
        "responses": {
            "200": {
                "description": "Aging report",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "required": ["data"],
                            "properties": {
                                "data": {
                                    "type": "object",
                                    "required": ["as_of", "currency", "summary", "items", "next_cursor"],
                                    "properties": {
                                        "as_of": {"type": "string", "format": "date"},
                                        "currency": {"type": "string", "const": "INR"},
                                        "summary": {
                                            "type": "object",
                                            "required": ["accounts_payable", "accounts_receivable", "total_outstanding"],
                                            "properties": {
                                                "accounts_payable": summary_pay,
                                                "accounts_receivable": summary_rec,
                                                "total_outstanding": {"type": "string"},
                                            },
                                        },
                                        "items": {"type": "array", "items": item_schema},
                                        "next_cursor": {"type": ["string", "null"]},
                                    },
                                }
                            },
                        }
                    }
                },
            },
            "401": {"$ref": "#/components/responses/Unauthorized"},
            "403": {"description": "Authorization denied", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}},
            "404": {"description": "Record unavailable", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}},
            "422": {"description": "Invalid input", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}},
            "400": {"description": "Malformed request", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}},
        },
        "description": "Read-only aging. Outstanding derives from verified settlements and allocations as of the Asia/Kolkata date. No payment is executed. Invoices without due_date use no_due_date bucket.",
    }
}
p.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
print("paths", len(d["paths"]))
