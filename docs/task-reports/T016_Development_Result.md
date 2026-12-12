# T016 development result

`0006_settlement` is at head on dedicated PostgreSQL development and test databases. Added
settlements and allocations, reviewer duties, payment requests, durable intents, attempts and
evidence, ledger accounts and periods, journal lines and reversal requests. The existing journal
was extended and backfilled. No competing accounting ledger was created.

With development authentication, milk and finance enabled for the synthetic directory:
`/api/v1/payments` provides cycles, farmer and branch preparation, scoped lists and summaries,
approval/rejection, requests, second authorization, Main Admin execution, reconciliation,
retry after definitive failure and receipts. `/api/v1/accounting` provides accounts, journals,
ledger, trial balance and independently approved payment-journal reversals. Scoped farmer
passbook and statement routes are available.

All 34 tests passed (30 retained, 4 added). Four distinct synthetic identities authenticated with
password and TOTP and posted INR 392.50. Tested concurrent allocation and execution, duplicate
evidence, stale verification denial, timeout recovery, definitive retry, mismatched currency,
rollback after journal flush, period guards, farmer and branch isolation, balanced posting and
linked reversal. One intake payable was recognized and payment brought outstanding to zero.
The accounting reversal left the simulated external transfer intact.

The tests exercise parts of RT009?RT012, RT030, RT037?RT039, RT048/RT049, RT088/RT089 and
WT008?WT010 and the closed-period guard from WT024. They do not run the full canonical
suite. Ruff, dependency, schema drift, live health and production simulator gate checks passed.
`seed-local-finance --first UUID --second UUID` ran twice in isolated test and retained four
chart accounts and three reviewer assignments.

Adjustment and advance authorization and posting, period administration, cancellation after
submission and automatic scheduling remain gated. Arithmetic supports advances and deductions
without negative or excessive recovery. Execution uses only immutable intake payables until
approved adjustment policies and grants exist. No live provider or real transfer exists.
Existing release gates remain. No commit, push or T017 work.
