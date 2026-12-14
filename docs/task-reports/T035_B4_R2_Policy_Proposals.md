# B4-R2 policy decisions awaiting approval

## Employee own-record access

Propose `employees.payroll.read_own` and `employees.payslip.download_own` for R10.
T002-V4 grants R10 coarse M15 read access but defines L05 for an individual
farmer or customer. Explicitly extend L05 to employee payroll ownership for
these two actions. Require an active account, organization equality and the
trusted EmployeeProfile.account_id relationship. Apply the same check on both
the history response and each payslip download.

Allow payroll period, salary components, deductions, net salary, payment
status and the employee's own payslip. Exclude bank credentials and other
employees' data. Preserve separate permissions for editing, approvals,
execution and finance exports.

Required tests include an allowed own-record read and download, substituted
record and payslip IDs within and across organizations, missing ownership,
inactive account, missing action grant, and denial of edits, approvals and
execution. Authorize a payslip artifact and its retention rules before adding
a downloadable reference. This proposal leaves the canonical matrix unchanged.

## Synthetic accrual mapping

The recognition examples in T003 are illustrative. Approve the recognition
events and actual chart codes for the synthetic environment before enabling
these entries.

| Source | Proposed recognition event | Proposed debit | Proposed credit |
| --- | --- | --- | --- |
| Expense claim | Independent final approval | Approved expense category account | Expense payable |
| Supplier invoice | Eligible invoice matched to accepted goods | Approved inventory or expense account | Supplier payable |
| Payroll record | Independent final approval of net payable | Salary expense, subject to the approved gross and deduction treatment | Employee payable |

Verified synthetic payments use the existing payable debit and bank credit.
A payment must leave the original recognition intact. Propose one source-key
unique recognition journal per eligible source, plus one per verified
settlement. Post inside the applicable open accounting period and reject
closed-period writes. Reverse through a separately authorized offsetting
journal linked to the original. Approve when a reversal must reopen the
underlying payable and how to handle a previously closed period.

Decisions still required include recognition timing, precise ledger codes,
supplier inventory-versus-expense classification, payroll gross/net and
deduction liability treatment, and reconciliation of reversals. No tax,
statutory or inventory valuation rule is proposed here.
