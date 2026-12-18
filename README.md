# Shree Milk Bank

Shree Milk Bank is a dairy ERP project for milk collection, quality control,
pricing, farmer settlement, manufacturing, inventory, traceability, sales,
payments, reporting and the associated distributor, retailer and household
portals.

## Documentation baseline

The approved requirements, workflows and architecture documents remain the
reference for the project.

- [Software requirements](docs/requirements/T001_SRS_V2.md)
- [Authorization and roles](docs/requirements/T002_Roles_and_Permissions_V4.md)
- [Approved workflows](docs/workflows/T003_Business_Workflows.md)
- [System architecture](docs/architecture/T004_System_Architecture.md)
- [Deployment architecture](docs/architecture/T004N_Deployment_Architecture.md)
- [Logical ER and foundation notes](docs/database/ER_Foundation.md)

Completion records are in [docs/task-reports](docs/task-reports).

## Technology

- **Backend:** Python 3.12, Flask and SQLAlchemy, with Alembic migrations
- **Frontend:** React 19, TypeScript, Vite and React Query, plus Tailwind CSS
- **Database:** PostgreSQL 17
- **Testing:** Pytest (backend), Vitest and Playwright (frontend)
- **Authentication:** JWT sessions, TOTP MFA and Fernet-encrypted secrets

## Repository layout

```text
backend/    Flask application, migrations, scripts, OpenAPI and tests
frontend/   React PWA, tests and Playwright end-to-end tests
docs/
  architecture/  T004 architecture workstreams
  database/      ER and foundation notes
  requirements/  Requirements and authorization baselines
  task-reports/  Completion records
  workflows/     Business and workflow specifications
.github/    GitHub contribution and pull-request templates
```

## Implemented scope

The backend is a modular Flask monolith with Alembic migrations at revision
`0032_aging_report_due_dates`. Implemented workstreams, each behind
feature flags for synthetic development data:

- **Foundation and identity:** organizations, branches, accounts, sessions,
  TOTP, phone and recovery flows, role permission matrix, scoped branches and
  farmers, and the portal routes.
- **Milk intake (`MILK_DEV_ENABLED`):** collection drafts, quality samples,
  rate charts, pricing previews, shift runs, finalized receipts, source lots
  and intake financial posting.
- **AMCS and offline (`AMCS_DEV_ENABLED`, `OFFLINE_DEV_ENABLED`):** AMCS
  integration and isolated offline draft replay.
- **Finance (`FINANCE_DEV_ENABLED`):** farmer settlements, payment cycles,
  approvals, payment requests, execution with durable provider intents,
  reconciliation, accounting journals, trial balance and farmer statements.
- **Supply (`SUPPLY_DEV_ENABLED`):** inventory, suppliers, procurement and
  transport.
- **Manufacturing (`MANUFACTURING_DEV_ENABLED`):** BMC operations, processing,
  recipes, production, packaging, traceability and recalls.
- **Distribution (`DISTRIBUTION_DEV_ENABLED`):** cold chain, assets,
  maintenance, customers, sales, distributors, subscriptions and deliveries.
- **Enterprise (`ENTERPRISE_DEV_ENABLED`):** employees, attendance, leave,
  payroll, expenses, enterprise accounting, reports, notifications and
  configuration.

The frontend provides screens for login, dashboard, directory, collections,
quality, pricing, supply, settlements, payments and accounting.

Business and feature routes are registered only when `AUTH_ENABLED=1` and
their feature flag is set. Some flags depend on others: `OFFLINE_DEV_ENABLED`,
`AMCS_DEV_ENABLED` and `FINANCE_DEV_ENABLED` need `MILK_DEV_ENABLED`;
`MANUFACTURING_DEV_ENABLED` needs milk and supply; `DISTRIBUTION_DEV_ENABLED`
needs manufacturing; `ENTERPRISE_DEV_ENABLED` needs supply. All feature flags
are rejected when `APP_ENV=production`. With authentication disabled, only
`GET /`, `GET /health/live` and `GET /health/ready` are active.

## Development prerequisites

Use Windows, Python 3.12, Node.js 24 LTS and PostgreSQL 17. Do not commit
virtual environments, `.env` files or credentials.

### Backend on Windows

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

Use PostgreSQL, two empty databases named `smb_dev` and `smb_test` and
synthetic data. Run the test suite with `TEST_DATABASE_URL` set to a
disposable database ending in `_test` and credentials that own it. Run normal
development migrations only against `smb_dev` with the migration owner. Keep
test and development credentials separate.

Install PostgreSQL 17 with the
[Windows installer](https://www.postgresql.org/download/windows/). From the
repository root, provision roles from an authorized PostgreSQL admin session:

```powershell
psql -h 127.0.0.1 -U postgres -d postgres -f backend/scripts/provision_local.psql
```

The script prompts for passwords and stops if setup SQL fails. Run it only on
a fresh local PostgreSQL cluster without those database or role names. After
creating roles, configure the URLs locally with passwords encoded as URL
components.

### Local database notes

The development laptop uses PostgreSQL on port 5432 with dedicated databases
`smb_erp_dev` and `smb_erp_test`. The ignored backend environment points to
the runtime role on `smb_erp_dev`. Use the separately provisioned migration
role for Alembic only.

The ignored `backend/.env` may define `TEST_DATABASE_URL` for the dedicated
`smb_erp_test` database. Keep its password in the protected `PGPASSFILE`, not
in the URL. Before running tests from `backend`, load the test settings and
replace `DATABASE_URL` in the test process so code that reads the default DSN
cannot fall back to development:

```powershell
$local = @{}
foreach ($line in Get-Content .env) {
    if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
        $local[$matches[1]] = $matches[2]
    }
}
$testUrl = $local["TEST_DATABASE_URL"]
if ($testUrl -notmatch '^postgresql\+psycopg://smb_erp_test@127\.0\.0\.1:5432/smb_erp_test$') {
    throw "TEST_DATABASE_URL must target smb_erp_test."
}
$env:TEST_DATABASE_URL = $testUrl
$env:DATABASE_URL = $testUrl
$env:PGPASSFILE = $local["PGPASSFILE"]
.\.venv\Scripts\python.exe -m pytest -q
```

`backend/start-development.ps1` starts the authenticated development server
on `127.0.0.1:5000` from `backend/.env`. Pass `-Enterprise` to enable the
enterprise routes. It requires `APP_ENV=development` and the runtime DSN for
`smb_erp_runtime` on `smb_erp_dev`.

### Notification worker

The notification worker is a separate Flask CLI process and is never started
by application import or test fixtures. It uses the synthetic notification
provider only and requires no real email, SMS or push credentials.

From `backend`:

```powershell
.\.venv\Scripts\python.exe -m flask --app wsgi run-notification-worker --once --batch 25
.\.venv\Scripts\python.exe -m flask --app wsgi run-notification-worker --batch 25 --interval 5
```

Use `--once` for a bounded maintenance or test run. For a persistent local
worker, use `--batch` for the maximum notifications processed per poll and
`--interval` for the polling delay in seconds. Stop it with `Ctrl+C`; the
process closes the database session during shutdown.

Production deployment should run the persistent worker as a separate supervised
process or service, with the database runtime DSN and synthetic-provider
configuration explicitly set. Do not expose the worker endpoint or provider
credentials through the web tier.

### Development authentication

Authentication for synthetic development is opt-in. Set `AUTH_ENABLED=1` and
configure a strong `JWT_SECRET_KEY` and a separate Fernet `AUTH_TOTP_KEY` in
the ignored environment. Use HTTPS to exercise the Secure refresh cookie.

Provision a local account with:

```powershell
.\.venv\Scripts\python.exe -m flask --app wsgi create-local-account ORGANIZATION_UUID LOGIN_ID ROLE_CODE
```

The command uses a hidden password prompt and requires local TOTP confirmation
for privileged roles. It grants no business scope. No accounts are seeded by
migrations.

Base session routes include `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`,
`GET /api/v1/auth/me`, and `POST /api/v1/auth/logout`. Refresh requires the
cookie and the `X-CSRF-Token` returned by the previous login or refresh.

For the development phone and recovery flows, set `AUTH_DEV_SIMULATOR=1`. The
simulator records encrypted deliveries; the local `read-simulated-auth-delivery`
command retrieves a valid delivery for the specified synthetic account. Public
request endpoints return no code or token. Keep the simulator disabled outside
isolated development.

The local `seed-local-identities` command creates inactive synthetic role
fixtures only. Use the migration identity to run `seed-permission-matrix`; the
runtime identity has read-only access to the snapshot. Synthetic fixtures for
the feature workflows are created by `seed-local-directory`,
`seed-local-milk` and `seed-local-finance`. The finance seed requires two
separate Dairy Managers.

See the [T010/T011 execution and coverage notes](docs/task-reports/T010-T011_Development_Result.md)
for verified endpoints and release gates.

## Frontend

From `frontend`:

```powershell
npm.cmd ci
npm.cmd run dev
npm.cmd test
npm.cmd run lint
npm.cmd run build
```

The frontend runs at `https://127.0.0.1:5173`. Vite uses a local development
certificate and proxies the API to Flask at `http://127.0.0.1:5000`. Set
`ERP_BACKEND_ORIGIN` before starting Vite to use another local Flask port.

See [frontend/README.md](frontend/README.md) for browser tests with the
isolated fixture server.

## Checks and release gates

Do not enable or implement live outgoing payments until provider idempotency,
reconciliation, evidence procedures and independent approvals are verified.
Execution uses only immutable intake payables and no live provider or real
transfer exists.

Production release also requires mandatory first-login phone verification and
password replacement, privileged MFA, scope isolation, backup/restore and
hardware validation. Business routes remain gated behind development
authentication and synthetic feature flags.

## Contributing

- Preserve the approved T001, T002 and T003 baselines.
- Follow the T004 architecture decisions unless a change is explicitly reviewed.
- Add or update tests with implementation changes.
- Keep sensitive payment, quality, recall and financial workflows behind their
  required authorization and approval controls.
