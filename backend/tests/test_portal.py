from sqlalchemy import select
from test_branch_farmer import headers, user
from test_milk_intake import draft, open_shift, post, rate, review
from test_milk_intake import intake as intake_fixture  # noqa: F401
from test_postgres import postgres  # noqa: F401

from app.extensions import db
from app.models import Account, Branch, Farmer, ScopeAssignment

PORTAL = "/api/v1/portal"


def test_collection_reads_use_assigned_branch_and_minimal_projection(request):
    intake = request.getfixturevalue("intake_fixture")
    operator = intake.operator
    branch = intake.branch
    overview = intake.client.get(PORTAL, headers=operator)
    assert overview.status_code == 200
    data = overview.json["data"]
    assert data["screens"]["collections"]
    assert not data["screens"]["farmers"]
    assert [row["id"] for row in data["branches"]] == [branch]

    lookup = PORTAL + "/collections/farmers"
    response = intake.client.get(
        lookup, query_string={"branch_id": branch, "q": "test-f01"}, headers=operator
    )
    assert response.status_code == 200
    assert response.json["data"] == [
        {"id": intake.farmer, "code": "TEST-F01", "name": "Synthetic Intake Farmer"}
    ]
    assert (
        intake.client.get(
            lookup, query_string={"branch_id": intake.other}, headers=operator
        ).status_code
        == 403
    )
    shifts = PORTAL + "/collections/shifts"
    query = {"branch_id": branch, "date": intake.day.isoformat()}
    response = intake.client.get(shifts, query_string=query, headers=operator)
    assert response.status_code == 200
    assert {row["status"] for row in response.json["data"]} == {"unopened"}
    query["branch_id"] = intake.other
    assert intake.client.get(shifts, query_string=query, headers=operator).status_code == 403


def test_farmer_portal_uses_own_scope_and_hides_foreign_receipts(request):
    intake = request.getfixturevalue("intake_fixture")
    organization = db.session.scalar(
        select(Branch.organization_id)
        .where(Branch.code == "BR-IN")
        .where(Branch.id == intake.branch)
    )
    admin = db.session.scalar(
        select(Account).where(Account.organization_id == organization, Account.role_code == "R01")
    )
    farmer, _ = user(admin, "R11")
    db.session.add(ScopeAssignment(account_id=farmer.id, scope_code="L05", resource_id=farmer.id))
    db.session.commit()
    auth = headers(farmer)
    history = PORTAL + "/farmer/collections"
    assert intake.client.get(history, headers=auth).json["data"] == []
    rate(intake)
    open_shift(intake)
    created = draft(intake)
    path, etag = review(intake, created)
    finalized = post(intake, path + "/finalize", "operator", version=etag)
    assert finalized.status_code == 200
    receipt_url = history + "/" + created.json["data"]["id"] + "/receipt"
    assert intake.client.get(receipt_url, headers=auth).status_code == 404

    linked = db.session.get(Farmer, intake.farmer)
    linked.account_id = farmer.id
    db.session.commit()
    own = intake.client.get(history, headers=auth, query_string={"date": intake.day.isoformat()})
    assert own.status_code == 200
    assert own.json["data"][0]["payable"] == "392.5000"
    receipt = intake.client.get(receipt_url, headers=auth)
    assert receipt.status_code == 200
    assert receipt.json["data"]["receipt_type"] == "synthetic_finalized"
    assert receipt.json["data"]["branch_name"] == "Intake"
    assert intake.client.get(history, headers=intake.operator).status_code == 404
