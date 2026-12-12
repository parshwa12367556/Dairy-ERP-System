# T004-F PostgreSQL data architecture

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Use PostgreSQL as the authoritative store with SQLAlchemy and Alembic. Separate data by business domain and enforce keys, uniqueness and valid quantities at the database boundary. Include explicit branch, facility and owner relationships where access depends on them. Persist versions and immutable financial and audit history.

Use transactions for related mutations. Protect stock reservation with atomic updates or appropriate row locks and quantity constraints. Define the ER model in T005 and detailed constraints in T006. The database isolation strategy and retention policies require review.
