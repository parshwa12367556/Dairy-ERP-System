# Shree Milk Bank

Shree Milk Bank is a dairy ERP project for milk collection, quality control,
pricing, farmer settlement, manufacturing, inventory, traceability, sales,
payments, reporting and the associated distributor, retailer and household
portals.

## Documentation baseline

The project is currently in the architecture and requirements phase.

- [Software requirements](docs/requirements/T001_SRS_V2.md)
- [Authorization and roles](docs/requirements/T002_Roles_and_Permissions_V4.md)
- [Approved workflows](docs/workflows/T003_Business_Workflows.md)
- [System architecture](docs/architecture/T004_System_Architecture.md)
- [Deployment architecture](docs/architecture/T004N_Deployment_Architecture.md)

The T004 baseline is the proposed implementation architecture. It is not a
completed runtime. Canonical package, schema and API names must be reconciled
before implementation.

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

