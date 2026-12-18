from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model import Entity, Versioned
from app.extensions import db
from app.modules.supply import OrganizationRecord


class EmployeeProfile(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "employee_profiles"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        UniqueConstraint("account_id"),
        CheckConstraint(
            "state IN ('pending','active','inactive','transferred')",
            name="employee_state",
        ),
    )
    account_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    branch_id: Mapped[UUID] = mapped_column(ForeignKey("branches.id"))
    facility_id: Mapped[UUID | None] = mapped_column(ForeignKey("facilities.id"))
    department: Mapped[str] = mapped_column(String(80))
    designation: Mapped[str] = mapped_column(String(80))
    manager_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    start_date: Mapped[date]
    state: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))
    bank_ciphertext: Mapped[str | None] = mapped_column(String(4096))
    emergency_ciphertext: Mapped[str | None] = mapped_column(String(4096))
    verified_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class EmployeeAssignment(Entity, db.Model):
    __tablename__ = "employee_assignments"
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employee_profiles.id"), index=True)
    branch_id: Mapped[UUID] = mapped_column(ForeignKey("branches.id"))
    facility_id: Mapped[UUID | None] = mapped_column(ForeignKey("facilities.id"))
    department: Mapped[str] = mapped_column(String(80))
    effective_on: Mapped[date]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class AttendanceRecord(OrganizationRecord, db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("employee_id", "business_date", "shift"),
        CheckConstraint(
            "status IN ('present','absent','leave','corrected')",
            name="attendance_status",
        ),
    )
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employee_profiles.id"), index=True)
    business_date: Mapped[date]
    shift: Mapped[str] = mapped_column(String(16))
    checkin_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checkout_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'present'"))
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class AttendanceCorrection(Entity, db.Model):
    __tablename__ = "attendance_corrections"
    __table_args__ = (
        CheckConstraint("approved_by IS NULL OR approved_by <> requested_by", name="attendance_independent"),
    )
    attendance_id: Mapped[UUID] = mapped_column(ForeignKey("attendance_records.id"), index=True)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    reason: Mapped[str] = mapped_column(String(240))
    corrected_status: Mapped[str] = mapped_column(String(12))


class LeaveRequest(Entity, db.Model):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("ends_on >= starts_on", name="leave_range"),
        CheckConstraint(
            "state IN ('requested','approved','rejected','cancelled')",
            name="leave_state",
        ),
    )
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employee_profiles.id"), index=True)
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    kind: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(240))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'requested'"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class SalaryStructureVersion(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "salary_structure_versions"
    __table_args__ = (
        UniqueConstraint("employee_id", "effective_on"),
        CheckConstraint("basic >= 0 AND allowances >= 0 AND deductions >= 0", name="salary_positive"),
        CheckConstraint("approved_by IS NULL OR approved_by <> created_by", name="salary_independent"),
    )
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employee_profiles.id"), index=True)
    effective_on: Mapped[date]
    basic: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    allowances: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    deductions: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class PayrollPeriod(OrganizationRecord, db.Model):
    __tablename__ = "payroll_periods"
    __table_args__ = (
        UniqueConstraint("organization_id", "start_date", "end_date"),
        CheckConstraint("end_date >= start_date", name="payroll_range"),
        CheckConstraint("state IN ('draft','prepared','approved','paid')", name="payroll_state"),
    )
    start_date: Mapped[date]
    end_date: Mapped[date]
    state: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))


class PayrollRecord(OrganizationRecord, db.Model):
    __tablename__ = "payroll_records"
    __table_args__ = (
        UniqueConstraint("employee_id", "period_id"),
        CheckConstraint("gross >= net AND net >= 0", name="payroll_amount"),
        CheckConstraint("approved_by IS NULL OR approved_by <> prepared_by", name="payroll_independent"),
        CheckConstraint("state IN ('draft','prepared','approved','paid')", name="payroll_record_state"),
    )
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employee_profiles.id"), index=True)
    period_id: Mapped[UUID] = mapped_column(ForeignKey("payroll_periods.id"), index=True)
    structure_id: Mapped[UUID] = mapped_column(ForeignKey("salary_structure_versions.id"))
    gross: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    net: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    prepared_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    journal_id: Mapped[UUID | None] = mapped_column(ForeignKey("journal_entries.id"), unique=True)
    state: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))

    @property
    def version(self) -> int:
        return {"draft": 1, "prepared": 2, "approved": 3, "paid": 4}[self.state]


class ExpenseCategory(OrganizationRecord, db.Model):
    __tablename__ = "expense_categories"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))


class ExpenseClaim(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "expense_claims"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference"),
        CheckConstraint("amount > 0", name="expense_positive"),
        CheckConstraint(
            "state IN ('draft','submitted','approved','rejected','cancelled','paid')",
            name="expense_state",
        ),
        CheckConstraint("approved_by IS NULL OR approved_by <> submitted_by", name="expense_independent"),
    )
    category_id: Mapped[UUID] = mapped_column(ForeignKey("expense_categories.id"))
    employee_id: Mapped[UUID | None] = mapped_column(ForeignKey("employee_profiles.id"))
    branch_id: Mapped[UUID | None] = mapped_column(ForeignKey("branches.id"))
    facility_id: Mapped[UUID | None] = mapped_column(ForeignKey("facilities.id"))
    reference: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(240))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    expense_date: Mapped[date]
    submitted_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    journal_id: Mapped[UUID | None] = mapped_column(ForeignKey("journal_entries.id"), unique=True)
    state: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))


class AccountingPeriodCloseRequest(Entity, Versioned, db.Model):
    __tablename__ = "accounting_period_close_requests"
    __table_args__ = (
        UniqueConstraint("period_id"),
        CheckConstraint("approved_by IS NULL OR approved_by <> requested_by", name="close_independent"),
    )
    period_id: Mapped[UUID] = mapped_column(ForeignKey("accounting_periods.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    evidence: Mapped[str] = mapped_column(String(240))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))


class BankAccount(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("organization_id", "account_reference", name="uq_bank_accounts_org_reference"),
        CheckConstraint("currency = 'INR'", name="bank_account_currency"),
        CheckConstraint("status IN ('active','inactive')", name="bank_account_status"),
    )
    branch_id: Mapped[UUID | None] = mapped_column(ForeignKey("branches.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    account_reference: Mapped[str] = mapped_column(String(80))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'INR'"))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'active'"))


class BankReconciliation(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "bank_reconciliation_records"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference"),
        CheckConstraint("approved_by IS NULL OR approved_by <> requested_by", name="reconciliation_independent"),
    )
    reference: Mapped[str] = mapped_column(String(80))
    period_id: Mapped[UUID] = mapped_column(ForeignKey("accounting_periods.id"))
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("bank_accounts.id"))
    branch_id: Mapped[UUID | None] = mapped_column(ForeignKey("branches.id"))
    opening_balance: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    closing_balance: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    matching_digest: Mapped[str | None] = mapped_column(String(64))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    evidence: Mapped[str] = mapped_column(String(240))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))


class NotificationTemplate(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "notification_templates"
    __table_args__ = (UniqueConstraint("organization_id", "code", "revision"),)
    code: Mapped[str] = mapped_column(String(80))
    revision: Mapped[int]
    subject: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(String(4096))


class NotificationPreference(Entity, db.Model):
    __tablename__ = "notification_preferences"
    __table_args__ = (UniqueConstraint("account_id", "category"),)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    category: Mapped[str] = mapped_column(String(80))
    enabled: Mapped[bool]


class Notification(OrganizationRecord, db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("organization_id", "operation_id"),
        Index("ix_notifications_worker", "status", "next_attempt_at", "created_at"),
        Index("ix_notifications_claim_recovery", "status", "claim_expires_at"),
        CheckConstraint(
            "attempt_count >= 0",
            name="notification_attempt_count",
        ),
        CheckConstraint(
            "status IN ('queued','delivering','delivered','failed','disabled')",
            name="notification_status",
        ),
    )
    operation_id: Mapped[UUID]
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    category: Mapped[str] = mapped_column(String(80))
    payload: Mapped[str] = mapped_column(String(4096))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'queued'"))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(240))
    claim_token: Mapped[UUID | None] = mapped_column()
    claim_owner: Mapped[str | None] = mapped_column(String(80))
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationAttempt(Entity, db.Model):
    __tablename__ = "notification_delivery_attempts"
    __table_args__ = (
        CheckConstraint("attempt_no > 0", name="notification_attempt_positive"),
        UniqueConstraint("notification_id", "attempt_no"),
    )
    notification_id: Mapped[UUID] = mapped_column(ForeignKey("notifications.id"), index=True)
    attempt_no: Mapped[int]
    outcome: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[str] = mapped_column(String(240))


class ConfigurationVersion(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "configuration_versions"
    __table_args__ = (
        UniqueConstraint("organization_id", "key", "revision"),
        CheckConstraint("revision > 0", name="configuration_revision"),
    )
    key: Mapped[str] = mapped_column(String(80))
    revision: Mapped[int]
    value_json: Mapped[str] = mapped_column(String(4096))
    effective_on: Mapped[date]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))


class ReportExportJob(OrganizationRecord, db.Model):
    __tablename__ = "report_export_jobs"
    __table_args__ = (
        UniqueConstraint("organization_id", "operation_id"),
        CheckConstraint("state IN ('queued','running','completed','failed')", name="export_state"),
    )
    operation_id: Mapped[UUID]
    report_code: Mapped[str] = mapped_column(String(80))
    filters_json: Mapped[str] = mapped_column(String(4096))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'queued'"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))


class EmployeePayable(Entity, db.Model):
    __tablename__ = "employee_payables"
    __table_args__ = (
        UniqueConstraint("organization_id", "payroll_id"),
        CheckConstraint("amount >= 0 AND paid_amount >= 0 AND paid_amount <= amount", name="employee_payable_amount"),
    )
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    payroll_id: Mapped[UUID] = mapped_column(ForeignKey("payroll_records.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default=text("0"))


class ExpensePayable(Entity, db.Model):
    __tablename__ = "expense_payables"
    __table_args__ = (
        UniqueConstraint("organization_id", "expense_id"),
        CheckConstraint("amount >= 0 AND paid_amount >= 0 AND paid_amount <= amount", name="expense_payable_amount"),
    )
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    expense_id: Mapped[UUID] = mapped_column(ForeignKey("expense_claims.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default=text("0"))


class BankReconciliationMatch(Entity, db.Model):
    __tablename__ = "bank_reconciliation_matches"
    __table_args__ = (
        UniqueConstraint("reconciliation_id", "operation_id"),
        UniqueConstraint("transaction_id", name="uq_bank_reconciliation_matches_transaction"),
    )
    reconciliation_id: Mapped[UUID] = mapped_column(ForeignKey("bank_reconciliation_records.id"), index=True)
    operation_id: Mapped[UUID]
    transaction_id: Mapped[UUID | None] = mapped_column(ForeignKey("bank_transactions.id"))
    source_kind: Mapped[str | None] = mapped_column(String(16))
    source_id: Mapped[UUID | None] = mapped_column()
    journal_id: Mapped[UUID | None] = mapped_column(ForeignKey("journal_entries.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'matched'"))


class ConfigurationChangeRequest(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "configuration_change_requests"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "configuration_id",
            "requested_revision",
            name="uq_configuration_change_request",
        ),
        CheckConstraint("approved_by IS NULL OR approved_by <> requested_by", name="configuration_change_independent"),
    )
    configuration_id: Mapped[UUID | None] = mapped_column(ForeignKey("configuration_versions.id"))
    key: Mapped[str] = mapped_column(String(80))
    requested_revision: Mapped[int]
    value_json: Mapped[str] = mapped_column(String(4096))
    effective_on: Mapped[date]
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'pending'"))


class ProductionOutput(Entity, db.Model):
    __tablename__ = "production_outputs"
    __table_args__ = (
        UniqueConstraint("order_id", "output_batch_id"),
        CheckConstraint("quantity > 0", name="production_output_quantity"),
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_orders.id"), index=True)
    output_batch_id: Mapped[UUID] = mapped_column(ForeignKey("source_batches.id"))
    kind: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    unit: Mapped[str] = mapped_column(String(12))


class IncomingProviderEvent(OrganizationRecord, db.Model):
    __tablename__ = "incoming_provider_events"
    __table_args__ = (
        UniqueConstraint("event_reference", name="uq_incoming_provider_event_reference"),
        UniqueConstraint("operation_id", name="uq_incoming_provider_operation"),
        Index("uq_incoming_provider_success_reference", "transaction_reference", unique=True,
              postgresql_where=text("outcome = 'success'")),
        CheckConstraint("amount > 0", name="incoming_provider_amount"),
        CheckConstraint("outcome IN ('success','failed','unknown')", name="incoming_provider_outcome"),
        CheckConstraint("provenance = 'incoming-simulator-v1'", name="incoming_provider_provenance"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), index=True
    )
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"))
    transaction_reference: Mapped[str] = mapped_column(String(80))
    event_reference: Mapped[str] = mapped_column(String(80))
    operation_id: Mapped[UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    outcome: Mapped[str] = mapped_column(String(12))
    provenance: Mapped[str] = mapped_column(String(24))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class CustomerReceipt(OrganizationRecord, Versioned, db.Model):
    __tablename__ = "customer_receipts"
    __table_args__ = (
        UniqueConstraint("provider_event_id", name="uq_customer_receipts_provider_event"),
        UniqueConstraint("organization_id", "operation_id", name="uq_customer_receipts_org_operation"),
        UniqueConstraint("organization_id", "reference", name="uq_customer_receipts_org_reference"),
        CheckConstraint("amount > 0 AND currency = 'INR'", name="customer_receipt_terms"),
        CheckConstraint("status IN ('draft','verified','rejected')", name="customer_receipt_status"),
    )
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    provider_event_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("incoming_provider_events.id", ondelete="RESTRICT",
                   name="fk_customer_receipts_incoming_provider_event")
    )
    operation_id: Mapped[UUID]
    reference: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'INR'"))
    evidence: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))


class ReceivableAllocation(Entity, db.Model):
    __tablename__ = "receivable_allocations"
    __table_args__ = (
        UniqueConstraint("receipt_id", "invoice_id", name="uq_receivable_allocations_receipt_invoice"),
        UniqueConstraint("receipt_id", "operation_id", name="uq_receivable_allocations_receipt_operation"),
        CheckConstraint("amount > 0", name="receivable_allocation_amount"),
    )
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("customer_receipts.id"), index=True)
    invoice_id: Mapped[UUID] = mapped_column(ForeignKey("sales_invoices.id"), index=True)
    operation_id: Mapped[UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))


class LiabilitySettlement(Entity, Versioned, db.Model):
    __tablename__ = "liability_settlements"
    __table_args__ = (
        UniqueConstraint("source_kind", "source_id", "operation_id", name="uq_liability_settlements_source_operation"),
        CheckConstraint("source_kind IN ('expense','payroll','supplier')", name="liability_source"),
        CheckConstraint("amount > 0 AND currency = 'INR'", name="liability_terms"),
        CheckConstraint("status IN ('prepared','approved','settled','rejected','failed')", name="liability_status"),
        CheckConstraint("approved_by IS NULL OR approved_by <> prepared_by", name="liability_independent"),
    )
    source_kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[UUID]
    operation_id: Mapped[UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'INR'"))
    prepared_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    first_approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    second_authorized_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    executed_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'prepared'"))
    evidence: Mapped[str | None] = mapped_column(String(240))


class BankStatementDraft(OrganizationRecord, db.Model):
    __tablename__ = "bank_statement_drafts"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference", name="uq_bank_statement_drafts_org_reference"),
        UniqueConstraint("organization_id", "import_hash", name="uq_bank_statement_drafts_org_import_hash"),
        CheckConstraint("status IN ('draft','submitted','approved')", name="bank_statement_status"),
        CheckConstraint(
            "statement_start IS NULL OR statement_end IS NULL OR statement_end >= statement_start",
            name="bank_statement_dates",
        ),
    )
    reference: Mapped[str] = mapped_column(String(80))
    period_id: Mapped[UUID] = mapped_column(ForeignKey("accounting_periods.id"))
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("bank_accounts.id"))
    opening_balance: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    closing_balance: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    statement_start: Mapped[date | None]
    statement_end: Mapped[date | None]
    import_adapter: Mapped[str | None] = mapped_column(String(80))
    import_evidence: Mapped[str | None] = mapped_column(String(240))
    import_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'draft'"))
    submitted_by: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id"))

    @property
    def version(self) -> int:
        return {"draft": 1, "submitted": 2, "approved": 3}[self.status]


class BankTransaction(Entity, db.Model):
    __tablename__ = "bank_transactions"
    __table_args__ = (
        UniqueConstraint("statement_id", "reference", name="uq_bank_transactions_statement_reference"),
        UniqueConstraint("statement_id", "line_number", name="uq_bank_transactions_statement_line"),
        CheckConstraint("amount >= 0", name="bank_transaction_amount"),
        CheckConstraint("status IN ('unmatched','matched','disputed')", name="bank_transaction_status"),
        CheckConstraint("direction IN ('incoming','outgoing','unknown')", name="bank_transaction_direction"),
        CheckConstraint("line_number IS NULL OR line_number > 0", name="bank_transaction_line"),
        CheckConstraint(
            "source_kind IS NULL OR source_kind IN "
            "('customer_receipt','liability_settlement','payment_request','journal','unclassified')",
            name="bank_transaction_source",
        ),
    )
    statement_id: Mapped[UUID] = mapped_column(ForeignKey("bank_statement_drafts.id"), index=True)
    reference: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'INR'"))
    transaction_date: Mapped[date | None]
    direction: Mapped[str] = mapped_column(String(8), server_default=text("'unknown'"))
    line_number: Mapped[int | None]
    original_evidence: Mapped[str | None] = mapped_column(String(240))
    source_kind: Mapped[str | None] = mapped_column(String(16))
    source_id: Mapped[UUID | None] = mapped_column()
    matched_amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default=text("0"))
    status: Mapped[str] = mapped_column(String(12), server_default=text("'unmatched'"))



class LiabilityProviderTransaction(db.Model):
    __tablename__ = "liability_provider_transactions"
    __table_args__ = (
        UniqueConstraint("transaction_reference", name="liability_provider_transactions_transaction_reference_key"),
        CheckConstraint("amount > 0 AND currency = 'INR'", name="liability_provider_terms"),
        CheckConstraint("outcome IN ('success','failed','unknown')", name="liability_provider_outcome"),
    )

    settlement_id: Mapped[UUID] = mapped_column(
        ForeignKey("liability_settlements.id", ondelete="RESTRICT"), primary_key=True
    )
    operation_id: Mapped[UUID]
    transaction_reference: Mapped[str] = mapped_column(String(80))
    recipient: Mapped[UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    outcome: Mapped[str] = mapped_column(String(12))
    provenance: Mapped[str] = mapped_column(String(24))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
