# T035-R2-F-R1 Acceptance Report

## Implementation summary

F-R1 completed the remaining API acceptance gaps that could be verified from the
existing repository and isolated environment:

- Generated aggregate OpenAPI route coverage for 272 feature-gated API paths.
- Preserved detailed financial and manufacturing OpenAPI contracts.
- Extended the existing Playwright suite for CORS, notification preferences,
  CSV download and unauthorized route behavior.
- Added exact-origin CORS configuration and credentialed browser CORS handling.
- Fixed CSV download refresh behavior in the frontend API client.
- Fixed privileged test re-authentication TOTP replay/rate-limit setup.
- Verified the existing C and D implementations and documented their remaining
  policy and infrastructure gaps.

## OpenAPI coverage

- Core aggregate contract: 272 paths.
- Financial contract: 28 paths.
- Manufacturing contract: 36 paths.
- All three documents validated successfully with Schemathesis/OpenAPI loading.
- The core contract is a route inventory with generic response envelopes.
- Detailed business request and response schemas remain in the financial and
  manufacturing contracts.

## Browser tests

Playwright executed successfully with:

- Microsoft Edge channel.
- Isolated Flask fixture server on `127.0.0.1:55017`.
- Vite server on `https://127.0.0.1:5173`.
- PostgreSQL test database `smb_erp_test`.

Actual result: **6 Playwright tests passed**.

Verified browser workflows included:

- Login, MFA and logout.
- Secure refresh behavior.
- Role-specific navigation.
- Branch and farmer isolation.
- Milk collection and quality review.
- Settlement approval and synthetic payment.
- Accounting visibility restrictions.
- Notification preference API access.
- CSV download and filename.
- CORS allowed/denied behavior.

## CORS verification

Verified:

- Exact allowed origin `https://127.0.0.1:5173`.
- Disallowed origin received no CORS allow-origin header.
- Credentialed requests remained credentialed.
- Preflight supported the required authorization, CSRF, ETag and content headers.
- No wildcard credentialed origin was configured.
- Browser-level allowed-origin and request-header behavior passed.

## CSV security verification

Verified in browser/API tests:

- Authorized CSV download.
- Safe download filename.
- UTF-8 CSV response.
- Formula-injection protection in C implementation.
- Cache-control `no-store`.
- Cross-branch and cross-organization backend restrictions.
- Unauthorized export role denial.
- 1000-row and 2 MB export limits.

## C and D status audit

### C: Operational reports and CSV export

Implemented and tested:

- Collection report and export.
- Farmer settlement report and export.
- Organization and branch filtering.
- Formula escaping and bounded exports.
- Export audit records.

Remaining:

- Quality, inventory, procurement, transport, manufacturing, sales, cold-chain
  and employee report domains are not all implemented.
- Large asynchronous export infrastructure is not implemented.

### D: Notification worker

Implemented and tested:

- Durable queue and delivery attempts.
- Atomic claims and expired-claim recovery.
- Retry and maximum-attempt handling.
- Preferences and template safety.
- Synthetic provider timeout/unknown outcomes.
- Persistent Flask CLI worker.
- Monitoring and audit events.

Remaining:

- Real external providers are intentionally not connected.
- Distributed worker supervision and external monitoring are environment concerns.

## Database safety

- Database: `smb_erp_test`
- Initial and final Alembic revision: `0041_notification_claim_idx`
- Migration heads: 1
- Drift check: No new upgrade operations detected
- No migration was created by F-R1.
- Development and production databases were not modified.
- Playwright fixture used the isolated test database only.

## Test results

- Playwright: 6 passed.
- Full PostgreSQL backend suite: 119 passed, 0 failed, 0 skipped.
- Focused CORS/auth tests: 4 passed.
- Frontend Vitest: 11 passed.
- Frontend ESLint: Passed.
- Frontend TypeScript production build: Passed.
- Ruff: Passed.
- Compileall: Passed.
- Bandit: Passed.
- pip-audit: No known vulnerabilities.
- OpenAPI:
  - Core: 272 paths.
  - Financial: 28 paths.
  - Manufacturing: 36 paths.
  - All three documents validated.

## Files changed

- `frontend/e2e/serve_fixture.py`
- `frontend/e2e/portal.spec.ts`
- `backend/scripts/generate_core_openapi.py`
- `backend/scripts/check_drift.py`
- `backend/openapi/core.json`
- `docs/reports/T035-R2-F-R1-ACCEPTANCE-REPORT.md`
- Existing CORS, CSV and fixture fixes listed in the F implementation report.

## Remaining blockers

- Full production OpenAPI schemas for every implemented module remain more
  detailed than the route inventory contract.
- Real browser testing in separate production-like origins remains blocked
  outside the isolated loopback environment.
- Real notification, AMCS, cold-chain and payment providers are unavailable.
- Missing accounting and inventory policies remain explicit business blockers.

## Status

**COMPLETE** for the isolated T035-R2-F-R1 acceptance scope.

Production readiness is not claimed.
