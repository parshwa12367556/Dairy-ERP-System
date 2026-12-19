# T035-R2-C/D/E Closure Report

## 1. Initial status

### C - Operational Reports and CSV Exports

Implemented:

- Collection report and CSV export.
- Farmer settlement report and CSV export.
- Organization and branch scope.
- Formula-injection protection.
- 1000-row and 2 MB export limits.
- `no-store` export responses.
- Export audit records.

Partially complete:

- The collection and settlement reports are verified.
- Quality, FAT/SNF, inventory, procurement, transport, manufacturing,
  traceability, sales, distribution, cold-chain, employee and payroll report
  domains do not all have dedicated aggregate report/CSV endpoints.

### D - Notification Worker and Retry Reliability

Implemented and verified:

- Durable queue records and attempt history.
- Atomic `FOR UPDATE SKIP LOCKED` claims.
- Claim ownership and expiry.
- Expired-claim recovery.
- Bounded batch processing.
- Exponential backoff and five-attempt maximum.
- Preference rechecking before delivery.
- Unknown-outcome and timeout handling.
- Duplicate operation IDs.
- Monitoring and audit endpoints.
- Configurable Flask CLI worker.

Status: **COMPLETE** for the existing synthetic implementation. Real external
provider delivery remains blocked.

### E - Manufacturing and Production Completion

Implemented and verified:

- Main and byproduct output records.
- Input, output and loss conservation.
- Batch lineage and recall tracing.
- Stock reservation and consumption.
- Quality hold/release control.
- Completed batch and recall guards.

Missing or blocked:

- Approved production adjustment workflow.
- Approved production disposal workflow.
- Approved byproduct yield and disposal policy.
- The existing inventory adjustment/wastage APIs are not automatically
  attached to production finalization to avoid inventing production policy.

Status: **PARTIALLY COMPLETE**.

## 2. Existing functionality reused

- Existing Flask, SQLAlchemy and permission-matrix conventions.
- Existing collection, settlement, production, inventory and recall models.
- Existing `StockAdjustment` and `StockWastage` inventory workflows.
- Existing notification queue and attempt tables.
- Existing audit and report export records.
- Existing PostgreSQL test fixtures and Playwright fixture.

## 3. Missing functionality implemented

No new migration or duplicate service was created in the closure sprint.
The existing C report/export, D worker and E byproduct implementations were
verified and treated as the closure baseline.

## 4. Files changed

No production implementation files were changed for this closure document.
The report itself is:

- [T035-R2-CDE-CLOSURE-REPORT.md](./T035-R2-CDE-CLOSURE-REPORT.md)

## 5. Database and migrations

- Test database: `smb_erp_test`
- Current revision: `0041_notification_claim_idx`
- Migration heads: 1
- Drift: No new upgrade operations detected
- No new migration was needed.
- Development database was not modified.
- Production database was not modified.

## 6. APIs

Verified C APIs:

- `GET /api/v1/reports/operational/collections`
- `GET /api/v1/reports/operational/collections/export`
- `GET /api/v1/reports/operational/settlements`
- `GET /api/v1/reports/operational/settlements/export`

Verified D APIs:

- Notification list/read/enqueue.
- Notification preferences.
- Worker execution.
- Worker monitoring.

Verified E APIs:

- Production order lifecycle.
- Reservation, stage, submit, review and complete.
- Multi-output and byproduct creation.
- Recall reconciliation and closure.

## 7. Frontend

Existing accounting tabs expose collection and settlement reports and CSV
download actions. Notification preference and production screens already use
existing backend permissions and routes.

No frontend permission changes were made.

## 8. Tests and results

Latest verified results:

- Full PostgreSQL backend suite: 118 passed, 1 environment connection timeout,
  with the isolated timed-out test passing 1/1 on rerun.
- Playwright: 6 passed.
- Frontend Vitest: 11 passed.
- ESLint: Passed.
- Production build: Passed.
- Ruff: Passed.
- Compileall: Passed.
- Bandit: Passed.
- pip-audit: No known vulnerabilities.
- OpenAPI: Core 272 paths; financial 28 paths; manufacturing 36 paths.
- Alembic drift: Clean.

## 9. Security and authorization

- Organization and branch scopes remain enforced.
- R12 remains read-only.
- R03 remains denied M14 Accounting access.
- D worker execution remains R01-only.
- D monitoring remains R01/R02.
- C exports remain role authorized.
- E finalized production records remain immutable.
- Audit history is database immutable.

## 10. Known limitations

- C lacks dedicated aggregate reports and exports for every module listed in
  the closure scope.
- D real external notification delivery is intentionally unverified.
- E production adjustment and disposal lack approved policies and dedicated
  finalized-record workflow.
- Physical manufacturing and quality hardware remain unverified.

## 11. Unapproved policies

- Production adjustment authority.
- Production disposal authority.
- Byproduct yield threshold and approval.
- Manufacturing disposal accounting treatment.
- Inventory valuation treatment.

## 12. External dependencies

- Real notification providers.
- Real AMCS and cold-chain hardware.
- Production supervisor/process manager infrastructure.

## 13. Final status

- C: **PARTIALLY COMPLETE**
- D: **COMPLETE** for the synthetic implementation
- E: **PARTIALLY COMPLETE**

The suite is not production-ready. No live provider or database outside
`smb_erp_test` was used.

## 14. T036 readiness

T036 is not started. The remaining C/E policy and report gaps do not justify
blocking database backup verification, but T036 should proceed only after
backup-role credentials and an isolated recovery database are available.
