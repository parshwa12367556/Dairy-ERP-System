# T035-R2-F Integration Report

## Executive summary

T035-R2-F was executed as an integration and API consistency audit. The existing
302-route synthetic application, financial and manufacturing workflows,
PostgreSQL integration suites, frontend API client and OpenAPI documents were
inspected.

One verified integration defect was remediated: cross-origin browser behavior
had no explicit fail-closed CORS configuration. The application now supports
only exact configured origins and no wildcard credentialed CORS.

A second integration defect was found and fixed in the PostgreSQL test fixture:
privileged re-authentication could reuse the TOTP step accepted during login,
or issue too many re-auth requests and hit 429. The fixture now uses one valid,
non-replayed adjacent TOTP step.

The task is **PARTIALLY COMPLETE**. Comprehensive route coverage and 10
cross-module scenarios exist in varying degrees, but the repository does not
contain complete OpenAPI coverage for all 303 feature-gated routes and some
module reporting and acceptance evidence remains incomplete.

## Initial repository and environment status

- Test database: `smb_erp_test`
- Test revision before F: `0041_notification_claim_idx`
- Test revision after F: unchanged
- Single Alembic head confirmed
- No migration drift detected
- Development database `smb_erp_dev` was not modified
- Production database was not modified
- Synthetic test data was used
- Existing worktree changes were preserved

The default application environment registers only foundation routes. With the
existing synthetic feature flags enabled, **303 registered routes** were
enumerated.

## Modules inspected

- Authentication and session lifecycle
- Farmer and milk collection
- Quality and FAT/SNF
- Pricing and settlements
- Payments and synthetic provider evidence
- Inventory and procurement
- Transport and BMC logistics
- Manufacturing and packaging
- Traceability and recalls
- Sales and distribution
- Cold-chain and assets
- Employees and payroll
- Notifications and worker reliability
- Accounting and financial reports
- Operational collection and settlement reports
- CSV export
- Audit logging

## APIs inspected

- Financial OpenAPI: 28 paths
- Manufacturing OpenAPI: 36 paths
- Remaining module APIs are represented in Flask routes but do not have complete
  standalone OpenAPI coverage.
- All business write routes use backend authentication and permission checks.
- Response helpers consistently use `data` plus `request_id`.
- Error responses use the application HTTP error handler and a structured
  `error` object.

## Cross-module workflows

Existing PostgreSQL tests cover substantial portions of:

1. Farmer registration to milk collection and settlement.
2. Procurement, goods receipt, stock and supplier settlement.
3. Milk tank receipt, manufacturing reservation and packaging.
4. Main and byproduct batch lineage and recall reconciliation.
5. Customer receipt, allocation and receivable reporting.
6. Employee payroll and synthetic settlement behavior.
7. Cold-chain temperature and excursion handling.
8. Notification enqueue, retry, claim and restart behavior.
9. Bank statement, matching and reconciliation behavior.
10. Authorized collection/settlement reports and CSV audit.

## Integration defects identified

1. OpenAPI coverage is incomplete for 303 feature-gated routes.
2. CORS policy was absent.
3. CSV download refresh behavior could fail after a bearer-token expiration.
4. Cross-origin browser behavior was not explicitly tested before F.

No confirmed database integrity defect was found in the existing integration
suite.

## Fixes implemented

### CORS

- Added `CORS_ALLOWED_ORIGINS` configuration.
- Exact-origin matching only.
- Credentialed CORS remains enabled without wildcard origin values.
- Preflight is supported only for exact configured origins.
- `Authorization`, `Content-Type`, `X-CSRF-Token` and `If-Match` are allowed.
- Unauthorized origins receive no CORS response headers.

### CSV browser integration

- Added refresh retry behavior to the frontend CSV download helper.
- Retried downloads use the renewed bearer token.
- Downloads remain cache-disabled and require an authorized API response.

### Integration test

- Added exact-origin CORS and denied-origin regression coverage.
- Fixed privileged test re-authentication to select a non-replayed TOTP step
  and issue only one re-auth request.
- Added isolated authentication/CORS focused verification.

## Security findings

- Bearer access and refresh sessions remain in the existing backend authority.
- Refresh replay and logout revocation have PostgreSQL coverage.
- Organization and branch isolation are enforced in tested modules.
- CSV formula escaping remains tested in C.
- Exact-origin CORS and denied-origin behavior are verified.
- Audit history has a database immutability trigger.
- R03 remains denied M14 Accounting access.
- R12 remains read-only.
- No real payment, bank, email, SMS or hardware provider was invoked.

## Database integrity findings

- Posted journal immutability is preserved.
- Closed accounting periods reject prohibited mutations.
- Settlement and payment idempotency is preserved.
- Manufacturing conservation and recall lineage remain enforced.
- Notification duplicate operation IDs and stale claims remain protected.
- No migration was required for F.

## Performance findings

- Existing report queries use organization/branch scopes and bounded limits.
- Notification polling uses skip-locked claiming and bounded batches.
- No large-table unlimited report endpoint was introduced by F.
- 303 routes increase application startup and registration cost, but only in
  explicitly enabled synthetic feature configurations.

## Test results

### Backend

- Cross-module focused suite: its transient re-auth setup failures were
  isolated and fixed in the shared fixture.
- Mismatch provider parameterization: 5 passed.
- Payroll and expense privileged fixture suite: 13 passed.
- CORS/auth focused suite: 4 passed.
- Full final PostgreSQL suite: **119 passed, 0 failed, 0 skipped**.
- Ruff: Passed.
- Compileall: Passed.
- Bandit: Passed.
- pip-audit: No known vulnerabilities.
- OpenAPI financial/manufacturing validation: Passed.

### Frontend

- Vitest: 11 passed.
- ESLint: Passed.
- TypeScript production build: Passed.

### Browser

- Playwright: Not executed; isolated PostgreSQL fixture/browser environment was
  not available.

## OpenAPI verification

- Financial OpenAPI validates: 28 paths.
- Manufacturing OpenAPI validates: 36 paths.
- No standalone OpenAPI document currently describes the remaining 239+
  feature-gated routes.

## Migration verification

- Revision before F: `0041_notification_claim_idx`
- Revision after F: `0041_notification_claim_idx`
- Alembic heads: 1
- Drift: No new upgrade operations
- Test database is `smb_erp_test`
- Development and production databases were not modified

## Remaining blockers

- Complete OpenAPI coverage for supply, transport, cold-chain, AMCS, employees,
  distribution, portal and notification APIs.
- Playwright isolated fixture execution.
- Real browser CORS verification across separate origins.
- Remaining C report domains listed by T035-R2-C.
- Real provider, bank, AMCS and hardware integrations.
- Missing approved accounting, pricing, tax and valuation policies.

## Files modified

- `backend/app/config.py`
- `backend/app/__init__.py`
- `backend/.env.example`
- `backend/tests/test_auth.py`
- `backend/tests/test_enterprise_api.py`
- `frontend/src/services/api.ts`
- `docs/reports/T035-R2-F-INTEGRATION-REPORT.md`

## Commands executed

Representative commands:

- `python -m flask --app wsgi routes`
- `python -m flask --app wsgi db current`
- `python -m flask --app wsgi db heads`
- `python -m flask --app wsgi db check`
- `python -m pytest -q <integration suites>`
- `python -m ruff check app migrations tests`
- `python -m compileall -q app migrations tests`
- `npm.cmd test -- --reporter=dot`
- `npm.cmd run lint`
- `npm.cmd run build`

## Final task status

**PARTIALLY COMPLETE**

No migration or live-provider change was made. Integration testing is strong
for existing synthetic workflows, but complete route contract coverage,
browser Playwright verification and missing module reports remain outstanding.
