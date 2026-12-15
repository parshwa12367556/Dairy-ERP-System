import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, request
from sqlalchemy import String, func, select
from sqlalchemy.exc import IntegrityError

from app.api.directory_validation import body, precondition, text_value, typed_id
from app.api.milk_common import business_date, decimal_value, event, serialized
from app.api.supply_common import page
from app.core.auth_lifecycle import authenticated
from app.core.directory_policy import policy
from app.core.finance_posting import (
    customer_allocated_amount,
    invoice_allocated_amount,
    open_period,
)
from app.core.payment_simulator import DurableLiabilityProvider, SyntheticReceiptProvider
from app.extensions import db
from app.modules.auth import Account
from app.modules.branches import Organization
from app.modules.collections import CollectionDraft
from app.modules.distribution import Customer, SalesInvoice, SalesOrder
from app.modules.enterprise import (
    AccountingPeriodCloseRequest,
    AttendanceCorrection,
    AttendanceRecord,
    BankReconciliation,
    BankReconciliationMatch,
    BankStatementDraft,
    BankTransaction,
    ConfigurationChangeRequest,
    ConfigurationVersion,
    CustomerReceipt,
    EmployeeAssignment,
    EmployeePayable,
    EmployeeProfile,
    ExpenseCategory,
    ExpenseClaim,
    ExpensePayable,
    LeaveRequest,
    LiabilityProviderTransaction,
    LiabilitySettlement,
    Notification,
    NotificationTemplate,
    PayrollPeriod,
    PayrollRecord,
    ReceivableAllocation,
    SalaryStructureVersion,
)
from app.modules.farmers import Farmer
from app.modules.finance import AccountingPeriod, LedgerAccount
from app.modules.intake_ledger import FarmerPayable
from app.modules.settlements import SettlementAllocation
from app.modules.supply import (
    GoodsReceipt,
    PurchaseInvoice,
    PurchaseOrder,
    PurchaseRequest,
    Supplier,
    SupplierPayable,
)

employees = Blueprint("employees", __name__, url_prefix="/api/v1/employees")
attendance = Blueprint("attendance", __name__, url_prefix="/api/v1/attendance")
leave = Blueprint("leave", __name__, url_prefix="/api/v1/leave")
payroll = Blueprint("payroll", __name__, url_prefix="/api/v1/payroll")
expenses = Blueprint("expenses", __name__, url_prefix="/api/v1/expenses")
accounting_enterprise = Blueprint("accounting_enterprise", __name__, url_prefix="/api/v1/accounting")
reports = Blueprint("enterprise_reports", __name__, url_prefix="/api/v1/reports")
notifications = Blueprint("notifications", __name__, url_prefix="/api/v1/notifications")
configuration = Blueprint("configuration", __name__, url_prefix="/api/v1/configuration")


def gate(actor):
    from flask import current_app

    if not current_app.config["ENTERPRISE_DEV_ENABLED"]:
        abort(404)
    org = db.session.get(Organization, actor.organization_id)
    if not org:
        abort(404)
    if not current_app.testing and not org.code.startswith("SMB"):
        abort(404)


def permit(actor, module, action, roles):
    gate(actor)
    grants = policy().grants
    if actor.role_code not in roles or action not in grants.get((actor.role_code, module), ()):
        abort(403)
    if not policy().assigned(actor.id, "L02", actor.organization_id):
        abort(403)


def employee_for(actor, id, lock=False):
    gate(actor)
    statement = select(EmployeeProfile).where(
        EmployeeProfile.id == id,
        EmployeeProfile.organization_id == actor.organization_id,
    )
    if lock:
        statement = statement.with_for_update()
    row = db.session.scalar(statement)
    if not row:
        abort(404)
    return row


@employees.post("")
@authenticated(fresh=True)
def employee_create(_session, actor):
    permit(actor, "M15", "create", {"R01", "R10"})
    values = body(
        {"account_id", "code", "name", "branch_id", "facility_id", "department", "designation", "manager_id", "start_date"},
        {"account_id", "code", "name", "branch_id", "department", "designation", "start_date"},
    )
    account = db.session.get(Account, typed_id(values["account_id"]))
    if not account or account.organization_id != actor.organization_id or not account.active:
        abort(422)
    if db.session.scalar(select(EmployeeProfile.id).where(EmployeeProfile.account_id == account.id)):
        abort(409)
    row = EmployeeProfile(
        organization_id=actor.organization_id,
        account_id=account.id,
        code=text_value(values["code"], 32),
        name=text_value(values["name"], 160),
        branch_id=typed_id(values["branch_id"]),
        facility_id=typed_id(values["facility_id"]) if "facility_id" in values else None,
        department=text_value(values["department"], 80),
        designation=text_value(values["designation"], 80),
        manager_id=typed_id(values["manager_id"]) if "manager_id" in values else None,
        start_date=business_date(values["start_date"]),
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "employees.register", "employee_profile", row.id)
    db.session.commit()
    return serialized(employee_data(row), 201, row)


def employee_data(row):
    return {
        "id": str(row.id),
        "code": row.code,
        "name": row.name,
        "department": row.department,
        "designation": row.designation,
        "state": row.state,
        "version": row.version,
    }


@employees.get("")
@authenticated()
def employee_list(_session, actor):
    permit(actor, "M15", "read", {"R01", "R10", "R02", "R03"})
    query = select(EmployeeProfile).where(
        EmployeeProfile.organization_id == actor.organization_id
    )
    if request.args.get("state"):
        query = query.where(EmployeeProfile.state == request.args["state"])
    return serialized([employee_data(row) for row in page(query, EmployeeProfile)])


@employees.post("/<uuid:id>/activate")
@authenticated(fresh=True)
def employee_activate(_session, actor, id):
    permit(actor, "M15", "approve", {"R01"})
    row = employee_for(actor, id, True)
    precondition(row)
    if row.verified_by == actor.id:
        abort(403)
    if row.state != "pending":
        abort(409)
    row.state, row.verified_by = "active", actor.id
    event(actor, "employees.activate", "employee_profile", id)
    db.session.commit()
    return serialized(employee_data(row), entity=row)


@employees.post("/<uuid:id>/transfer")
@authenticated(fresh=True)
def employee_transfer(_session, actor, id):
    permit(actor, "M15", "update", {"R01", "R02", "R03"})
    row = employee_for(actor, id, True)
    values = body({"branch_id", "effective_on", "department"}, {"branch_id", "effective_on", "department"})
    db.session.add(
        EmployeeAssignment(
            employee_id=row.id,
            branch_id=typed_id(values["branch_id"]),
            facility_id=row.facility_id,
            department=text_value(values["department"], 80),
            effective_on=business_date(values["effective_on"]),
            actor_id=actor.id,
        )
    )
    event(actor, "employees.transfer", "employee_profile", id)
    db.session.commit()
    return serialized(employee_data(row), entity=row)


@attendance.post("/check-in")
@authenticated(fresh=True)
def check_in(_session, actor):
    permit(actor, "M15", "update", {"R01", "R10"})
    values = body({"employee_id", "shift", "business_date"}, {"employee_id", "shift", "business_date"})
    employee = employee_for(actor, typed_id(values["employee_id"]), True)
    if employee.state != "active":
        abort(409)
    day = business_date(values["business_date"])
    found = db.session.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.employee_id == employee.id,
            AttendanceRecord.business_date == day,
            AttendanceRecord.shift == text_value(values["shift"], 16),
        ).with_for_update()
    )
    if found:
        abort(409)
    row = AttendanceRecord(
        organization_id=actor.organization_id,
        employee_id=employee.id,
        business_date=day,
        shift=text_value(values["shift"], 16),
        checkin_at=__import__("app.core.auth_lifecycle", fromlist=["now"]).now(),
        status="present",
        recorded_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "attendance.checkin", "attendance_record", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


@attendance.post("/<uuid:id>/correction-requests")
@authenticated(fresh=True)
def attendance_correction_request(_session, actor, id):
    permit(actor, "M15", "update", {"R01", "R10", "R02", "R03"})
    row = db.session.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.id == id,
            AttendanceRecord.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    values = body({"corrected_status", "reason"}, {"corrected_status", "reason"})
    if values["corrected_status"] not in {"present", "absent", "leave", "corrected"}:
        abort(422)
    correction = AttendanceCorrection(
        attendance_id=row.id,
        requested_by=actor.id,
        reason=text_value(values["reason"], 240),
        corrected_status=text_value(values["corrected_status"], 12),
    )
    db.session.add(correction)
    db.session.flush()
    event(actor, "attendance.correction.request", "attendance_correction", correction.id)
    db.session.commit()
    return serialized({"id": str(correction.id), "state": "pending"}, 201, correction)


@leave.post("")
@authenticated(fresh=True)
def leave_create(_session, actor):
    permit(actor, "M15", "create", {"R01", "R10"})
    values = body({"employee_id", "starts_on", "ends_on", "kind", "reason"}, {"employee_id", "starts_on", "ends_on", "kind", "reason"})
    employee = employee_for(actor, typed_id(values["employee_id"]), True)
    row = LeaveRequest(
        employee_id=employee.id,
        starts_on=business_date(values["starts_on"]),
        ends_on=business_date(values["ends_on"]),
        kind=text_value(values["kind"], 32),
        reason=text_value(values["reason"], 240),
        requested_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "leave.request", "leave_request", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "state": row.state}, 201, row)


@leave.post("/<uuid:id>/approve")
@authenticated(fresh=True)
def leave_approve(_session, actor, id):
    permit(actor, "M15", "approve", {"R01", "R02", "R03"})
    row = db.session.scalar(select(LeaveRequest).where(LeaveRequest.id == id).with_for_update())
    if not row:
        abort(404)
    employee = employee_for(actor, row.employee_id, True)
    if employee.organization_id != actor.organization_id:
        abort(404)
    if row.requested_by == actor.id or row.state != "requested":
        abort(409)
    row.approved_by, row.state = actor.id, "approved"
    event(actor, "leave.approve", "leave_request", id)
    db.session.commit()
    return serialized({"id": str(id), "state": row.state}, entity=row)


@payroll.post("/periods")
@authenticated(fresh=True)
def payroll_period_create(_session, actor):
    permit(actor, "M14", "create", {"R01", "R06"})
    values = body({"start_date", "end_date"}, {"start_date", "end_date"})
    row = PayrollPeriod(
        organization_id=actor.organization_id,
        start_date=business_date(values["start_date"]),
        end_date=business_date(values["end_date"]),
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "payroll.period.create", "payroll_period", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "state": row.state}, 201)


@payroll.post("/structures")
@authenticated(fresh=True)
def salary_structure_create(_session, actor):
    permit(actor, "M14", "create", {"R01", "R06"})
    values = body(
        {"employee_id", "effective_on", "basic", "allowances", "deductions"},
        {"employee_id", "effective_on", "basic", "allowances", "deductions"},
    )
    employee = employee_for(actor, typed_id(values["employee_id"]), True)
    basic = decimal_value(values["basic"])
    allowances = decimal_value(values["allowances"])
    deductions = decimal_value(values["deductions"])
    if basic < 0 or allowances < 0 or deductions < 0:
        abort(422)
    row = SalaryStructureVersion(
        organization_id=actor.organization_id,
        employee_id=employee.id,
        effective_on=business_date(values["effective_on"]),
        basic=basic.quantize(Decimal("0.0001")),
        allowances=allowances.quantize(Decimal("0.0001")),
        deductions=deductions.quantize(Decimal("0.0001")),
        created_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "payroll.structure.create", "salary_structure", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "effective_on": row.effective_on.isoformat()}, 201, row)


@payroll.post("/structures/<uuid:id>/approve")
@authenticated(fresh=True)
def salary_structure_approve(_session, actor, id):
    permit(actor, "M14", "approve", {"R01"})
    row = db.session.scalar(
        select(SalaryStructureVersion)
        .where(
            SalaryStructureVersion.id == id,
            SalaryStructureVersion.organization_id == actor.organization_id,
        )
        .with_for_update()
    )
    if not row:
        abort(404)
    precondition(row)
    if row.created_by == actor.id or row.approved_by:
        abort(403)
    row.approved_by = actor.id
    event(actor, "payroll.structure.approve", "salary_structure", id)
    db.session.commit()
    return serialized({"id": str(id), "status": "approved"}, entity=row)


@payroll.post("/records")
@authenticated(fresh=True)
def payroll_prepare(_session, actor):
    permit(actor, "M14", "create", {"R01", "R06"})
    values = body({"employee_id", "period_id"}, {"employee_id", "period_id"})
    employee = employee_for(actor, typed_id(values["employee_id"]), True)
    period = db.session.scalar(
        select(PayrollPeriod).where(PayrollPeriod.id == typed_id(values["period_id"]), PayrollPeriod.organization_id == actor.organization_id).with_for_update()
    )
    if not period:
        abort(404)
    if employee.state != "active":
        abort(409)
    structure = db.session.scalar(
        select(SalaryStructureVersion).where(
            SalaryStructureVersion.employee_id == employee.id,
            SalaryStructureVersion.approved_by.is_not(None),
            SalaryStructureVersion.effective_on <= period.end_date,
        ).order_by(SalaryStructureVersion.effective_on.desc()).limit(1).with_for_update()
    )
    if not structure:
        abort(409)
    gross = structure.basic + structure.allowances
    net = gross - structure.deductions
    if net < 0:
        abort(422)
    row = PayrollRecord(
        organization_id=actor.organization_id,
        employee_id=employee.id,
        period_id=period.id,
        structure_id=structure.id,
        gross=gross,
        net=net,
        prepared_by=actor.id,
        state="prepared",
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "payroll.prepare", "payroll_record", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "gross": str(gross), "net": str(net)}, 201, row)


@payroll.post("/records/<uuid:id>/approve")
@authenticated(fresh=True)
def payroll_approve(_session, actor, id):
    permit(actor, "M14", "approve", {"R01"})
    row = db.session.scalar(select(PayrollRecord).where(PayrollRecord.id == id, PayrollRecord.organization_id == actor.organization_id).with_for_update())
    if not row:
        abort(404)
    precondition(row)
    if row.prepared_by == actor.id or row.approved_by or row.state != "prepared":
        abort(403)
    row.approved_by, row.state = actor.id, "approved"
    payable = db.session.scalar(select(EmployeePayable).where(EmployeePayable.payroll_id == id))
    if payable:
        abort(409)
    db.session.add(
        EmployeePayable(
            organization_id=actor.organization_id,
            payroll_id=row.id,
            amount=row.net,
        )
    )
    event(actor, "payroll.approve", "payroll_record", id)
    db.session.commit()
    return serialized({"id": str(id), "state": row.state}, entity=row)


@payroll.get("/records/<uuid:id>/payable")
@authenticated()
def payroll_payable_detail(_session, actor, id):
    permit(actor, "M14", "read", {"R01", "R06", "R12"})
    payable = db.session.scalar(
        select(EmployeePayable).join(PayrollRecord).where(
            EmployeePayable.payroll_id == id,
            PayrollRecord.organization_id == actor.organization_id,
        )
    )
    if not payable:
        abort(404)
    record = db.session.get(PayrollRecord, id)
    if actor.role_code == "R21":
        abort(403)
    return serialized(
        {
            "id": str(payable.id),
            "payroll_id": str(id),
            "original": str(payable.amount),
            "paid": str(payable.paid_amount),
            "outstanding": str(payable.amount - payable.paid_amount),
            "gross": str(record.gross),
            "net": str(record.net),
            "currency": "INR",
            "mode": "synthetic",
        }
    )


@payroll.post("/records/<uuid:id>/payment-requests")
@authenticated(fresh=True)
def payroll_payment_request(_session, actor, id):
    permit(actor, "M14", "create", {"R01", "R06"})
    record = db.session.scalar(
        select(PayrollRecord).where(
            PayrollRecord.id == id,
            PayrollRecord.organization_id == actor.organization_id,
        ).with_for_update()
    )
    payable = db.session.scalar(select(EmployeePayable).where(EmployeePayable.payroll_id == id))
    if not record or not payable or record.state != "approved":
        abort(409)
    values = body({"operation_id", "amount"}, {"operation_id", "amount"})
    amount = decimal_value(values["amount"])
    outstanding = payable.amount - payable.paid_amount
    if amount <= 0 or amount != amount.quantize(Decimal("0.0001")) or amount > outstanding:
        abort(422)
    operation = typed_id(values["operation_id"])
    existing = db.session.scalar(
        select(LiabilitySettlement).where(
            LiabilitySettlement.source_kind == "payroll",
            LiabilitySettlement.source_id == id,
            LiabilitySettlement.operation_id == operation,
        )
    )
    if existing:
        return serialized({"id": str(existing.id), "status": existing.status})
    row = LiabilitySettlement(
        source_kind="payroll",
        source_id=id,
        operation_id=operation,
        amount=amount,
        currency="INR",
        prepared_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "payroll.payment.prepare", "liability_settlement", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


@expenses.post("/categories")
@authenticated(fresh=True)
def expense_category_create(_session, actor):
    permit(actor, "M13", "create", {"R01", "R06"})
    values = body({"code", "name"}, {"code", "name"})
    row = ExpenseCategory(
        organization_id=actor.organization_id,
        code=text_value(values["code"], 32),
        name=text_value(values["name"], 160),
    )
    db.session.add(row)
    db.session.flush()
    db.session.commit()
    return serialized({"id": str(row.id), "code": row.code}, 201, row)


@expenses.post("")
@authenticated(fresh=True)
def expense_create(_session, actor):
    permit(actor, "M13", "create", {"R01", "R10", "R06"})
    values = body(
        {"category_id", "reference", "description", "amount", "expense_date"},
        {"category_id", "reference", "description", "amount", "expense_date"},
    )
    category = db.session.scalar(
        select(ExpenseCategory).where(
            ExpenseCategory.id == typed_id(values["category_id"]),
            ExpenseCategory.organization_id == actor.organization_id,
        )
    )
    if not category:
        abort(404)
    amount = decimal_value(values["amount"])
    if amount != amount.quantize(Decimal("0.0001")) or amount <= 0:
        abort(422)
    row = ExpenseClaim(
        organization_id=actor.organization_id,
        category_id=category.id,
        employee_id=typed_id(values["employee_id"]) if "employee_id" in values else None,
        branch_id=typed_id(values["branch_id"]) if "branch_id" in values else None,
        facility_id=typed_id(values["facility_id"]) if "facility_id" in values else None,
        reference=text_value(values["reference"], 80),
        description=text_value(values["description"], 240),
        amount=amount,
        expense_date=business_date(values["expense_date"]),
        submitted_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "expenses.submit", "expense_claim", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "amount": str(row.amount), "state": row.state}, 201, row)


@expenses.post("/<uuid:id>/approve")
@authenticated(fresh=True)
def expense_approve(_session, actor, id):
    permit(actor, "M13", "approve", {"R01", "R02", "R06"})
    row = db.session.scalar(
        select(ExpenseClaim).where(
            ExpenseClaim.id == id,
            ExpenseClaim.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    precondition(row)
    if row.submitted_by == actor.id or row.state != "draft":
        abort(403)
    row.approved_by, row.state = actor.id, "approved"
    if db.session.scalar(select(ExpensePayable.id).where(ExpensePayable.expense_id == id)):
        abort(409)
    db.session.add(
        ExpensePayable(
            organization_id=actor.organization_id,
            expense_id=row.id,
            amount=row.amount,
        )
    )
    event(actor, "expenses.approve", "expense_claim", id)
    db.session.commit()
    return serialized({"id": str(id), "state": row.state, "paid": False}, entity=row)


@expenses.post("/<uuid:id>/reject")
@authenticated(fresh=True)
def expense_reject(_session, actor, id):
    permit(actor, "M13", "reject", {"R01", "R02", "R06"})
    row = db.session.scalar(
        select(ExpenseClaim).where(
            ExpenseClaim.id == id,
            ExpenseClaim.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    precondition(row)
    if row.submitted_by == actor.id or row.state not in {"draft", "submitted"}:
        abort(403)
    row.approved_by = None
    row.state = "rejected"
    event(actor, "expenses.reject", "expense_claim", id)
    db.session.commit()
    return serialized({"id": str(id), "state": row.state}, entity=row)


@expenses.get("/<uuid:id>/payable")
@authenticated()
def expense_payable_detail(_session, actor, id):
    permit(actor, "M13", "read", {"R01", "R02", "R06", "R12"})
    payable = db.session.scalar(
        select(ExpensePayable).join(ExpenseClaim).where(
            ExpensePayable.expense_id == id,
            ExpenseClaim.organization_id == actor.organization_id,
        )
    )
    if not payable:
        abort(404)
    claim = db.session.get(ExpenseClaim, id)
    return serialized(
        {
            "id": str(payable.id),
            "expense_id": str(id),
            "original": str(payable.amount),
            "paid": str(payable.paid_amount),
            "outstanding": str(payable.amount - payable.paid_amount),
            "reference": claim.reference,
            "currency": "INR",
            "mode": "synthetic",
        }
    )


@expenses.post("/<uuid:id>/payment-requests")
@authenticated(fresh=True)
def expense_payment_request(_session, actor, id):
    permit(actor, "M13", "create", {"R01", "R06"})
    payable = db.session.scalar(
        select(ExpensePayable).join(ExpenseClaim).where(
            ExpensePayable.expense_id == id,
            ExpenseClaim.organization_id == actor.organization_id,
        ).with_for_update()
    )
    claim = db.session.get(ExpenseClaim, id)
    if not payable or not claim or claim.state != "approved":
        abort(409)
    values = body({"operation_id", "amount"}, {"operation_id", "amount"})
    amount = decimal_value(values["amount"])
    outstanding = payable.amount - payable.paid_amount
    if amount <= 0 or amount != amount.quantize(Decimal("0.0001")) or amount > outstanding:
        abort(422)
    operation = typed_id(values["operation_id"])
    existing = db.session.scalar(
        select(LiabilitySettlement).where(
            LiabilitySettlement.source_kind == "expense",
            LiabilitySettlement.source_id == id,
            LiabilitySettlement.operation_id == operation,
        )
    )
    if existing:
        return serialized({"id": str(existing.id), "status": existing.status})
    row = LiabilitySettlement(
        source_kind="expense",
        source_id=id,
        operation_id=operation,
        amount=amount,
        currency="INR",
        prepared_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "expense.payment.prepare", "liability_settlement", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


@accounting_enterprise.post("/periods/<uuid:id>/close-requests")
@authenticated(fresh=True)
def close_request(_session, actor, id):
    permit(actor, "M14", "approve", {"R01", "R06"})
    period = db.session.scalar(
        select(AccountingPeriod).where(AccountingPeriod.id == id).with_for_update()
    )
    if not period or period.organization_id != actor.organization_id:
        abort(404)
    if period.closed:
        abort(409)
    values = body({"evidence"}, {"evidence"})
    row = AccountingPeriodCloseRequest(
        period_id=period.id,
        requested_by=actor.id,
        evidence=text_value(values["evidence"], 240),
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "accounting.period.close.request", "accounting_period", id)
    db.session.commit()
    return serialized({"id": str(row.id), "state": row.state}, 201, row)


@accounting_enterprise.post("/periods/<uuid:period_id>/close-requests/<uuid:id>/approve")
@authenticated(fresh=True)
def close_approve(_session, actor, period_id, id):
    permit(actor, "M14", "approve", {"R01"})
    row = db.session.scalar(
        select(AccountingPeriodCloseRequest).where(
            AccountingPeriodCloseRequest.id == id,
            AccountingPeriodCloseRequest.period_id == period_id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    period = db.session.get(AccountingPeriod, period_id)
    if not period or period.organization_id != actor.organization_id:
        abort(404)
    precondition(row)
    if row.requested_by == actor.id or row.approved_by:
        abort(403)
    period.closed, row.approved_by, row.state = True, actor.id, "approved"
    event(actor, "accounting.period.close", "accounting_period", period_id)
    db.session.commit()
    return serialized({"period_id": str(period_id), "closed": True}, entity=row)


def liability_for_update(actor, settlement_id):
    return db.session.scalar(
        select(LiabilitySettlement)
        .join(Account, Account.id == LiabilitySettlement.prepared_by)
        .where(
            LiabilitySettlement.id == settlement_id,
            Account.organization_id == actor.organization_id,
        )
        .with_for_update(of=LiabilitySettlement, key_share=True)
        .execution_options(populate_existing=True)
    )


@accounting_enterprise.post("/liability-settlements/<uuid:id>/approve")
@accounting_enterprise.post("/liability-settlements/<uuid:id>/first-approve")
@authenticated(fresh=True)
def liability_first_approve(_session, actor, id):
    permit(actor, "M14", "approve", {"R01", "R02", "R06"})
    row = liability_for_update(actor, id)
    if not row:
        abort(404)
    precondition(row)
    if row.prepared_by == actor.id or row.status != "prepared" or row.first_approved_by:
        abort(403)
    row.first_approved_by = actor.id
    event(actor, "liability.settlement.first_approve", "liability_settlement", id)
    db.session.commit()
    return serialized({"id": str(id), "status": row.status, "first_approved": True}, entity=row)


def approved_liability_terms(row, recipient):
    return json.dumps([
        row.source_kind, str(row.source_id), str(row.operation_id),
        str(row.amount), row.currency, str(recipient),
    ], separators=(",", ":"))


def liability_recipient(actor, row):
    if row.source_kind == "expense":
        claim = db.session.get(ExpenseClaim, row.source_id)
        if claim and claim.organization_id == actor.organization_id:
            return claim.employee_id or claim.submitted_by
    elif row.source_kind == "payroll":
        payroll_record = db.session.get(PayrollRecord, row.source_id)
        if payroll_record and payroll_record.organization_id == actor.organization_id:
            return payroll_record.employee_id
    elif row.source_kind == "supplier":
        supplier_id = db.session.scalar(
            select(PurchaseInvoice.supplier_id)
            .join(Supplier)
            .where(
                PurchaseInvoice.id == row.source_id,
                Supplier.organization_id == actor.organization_id,
            )
        )
        if supplier_id:
            return supplier_id
    abort(404)


@accounting_enterprise.post("/liability-settlements/<uuid:id>/second-authorize")
@authenticated(fresh=True)
def liability_second_authorize(session, actor, id):
    permit(actor, "M14", "approve", {"R01", "R02"})
    row = liability_for_update(actor, id)
    if not row:
        abort(404)
    precondition(row)
    if not session.mfa_verified_at or actor.id in {row.prepared_by, row.first_approved_by}:
        abort(403)
    if not row.first_approved_by or row.status != "prepared":
        abort(409)
    row.second_authorized_by = actor.id
    row.evidence = approved_liability_terms(row, liability_recipient(actor, row))
    row.status = "approved"
    event(actor, "liability.settlement.second_authorize", "liability_settlement", id)
    db.session.commit()
    return serialized({"id": str(id), "status": row.status}, entity=row)


liability_provider = DurableLiabilityProvider()


@accounting_enterprise.post("/liability-settlements/<uuid:id>/execute")
@accounting_enterprise.post("/liability-settlements/<uuid:id>/reconcile")
@authenticated(fresh=True)
def liability_execute(session, actor, id):
    permit(actor, "M14", "post", {"R01"})
    row = liability_for_update(actor, id)
    if not row or not session.mfa_verified_at:
        abort(403)
    precondition(row)
    identities = {row.prepared_by, row.first_approved_by, row.second_authorized_by}
    if actor.id in identities:
        abort(403)
    if None in identities or len(identities) != 3 or row.status != "approved":
        abort(409)
    reconcile = request.path.endswith("/reconcile")
    if (reconcile and row.executed_by != actor.id) or (not reconcile and row.executed_by):
        abort(409)
    return dispatch_liability(actor, row, reconcile)


def liability_payment_result(row, recipient, reconcile):
    attempt = SimpleNamespace(id=row.id, provider_request=str(row.operation_id))
    payment = SimpleNamespace(beneficiary_id=recipient, currency=row.currency, amount=row.amount)
    try:
        results = (
            (liability_provider.lookup(attempt, payment),)
            if reconcile
            else liability_provider.send(attempt, SimpleNamespace(scenario="success"), payment)
        )
    except TimeoutError:
        return None
    stage = "lookup" if reconcile else "dispatch"
    unique = set(results)
    if len(unique) != 1:
        return None
    evidence = unique.pop()
    if (
        evidence.event_key != f"{row.id}:{stage}"
        or evidence.provider_request != str(row.operation_id)
        or evidence.provider_transaction != f"SIM-TX-{row.id}"
        or evidence.beneficiary != str(recipient)
        or evidence.currency != row.currency
        or evidence.amount != str(row.amount)
        or evidence.outcome not in {"success", "failed"}
    ):
        return None
    return evidence


def dispatch_liability(actor, row, reconcile):
    recipient = liability_recipient(actor, row)
    if row.evidence != approved_liability_terms(row, recipient):
        abort(409, description="Payment terms do not match the approved authorization")
    if row.source_kind == "expense":
        payable = db.session.scalar(select(ExpensePayable).where(ExpensePayable.expense_id == row.source_id).with_for_update())
    elif row.source_kind == "payroll":
        payable = db.session.scalar(select(EmployeePayable).where(EmployeePayable.payroll_id == row.source_id).with_for_update())
    else:
        invoice = db.session.scalar(
            select(PurchaseInvoice).where(PurchaseInvoice.id == row.source_id).with_for_update()
        )
        if not invoice:
            abort(409)
        payable = db.session.scalar(
            select(SupplierPayable).where(SupplierPayable.invoice_id == invoice.id).with_for_update()
        )
    if not payable:
        abort(409)
    remaining = payable.amount - payable.paid_amount
    if row.amount > remaining:
        abort(409)
    open_period(actor.organization_id)
    debit = {
        "expense": "expense_payable",
        "payroll": "employee_payable",
        "supplier": "supplier_payable",
    }[row.source_kind]
    accounts = set(db.session.scalars(select(LedgerAccount.code).where(LedgerAccount.organization_id == actor.organization_id, LedgerAccount.code.in_((debit, "bank")))))
    if accounts != {debit, "bank"}:
        abort(409, description="Synthetic chart of accounts is incomplete")
    reserved = db.session.scalar(
        select(LiabilitySettlement.id).where(
            LiabilitySettlement.source_kind == row.source_kind,
            LiabilitySettlement.source_id == row.source_id,
            LiabilitySettlement.id != row.id,
            LiabilitySettlement.status == "approved",
            LiabilitySettlement.executed_by.is_not(None),
        ).limit(1)
    )
    if reserved:
        abort(409, description="Another payment requires reconciliation")
    if not reconcile:
        row.executed_by = actor.id
        event(actor, "liability.settlement.dispatch_intent", "liability_settlement", row.id)
        db.session.commit()
        # Reacquire the locks after committing the dispatch reservation.
        row = liability_for_update(actor, row.id)
        return settle_liability(actor, row, recipient, False)
    return settle_liability(actor, row, recipient, True)


def settle_liability(actor, row, recipient, reconcile):
    from app.core.finance_posting import add_journal
    from app.modules.intake_ledger import JournalEntry

    if row.status != "approved":
        abort(409)
    if row.evidence != approved_liability_terms(row, liability_recipient(actor, row)):
        abort(409)
    evidence = liability_payment_result(row, recipient, reconcile)
    if reconcile:
        event(actor, "liability.settlement.reconcile", "liability_settlement", row.id)
    if evidence is None:
        db.session.commit()
        return serialized({"id": str(row.id), "status": "uncertain", "verified": False}, 202, row)
    evidence_record = json.dumps([
        evidence.provider_request, evidence.provider_transaction, evidence.beneficiary,
        evidence.currency, evidence.amount, evidence.outcome, evidence.event_key,
    ], separators=(",", ":"))
    if evidence.outcome == "failed":
        row.status = "failed"
        row.evidence = evidence_record
        event(actor, "liability.settlement.provider_failed", "liability_settlement", row.id)
        db.session.commit()
        return serialized({"id": str(row.id), "status": row.status, "verified": False}, entity=row)
    models = {
        "expense": (ExpensePayable, ExpensePayable.expense_id, "expense_payable"),
        "payroll": (EmployeePayable, EmployeePayable.payroll_id, "employee_payable"),
        "supplier": (SupplierPayable, SupplierPayable.invoice_id, "supplier_payable"),
    }
    model, reference, debit = models[row.source_kind]
    payable = db.session.scalar(select(model).where(reference == row.source_id).with_for_update())
    if row.amount > payable.amount - payable.paid_amount:
        abort(409)
    payable.paid_amount += row.amount
    if payable.paid_amount == payable.amount:
        if row.source_kind == "expense":
            db.session.get(ExpenseClaim, row.source_id).state = "paid"
        elif row.source_kind == "payroll":
            db.session.get(PayrollRecord, row.source_id).state = "paid"
    row.status = "settled"
    row.evidence = evidence_record
    period = open_period(actor.organization_id)
    add_journal(JournalEntry(
        organization_id=actor.organization_id,
        period_id=period.id,
        source_key="liability-settlement:" + str(row.id),
        debit_account=debit,
        credit_account="bank",
        debit=row.amount,
        credit=row.amount,
    ))
    event(actor, "liability.settlement.execute", "liability_settlement", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status, "verified": True}, entity=row)


receipt_provider = SyntheticReceiptProvider()


@accounting_enterprise.post("/receipts")
@authenticated(fresh=True)
def customer_receipt_create(_session, actor):
    permit(actor, "M14", "create", {"R01", "R06"})
    values = body(
        {"customer_id", "operation_id", "reference", "amount", "currency", "evidence"},
        {"customer_id", "operation_id", "reference", "amount", "evidence"},
    )
    customer = db.session.scalar(
        select(Customer).where(
            Customer.id == typed_id(values["customer_id"]),
            Customer.organization_id == actor.organization_id,
        )
    )
    if not customer:
        abort(404)
    if customer.state != "active":
        abort(409)
    amount = decimal_value(values["amount"])
    currency = values.get("currency", "INR")
    if currency != "INR" or amount <= 0 or amount != amount.quantize(Decimal("0.0001")):
        abort(422)
    operation = typed_id(values["operation_id"])
    reference = text_value(values["reference"], 80)
    if db.session.scalar(
        select(CustomerReceipt.id).where(
            CustomerReceipt.organization_id == actor.organization_id,
            CustomerReceipt.operation_id == operation,
        )
    ) or db.session.scalar(
        select(CustomerReceipt.id).where(
            CustomerReceipt.organization_id == actor.organization_id,
            CustomerReceipt.reference == reference,
        )
    ):
        abort(409)
    row = CustomerReceipt(
        organization_id=actor.organization_id,
        customer_id=customer.id,
        operation_id=typed_id(values["operation_id"]),
        reference=text_value(values["reference"], 80),
        amount=amount,
        currency="INR",
        evidence=text_value(values["evidence"], 240),
    )
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError as error:
        if error.orig.sqlstate != "23505":
            raise
        db.session.rollback()
        abort(409, description="Duplicate receipt reference or operation")
    event(actor, "receivable.receipt.prepare", "customer_receipt", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


@accounting_enterprise.post("/receipts/<uuid:id>/verify")
@authenticated(fresh=True)
def customer_receipt_verify(_session, actor, id):
    permit(actor, "M14", "approve", {"R01", "R06"})
    row = db.session.scalar(
        select(CustomerReceipt).where(
            CustomerReceipt.id == id,
            CustomerReceipt.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    precondition(row)
    if row.status != "draft":
        abort(409)
    customer = db.session.get(Customer, row.customer_id)
    if not customer or customer.organization_id != actor.organization_id or customer.state != "active":
        abort(409)
    recorded = receipt_provider.lookup(row)
    if recorded is None:
        abort(409, description="No matching successful incoming provider event")
    if db.session.scalar(select(CustomerReceipt.id).where(CustomerReceipt.provider_event_id == recorded.id)):
        abort(409, description="Incoming provider event was already used")
    row.provider_event_id = recorded.id
    row.evidence = recorded.transaction_reference
    row.status = "verified"
    event(actor, "receivable.receipt.verify", "customer_receipt", id)
    db.session.commit()
    return serialized({
        "id": str(id), "status": row.status,
        "provider_reference": recorded.transaction_reference,
        "provider_event_reference": recorded.event_reference,
        "posting_status": "policy-gated",
    }, entity=row)


@accounting_enterprise.post("/receipts/<uuid:id>/allocate")
@authenticated(fresh=True)
def customer_receipt_allocate(_session, actor, id):
    permit(actor, "M14", "update", {"R01", "R06"})
    receipt = db.session.scalar(
        select(CustomerReceipt).where(
            CustomerReceipt.id == id,
            CustomerReceipt.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not receipt or receipt.status != "verified" or receipt.provider_event_id is None:
        abort(409)
    values = body({"invoice_id", "amount", "operation_id"}, {"invoice_id", "amount", "operation_id"})
    invoice = db.session.scalar(
        select(SalesInvoice).join(SalesOrder).where(
            SalesInvoice.id == typed_id(values["invoice_id"]),
            SalesOrder.customer_id == receipt.customer_id,
            SalesOrder.organization_id == actor.organization_id,
            SalesOrder.status == "confirmed",
        ).with_for_update(of=(SalesInvoice, SalesOrder))
    )
    if not invoice:
        abort(404)
    amount = decimal_value(values["amount"])
    if amount <= 0 or amount != amount.quantize(Decimal("0.0001")):
        abort(422)
    operation = typed_id(values["operation_id"])
    existing = db.session.scalar(
        select(ReceivableAllocation).where(
            ReceivableAllocation.receipt_id == receipt.id,
            ReceivableAllocation.operation_id == operation,
        )
    )
    if existing:
        if existing.invoice_id != invoice.id or existing.amount != amount:
            abort(409, description="Operation identifier already belongs to different allocation terms")
        return serialized({"id": str(existing.id), "amount": str(existing.amount)}, 200)
    allocated_receipt = db.session.scalar(
        select(func.coalesce(func.sum(ReceivableAllocation.amount), 0)).where(
            ReceivableAllocation.receipt_id == receipt.id
        )
    )
    allocated_invoice = db.session.scalar(select(invoice_allocated_amount(invoice.id)))
    already_linked = db.session.scalar(
        select(ReceivableAllocation.id).where(
            ReceivableAllocation.receipt_id == receipt.id,
            ReceivableAllocation.invoice_id == invoice.id,
        )
    )
    if already_linked:
        abort(409, description="This receipt has already been allocated to the invoice")
    if allocated_receipt + amount > receipt.amount:
        abort(409, description="Receipt over-allocation")
    if allocated_invoice + amount > invoice.amount:
        abort(409, description="Invoice over-allocation")
    row = ReceivableAllocation(
        receipt_id=receipt.id,
        invoice_id=invoice.id,
        operation_id=operation,
        amount=amount,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "receivable.receipt.allocate", "receivable_allocation", row.id)
    db.session.commit()
    return serialized(
        {
            "id": str(row.id),
            "receipt_remaining": str(receipt.amount - allocated_receipt - amount),
            "invoice_remaining": str(invoice.amount - allocated_invoice - amount),
        },
        201,
    )


@accounting_enterprise.get("/receipts/<uuid:id>/allocations")
@authenticated()
def receipt_allocations(_session, actor, id):
    permit(actor, "M14", "read", {"R01", "R02", "R06", "R12"})
    receipt = db.session.scalar(
        select(CustomerReceipt).filter_by(id=id, organization_id=actor.organization_id)
    )
    if not receipt:
        abort(404)
    query = select(ReceivableAllocation).where(ReceivableAllocation.receipt_id == id)
    rows = page(query, ReceivableAllocation, lookahead=True)
    limit = int(request.args.get("limit", "50"))
    allocated = db.session.scalar(
        select(func.coalesce(func.sum(ReceivableAllocation.amount), 0))
        .where(ReceivableAllocation.receipt_id == id)
    )
    return serialized({
        "receipt_id": str(id),
        "amount": str(receipt.amount),
        "status": receipt.status,
        "allocated": str(allocated),
        "unallocated": str(receipt.amount - allocated),
        "currency": receipt.currency,
        "allocations": [
            {"id": str(row.id), "invoice_id": str(row.invoice_id), "amount": str(row.amount),
             "allocated_at": row.created_at.isoformat()} for row in rows[:limit]
        ],
        "next_cursor": str(rows[limit - 1].id) if len(rows) > limit else None,
    })


@accounting_enterprise.get("/receivables/<uuid:customer_id>")
@authenticated()
def receivable_statement(_session, actor, customer_id):
    permit(actor, "M14", "read", {"R01", "R02", "R06", "R12"})
    customer = db.session.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == actor.organization_id,
        )
    )
    if not customer:
        abort(404)
    invoices = select(SalesInvoice).join(SalesOrder).where(SalesOrder.customer_id == customer_id)
    invoiced = (
        select(func.coalesce(func.sum(SalesInvoice.amount), 0))
        .join(SalesOrder)
        .where(SalesOrder.customer_id == customer_id)
        .scalar_subquery()
    )
    receipts = (
        select(func.coalesce(func.sum(CustomerReceipt.amount), 0))
        .where(
            CustomerReceipt.customer_id == customer_id, CustomerReceipt.status == "verified",
            CustomerReceipt.organization_id == actor.organization_id,
        )
        .scalar_subquery()
    )
    invoice_total, allocated, verified = db.session.execute(
        select(invoiced, customer_allocated_amount(customer_id), receipts)
    ).one()
    rows = page(invoices, SalesInvoice, lookahead=True)
    limit = int(request.args.get("limit", "50"))
    current = rows[:limit]
    balances = dict(db.session.execute(
        select(SalesInvoice.id, invoice_allocated_amount(SalesInvoice.id))
        .where(SalesInvoice.id.in_([invoice.id for invoice in current]))
    ).all())
    return serialized(
        {
            "customer_id": str(customer.id),
            "verified_receipts": str(verified),
            "posting_status": "policy-gated",
            "allocated": str(allocated),
            "unallocated": str(verified - allocated),
            "outstanding": str(invoice_total - allocated),
            "invoiced": str(invoice_total),
            "invoices": [
                {"id": str(invoice.id), "amount": str(invoice.amount),
                 "allocated": str(balances[invoice.id]),
                 "outstanding": str(invoice.amount - balances[invoice.id])}
                for invoice in current
            ],
            "next_cursor": str(current[-1].id) if len(rows) > limit else None,
            "currency": "INR",
            "mode": "synthetic",
        }
    )


@accounting_enterprise.get("/payables/summary")
@authenticated()
def payable_summary(_session, actor):
    permit(actor, "M14", "read", {"R01", "R02", "R06", "R12"})
    employee = db.session.execute(
        select(
            func.coalesce(func.sum(EmployeePayable.amount), 0),
            func.coalesce(func.sum(EmployeePayable.paid_amount), 0),
        ).where(EmployeePayable.organization_id == actor.organization_id)
    ).one()
    expense = db.session.execute(
        select(
            func.coalesce(func.sum(ExpensePayable.amount), 0),
            func.coalesce(func.sum(ExpensePayable.paid_amount), 0),
        ).where(ExpensePayable.organization_id == actor.organization_id)
    ).one()
    return serialized(
        {
            "employee": {
                "original": str(employee[0]),
                "paid": str(employee[1]),
                "outstanding": str(employee[0] - employee[1]),
            },
            "expense": {
                "original": str(expense[0]),
                "paid": str(expense[1]),
                "outstanding": str(expense[0] - expense[1]),
            },
            "currency": "INR",
            "mode": "synthetic",
        }
    )


def settlement_history(source_kind, source_id, payable, *, context):
    from app.modules.intake_ledger import JournalEntry

    query = select(LiabilitySettlement).where(
        LiabilitySettlement.source_kind == source_kind,
        LiabilitySettlement.source_id == source_id,
    )
    status = request.args.get("status")
    if status:
        if status not in {"prepared", "approved", "settled", "failed", "rejected"}:
            abort(422)
        query = query.where(LiabilitySettlement.status == status)
    dates = {
        key: business_date(request.args[key])
        for key in ("from_date", "to_date") if key in request.args
    }
    start, end = dates.get("from_date"), dates.get("to_date")
    if start and end and start > end:
        abort(422)
    if start or end:
        zone = ZoneInfo("Asia/Kolkata")
        posting = select(JournalEntry.id).where(
            JournalEntry.source_key == "liability-settlement:" + LiabilitySettlement.id.cast(String)
        )
        if start:
            posting = posting.where(JournalEntry.created_at >= datetime.combine(start, time.min, zone))
        if end and end != datetime.max.date():
            posting = posting.where(
                JournalEntry.created_at < datetime.combine(end + timedelta(days=1), time.min, zone)
            )
        query = query.where(posting.exists())
    rows = page(query, LiabilitySettlement, lookahead=True)
    limit = int(request.args.get("limit", "50"))
    has_more = len(rows) > limit
    rows = rows[:limit]
    provider_rows = db.session.scalars(
        select(LiabilityProviderTransaction).where(
            LiabilityProviderTransaction.settlement_id.in_([row.id for row in rows])
        )
    )
    provider = {row.settlement_id: row for row in provider_rows}
    journal_rows = db.session.scalars(
        select(JournalEntry).where(
            JournalEntry.source_key.in_(["liability-settlement:" + str(row.id) for row in rows])
        )
    )
    journals = {row.source_key: row for row in journal_rows}
    reversals = {
        row.reversal_of_id: row.id for row in db.session.scalars(
            select(JournalEntry).where(JournalEntry.reversal_of_id.in_([j.id for j in journals.values()]))
        )
    }
    items = []
    for row in rows:
        evidence = provider.get(row.id)
        journal = journals.get("liability-settlement:" + str(row.id))
        reversal = reversals.get(journal.id) if journal else None
        items.append({
            "id": str(row.id),
            "approved_amount": str(row.amount) if row.second_authorized_by else None,
            "settled_amount": str(row.amount) if row.status == "settled" else "0.0000",
            "settled_at": journal.created_at.isoformat() if journal else None,
            "status": row.status,
            "evidence_reference": evidence.transaction_reference if evidence else None,
            "journal_reference": str(journal.id) if journal else None,
            "reversal_reference": str(reversal) if reversal else None,
        })
    return serialized({
        **context,
        "payable_id": str(payable.id),
        "original_amount": str(payable.amount),
        "settled_amount": str(payable.paid_amount),
        "outstanding": str(payable.amount - payable.paid_amount),
        "items": items,
        "next_cursor": items[-1]["id"] if has_more else None,
    })


@accounting_enterprise.get("/payables/suppliers/<uuid:invoice_id>/settlements")
@authenticated()
def supplier_settlement_history(_session, actor, invoice_id):
    permit(actor, "M14", "read", {"R01", "R02", "R06", "R12"})
    query = (
        select(SupplierPayable, PurchaseInvoice.supplier_id, PurchaseRequest.branch_id)
        .join(PurchaseInvoice)
        .join(Supplier)
        .join(GoodsReceipt, PurchaseInvoice.receipt_id == GoodsReceipt.id)
        .join(PurchaseOrder)
        .join(PurchaseRequest)
        .where(
            PurchaseInvoice.id == invoice_id,
            Supplier.organization_id == actor.organization_id,
            PurchaseRequest.organization_id == actor.organization_id,
        )
    )
    if "branch_id" in request.args:
        query = query.where(PurchaseRequest.branch_id == typed_id(request.args["branch_id"]))
    result = db.session.execute(query).one_or_none()
    if not result:
        abort(404)
    payable, supplier_id, branch_id = result
    return settlement_history("supplier", invoice_id, payable, context={
        "invoice_id": str(invoice_id), "supplier_id": str(supplier_id), "branch_id": str(branch_id),
    })


@payroll.get("/records/<uuid:id>/settlements")
@authenticated()
def payroll_settlement_history(_session, actor, id):
    permit(actor, "M14", "read", {"R01", "R06", "R12"})
    record = db.session.scalar(
        select(PayrollRecord).where(
            PayrollRecord.id == id, PayrollRecord.organization_id == actor.organization_id
        )
    )
    if not record:
        abort(404)
    payable = db.session.scalar(select(EmployeePayable).where(EmployeePayable.payroll_id == id))
    if not payable:
        abort(404)
    period = db.session.get(PayrollPeriod, record.period_id)
    return settlement_history("payroll", id, payable, context={
        "payroll_id": str(id),
        "employee_id": str(record.employee_id),
        "payslip_reference": None,
        "period_start": period.start_date.isoformat(),
        "period_end": period.end_date.isoformat(),
    })


@accounting_enterprise.get("/payables/suppliers/<uuid:invoice_id>")
@authenticated()
def supplier_payable_detail(_session, actor, invoice_id):
    permit(actor, "M14", "read", {"R01", "R02", "R06", "R12"})
    invoice = db.session.scalar(
        select(PurchaseInvoice).join(Supplier).where(
            PurchaseInvoice.id == invoice_id,
            Supplier.organization_id == actor.organization_id,
        )
    )
    if not invoice:
        abort(404)
    payable = db.session.scalar(
        select(SupplierPayable).where(SupplierPayable.invoice_id == invoice_id)
    )
    if not payable:
        abort(404)
    return serialized(
        {
            "id": str(payable.id),
            "invoice_id": str(invoice_id),
            "original": str(payable.amount),
            "paid": str(payable.paid_amount),
            "outstanding": str(payable.amount - payable.paid_amount),
            "currency": "INR",
            "mode": "synthetic",
        }
    )


@accounting_enterprise.post("/payables/suppliers/<uuid:invoice_id>/payment-requests")
@authenticated(fresh=True)
def supplier_payment_request(_session, actor, invoice_id):
    permit(actor, "M14", "create", {"R01", "R06"})
    invoice = db.session.scalar(
        select(PurchaseInvoice).join(Supplier).where(
            PurchaseInvoice.id == invoice_id,
            Supplier.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not invoice:
        abort(404)
    payable = db.session.scalar(
        select(SupplierPayable).where(SupplierPayable.invoice_id == invoice_id).with_for_update()
    )
    if not payable:
        abort(409)
    values = body({"operation_id", "amount"}, {"operation_id", "amount"})
    amount = decimal_value(values["amount"])
    outstanding = payable.amount - payable.paid_amount
    if amount <= 0 or amount != amount.quantize(Decimal("0.0004")) or amount != amount.quantize(Decimal("0.0001")) or amount > outstanding:
        abort(422)
    operation = typed_id(values["operation_id"])
    existing = db.session.scalar(
        select(LiabilitySettlement).where(
            LiabilitySettlement.source_kind == "supplier",
            LiabilitySettlement.source_id == invoice_id,
            LiabilitySettlement.operation_id == operation,
        )
    )
    if existing:
        return serialized({"id": str(existing.id), "status": existing.status})
    row = LiabilitySettlement(
        source_kind="supplier",
        source_id=invoice_id,
        operation_id=operation,
        amount=amount,
        currency="INR",
        prepared_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "supplier.payment.prepare", "liability_settlement", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


def _aging_bucket(days_overdue):
    if days_overdue is None:
        return "no_due_date"
    if days_overdue <= 0:
        return "not_yet_due"
    if days_overdue <= 30:
        return "1-30"
    if days_overdue <= 60:
        return "31-60"
    if days_overdue <= 90:
        return "61-90"
    return "over_90"


@accounting_enterprise.get("/aging")
@authenticated()
def aging_summary(_session, actor):
    permit(actor, "M14", "read", {"R01", "R02", "R06", "R12"})

    # --- Parse and validate inputs ---
    as_of_raw = request.args.get("as_of")
    if as_of_raw:
        as_of = business_date(as_of_raw)
    else:
        as_of = business_today()

    limit = request.args.get("limit", "50")
    if not limit.isdecimal() or len(limit) > 3 or not 1 <= int(limit) <= 100:
        abort(422)
    limit = int(limit)
    after = request.args.get("after")
    after_id = typed_id(after) if after else None

    branch_id_arg = request.args.get("branch_id")
    branch_id = typed_id(branch_id_arg) if branch_id_arg else None
    supplier_id_arg = request.args.get("supplier_id")
    supplier_id = typed_id(supplier_id_arg) if supplier_id_arg else None
    customer_id_arg = request.args.get("customer_id")
    customer_id = typed_id(customer_id_arg) if customer_id_arg else None

    status_filter = request.args.get("status", "outstanding")
    if status_filter not in ("outstanding", "settled", "all"):
        abort(422)
    bucket_filter = request.args.get("aging_bucket")
    valid_buckets = {"not_yet_due", "1-30", "31-60", "61-90", "over_90", "no_due_date"}
    if bucket_filter and bucket_filter not in valid_buckets:
        abort(422)

    # Branch authorization: R03 requires L03 on the requested branch
    if branch_id is not None and actor.role_code == "R03":
        if not policy().assigned(actor.id, "L03", branch_id):
            abort(403)

    items = []
    ap_total = Decimal(0)
    ar_total = Decimal(0)
    ap_counts = {}
    ar_counts = {}
    for name in ("not_yet_due", "1-30", "31-60", "61-90", "over_90", "no_due_date"):
        ap_counts[name] = 0
        ar_counts[name] = 0
    # --- Accounts Payable: Supplier Payables ---
    sp_query = (
        select(SupplierPayable, PurchaseInvoice, Supplier)
        .join(PurchaseInvoice, PurchaseInvoice.id == SupplierPayable.invoice_id)
        .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
        .where(Supplier.organization_id == actor.organization_id)
    )
    if branch_id is not None:
        sp_query = sp_query.join(
            GoodsReceipt, PurchaseInvoice.receipt_id == GoodsReceipt.id
        ).join(
            PurchaseOrder, GoodsReceipt.order_id == PurchaseOrder.id
        ).join(
            PurchaseRequest, PurchaseOrder.requisition_id == PurchaseRequest.id
        ).where(PurchaseRequest.branch_id == branch_id)
    if supplier_id is not None:
        sp_query = sp_query.where(Supplier.id == supplier_id)
    for payable, invoice, supplier in db.session.execute(sp_query):
        outstanding = payable.amount - payable.paid_amount
        if status_filter == "outstanding" and outstanding <= 0:
            continue
        if status_filter == "settled" and outstanding > 0:
            continue
        due = invoice.due_date
        days = (as_of - due).days if due else None
        bucket = _aging_bucket(days)
        if bucket_filter and bucket != bucket_filter:
            continue
        ap_counts[bucket] = ap_counts.get(bucket, 0) + 1
        ap_total += outstanding
        items.append({
            "source": "supplier",
            "source_id": str(invoice.id),
            "invoice_id": str(invoice.id),
            "supplier_id": str(supplier.id),
            "supplier_name": supplier.name,
            "supplier_code": supplier.code,
            "reference": invoice.reference,
            "original": str(payable.amount),
            "settled": str(payable.paid_amount),
            "outstanding": str(outstanding),
            "due_date": due.isoformat() if due else None,
            "aging_days": days,
            "aging_bucket": bucket,
            "currency": "INR",
            "as_of": as_of.isoformat(),
            "_sort_key": (0, str(invoice.id)),
        })
    # --- Accounts Payable: Employee Payables ---
    ep_query = (
        select(EmployeePayable, PayrollRecord, PayrollPeriod, EmployeeProfile)
        .join(PayrollRecord, PayrollRecord.id == EmployeePayable.payroll_id)
        .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.period_id)
        .join(EmployeeProfile, EmployeeProfile.id == PayrollRecord.employee_id)
        .where(PayrollRecord.organization_id == actor.organization_id)
    )
    if branch_id is not None:
        ep_query = ep_query.where(EmployeeProfile.branch_id == branch_id)
    for payable, record, period, profile in db.session.execute(ep_query):
        outstanding = payable.amount - payable.paid_amount
        if status_filter == "outstanding" and outstanding <= 0:
            continue
        if status_filter == "settled" and outstanding > 0:
            continue
        due = period.end_date
        days = (as_of - due).days if due else None
        bucket = _aging_bucket(days)
        if bucket_filter and bucket != bucket_filter:
            continue
        ap_counts[bucket] = ap_counts.get(bucket, 0) + 1
        ap_total += outstanding
        items.append({
            "source": "payroll",
            "source_id": str(record.id),
            "payroll_id": str(record.id),
            "employee_id": str(profile.id),
            "employee_name": profile.name,
            "employee_code": profile.code,
            "original": str(payable.amount),
            "settled": str(payable.paid_amount),
            "outstanding": str(outstanding),
            "due_date": due.isoformat() if due else None,
            "aging_days": days,
            "aging_bucket": bucket,
            "currency": "INR",
            "as_of": as_of.isoformat(),
            "_sort_key": (1, str(record.id)),
        })
    # --- Accounts Payable: Farmer Payables ---
    fp_query = (
        select(FarmerPayable, CollectionDraft, Farmer)
        .join(CollectionDraft, CollectionDraft.id == FarmerPayable.collection_id)
        .join(Farmer, Farmer.id == CollectionDraft.farmer_id)
        .where(CollectionDraft.organization_id == actor.organization_id)
    )
    if branch_id is not None:
        fp_query = fp_query.where(CollectionDraft.branch_id == branch_id)
    farmer_paid = (
        select(SettlementAllocation.payable_id, func.sum(SettlementAllocation.amount))
        .where(SettlementAllocation.paid_at.is_not(None))
        .group_by(SettlementAllocation.payable_id)
        .subquery()
    )
    fp_query = fp_query.outerjoin(
        farmer_paid, farmer_paid.c.payable_id == FarmerPayable.id
    )
    for payable, draft, farmer, paid in db.session.execute(fp_query):
        paid_amount = paid or Decimal(0)
        outstanding = payable.amount - paid_amount
        if status_filter == "outstanding" and outstanding <= 0:
            continue
        if status_filter == "settled" and outstanding > 0:
            continue
        due = draft.business_date
        days = (as_of - due).days if due else None
        bucket = _aging_bucket(days)
        if bucket_filter and bucket != bucket_filter:
            continue
        ap_counts[bucket] = ap_counts.get(bucket, 0) + 1
        ap_total += outstanding
        items.append({
            "source": "farmer",
            "source_id": str(draft.id),
            "collection_id": str(draft.id),
            "farmer_id": str(farmer.id),
            "farmer_name": farmer.name,
            "farmer_code": farmer.code,
            "original": str(payable.amount),
            "settled": str(paid_amount),
            "outstanding": str(outstanding),
            "due_date": due.isoformat() if due else None,
            "aging_days": days,
            "aging_bucket": bucket,
            "currency": "INR",
            "as_of": as_of.isoformat(),
            "_sort_key": (3, str(draft.id)),
        })
    # --- Accounts Receivable: Customer Invoices ---
    ar_query = (
        select(SalesInvoice, SalesOrder, Customer)
        .join(SalesOrder, SalesOrder.id == SalesInvoice.order_id)
        .join(Customer, Customer.id == SalesOrder.customer_id)
        .where(Customer.organization_id == actor.organization_id)
    )
    if customer_id is not None:
        ar_query = ar_query.where(Customer.id == customer_id)
    invoice_allocated = (
        select(ReceivableAllocation.invoice_id, func.sum(ReceivableAllocation.amount))
        .group_by(ReceivableAllocation.invoice_id)
        .subquery()
    )
    ar_query = ar_query.outerjoin(
        invoice_allocated, invoice_allocated.c.invoice_id == SalesInvoice.id
    )
    for invoice, order, customer, allocated in db.session.execute(ar_query):
        allocated_amount = allocated or Decimal(0)
        outstanding = invoice.amount - allocated_amount
        if status_filter == "outstanding" and outstanding <= 0:
            continue
        if status_filter == "settled" and outstanding > 0:
            continue
        due = invoice.due_date
        days = (as_of - due).days if due else None
        bucket = _aging_bucket(days)
        if bucket_filter and bucket != bucket_filter:
            continue
        ar_counts[bucket] = ar_counts.get(bucket, 0) + 1
        ar_total += outstanding
        items.append({
            "source": "customer",
            "source_id": str(invoice.id),
            "invoice_id": str(invoice.id),
            "customer_id": str(customer.id),
            "customer_name": customer.name,
            "customer_code": customer.code,
            "order_id": str(order.id),
            "reference": order.reference,
            "original": str(invoice.amount),
            "settled": str(allocated_amount),
            "outstanding": str(outstanding),
            "due_date": due.isoformat() if due else None,
            "aging_days": days,
            "aging_bucket": bucket,
            "currency": "INR",
            "as_of": as_of.isoformat(),
            "_sort_key": (4, str(invoice.id)),
        })

    # --- Deterministic ordering ---
    items.sort(key=lambda it: it.pop("_sort_key"))

    # --- Stable cursor pagination ---
    if after_id is not None:
        found = False
        paginated = []
        for it in items:
            if found:
                paginated.append(it)
            elif it["source_id"] == str(after_id):
                found = True
        items = paginated

    has_more = len(items) > limit
    page_items = items[:limit]
    next_cursor = page_items[-1]["source_id"] if has_more else None

    result_items = []
    for it in page_items:
        result_items.append({k: v for k, v in it.items() if not k.startswith("_")})

    ap_bucket_totals = {}
    ar_bucket_totals = {}
    for name in ("not_yet_due", "1-30", "31-60", "61-90", "over_90", "no_due_date"):
        ap_bucket_totals[name] = ap_counts.get(name, 0)
        ar_bucket_totals[name] = ar_counts.get(name, 0)

    return serialized({
        "data": {
            "as_of": as_of.isoformat(),
            "currency": "INR",
            "summary": {
                "accounts_payable": {
                    "outstanding": str(ap_total),
                    "item_count": sum(ap_counts.values()),
                    "buckets": ap_bucket_totals,
                },
                "accounts_receivable": {
                    "outstanding": str(ar_total),
                    "item_count": sum(ar_counts.values()),
                    "buckets": ar_bucket_totals,
                },
                "total_outstanding": str(ap_total + ar_total),
            },
            "items": result_items,
            "next_cursor": next_cursor,
        }
    })


@accounting_enterprise.post("/bank-statements")
@authenticated(fresh=True)
def bank_statement_create(_session, actor):
    permit(actor, "M14", "create", {"R01", "R06"})
    values = body({"period_id", "reference"}, {"period_id", "reference"})
    period = db.session.scalar(
        select(AccountingPeriod).where(
            AccountingPeriod.id == typed_id(values["period_id"]),
            AccountingPeriod.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not period:
        abort(404)
    row = BankStatementDraft(
        organization_id=actor.organization_id,
        reference=text_value(values["reference"], 80),
        period_id=period.id,
        submitted_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "bank.statement.create", "bank_statement", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


@accounting_enterprise.post("/bank-statements/<uuid:id>/transactions")
@authenticated(fresh=True)
def bank_transaction_create(_session, actor, id):
    permit(actor, "M14", "create", {"R01", "R06"})
    statement = db.session.scalar(
        select(BankStatementDraft).where(
            BankStatementDraft.id == id,
            BankStatementDraft.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not statement:
        abort(404)
    if statement.status != "draft":
        abort(409)
    values = body({"reference", "amount", "currency"}, {"reference", "amount"})
    amount = decimal_value(values["amount"])
    currency = values.get("currency", "INR")
    if amount < 0 or amount != amount.quantize(Decimal("0.0001")) or currency != "INR":
        abort(422)
    row = BankTransaction(
        statement_id=statement.id,
        reference=text_value(values["reference"], 80),
        amount=amount,
        currency="INR",
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "bank.transaction.create", "bank_transaction", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201)


@accounting_enterprise.post("/bank-statements/<uuid:id>/approve")
@authenticated(fresh=True)
def bank_statement_approve(_session, actor, id):
    permit(actor, "M14", "approve", {"R01", "R02"})
    statement = db.session.scalar(
        select(BankStatementDraft).where(
            BankStatementDraft.id == id,
            BankStatementDraft.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not statement:
        abort(404)
    precondition(statement)
    if statement.submitted_by == actor.id or statement.status != "draft":
        abort(403)
    statement.approved_by, statement.status = actor.id, "approved"
    event(actor, "bank.statement.approve", "bank_statement", id)
    db.session.commit()
    return serialized({"id": str(id), "status": statement.status}, entity=statement)


@accounting_enterprise.post("/bank-reconciliations")
@authenticated(fresh=True)
def bank_reconciliation_create(_session, actor):
    permit(actor, "M14", "create", {"R01", "R06"})
    values = body({"period_id", "reference", "evidence"}, {"period_id", "reference", "evidence"})
    period = db.session.scalar(
        select(AccountingPeriod).where(
            AccountingPeriod.id == typed_id(values["period_id"]),
            AccountingPeriod.organization_id == actor.organization_id,
        )
    )
    if not period:
        abort(404)
    row = BankReconciliation(
        organization_id=actor.organization_id,
        reference=text_value(values["reference"], 80),
        period_id=period.id,
        requested_by=actor.id,
        evidence=text_value(values["evidence"], 240),
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "bank.reconciliation.create", "bank_reconciliation", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.state}, 201, row)


@accounting_enterprise.post("/bank-reconciliations/<uuid:id>/match")
@authenticated(fresh=True)
def bank_reconciliation_match(_session, actor, id):
    permit(actor, "M14", "update", {"R01", "R06"})
    reconciliation = db.session.scalar(
        select(BankReconciliation).where(
            BankReconciliation.id == id,
            BankReconciliation.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not reconciliation or reconciliation.state != "draft":
        abort(409)
    values = body({"transaction_id", "operation_id", "amount", "journal_id"}, {"transaction_id", "operation_id", "amount"})
    transaction = db.session.scalar(
        select(BankTransaction).join(BankStatementDraft).where(
            BankTransaction.id == typed_id(values["transaction_id"]),
            BankStatementDraft.organization_id == actor.organization_id,
            BankStatementDraft.period_id == reconciliation.period_id,
        ).with_for_update()
    )
    if not transaction:
        abort(404)
    amount = decimal_value(values["amount"])
    if amount != transaction.amount or amount != amount.quantize(Decimal("0.0001")):
        abort(422)
    if transaction.status != "unmatched":
        abort(409)
    operation = typed_id(values["operation_id"])
    if db.session.scalar(
        select(BankReconciliationMatch.id).where(
            BankReconciliationMatch.reconciliation_id == id,
            BankReconciliationMatch.operation_id == operation,
        )
    ):
        abort(409)
    transaction.status = "matched"
    row = BankReconciliationMatch(
        reconciliation_id=id,
        operation_id=operation,
        journal_id=typed_id(values["journal_id"]) if "journal_id" in values else None,
        amount=amount,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "bank.reconciliation.match", "bank_reconciliation_match", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": "matched"}, 201)


@accounting_enterprise.post("/bank-reconciliations/<uuid:id>/approve")
@authenticated(fresh=True)
def bank_reconciliation_approve(_session, actor, id):
    permit(actor, "M14", "approve", {"R01", "R02"})
    reconciliation = db.session.scalar(
        select(BankReconciliation).where(
            BankReconciliation.id == id,
            BankReconciliation.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not reconciliation:
        abort(404)
    precondition(reconciliation)
    if reconciliation.requested_by == actor.id or reconciliation.state != "draft":
        abort(403)
    unresolved = db.session.scalar(
        select(func.count(BankTransaction.id))
        .join(BankStatementDraft)
        .where(
            BankStatementDraft.organization_id == actor.organization_id,
            BankStatementDraft.period_id == reconciliation.period_id,
            BankTransaction.status.in_(("unmatched", "disputed")),
        )
    )
    if unresolved:
        abort(409, description="Unmatched or disputed bank transactions remain")
    reconciliation.approved_by, reconciliation.state = actor.id, "approved"
    event(actor, "bank.reconciliation.approve", "bank_reconciliation", id)
    db.session.commit()
    return serialized({"id": str(id), "status": reconciliation.state}, entity=reconciliation)


@accounting_enterprise.post("/bank-reconciliations/<uuid:id>/discrepancy")
@authenticated(fresh=True)
def bank_reconciliation_discrepancy(_session, actor, id):
    permit(actor, "M14", "update", {"R01", "R06"})
    reconciliation = db.session.scalar(
        select(BankReconciliation).where(
            BankReconciliation.id == id,
            BankReconciliation.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not reconciliation:
        abort(404)
    if reconciliation.state != "draft":
        abort(409)
    values = body({"transaction_id", "reason"}, {"transaction_id", "reason"})
    transaction = db.session.scalar(
        select(BankTransaction).join(BankStatementDraft).where(
            BankTransaction.id == typed_id(values["transaction_id"]),
            BankStatementDraft.organization_id == actor.organization_id,
            BankStatementDraft.period_id == reconciliation.period_id,
        ).with_for_update()
    )
    if not transaction:
        abort(404)
    if transaction.status != "unmatched":
        abort(409)
    transaction.status = "disputed"
    event(actor, "bank.reconciliation.discrepancy", "bank_transaction", transaction.id)
    db.session.commit()
    return serialized({"id": str(transaction.id), "status": "disputed"}, 201)


@reports.get("/summary")
@authenticated()
def report_summary(_session, actor):
    permit(actor, "M17", "read", {"R01", "R02", "R03", "R06"})
    from app.modules.distribution import Customer, SalesOrder
    employee_count = db.session.scalar(
        select(func.count(EmployeeProfile.id)).where(
            EmployeeProfile.organization_id == actor.organization_id,
            EmployeeProfile.state == "active",
        )
    )
    expense_total = db.session.scalar(
        select(func.coalesce(func.sum(ExpenseClaim.amount), 0)).where(
            ExpenseClaim.organization_id == actor.organization_id,
            ExpenseClaim.state == "approved",
        )
    )
    order_count = db.session.scalar(
        select(func.count(SalesOrder.id)).where(SalesOrder.organization_id == actor.organization_id)
    )
    customer_count = db.session.scalar(
        select(func.count(Customer.id)).where(Customer.organization_id == actor.organization_id)
    )
    return serialized({
        "active_employees": employee_count,
        "approved_expenses": str(expense_total),
        "sales_orders": order_count,
        "customers": customer_count,
    })


@notifications.get("")
@authenticated()
def notification_list(_session, actor):
    permit(actor, "M18", "read", {"R01", "R02", "R03", "R10", "R21"})
    query = select(Notification).where(
        Notification.organization_id == actor.organization_id,
        Notification.recipient_id == actor.id,
    )
    return serialized([
        {"id": str(row.id), "category": row.category, "status": row.status, "read": row.read_at is not None}
        for row in page(query, Notification)
    ])


@notifications.post("/<uuid:id>/read")
@authenticated(fresh=True)
def notification_read(_session, actor, id):
    permit(actor, "M18", "update", set({"R01", "R02", "R03", "R10", "R21"}))
    row = db.session.scalar(
        select(Notification).where(
            Notification.id == id,
            Notification.organization_id == actor.organization_id,
            Notification.recipient_id == actor.id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    if not row.read_at:
        from app.core.auth_lifecycle import now
        row.read_at = now()
        db.session.commit()
    return serialized({"id": str(id), "read": True}, entity=row)


@notifications.post("/templates")
@authenticated(fresh=True)
def template_create(_session, actor):
    permit(actor, "M18", "manage", {"R01"})
    values = body({"code", "subject", "body", "revision"}, {"code", "subject", "body", "revision"})
    if type(values["revision"]) is not int or values["revision"] <= 0:
        abort(422)
    row = NotificationTemplate(
        organization_id=actor.organization_id,
        code=text_value(values["code"], 80),
        revision=values["revision"],
        subject=text_value(values["subject"], 160),
        body=text_value(values["body"], 4096),
    )
    db.session.add(row)
    db.session.flush()
    db.session.commit()
    return serialized({"id": str(row.id), "revision": row.revision}, 201, row)


@notifications.post("/enqueue")
@authenticated(fresh=True)
def notification_enqueue(_session, actor):
    permit(actor, "M18", "create", {"R01", "R02", "R03"})
    values = body({"recipient_id", "operation_id", "category", "payload"}, {"recipient_id", "operation_id", "category", "payload"})
    recipient = db.session.get(Account, typed_id(values["recipient_id"]))
    if not recipient or recipient.organization_id != actor.organization_id or not recipient.active:
        abort(422)
    payload = values["payload"]
    if not isinstance(payload, dict):
        abort(422)
    row = Notification(
        organization_id=actor.organization_id,
        operation_id=typed_id(values["operation_id"]),
        recipient_id=recipient.id,
        category=text_value(values["category"], 80),
        payload=json.dumps(payload, sort_keys=True),
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "notifications.enqueue", "notification", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "status": row.status}, 201, row)


@configuration.post("")
@authenticated(fresh=True)
def configuration_create(_session, actor):
    permit(actor, "M23", "manage", {"R01"})
    values = body({"key", "value_json", "effective_on"}, {"key", "value_json", "effective_on"})
    try:
        json.loads(values["value_json"] if isinstance(values["value_json"], str) else json.dumps(values["value_json"]))
    except json.JSONDecodeError:
        abort(422)
    key = text_value(values["key"], 80)
    if key in {"auth_enabled", "mandatory_mfa", "audit_logging", "database_integrity"}:
        abort(409, description="Mandatory security controls cannot be changed")
    previous = db.session.scalar(
        select(ConfigurationVersion.revision).where(
            ConfigurationVersion.organization_id == actor.organization_id,
            ConfigurationVersion.key == key,
        ).order_by(ConfigurationVersion.revision.desc()).limit(1)
    )
    row = ConfigurationVersion(
        organization_id=actor.organization_id,
        key=key,
        revision=(previous or 0) + 1,
        value_json=json.dumps(values["value_json"], sort_keys=True),
        effective_on=business_date(values["effective_on"]),
        created_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    db.session.commit()
    return serialized({"id": str(row.id), "key": row.key, "revision": row.revision}, 201, row)


@configuration.post("/change-requests")
@authenticated(fresh=True)
def configuration_change_request(_session, actor):
    permit(actor, "M23", "update", {"R01"})
    values = body({"key", "value_json", "effective_on", "revision"}, {"key", "value_json", "effective_on", "revision"})
    key = text_value(values["key"], 80)
    if key in {"auth_enabled", "mandatory_mfa", "audit_logging", "authorization", "maker_checker", "financial_approval", "database_integrity"}:
        abort(409, description="Mandatory security control")
    if type(values["revision"]) is not int or values["revision"] < 1:
        abort(422)
    row = ConfigurationChangeRequest(
        organization_id=actor.organization_id,
        key=key,
        requested_revision=values["revision"],
        value_json=json.dumps(values["value_json"], sort_keys=True),
        effective_on=business_date(values["effective_on"]),
        requested_by=actor.id,
    )
    db.session.add(row)
    db.session.flush()
    event(actor, "configuration.change.request", "configuration_change_request", row.id)
    db.session.commit()
    return serialized({"id": str(row.id), "state": row.state}, 201, row)


@configuration.post("/change-requests/<uuid:id>/approve")
@authenticated(fresh=True)
def configuration_change_approve(_session, actor, id):
    permit(actor, "M23", "approve", {"R01"})
    row = db.session.scalar(
        select(ConfigurationChangeRequest).where(
            ConfigurationChangeRequest.id == id,
            ConfigurationChangeRequest.organization_id == actor.organization_id,
        ).with_for_update()
    )
    if not row:
        abort(404)
    precondition(row)
    if row.requested_by == actor.id or row.approved_by or row.state != "pending":
        abort(403)
    current = db.session.scalar(
        select(ConfigurationVersion.revision).where(
            ConfigurationVersion.organization_id == actor.organization_id,
            ConfigurationVersion.key == row.key,
        ).order_by(ConfigurationVersion.revision.desc()).limit(1)
    )
    if (current or 0) + 1 != row.requested_revision:
        abort(409, description="Stale configuration revision")
    row.approved_by, row.state = actor.id, "approved"
    version = ConfigurationVersion(
        organization_id=actor.organization_id,
        key=row.key,
        revision=row.requested_revision,
        value_json=row.value_json,
        effective_on=row.effective_on,
        created_by=row.requested_by,
        approved_by=actor.id,
    )
    db.session.add(version)
    db.session.flush()
    row.configuration_id = version.id
    event(actor, "configuration.change.approve", "configuration_change_request", id)
    db.session.commit()
    return serialized({"id": str(id), "revision": row.requested_revision, "state": row.state}, entity=row)
