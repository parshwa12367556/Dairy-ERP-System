
# Shree Milk Bank – Dairy ERP System

## 1. Project Overview

This repository contains the Shree Milk Bank Dairy ERP System, an integrated dairy management platform.

The system manages:
- User authentication and authorization
- Organization and branch management
- Farmer registration and management
- Milk collection and quality testing
- FAT/SNF-based milk pricing
- Farmer settlements and payments
- Accounting and financial reports
- Inventory and procurement
- Transportation and tanker management
- Manufacturing and production
- Product packaging and traceability
- Distribution and customer management
- Cold-chain monitoring
- Employee management and payroll
- Notifications and system configuration
- Operational reports and CSV exports
- Audit logs and security monitoring

Preserve the existing architecture and implementation. Do not rebuild the application from scratch.

## 2. Technology Stack

### Backend
- Python 3.12
- Flask
- SQLAlchemy
- PostgreSQL
- Alembic
- Pytest

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS
- Vitest
- Playwright

### Development and Security Tools
- Ruff
- Bandit
- pip-audit
- Schemathesis
- ESLint

## 3. Architecture Rules

- Follow the existing application architecture.
- Use Flask application factory patterns.
- Keep business logic separate from API routes.
- Use SQLAlchemy models and database migrations.
- Follow existing service, repository, schema, and API conventions.
- Use reusable React components.
- Keep frontend API communication centralized.
- Use TypeScript types instead of unnecessary `any`.
- Avoid duplicate business logic.
- Keep modules independent and maintainable.
- Do not introduce unnecessary dependencies.

## 4. Backend Development Rules

- Validate all incoming API data.
- Use consistent HTTP status codes.
- Handle errors safely.
- Use database transactions for financial and inventory operations.
- Prevent duplicate operations using idempotency controls.
- Use pagination for large datasets.
- Add indexes where query performance requires them.
- Avoid N+1 database queries.
- Use parameterized queries through SQLAlchemy.
- Keep API responses consistent.
- Never expose internal exceptions, credentials, or sensitive information.

## 5. Database and Migration Rules

- PostgreSQL is the primary database.
- Use Alembic for every schema change.
- Never modify an already-applied migration.
- Create a new migration for every required schema update.
- Check migration dependencies and revision history.
- Maintain a single valid migration head unless the existing project explicitly supports otherwise.
- Test migrations against the isolated test database first.
- Never drop, reset, or overwrite development or production databases.
- Never delete existing business records to make tests pass.
- Preserve foreign keys, unique constraints, check constraints, and indexes.
- Use appropriate decimal types for monetary and milk measurement values.
- Preserve transaction integrity.

## 6. Authentication and Authorization

The backend is the authority for authentication and authorization.

- Protect every sensitive API.
- Apply role-based access control on the backend.
- Follow the existing role and module permission matrix.
- Apply default-deny authorization.
- Never assume frontend visibility means authorization.
- Enforce organization and branch isolation in every applicable query and mutation.
- Farmers must only access their own permitted records.
- Prevent unauthorized privilege escalation.
- Enforce MFA for privileged operations as configured.
- Validate session and refresh-token lifecycle.
- Revoke invalidated sessions and tokens.
- Log security-sensitive events.
- Never allow ordinary users to modify audit history.

## 7. Financial and Payment Safety

Financial operations require strict integrity.

- Never use floating-point arithmetic for financial calculations.
- Use Decimal or database numeric types.
- Prevent duplicate settlements and payment execution.
- Preserve maker-checker and independent approval requirements.
- Verify permissions and approval state on the backend.
- Bind approvals to the exact transaction version.
- Invalidate approvals when relevant transaction data changes.
- Never modify posted financial transactions directly.
- Use reversal workflows for posted transaction corrections.
- Preserve journal balance requirements.
- Never mark a payment as successful without valid provider evidence.
- Keep synthetic payment processing separate from real provider integrations.
- Never execute real payments without explicit authorization and configured provider integration.

## 8. Milk Collection and Pricing

- Milk pricing must support FAT and SNF-based calculations.
- Do not calculate farmer milk prices using litres alone.
- Preserve the applicable approved rate chart and pricing version.
- Store the rate snapshot used for each finalized collection.
- Do not overwrite approved historical rates.
- Validate milk quantity, FAT, SNF, quality, and collection timestamps.
- Prevent duplicate milk collection records.
- Maintain farmer, branch, collection-center, and shift relationships.
- Preserve collection correction and approval history.
- Do not invent milk pricing formulas or business policies.

## 9. Inventory and Manufacturing

- Maintain stock movement history.
- Prevent negative inventory unless an explicitly approved business rule allows it.
- Use transaction-safe stock reservations and consumption.
- Preserve batch and product genealogy.
- Apply FEFO where required for perishable inventory.
- Maintain manufacturing input, output, and loss records.
- Do not silently alter finalized production records.
- Apply quality holds and release checks.
- Prevent recalled or quarantined batches from being dispatched.
- Preserve traceability from raw milk to finished products.

## 10. Offline Operations

Offline operations must remain restricted.

- Allow only explicitly authorized offline workflows.
- Use device authorization and expiry controls.
- Use unique operation identifiers.
- Revalidate offline records during synchronization.
- Detect duplicate submissions and synchronization conflicts.
- Quarantine revoked-device submissions.
- Do not allow offline payment execution.
- Do not allow offline financial approvals.
- Do not allow offline accounting posting.
- Do not allow offline permission changes or backup operations.

## 11. Frontend Development Rules

- Use React functional components and hooks.
- Use TypeScript interfaces and types.
- Follow existing routing and layout conventions.
- Reuse existing components.
- Implement loading, empty, success, and error states.
- Validate forms on the client and server.
- Never rely on frontend validation for security.
- Do not hardcode API responses or fake business data.
- Respect backend permissions when rendering actions.
- Ensure responsive layouts.
- Maintain accessibility and keyboard navigation.
- Avoid unnecessary component duplication.

## 12. API and Integration Rules

- Follow existing API versioning conventions.
- Maintain backward compatibility where possible.
- Update OpenAPI documentation when APIs change.
- Validate request and response schemas.
- Apply organization and branch scoping.
- Implement idempotency for retryable operations.
- Protect webhook and provider-event processing.
- Verify provider event organization, reference, amount, currency, and outcome.
- Never trust external event data without validation.
- Do not create real external integrations without authorization.

## 13. Security Requirements

Always consider:

- SQL injection
- Cross-site scripting (XSS)
- Cross-site request forgery (CSRF)
- Server-side request forgery (SSRF)
- Insecure direct object references (IDOR)
- Broken access control
- Authentication weaknesses
- Session and JWT security
- CORS configuration
- Rate limiting
- Input validation
- Sensitive data exposure
- Audit-log tampering
- Duplicate financial operations
- Race conditions
- Secrets management

Never:
- Commit `.env` files or credentials.
- Print passwords, tokens, or database credentials.
- Hardcode secrets in source code.
- Disable security controls to make tests pass.
- Expose sensitive farmer bank information.
- Give database superuser privileges to the runtime application.

## 14. Testing Requirements

For every implementation:

### Backend
- Add or update Pytest tests.
- Test successful operations.
- Test invalid input.
- Test unauthorized access.
- Test cross-organization access.
- Test cross-branch access.
- Test duplicate operations.
- Test concurrency where relevant.
- Test transaction rollback.
- Test financial integrity where relevant.

### Frontend
- Add or update Vitest tests.
- Test loading and error states.
- Test form validation.
- Test permission-based UI behavior.
- Test API integration behavior.

### Browser Testing
- Use Playwright for important end-to-end workflows.
- Test authentication and role-specific workflows.
- Test financial and operational workflows.
- Do not claim browser testing was completed unless Playwright actually ran.

### Security and Quality
Run applicable checks:
- Ruff
- ESLint
- Bandit
- pip-audit
- TypeScript checks
- Production frontend build
- OpenAPI validation
- Migration drift checks

Never report tests as passed unless they were actually executed.

## 15. Environment and Configuration

- Read configuration from environment variables.
- Keep development, testing, and production configurations separate.
- Never commit secrets.
- Do not expose database connection strings.
- Do not overwrite protected environment files.
- Use separate database roles for runtime, migration, and backup operations.
- Keep production settings secure.
- Do not assume external services are configured.

## 16. Reporting and CSV Exports

- Restrict reports to authorized organization and branch data.
- Prevent sensitive information from appearing in exports.
- Protect CSV exports against spreadsheet formula injection.
- Apply export size and row limits.
- Use safe filenames.
- Avoid caching sensitive exports.
- Record export audit events.
- Test large exports and failure handling.
- Do not expose another organization's records.

## 17. Audit and Monitoring

- Maintain immutable audit history.
- Record important authentication, authorization, financial, and administrative events.
- Use organization-scoped audit access.
- Do not expose audit modification endpoints to normal users.
- Record worker failures and retry activity.
- Provide safe operational monitoring.
- Avoid logging sensitive personal or financial information.

## 18. AI Coding Agent Instructions

Before modifying code:

1. Inspect the existing implementation.
2. Read relevant models, services, routes, migrations, frontend components, and tests.
3. Identify existing functionality that can be reused.
4. Identify dependencies and potential side effects.
5. Explain the intended changes before major modifications.

During implementation:

1. Make focused changes.
2. Preserve existing functionality.
3. Follow existing naming conventions.
4. Avoid unrelated refactoring.
5. Add appropriate tests.
6. Never bypass authorization or validation.
7. Never invent business rules.
8. Never modify production data.
9. Do not skip failing tests without explaining why.
10. Do not mark unfinished work as complete.

After implementation:

1. Run relevant backend tests.
2. Run relevant frontend tests.
3. Run lint and security checks.
4. Validate database migrations.
5. Check the Git diff.
6. Report modified files.
7. Report commands actually executed.
8. Report passed, failed, and skipped tests.
9. Document remaining limitations and blockers.

## 19. Important Project Boundaries

The following must not be represented as production-ready without separate verification:

- Real payment provider integration
- Real bank connectivity
- Physical AMCS hardware integration
- Physical cold-chain sensor integration
- Production notification providers
- Actual database backup restoration
- Production deployment
- Browser-level security verification

Simulators and synthetic test providers must be clearly identified as test-only.

## 20. Definition of Done

A task is complete only when:

- Requirements are implemented.
- Existing functionality is preserved.
- Backend validation and authorization are enforced.
- Relevant tests pass.
- Frontend tests pass where applicable.
- Database migrations are verified where applicable.
- Security checks are completed where applicable.
- No unauthorized database or environment changes occurred.
- Documentation is updated.
- Remaining limitations are clearly reported.

Never claim full completion based only on successful compilation, code generation, or partial test results.
