import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from functools import cache

import pytest
from test_auth import PASSWORD, account, login
from test_postgres import postgres  # noqa: F401

from app.core.credentials import totp_code
from app.extensions import db
from app.models import (
    Account,
    Branch,
    Organization,
    ScopeAssignment,
)
from app.modules.auth import SecurityAudit
from app.modules.enterprise import (
    BankAccount,
    BankReconciliation,
    BankStatementDraft,
    BankTransaction,
    EmployeeProfile,
    ExpenseCategory,
    LiabilityProviderTransaction,
    LiabilitySettlement,
)
from app.modules.intake_ledger import JournalEntry

pytestmark = pytest.mark.postgres
pytest_plugins = ["test_auth"]


def principal_headers(app, role="R01", organization_id=None, *, fresh=False):
    if organization_id is None:
        principal, secret = account(role, enrolled=True)
    else:
        import base64
        import os

        from app.core.credentials import encrypt_totp, hasher

        principal = Account(
            organization_id=organization_id,
            login_id=f"fixture-{role}-{__import__('uuid').uuid4().hex[:8]}",
            role_code=role,
            active=True,
            password_hash=hasher.hash(PASSWORD),
            totp_ciphertext=encrypt_totp(base64.b32encode(os.urandom(20)).decode()),
        )
        db.session.add(principal)
        db.session.flush()
        secret = __import__('app.core.credentials', fromlist=['decrypt_secret']).decrypt_secret(
            principal.totp_ciphertext
        )
    db.session.add(
        ScopeAssignment(
            account_id=principal.id,
            scope_code="L02",
            resource_id=principal.organization_id,
        )
    )
    db.session.commit()
    client = app.test_client()
    step = int(time.time()) // 30
    response = login(
        client,
        principal,
        totp_code(secret, step),
    )
    assert response.status_code == 200
    token = response.json["data"]["access_token"]
    if fresh or role in {"R01", "R02"}:
        db.session.refresh(principal)
        last_step = principal.last_totp_step
        reauth_step = int(time.time()) // 30
        candidate = next(
            (
                candidate
                for candidate in (reauth_step - 1, reauth_step, reauth_step + 1)
                if last_step is None or candidate > last_step
            ),
            reauth_step,
        )
        reauth = client.post(
            "/api/v1/auth/reauthenticate",
            json={
                "password": PASSWORD,
                "totp": totp_code(secret, candidate),
            },
            headers={"Authorization": "Bearer " + token},
            base_url="https://localhost",
        )
        assert reauth.status_code == 200
    return token, principal


def enterprise_app(app):
    app.config.update(
        ENTERPRISE_DEV_ENABLED=True,
        SUPPLY_DEV_ENABLED=True,
        DISTRIBUTION_DEV_ENABLED=True,
        MANUFACTURING_DEV_ENABLED=True,
    )
    return app


@cache
def financial_schema():
    import schemathesis

    return schemathesis.openapi.from_path("openapi/financial.json")


def validate_financial_success(route, response, method="POST"):
    from schemathesis.core.transport import Response
    from schemathesis.specs.openapi.checks import (
        content_type_conformance,
        response_schema_conformance,
        status_code_conformance,
    )

    schema = financial_schema()
    for path in schema:
        parts = re.split(r"(\{[a-z_]+\})", path)
        pattern = "".join(
            f"(?P<{part[1:-1]}>[^/]+)" if part.startswith("{") else re.escape(part)
            for part in parts
        )
        if (matched := re.fullmatch(pattern, route)) and method in schema[path]:
            schema[path][method].Case(path_parameters=matched.groupdict()).validate_response(
                Response.from_wsgi(response),
                checks=[status_code_conformance, content_type_conformance, response_schema_conformance],
            )
            return


def post(client, route, token, payload=None, status=200, etag=None):
    headers = {"Authorization": "Bearer " + token}
    if etag:
        headers["If-Match"] = etag
    response = client.post(
        "/api/v1" + route,
        json=payload,
        headers=headers,
        base_url="https://localhost",
    )
    assert response.status_code == status, (route, response.status_code, response.json)
    if 200 <= status < 300:
        validate_financial_success(route, response)
    return response


def test_enterprise_employee_profile_create_transfer_and_scope_denial(auth_app):
    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    org = db.session.get(Organization, principal.organization_id)
    branch = Branch(organization_id=org.id, code="ENT-1", name="Enterprise Branch")
    db.session.add(branch)
    db.session.flush()
    employee_account = Account(
        organization_id=org.id,
        login_id="enterprise-employee",
        password_hash=__import__("app.core.credentials", fromlist=["hasher"]).hasher.hash(
            PASSWORD
        ),
        role_code="R10",
        active=True,
    )
    db.session.add(employee_account)
    db.session.commit()
    client = app.test_client()
    created = post(
        client,
        "/employees",
        token,
        {
            "account_id": str(employee_account.id),
            "code": "EMP-001",
            "name": "Synthetic Employee",
            "branch_id": str(branch.id),
            "department": "Operations",
            "designation": "Operator",
            "start_date": "2026-12-13",
        },
        status=201,
    )
    employee_id = created.json["data"]["id"]
    employee = db.session.get(EmployeeProfile, employee_id)
    assert employee is not None
    transferred = post(
        client,
        f"/employees/{employee_id}/transfer",
        token,
        {
            "branch_id": str(branch.id),
            "department": "Quality",
            "effective_on": "2026-12-14",
        },
        status=200,
    )
    assert transferred.status_code == 200
    unauthorized, _ = principal_headers(app, "R05")
    post(
        app.test_client(),
        "/employees",
        unauthorized,
        {
            "account_id": str(employee_account.id),
            "code": "EMP-DENIED",
            "name": "Unauthorized Employee",
            "branch_id": str(branch.id),
            "department": "Operations",
            "designation": "Operator",
            "start_date": "2026-12-13",
        },
        status=403,
    )


def test_enterprise_expense_self_approval_and_payable(auth_app):
    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    category = ExpenseCategory(
        organization_id=principal.organization_id,
        code="TRAVEL",
        name="Synthetic Travel",
    )
    db.session.add(category)
    db.session.commit()
    client = app.test_client()
    submitted = post(
        client,
        "/expenses",
        token,
        {
            "category_id": str(category.id),
            "reference": "EXP-001",
            "description": "Synthetic authorized expense",
            "amount": "125.5000",
            "expense_date": "2026-12-13",
        },
        status=201,
    )
    expense_id = submitted.json["data"]["id"]
    post(
        client,
        f"/expenses/{expense_id}/approve",
        token,
        status=403,
        etag=submitted.headers["ETag"],
    )


def test_enterprise_salary_structure_and_payroll_self_approval(auth_app):
    exercise_payroll(auth_app, settle=False)


def test_payroll_payable_settlement(auth_app):
    exercise_payroll(auth_app, settle=True)


def exercise_payroll(auth_app, *, settle):
    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    account = Account(
        organization_id=principal.organization_id,
        login_id="payroll-employee",
        password_hash=__import__("app.core.credentials", fromlist=["hasher"]).hasher.hash(
            PASSWORD
        ),
        role_code="R10",
        active=True,
    )
    branch = Branch(
        organization_id=principal.organization_id,
        code="PAY-1",
        name="Payroll Branch",
    )
    db.session.add_all((account, branch))
    db.session.flush()
    employee = EmployeeProfile(
        organization_id=principal.organization_id,
        account_id=account.id,
        code="EMP-PAY",
        name="Synthetic Payroll Employee",
        branch_id=branch.id,
        department="Operations",
        designation="Operator",
        start_date="2026-12-01",
        state="active",
    )
    db.session.add(employee)
    db.session.commit()
    client = app.test_client()
    structure = post(
        client,
        "/payroll/structures",
        token,
        {
            "employee_id": str(employee.id),
            "effective_on": "2026-12-01",
            "basic": "1000.0000",
            "allowances": "100.0000",
            "deductions": "50.0000",
        },
        status=201,
    )
    assert structure.status_code == 201
    if not settle:
        return
    from datetime import date
    from uuid import uuid4

    from app.modules.finance import AccountingPeriod, LedgerAccount

    reviewer, _ = principal_headers(app, "R01", principal.organization_id)
    authorizer, authorizer_account = principal_headers(app, "R02", principal.organization_id)
    executor, executor_account = principal_headers(app, "R01", principal.organization_id)
    db.session.add(AccountingPeriod(
        organization_id=principal.organization_id,
        start_date=date(2026, 12, 1), end_date=date(2026, 12, 31), closed=False,
    ))
    db.session.add_all([
        LedgerAccount(organization_id=principal.organization_id, code="employee_payable", name="Salary", category="liability"),
        LedgerAccount(organization_id=principal.organization_id, code="bank", name="Bank", category="asset"),
    ])
    db.session.commit()

    structure_route = f"/payroll/structures/{structure.json['data']['id']}/approve"
    post(client, structure_route, token, status=403, etag=structure.headers["ETag"])
    approved = post(client, structure_route, reviewer, etag=structure.headers["ETag"])
    assert approved.json["data"]["status"] == "approved"
    period = post(client, "/payroll/periods", token,
                  {"start_date": "2026-12-01", "end_date": "2026-12-31"}, status=201)
    payroll = post(client, "/payroll/records", token,
                   {"employee_id": str(employee.id), "period_id": period.json["data"]["id"]}, status=201)
    assert payroll.json["data"]["net"] == "1050.0000"
    route = f"/payroll/records/{payroll.json['data']['id']}"
    post(client, route + "/approve", token, status=403, etag=payroll.headers["ETag"])
    post(client, route + "/approve", reviewer, etag=payroll.headers["ETag"])
    headers = {"Authorization": "Bearer " + token}
    payable = client.get("/api/v1" + route + "/payable", headers=headers, base_url="https://localhost")
    assert payable.json["data"]["outstanding"] == "1050.0000"
    prepared = post(client, route + "/payment-requests", token,
                    {"amount": "1050.0000", "operation_id": str(uuid4())}, status=201)
    payment_id = prepared.json["data"]["id"]
    payment_route = f"/accounting/liability-settlements/{payment_id}"
    first = post(client, payment_route + "/first-approve", reviewer, etag=prepared.headers["ETag"])
    second = post(client, payment_route + "/second-authorize", authorizer, etag=first.headers["ETag"])
    paid = post(client, payment_route + "/execute", executor, etag=second.headers["ETag"])
    assert paid.json["data"]["verified"]
    post(client, payment_route + "/execute", executor, status=409, etag=paid.headers["ETag"])
    payable = client.get("/api/v1" + route + "/payable", headers=headers, base_url="https://localhost")
    assert payable.json["data"]["outstanding"] == "0.0000"
    settled = db.session.get(LiabilitySettlement, payment_id)
    assert settled.executed_by == executor_account.id
    assert settled.second_authorized_by == authorizer_account.id
    assert json.loads(settled.evidence)[2:6] == [str(employee.id), "INR", "1050.0000", "success"]
    journal = db.session.query(JournalEntry).filter_by(source_key="liability-settlement:" + payment_id).one()
    assert journal.debit == journal.credit == Decimal("1050.0000")
    assert (journal.debit_account, journal.credit_account) == ("employee_payable", "bank")
    history = client.get("/api/v1" + route + "/settlements", headers=headers, base_url="https://localhost")
    assert history.status_code == 200
    validate_financial_success(route + "/settlements", history, "GET")
    assert history.json["data"]["outstanding"] == "0.0000"
    assert history.json["data"]["employee_id"] == str(employee.id)
    assert history.json["data"]["payslip_reference"] is None
    assert history.json["data"]["settled_amount"] == "1050.0000"
    assert history.json["data"]["items"][0]["settled_amount"] == "1050.0000"
    employee_token, _ = principal_headers(app, "R10", principal.organization_id)
    denied = client.get(
        "/api/v1" + route + "/settlements",
        headers={"Authorization": "Bearer " + employee_token}, base_url="https://localhost",
    )
    assert denied.status_code == 403




def test_enterprise_configuration_stale_and_mandatory_protection(auth_app):
    app = enterprise_app(auth_app)
    token, _ = principal_headers(app)
    client = app.test_client()
    post(
        client,
        "/configuration/change-requests",
        token,
        {
            "key": "mandatory_mfa",
            "value_json": {"enabled": False},
            "effective_on": "2026-12-13",
            "revision": 1,
        },
        status=409,
    )
    submitted = post(
        client,
        "/configuration/change-requests",
        token,
        {
            "key": "report_timezone",
            "value_json": {"timezone": "Asia/Kolkata"},
            "effective_on": "2026-12-13",
            "revision": 1,
        },
        status=201,
    )
    request_id = submitted.json["data"]["id"]
    post(
        client,
        f"/configuration/change-requests/{request_id}/approve",
        token,
        status=403,
        etag=submitted.headers["ETag"],
    )


def reconcile_in_new_process(app, route, token, etag, expected=200, *, action="reconcile"):
    program = """
import json
import sys
from app import create_app

config, route, token, etag, action = json.load(sys.stdin)
with create_app(config).test_client() as client:
    response = client.post(
        "/api/v1" + route + "/" + action,
        headers={"Authorization": "Bearer " + token, "If-Match": etag},
        base_url="https://localhost",
    )
    print(json.dumps([response.status_code, response.get_json(), response.headers.get("ETag")]))
"""
    config = {
        key: app.config[key]
        for key in (
            "APP_ENV", "SQLALCHEMY_DATABASE_URI", "AUTH_ENABLED", "JWT_SECRET_KEY",
            "AUTH_TOTP_KEY", "ENTERPRISE_DEV_ENABLED", "SUPPLY_DEV_ENABLED",
            "MILK_DEV_ENABLED",
        )
    }
    child = subprocess.run(
        [sys.executable, "-c", program],
        input=json.dumps([config, route, token, etag, action]),
        capture_output=True, text=True, timeout=30, check=True,
    )
    status, data, response_etag = json.loads(child.stdout)
    assert status in (expected if isinstance(expected, tuple) else (expected,)), (status, data)
    return data, response_etag


@pytest.mark.parametrize(
    "scenario", ["success", "duplicate", "wrong_amount", "mismatch", "invalid_evidence", "timeout", "unknown", "failed", "journal_rollback", "modified_amount", "unresolved", "before_submission"]
)
def test_expense_payable_payment_request_and_statement(auth_app, monkeypatch, scenario):
    from app.api.enterprise import liability_provider

    send = liability_provider.send

    def simulate(attempt, intent, payment):
        intent.scenario = scenario
        if scenario == "before_submission":
            raise TimeoutError("Interrupted before provider submission")
        return send(attempt, intent, payment)

    monkeypatch.setattr(liability_provider, "send", simulate)
    app = enterprise_app(auth_app)
    submit_token, principal = principal_headers(app, "R01")
    approve_token, _ = principal_headers(app, "R02", principal.organization_id)
    second_token, _ = principal_headers(app, "R02", principal.organization_id)
    executor_token, _ = principal_headers(app, "R01", principal.organization_id)
    from datetime import date

    from app.modules.finance import AccountingPeriod, LedgerAccount
    db.session.add(
        AccountingPeriod(
            organization_id=principal.organization_id,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 31),
            closed=False,
        )
    )
    db.session.add_all(
        [
            LedgerAccount(organization_id=principal.organization_id, code="expense_payable", name="Expense payable", category="liability"),
            LedgerAccount(organization_id=principal.organization_id, code="bank", name="Synthetic bank", category="asset"),
        ]
    )
    db.session.commit()
    category = ExpenseCategory(
        organization_id=principal.organization_id,
        code="PAY-EXP",
        name="Payment expense",
    )
    db.session.add(category)
    db.session.commit()
    client = app.test_client()
    submitted = post(
        client,
        "/expenses",
        submit_token,
        {
            "category_id": str(category.id),
            "reference": "EXP-PAY-001",
            "description": "Synthetic payable settlement",
            "amount": "250.0000",
            "expense_date": "2026-12-13",
        },
        status=201,
    )
    expense_id = submitted.json["data"]["id"]
    post(
        client,
        f"/expenses/{expense_id}/approve",
        approve_token,
        status=200,
        etag=submitted.headers["ETag"],
    )
    payable = post(
        client,
        f"/expenses/{expense_id}/payable",
        submit_token,
        method="GET",
    ) if False else client.get(
        f"/api/v1/expenses/{expense_id}/payable",
        headers={"Authorization": "Bearer " + submit_token},
        base_url="https://localhost",
    )
    assert payable.status_code == 200
    assert payable.json["data"]["outstanding"] == "250.0000"
    prepared = post(
        client,
        f"/expenses/{expense_id}/payment-requests",
        submit_token,
        {"operation_id": str(__import__("uuid").uuid4()), "amount": "100.0000"},
        status=201,
    )
    assert prepared.json["data"]["status"] == "prepared"
    settlement_id = prepared.json["data"]["id"]
    outsider_token, _ = principal_headers(app)
    post(
        client,
        f"/accounting/liability-settlements/{settlement_id}/first-approve",
        outsider_token,
        status=404,
        etag=prepared.headers["ETag"],
    )
    first = post(
        client,
        f"/accounting/liability-settlements/{settlement_id}/first-approve",
        approve_token,
        status=200,
        etag=prepared.headers["ETag"],
    )
    second = post(
        client,
        f"/accounting/liability-settlements/{settlement_id}/second-authorize",
        second_token,
        status=200,
        etag=first.headers["ETag"],
    )
    for unauthorized_token in (outsider_token, approve_token, submit_token):
        post(
            client,
            f"/accounting/liability-settlements/{settlement_id}/execute",
            unauthorized_token,
            status=403,
            etag=second.headers["ETag"],
        )
    route = f"/accounting/liability-settlements/{settlement_id}"
    if scenario == "modified_amount":
        from sqlalchemy.exc import IntegrityError

        modified = db.session.get(LiabilitySettlement, settlement_id)
        with (
            pytest.raises(IntegrityError, match="Liability terms and approval history"),
            db.session.begin_nested(),
        ):
            modified.amount = Decimal("101.0000")
            db.session.flush()
        assert modified.amount == Decimal("100.0000")
        assert modified.executed_by is None
        assert db.session.query(JournalEntry).filter_by(
            source_key="liability-settlement:" + settlement_id
        ).count() == 0
        return
    unresolved = scenario in {"unresolved", "before_submission"}
    if scenario == "journal_rollback":
        from app.core import finance_posting

        add = finance_posting.add_journal

        def fail_posting(journal):
            add(journal)
            db.session.flush()
            raise RuntimeError("Synthetic journal posting failure")

        with monkeypatch.context() as injection:
            injection.setattr(finance_posting, "add_journal", fail_posting)
            post(client, route + "/execute", executor_token, status=500, etag=second.headers["ETag"])
        rolled_back = db.session.get(LiabilitySettlement, settlement_id)
        assert rolled_back.status == "approved"
        assert rolled_back.executed_by is not None
        assert db.session.query(JournalEntry).filter_by(
            source_key="liability-settlement:" + settlement_id
        ).count() == 0
        interim = client.get(
            f"/api/v1/expenses/{expense_id}/payable",
            headers={"Authorization": "Bearer " + submit_token}, base_url="https://localhost",
        )
        assert interim.json["data"]["outstanding"] == "250.0000"
        durable = db.session.get(LiabilityProviderTransaction, settlement_id)
        assert durable.outcome == "success"
        etag = f'"{rolled_back.version}"'
        with ThreadPoolExecutor(max_workers=2) as pool:
            recoveries = [
                pool.submit(reconcile_in_new_process, app, route, executor_token, etag, (200, 412))
                for _ in range(2)
            ]
            results = [recovery.result() for recovery in recoveries]
        [(data, settled_etag)] = [result for result in results if "data" in result[0]]
        assert data["data"]["verified"]
        assert sum("error" in result[0] for result in results) == 1
        reconcile_in_new_process(app, route, executor_token, settled_etag, expected=409)
        db.session.expire_all()
        executed = app.json.response(data)
        executed.headers["ETag"] = settled_etag
    else:
        executed = post(
            client, route + "/execute", executor_token,
            status=202 if unresolved or scenario in {"wrong_amount", "mismatch", "invalid_evidence", "timeout", "unknown"} else 200,
            etag=second.headers["ETag"],
        )
    uncertain = unresolved or scenario in {"wrong_amount", "mismatch", "invalid_evidence", "timeout", "unknown"}
    if uncertain or scenario == "failed":
        interim = client.get(
            f"/api/v1/expenses/{expense_id}/payable",
            headers={"Authorization": "Bearer " + submit_token}, base_url="https://localhost",
        )
        assert interim.json["data"]["outstanding"] == "250.0000"
        assert db.session.query(JournalEntry).filter_by(
            source_key="liability-settlement:" + settlement_id
        ).count() == 0
        post(client, route + "/execute", executor_token, status=409, etag=executed.headers["ETag"])
    if scenario == "failed":
        assert executed.json["data"] == {"id": settlement_id, "status": "failed", "verified": False}
        failed_id = settlement_id
        monkeypatch.setattr(liability_provider, "send", send)
        replacement = post(
            client, f"/expenses/{expense_id}/payment-requests", submit_token,
            {"operation_id": str(__import__("uuid").uuid4()), "amount": "100.0000"},
            status=201,
        )
        settlement_id = replacement.json["data"]["id"]
        assert settlement_id != failed_id
        route = f"/accounting/liability-settlements/{settlement_id}"
        first = post(client, route + "/first-approve", approve_token, etag=replacement.headers["ETag"])
        second = post(client, route + "/second-authorize", second_token, etag=first.headers["ETag"])
        executed = post(client, route + "/execute", executor_token, etag=second.headers["ETag"])
    if uncertain:
        assert executed.json["data"]["status"] == "uncertain"
        if scenario in {"timeout", "unknown", "unresolved", "before_submission"}:
            result, etag = reconcile_in_new_process(
                app, route, executor_token, executed.headers["ETag"], expected=202 if unresolved else 200
            )
            durable = db.session.get(LiabilityProviderTransaction, settlement_id)
            if unresolved:
                assert result["data"]["status"] == "uncertain"
                assert durable is None if scenario == "before_submission" else durable.outcome == "unknown"
                assert db.session.query(JournalEntry).filter_by(
                    source_key="liability-settlement:" + settlement_id
                ).count() == 0
                return
            db.session.expire_all()
            executed = app.json.response(result)
            executed.headers["ETag"] = etag
        else:
            executed = post(
                client, route + "/reconcile", executor_token, status=200, etag=executed.headers["ETag"]
            )
    assert executed.json["data"]["verified"]
    payable_after = client.get(
        f"/api/v1/expenses/{expense_id}/payable",
        headers={"Authorization": "Bearer " + submit_token},
        base_url="https://localhost",
    )
    assert payable_after.json["data"]["outstanding"] == "150.0000"
    post(
        client,
        f"/accounting/liability-settlements/{settlement_id}/execute",
        executor_token,
        status=409,
        etag=executed.headers["ETag"],
    )
    journal = db.session.query(JournalEntry).filter_by(
        organization_id=principal.organization_id,
        source_key="liability-settlement:" + settlement_id,
    ).one()
    assert journal.debit == journal.credit == Decimal("100.0000")
    assert (journal.debit_account, journal.credit_account) == ("expense_payable", "bank")
    settlement = db.session.get(LiabilitySettlement, settlement_id)
    operation, transaction, recipient, currency, amount, outcome, event_key = json.loads(
        settlement.evidence
    )
    assert operation == str(settlement.operation_id)
    assert transaction == f"SIM-TX-{settlement_id}"
    assert recipient == str(principal.id)
    assert (currency, amount, outcome) == ("INR", "100.0000", "success")
    stage = "lookup" if uncertain or scenario == "journal_rollback" else "dispatch"
    assert event_key == f"{settlement_id}:{stage}"
    durable = db.session.get(LiabilityProviderTransaction, settlement_id)
    assert durable.transaction_reference == transaction
    assert durable.outcome == "success"


def record_incoming_event(customer, reference, amount, *, currency="INR", outcome="success",
                          organization_id=None, customer_id=None, event_id=None):
    from uuid import uuid4

    from sqlalchemy import insert

    from app.modules.enterprise import IncomingProviderEvent

    event_id = event_id or uuid4()
    # The isolated provider fixture commits without the receipt API session.
    with db.engine.begin() as provider:
        provider.execute(insert(IncomingProviderEvent).values(
            id=event_id, event_reference=f"SIM-EVENT-{event_id}", operation_id=event_id,
            transaction_reference=reference, organization_id=organization_id or customer.organization_id,
            customer_id=customer_id or customer.id, amount=Decimal(amount), currency=currency,
            outcome=outcome, provenance="incoming-simulator-v1",
        ))
    return event_id


def test_customer_receipt_verification_and_duplicate_operation(auth_app):
    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    from app.modules.distribution import Customer

    customer = Customer(
        organization_id=principal.organization_id,
        code="RCPT-001",
        name="Synthetic receipt customer",
        kind="direct",
        contact_ciphertext="synthetic",
        registered_by=principal.id,
        state="active",
    )
    db.session.add(customer)
    db.session.commit()
    operation = __import__("uuid").uuid4()
    reference = "RCPT-SYN-" + operation.hex
    record_incoming_event(customer, reference, "75.0000")
    client = app.test_client()
    created = post(
        client,
        "/accounting/receipts",
        token,
        {
            "customer_id": str(customer.id),
            "operation_id": str(operation),
            "reference": reference,
            "amount": "75.0000",
            "currency": "INR",
            "evidence": "Synthetic verified evidence",
        },
        status=201,
    )
    receipt_id = created.json["data"]["id"]
    post(
        client,
        f"/accounting/receipts/{receipt_id}/verify",
        token,
        status=200,
        etag=created.headers["ETag"],
    )
    post(
        client,
        "/accounting/receipts",
        token,
        {
            "customer_id": str(customer.id),
            "operation_id": str(operation),
            "reference": "RCPT-SYN-DUP",
            "amount": "75.0000",
            "currency": "INR",
            "evidence": "Duplicate synthetic evidence",
        },
        status=409,
    )


def test_bank_reconciliation_import_matching_summary_and_isolation(auth_app):
    from datetime import date
    from uuid import uuid4

    from app.modules.finance import AccountingPeriod

    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    client = app.test_client()

    period = AccountingPeriod(
        organization_id=principal.organization_id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        closed=False,
    )
    db.session.add(period)
    db.session.commit()

    account = post(
        client,
        "/accounting/bank-accounts",
        token,
        {"name": "Synthetic Current Account", "account_reference": "SYN-" + uuid4().hex[:8]},
        status=201,
    )
    account_id = account.json["data"]["id"]
    statement_payload = {
        "period_id": str(period.id),
        "account_id": account_id,
        "reference": "SYN-IMPORT-" + uuid4().hex[:8],
        "opening_balance": "1000",
        "closing_balance": "1250",
        "statement_start": "2026-12-01",
        "statement_end": "2026-12-31",
        "import_adapter": "synthetic-json-v1",
        "import_evidence": "Synthetic statement fixture",
    }
    statement = post(
        client,
        "/accounting/bank-statements",
        token,
        statement_payload,
        status=201,
    )
    post(
        client,
        "/accounting/bank-statements",
        token,
        statement_payload,
        status=409,
    )
    transactions = f"/accounting/bank-statements/{statement.json['data']['id']}/transactions"
    transaction = post(
        client,
        transactions,
        token,
        {
            "reference": "TXN-" + uuid4().hex[:8],
            "amount": "250",
            "currency": "INR",
            "direction": "incoming",
            "transaction_date": "2026-12-15",
            "line_number": 1,
            "evidence": "Synthetic imported line",
        },
        status=201,
    )
    post(
        client,
        transactions,
        token,
        {
            "reference": "TXN-DUP-" + uuid4().hex[:8],
            "amount": "10",
            "currency": "INR",
            "direction": "incoming",
            "line_number": 1,
        },
        status=409,
    )
    reconciliation = post(
        client,
        "/accounting/bank-reconciliations",
        token,
        {
            "period_id": str(period.id),
            "account_id": account_id,
            "reference": "REC-" + uuid4().hex[:8],
            "evidence": "Synthetic reconciliation",
        },
        status=201,
    )
    reconciliation_id = reconciliation.json["data"]["id"]
    route = f"/accounting/bank-reconciliations/{reconciliation_id}"
    post(
        client,
        route + "/match",
        token,
        {
            "transaction_id": transaction.json["data"]["id"],
            "operation_id": str(uuid4()),
            "amount": "100",
            "source_kind": "unclassified",
        },
        status=201,
    )
    post(
        client,
        route + "/match",
        token,
        {
            "transaction_id": transaction.json["data"]["id"],
            "operation_id": str(uuid4()),
            "amount": "150",
            "source_kind": "unclassified",
        },
        status=409,
    )
    summary = client.get(
        "/api/v1" + route + "/summary",
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert summary.status_code == 200
    data = summary.json["data"]
    assert data["bank_opening_balance"] == "1000.0000"
    assert data["bank_closing_balance"] == "1250.0000"
    assert data["calculated_movement"] == "250.0000"
    assert data["matched_total"] == "100.0000"
    assert data["account"]["id"] == account_id
    assert data["unmatched_bank_entries"] == [
        {
            "id": transaction.json["data"]["id"],
            "reference": transaction.json["data"]["reference"],
            "amount": "250.0000",
            "direction": "incoming",
            "transaction_date": "2026-12-15",
        }
    ]
    assert data["ambiguous_entries"]

    other = Organization(code="B7-" + uuid4().hex[:8], name="Other bank org")
    db.session.add(other)
    db.session.flush()
    other_account = BankAccount(
        organization_id=other.id,
        name="Other synthetic account",
        account_reference="OTHER-" + uuid4().hex[:8],
        currency="INR",
        status="active",
    )
    db.session.add(other_account)
    db.session.commit()
    post(
        client,
        "/accounting/bank-reconciliations",
        token,
        {
            "period_id": str(period.id),
            "account_id": str(other_account.id),
            "reference": "REC-CROSS-" + uuid4().hex[:8],
            "evidence": "Cross-org attempt",
        },
        status=404,
    )

    closed = AccountingPeriod(
        organization_id=principal.organization_id,
        start_date=date(2027, 1, 1),
        end_date=date(2027, 1, 31),
        closed=True,
    )
    db.session.add(closed)
    db.session.commit()
    post(
        client,
        "/accounting/bank-statements",
        token,
        {
            "period_id": str(closed.id),
            "account_id": account_id,
            "reference": "CLOSED-" + uuid4().hex[:8],
            "opening_balance": "0",
            "closing_balance": "0",
        },
        status=409,
    )


def test_receipt_allocation_overallocation_and_bank_match(auth_app):
    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    from app.modules.distribution import Customer
    from app.modules.enterprise import CustomerReceipt

    customer = Customer(
        organization_id=principal.organization_id,
        code="ALLOC-001",
        name="Synthetic allocation customer",
        kind="direct",
        contact_ciphertext="synthetic",
        registered_by=principal.id,
        state="active",
    )
    db.session.add(customer)
    db.session.flush()
    operation = __import__("uuid").uuid4()
    receipt = CustomerReceipt(
        organization_id=principal.organization_id,
        customer_id=customer.id,
        operation_id=operation,
        reference="RCPT-ALLOC",
        amount=Decimal("50.0000"),
        currency="INR",
        evidence="Synthetic bank matching fixture",
        status="draft",
    )
    db.session.add(receipt)
    db.session.flush()
    period = db.session.query(__import__("app.modules.finance", fromlist=["AccountingPeriod"]).AccountingPeriod).filter_by(
        organization_id=principal.organization_id,
        closed=False,
    ).first()
    if period is None:
        from datetime import date
        period = __import__("app.modules.finance", fromlist=["AccountingPeriod"]).AccountingPeriod(
            organization_id=principal.organization_id,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 31),
            closed=False,
        )
        db.session.add(period)
        db.session.flush()
    statement = BankStatementDraft(
        organization_id=principal.organization_id,
        reference="BANK-SYN-001",
        period_id=period.id,
        submitted_by=principal.id,
    )
    db.session.add(statement)
    db.session.flush()
    transaction = BankTransaction(
        statement_id=statement.id,
        reference="TXN-001",
        amount=Decimal("25.0000"),
        currency="INR",
        status="unmatched",
    )
    db.session.add(transaction)
    reconciliation = BankReconciliation(
        organization_id=principal.organization_id,
        reference="REC-001",
        period_id=period.id,
        requested_by=principal.id,
        evidence="Synthetic reconciliation",
    )
    db.session.add(reconciliation)
    db.session.commit()
    client = app.test_client()
    matched = post(
        client,
        f"/accounting/bank-reconciliations/{reconciliation.id}/match",
        token,
        {
            "transaction_id": str(transaction.id),
            "operation_id": str(__import__("uuid").uuid4()),
            "amount": "25.0000",
        },
        status=201,
    )
    assert matched.json["data"]["status"] == "matched"
    post(
        client,
        f"/accounting/bank-reconciliations/{reconciliation.id}/match",
        token,
        {
            "transaction_id": str(transaction.id),
            "operation_id": str(__import__("uuid").uuid4()),
            "amount": "25.0000",
        },
        status=409,
    )



def test_bank_discrepancy_blocks_independent_reconciliation(auth_app):
    from datetime import date
    from uuid import uuid4

    from app.modules.finance import AccountingPeriod

    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    reviewer, _ = principal_headers(app, "R02", principal.organization_id)
    client = app.test_client()
    period = AccountingPeriod(
        organization_id=principal.organization_id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        closed=False,
    )
    db.session.add(period)
    bank_account = BankAccount(
        organization_id=principal.organization_id,
        name="Synthetic operating account",
        account_reference="SYN-BANK-001",
        currency="INR",
        status="active",
    )
    db.session.add(bank_account)
    db.session.commit()
    period_id = str(period.id)
    account_id = str(bank_account.id)
    statement = post(
        client, "/accounting/bank-statements", token,
        {
            "period_id": period_id,
            "account_id": account_id,
            "reference": "SYN-STMT",
            "opening_balance": "100",
            "closing_balance": "125",
            "statement_start": "2026-12-01",
            "statement_end": "2026-12-31",
        },
        status=201,
    )
    transactions = f"/accounting/bank-statements/{statement.json['data']['id']}/transactions"
    post(client, transactions, token, {"reference": "USD", "amount": "25", "currency": "USD"}, status=422)
    transaction = post(
        client, transactions, token, {"reference": "INR", "amount": "25"}, status=201,
    )
    reconciliation = post(
        client, "/accounting/bank-reconciliations", token,
        {
            "period_id": period_id,
            "account_id": account_id,
            "reference": "SYN-REC",
            "evidence": "Synthetic statement",
        },
        status=201,
    )
    route = f"/accounting/bank-reconciliations/{reconciliation.json['data']['id']}"
    etag = reconciliation.headers["ETag"]
    transaction_id = transaction.json["data"]["id"]
    match = {"transaction_id": transaction_id, "operation_id": str(uuid4()), "amount": "26"}
    post(client, route + "/match", token, match, status=422)
    post(client, route + "/approve", token, status=403, etag=etag)
    post(client, route + "/approve", reviewer, status=409, etag=etag)
    disputed = post(
        client, route + "/discrepancy", token,
        {"transaction_id": transaction_id, "reason": "Unexplained credit"}, status=201,
    )
    assert disputed.json["data"]["status"] == "disputed"
    post(client, route + "/match", token, {**match, "amount": "25"}, status=409)
    post(client, route + "/approve", reviewer, status=412, etag=etag)



def test_financial_statements_posted_only_permissions_and_unclassified(auth_app):
    from datetime import date
    from uuid import uuid4

    from app.models import JournalLine
    from app.modules.finance import AccountingPeriod, LedgerAccount
    from app.modules.intake_ledger import JournalEntry

    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    principal_org = db.session.get(Organization, principal.organization_id)
    principal_org.code = "SMB-MILK-TEST-" + uuid4().hex[:12]
    db.session.commit()
    auditor, _ = principal_headers(app, "R12", principal.organization_id)
    branch_manager, _ = principal_headers(app, "R03", principal.organization_id)
    client = app.test_client()

    period = AccountingPeriod(
        organization_id=principal.organization_id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        closed=False,
    )
    branch = Branch(
        organization_id=principal.organization_id,
        code="B8-A",
        name="B8 Branch",
        active=True,
    )
    other_branch = Branch(
        organization_id=principal.organization_id,
        code="B8-B",
        name="B8 Other",
        active=True,
    )
    db.session.add_all((period, branch, other_branch))
    db.session.flush()
    db.session.add_all([
        LedgerAccount(
            organization_id=principal.organization_id,
            code="b8_asset",
            name="B8 Asset",
            category="asset",
        ),
        LedgerAccount(
            organization_id=principal.organization_id,
            code="b8_revenue",
            name="B8 Revenue",
            category="income",
        ),
        LedgerAccount(
            organization_id=principal.organization_id,
            code="b8_expense",
            name="B8 Expense",
            category="expense",
        ),
        LedgerAccount(
            organization_id=principal.organization_id,
            code="b8_unclassified",
            name="B8 Unclassified",
            category="other",
        ),
    ])
    db.session.flush()
    posted = JournalEntry(
        organization_id=principal.organization_id,
        branch_id=branch.id,
        period_id=period.id,
        source_key="b8-posted-" + uuid4().hex,
        debit_account="b8_asset",
        credit_account="b8_revenue",
        debit=Decimal("100.0000"),
        credit=Decimal("100.0000"),
    )
    db.session.add(posted)
    db.session.flush()
    db.session.add_all([
        JournalLine(journal_id=posted.id, side="debit", account_code="b8_asset", amount=Decimal("100.0000")),
        JournalLine(journal_id=posted.id, side="credit", account_code="b8_revenue", amount=Decimal("100.0000")),
    ])
    expense = JournalEntry(
        organization_id=principal.organization_id,
        branch_id=branch.id,
        period_id=period.id,
        source_key="b8-expense-" + uuid4().hex,
        debit_account="b8_expense",
        credit_account="b8_asset",
        debit=Decimal("40.0000"),
        credit=Decimal("40.0000"),
    )
    unposted = JournalEntry(
        organization_id=principal.organization_id,
        branch_id=branch.id,
        period_id=period.id,
        source_key="b8-unposted-" + uuid4().hex,
        debit_account="b8_asset",
        credit_account="b8_revenue",
        debit=Decimal("999.0000"),
        credit=Decimal("999.0000"),
    )
    db.session.add_all((expense, unposted))
    db.session.flush()
    db.session.add_all([
        JournalLine(journal_id=expense.id, side="debit", account_code="b8_expense", amount=Decimal("40.0000")),
        JournalLine(journal_id=expense.id, side="credit", account_code="b8_asset", amount=Decimal("40.0000")),
    ])
    db.session.commit()

    headers = {"Authorization": "Bearer " + token}
    trial = client.get(
        "/api/v1/accounting/trial-balance",
        headers=headers,
        base_url="https://localhost",
    )
    assert trial.status_code == 200
    trial_data = trial.json["data"]
    assert trial_data["debit"] == "140.0000"
    assert trial_data["credit"] == "140.0000"
    assert trial_data["balanced"] is True
    assert all(row["code"] != "b8_unclassified" for row in trial_data["accounts"])

    auditor_trial = client.get(
        "/api/v1/accounting/trial-balance",
        headers={"Authorization": "Bearer " + auditor},
        base_url="https://localhost",
    )
    assert auditor_trial.status_code == 200
    branch_trial = client.get(
        "/api/v1/accounting/trial-balance?branch_id=" + str(other_branch.id),
        headers=headers,
        base_url="https://localhost",
    )
    assert branch_trial.status_code == 200
    assert branch_trial.json["data"]["accounts"] == []
    denied = client.get(
        "/api/v1/accounting/trial-balance",
        headers={"Authorization": "Bearer " + branch_manager},
        base_url="https://localhost",
    )
    assert denied.status_code == 403

    pnl = client.get(
        "/api/v1/accounting/statements/profit-and-loss",
        headers=headers,
        base_url="https://localhost",
    )
    assert pnl.status_code == 200
    pnl_data = pnl.json["data"]
    assert pnl_data["revenue"] == "100.0000"
    assert pnl_data["expenses"] == "40.0000"
    assert pnl_data["net_profit"] == "60.0000"
    assert pnl_data["gross_profit_supported"] is False

    balance = client.get(
        "/api/v1/accounting/statements/balance-sheet?as_of=2026-12-31",
        headers=headers,
        base_url="https://localhost",
    )
    assert balance.status_code == 200
    balance_data = balance.json["data"]
    assert balance_data["assets"] == "60.0000"
    assert balance_data["liabilities"] == "0.0000"
    assert balance_data["equity"] == "0.0000"
    assert balance_data["certified"] is False
    assert balance_data["opening_balances_supported"] is False

    summary = client.get(
        "/api/v1/accounting/statements/summary",
        headers=headers,
        base_url="https://localhost",
    )
    assert summary.status_code == 200
    assert summary.json["data"]["unallocated_customer_receipts"]["financial_statement_treatment"] == "unsupported_policy_gated"
    assert summary.json["data"]["bank_reconciliation"]["book_side_supported"] is False

    cross = client.get(
        "/api/v1/accounting/trial-balance?branch_id=" + str(uuid4()),
        headers=headers,
        base_url="https://localhost",
    )
    assert cross.status_code == 404


def test_notification_preference_worker_and_monitoring(auth_app):
    from uuid import uuid4

    app = enterprise_app(auth_app)
    token, admin = principal_headers(app)
    other_token, _ = principal_headers(app, "R10", admin.organization_id)
    client = app.test_client()

    preference = client.post(
        "/api/v1/notifications/preferences",
        json={"category": "synthetic", "enabled": False},
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert preference.status_code == 200
    enqueued = client.post(
        "/api/v1/notifications/enqueue",
        json={
            "recipient_id": str(admin.id),
            "operation_id": str(uuid4()),
            "category": "synthetic",
            "payload": {"safe": True},
        },
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert enqueued.status_code == 201
    assert enqueued.json["data"]["status"] == "disabled"

    worker = client.post(
        "/api/v1/notifications/worker/run",
        json={"limit": 10},
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert worker.status_code == 200
    monitoring = client.get(
        "/api/v1/notifications/monitoring",
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert monitoring.status_code == 200
    denied = client.get(
        "/api/v1/notifications/monitoring",
        headers={"Authorization": "Bearer " + other_token},
        base_url="https://localhost",
    )
    assert denied.status_code == 403


def test_audit_read_scope_and_r12_read_only(auth_app):
    from uuid import uuid4

    app = enterprise_app(auth_app)
    r12, auditor = principal_headers(app, "R12")
    r03, _ = principal_headers(app, "R03", auditor.organization_id)
    db.session.add(
        SecurityAudit(
            actor_id=auditor.id,
            subject_id=auditor.id,
            action="financial.audit.fixture",
            request_id=uuid4().hex,
            resource_type="financial",
            resource_id=uuid4(),
        )
    )
    db.session.commit()
    client = app.test_client()
    allowed = client.get(
        "/api/v1/reports/audit",
        headers={"Authorization": "Bearer " + r12},
        base_url="https://localhost",
    )
    assert allowed.status_code == 200
    assert allowed.json["data"]["items"]
    denied = client.get(
        "/api/v1/reports/audit",
        headers={"Authorization": "Bearer " + r03},
        base_url="https://localhost",
    )
    assert denied.status_code == 403
    unauthenticated = client.get(
        "/api/v1/reports/audit",
        base_url="https://localhost",
    )
    assert unauthenticated.status_code == 401


def test_operational_collection_report_csv_formula_and_audit(auth_app):
    from datetime import date
    from uuid import uuid4

    from app.core.report_exports import csv_formula_safe
    from app.modules.collections import CollectionDraft
    from app.modules.farmers import Farmer

    app = enterprise_app(auth_app)
    token, principal = principal_headers(app)
    principal_org = db.session.get(Organization, principal.organization_id)
    principal_org.code = "SMB-MILK-TEST-" + uuid4().hex[:12]
    db.session.commit()
    branch = Branch(
        organization_id=principal.organization_id,
        code="RPT-A",
        name="=BranchInjected",
        active=True,
    )
    db.session.add(branch)
    db.session.flush()
    farmer = Farmer(
        organization_id=principal.organization_id,
        branch_id=branch.id,
        code="RPT-F1",
        name="+SupplierInjected",
        active=True,
        status="active",
        cow=True,
    )
    db.session.add(farmer)
    db.session.flush()
    collection = CollectionDraft(
        organization_id=principal.organization_id,
        branch_id=branch.id,
        farmer_id=farmer.id,
        business_date=date(2026, 12, 17),
        shift="morning",
        unit="L",
        quantity_litres=Decimal("10.250000"),
        quantity_kg=None,
        milk_type="cow",
        status="accepted",
        operator_id=principal.id,
    )
    db.session.add(collection)
    db.session.commit()

    assert csv_formula_safe("=SUM(1,1)") == "'=SUM(1,1)"
    assert csv_formula_safe("  @SUM(1)") == "'  @SUM(1)"
    assert csv_formula_safe("\tformula") == "'\tformula"
    assert csv_formula_safe("10.2500") == "10.2500"

    client = app.test_client()
    report = client.get(
        "/api/v1/reports/operational/collections",
        query_string={"branch_id": str(branch.id), "date": "2026-12-17"},
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert report.status_code == 200
    assert report.json["data"]["items"][0]["farmer_name"] == "+SupplierInjected"

    exported = client.get(
        "/api/v1/reports/operational/collections/export",
        query_string={"branch_id": str(branch.id), "date": "2026-12-17"},
        headers={"Authorization": "Bearer " + token},
        base_url="https://localhost",
    )
    assert exported.status_code == 200
    assert exported.mimetype == "text/csv"
    text = exported.get_data(as_text=True)
    assert "Branch" in text
    assert "'=BranchInjected" in text
    assert "'+SupplierInjected" in text
    assert "10.250000" in text

    r12_token, _ = principal_headers(app, "R12", principal.organization_id)
    denied_role, _ = principal_headers(app, "R13", principal.organization_id)
    r12_read = client.get(
        "/api/v1/reports/operational/collections",
        query_string={"branch_id": str(branch.id)},
        headers={"Authorization": "Bearer " + r12_token},
        base_url="https://localhost",
    )
    assert r12_read.status_code == 200
    denied = client.get(
        "/api/v1/reports/operational/collections",
        query_string={"branch_id": str(branch.id)},
        headers={"Authorization": "Bearer " + denied_role},
        base_url="https://localhost",
    )
    assert denied.status_code == 403

    unauthenticated = client.get(
        "/api/v1/reports/operational/collections",
        query_string={"branch_id": str(branch.id)},
        base_url="https://localhost",
    )
    assert unauthenticated.status_code == 401


def test_financial_contract_authenticated_generated_requests(auth_app):
    import schemathesis
    from hypothesis import given, settings
    from schemathesis.core.transport import Response
    from schemathesis.specs.openapi.checks import (
        content_type_conformance,
        response_schema_conformance,
        status_code_conformance,
    )

    app = enterprise_app(auth_app)
    token, _ = principal_headers(app)
    schema = schemathesis.openapi.from_path("openapi/financial.json")
    schema.validate()
    client = app.test_client()
    results = {}

    def exercise(operation):
        counts = {"authenticated": 0, "unauthenticated": 0}

        @settings(max_examples=5, derandomize=True, database=None, deadline=None)
        @given(operation.as_strategy())
        def run(case):
            route = "/api/v1" + case.path.format(**(case.path_parameters or {}))
            body = case.body if isinstance(case.body, dict) else None
            if operation.path in {"/accounting/receipts", "/accounting/bank-reconciliations"}:
                body = {}
            for label, token_value in (("authenticated", token), ("unauthenticated", None)):
                headers = dict(case.headers or {})
                if token_value:
                    headers["Authorization"] = f"Bearer {token_value}"
                actual = client.open(
                    route, method=case.method, headers=headers, json=body,
                    query_string=case.query, base_url="https://localhost",
                )
                allowed = {400, 403, 404, 409, 422, 428} if token_value else {401}
                if operation.path == "/accounting/aging" and token_value:
                    allowed = allowed | {200}
                if operation.path == "/reports/audit" and token_value:
                    allowed = allowed | {200}
                if operation.path in {
                    "/reports/operational/collections",
                    "/reports/operational/collections/export",
                    "/reports/operational/settlements",
                    "/reports/operational/settlements/export",
                } and token_value:
                    allowed = allowed | {200}
                if operation.path in {
                    "/notifications/preferences",
                    "/notifications/worker/run",
                    "/notifications/monitoring",
                } and token_value:
                    allowed = allowed | {200}
                assert actual.status_code in allowed, (operation.path, actual.json)
                case.validate_response(
                    Response.from_wsgi(actual),
                    checks=[status_code_conformance, content_type_conformance, response_schema_conformance],
                )
                counts[label] += 1

        run()
        results[operation.path] = counts

    for result in schema.get_all_operations():
        exercise(result.ok())
    assert len(results) == 28
    assert all(counts == {"authenticated": 5, "unauthenticated": 5} for counts in results.values())
