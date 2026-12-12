# T012/T013 development result

Applied `0004_branch_farmer` to dedicated PostgreSQL development and isolated test databases.
Added `branch_shifts`, `branch_manager_assignments` and `farmer_change_requests`, plus
scoped relationships, lifecycle fields, business ID sequences and resource audit references.

Implemented scoped branch list/search/detail, creation/update, activate/deactivate, manager
assignment/replacement, shifts and facility reads. A Branch ID resolves the current manager
at login. Replacement preserves history and revokes the previous manager's branch assignment
and sessions. No offline-grant storage is active yet.

Implemented scoped farmer list/search/detail and own profile, registration, independent
verification, activation/deactivation and routine edits. Transfer and encrypted bank changes
are pending requests only. Bank numbers are masked in eligible projections. Verification stores
a review reference. Secure document uploads and independent completion workflows remain gated.
RT005/RT006 cover branch/owner denial, RT031?RT035 cover IDs and scoped registration and the
development first-login flow, and RT045/RT053 cover replacement and verified activation.
RT043 and RT046 remain pending with their owning recovery and synchronization workflows.

The documents require duplicate detection but do not publish an exact match key. The provisional
development guard rejects an exact normalized identity match within the organization without
making phone numbers unique. It needs confirmation before production. Real phone delivery remains
disabled. `seed-local-directory` was verified in the test database only, creating two branches
and seven accounts and changing no rows on rerun. Supply staff credentials privately when using it.

25 tests passed, including the existing 20. Ruff, dependency checks, Alembic drift checks and live
health smoke tests passed. Default auth-off startup leaves business routes unavailable. Runtime
database DELETE on branches and farmers and audit UPDATE/DELETE were denied. No commit or push
was made. T014/T015 were not started.
