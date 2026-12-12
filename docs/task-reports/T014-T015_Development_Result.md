# T014/T015 development result

Applied `0005_milk_intake` to the dedicated PostgreSQL development and test databases.
Reused `collection_drafts` for the lifecycle. Added shift runs, correction requests, quality
policies and samples, rate charts, price snapshots, source batches, inventory movements,
farmer payables, balanced intake journals and a durable outbox.

With `AUTH_ENABLED=1` and `MILK_DEV_ENABLED=1`, the synthetic directory can use:

- `/api/v1/quality` samples, readings, submission, independent raw-milk review and policy reads.
- `/api/v1/pricing` rate chart create/read/submit/approve/reject, applicable rates and preview.
- `/api/v1/collections` scoped drafts, shift open/close, readings, synthetic finalization,
  provisional and finalized receipts, daily summaries and correction/cancellation requests.

Verification used the supplied T001-A illustrative cases: FAT-only INR 320, cow two-axis
INR 392.50, buffalo INR 552.50, CLR SNF 8.44%, with Decimal rounding and density checks.
T002 role/scope and maker-checker checks and WF05?WF07 lifecycle behavior were exercised.
The acceptance tests cover WT003-like synthetic posting, held/rejected exclusion and WT005-like
online replay. Offline replay and correction execution were not tested or enabled.

Finalization posted the exact collection quantity, linked source lot, immutable price snapshot,
INR 392.50 payable, equal journal debit and credit, audit and outbox together. Injected failure
rolled all writes back. Concurrent create replay produced one draft. PostgreSQL denied mutation
of approved prices, decided quality samples and finalized collections. All 30 tests passed
(25 retained, 5 added). Ruff, dependency checks, Alembic drift and three live health routes passed.

The isolated test seed added two illustrative policies and two unapproved rate drafts, then added
nothing on rerun. Real rates, accepted operating limits, measurement conventions and accounting
recognition remain pending. Hardware intake, finished-batch release, reversals, real settlements
and payments remain gated. The synthetic ledger is a testable foundation, not a live payable
ledger. No T016 work, commit or push.
