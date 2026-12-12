# Repository instructions

- Treat the approved T001, T002 and T003 documents as the requirements baseline.
- Use the T004 architecture documents for technical implementation decisions.
- Implement a Flask modular monolith with PostgreSQL, SQLAlchemy and Alembic.
- Preserve module ownership and coordinate cross-module database transactions in
  application services.
- Revalidate actor, scope and action grants at protected mutations and offline
  replay.
- Use exact decimal arithmetic for financial and measurement calculations.
- Commit domain updates, audit records and durable outbox entries together.
- Never bypass independent approval, quality release or recall controls.
- Do not add live payment execution until provider idempotency and
  reconciliation procedures are implemented and verified.
- Keep recovery, audit, security and payment events free of unnecessary secrets
  or sensitive payloads.
