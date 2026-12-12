# Shree Milk Bank

Shree Milk Bank is a dairy ERP project for milk collection, quality control,
pricing, farmer settlement, manufacturing, inventory, traceability, sales,
payments, reporting and the associated distributor, retailer and household
portals.

## Documentation baseline

The project documentation baseline is retained alongside the initial backend foundation.

- [Software requirements](docs/requirements/T001_SRS_V2.md)
- [Authorization and roles](docs/requirements/T002_Roles_and_Permissions_V4.md)
- [Approved workflows](docs/workflows/T003_Business_Workflows.md)
- [System architecture](docs/architecture/T004_System_Architecture.md)
- [Deployment architecture](docs/architecture/T004N_Deployment_Architecture.md)

The T004 baseline is the proposed implementation architecture. It is not a
completed runtime. The initial backend uses the scoped tables listed below. Full domain and API reconciliation remains pending.

## Proposed technology

- **Backend:** Python and Flask modular monolith
- **Frontend:** React, TypeScript and Vite PWA
- **Database:** PostgreSQL with SQLAlchemy and Alembic
- **Background work:** PostgreSQL-backed jobs and a separate worker
- **Testing:** Pytest, Vitest and Playwright
- **Offline support:** Protected, account-isolated IndexedDB drafts

## Repository layout

```text
backend/    Backend implementation area
docs/
  architecture/  T004 architecture workstreams
  requirements/  Requirements and authorization baselines
  task-reports/  Completion records
  workflows/     Business and workflow specifications
.github/    GitHub contribution and pull-request templates
```

## Development prerequisites

The proposed local stack uses Windows, Python, Node.js and PostgreSQL. Exact
library versions and commands will be finalized when executable backend and
frontend projects are added.

For the existing Python virtual environment:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python --version
```

Virtual environments must not be committed. Generate a fresh environment after
the Python dependency manifest is added.

## Implementation gates

Do not enable or implement live outgoing payments until provider idempotency,
reconciliation, evidence procedures and independent approvals are verified.
Production release also requires mandatory first-login phone verification and
password replacement, privileged MFA, scope isolation, backup/restore and
hardware validation.

## Contributing

- Preserve the approved T001, T002 and T003 baselines.
- Follow the T004 architecture decisions unless a change is explicitly reviewed.
- Add or update tests with implementation changes.
- Keep sensitive payment, quality, recall and financial workflows behind their
  required authorization and approval controls.


## Backend on Windows

From the repository root in PowerShell:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
Copy-Item .env.example .env
# Set DATABASE_URL in .env. Use the migration role for db upgrade only.
.\.venv\Scripts\python.exe -m flask --app wsgi db upgrade
# Run the grants as the migration owner, then restore the runtime DATABASE_URL.
psql -h 127.0.0.1 -U smb_migrator -d smb_dev -f scripts/grant_runtime.psql
.\.venv\Scripts\python.exe -m flask --app wsgi run
.\.venv\Scripts\python.exe -m pytest -q
```

Use PostgreSQL, two empty databases named `smb_dev` and `smb_test` and synthetic data. Run the
test suite with `TEST_DATABASE_URL` set to a disposable database ending in `_test` and
credentials that own it. Run normal development migrations only against `smb_dev` with the
migration owner. Keep test and development credentials separate.

Install PostgreSQL 17 with the [Windows installer](https://www.postgresql.org/download/windows/).
From the repository root, provision roles from an authorized PostgreSQL admin session:

```powershell
psql -h 127.0.0.1 -U postgres -d postgres -f backend/scripts/provision_local.psql
```
 The script prompts for passwords and stops if setup SQL
fails. Run it only on a fresh local PostgreSQL cluster without those database or role names.
After creating roles, configure the URLs locally with passwords encoded as URL components.

With development authentication disabled, the routes are `GET /`, `GET /health/live` and `GET /health/ready`. Readiness performs
a database query. No business routes, payment execution, offline mutations or authorization
seeds are enabled. First-login phone verification and forced password replacement remain
production-release gates.

The first migration covers organizations, branches, facilities, farmers, scoped collection drafts
and persistent idempotency records. Organization and branch together constrain farmer references
and collection ownership. Scope assignments, financial history, full genealogy and authentication
tables remain later work under the approved architecture. Business dates are explicit dates in the
Asia/Kolkata business calendar, distinct from UTC event timestamps.

See the [logical ER and migration notes](docs/database/ER_Foundation.md).


## Local database cutover and development authentication

This laptop uses PostgreSQL on port 5432. Dedicated databases are `smb_erp_dev` and
`smb_erp_test`. The ignored backend environment points to the runtime role on
`smb_erp_dev`. Use the separately provisioned migration role for Alembic only.
The source database on port 55482 was backed up before cutover. Its cluster is stopped.

The T010/T011 development slice is opt-in. Set `AUTH_ENABLED=1` and configure a
strong `JWT_SECRET_KEY` and a separate Fernet `AUTH_TOTP_KEY` in the ignored environment.
Use HTTPS to exercise the Secure refresh cookie. Provision an approved role for a local
development account using `flask --app wsgi create-local-account ORGANIZATION_UUID LOGIN_ID ROLE_CODE`.
The command uses a hidden password prompt and requires local TOTP confirmation for
privileged roles. It grants no business scope. No accounts are seeded by migrations.

Base session routes include `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`,
`GET /api/v1/auth/me`, and `POST /api/v1/auth/logout`. Refresh requires the cookie and the
`X-CSRF-Token` returned by the previous login or refresh. Production activation,
verified recovery, first-login phone verification with password replacement,
remaining scopes and business permission gates are pending.


For the development phone and recovery flows, explicitly set `AUTH_DEV_SIMULATOR=1`.
The simulator records encrypted deliveries; the local `read-simulated-auth-delivery`
command retrieves a valid delivery for the specified synthetic account. Public request
endpoints return no code or token. Keep the simulator disabled outside isolated development.
The local `seed-local-identities` command creates inactive synthetic role fixtures only.
Use the migration identity to run `seed-permission-matrix`; the runtime identity has
read-only access to the snapshot.

See the [T010/T011 execution and coverage notes](docs/task-reports/T010-T011_Development_Result.md)
for verified endpoints and release gates.
