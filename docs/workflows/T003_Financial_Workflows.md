# T003 Financial Workflows

**Status:** Finalized workflow baseline.

[Complete workflow specification](T003_Business_Workflows.md)

## **WF08 — Farmer Payments**

Farmer settlements will follow the approved payment cycle.

Every month

# **3**

Payment date

Every month

# **13**

Payment date

Every month

# **23**

Payment date

### **Settlement preparation**

### Static settlement example

An illustrative settlement totals INR 8,700 after eligible earnings, unpaid balances, advance recovery and authorized deductions are reconciled. Actual deductions and carry-forward depend on approved settlement rules.

### **Approved payment execution workflow**

**Payment preparer**

Accountant prepares eligible settlement and reconciles balances.

**Independent first approver**

Verifies and approves the specific settlement version. The preparer, first approver, second authorizer and executing Main Admin must be four distinct identities. Material changes invalidate both authorizations.

**Second payment authorizer**

Explicitly authorized Dairy Manager completes fresh MFA and version-bound authorization.

**Main Admin**

Reviews approved beneficiary and amount, completes fresh MFA and executes payment.

**Payment provider / cash evidence**

Verify success, failure or unresolved payment status.

**Accounting engine**

Post the verified financial transaction exactly once.

**Farmer and Branch Manager**

View authorized payment status and receipt.

### **Payment transaction states**

Failed and unconfirmed payments must not be marked as paid. Before retrying an uncertain payment, the system must reconcile the provider status to prevent duplicate transfers.

The same centralized workflow applies to salaries, supplier payments, expenses, advances, maintenance payments and customer refunds.

## **WF13 — Expense Management**

1

Employee or Branch Manager submits expense

2

Attach supporting bill or receipt

3

Assign category, branch and cost centre

4

Independent authorized manager approves or rejects

5

Create approved payable or reconcile existing liability

6

Main Admin executes authorized payment if required

7

Accounting records transaction

An expense submitter cannot approve their own expense. Branch Managers cannot execute outgoing expense payments.

## **WF14 — Accounting & Finance**

Accounting operates across the entire ERP through a common double-entry posting system.

### **Illustrative accounting integration**

| Business event                     | Debit                           | Credit                   |
| ---------------------------------- | ------------------------------- | ------------------------ |
| Accepted milk procurement          | Raw milk inventory              | Farmer payable           |
| Verified farmer payment            | Farmer payable                  | Bank or cash             |
| Supplier purchase                  | Inventory or applicable expense | Supplier payable         |
| Verified supplier payment          | Supplier payable                | Bank or cash             |
| Raw materials issued to production | Work in progress                | Raw material inventory   |
| Finished production completed      | Finished goods inventory        | Work in progress         |
| Credit sale                        | Accounts receivable             | Sales revenue            |
| Cost of goods sold                 | Cost of goods sold              | Finished goods inventory |
| Customer payment received          | Bank or cash                    | Accounts receivable      |
| Approved salary recognition        | Salary expense                  | Salary payable           |
| Verified salary payment            | Salary payable                  | Bank or cash             |

These entries are illustrative. Final recognition policies, tax treatment, wastage accounting and inventory valuation require accounting approval.

### **Accounting transaction lifecycle**

Draft journal → validation → independent authorization where required → balanced posting → ledger update → financial reports → controlled reversal when necessary.

Posted financial transactions must not be permanently deleted. Corrections must preserve the original transaction and reference the reversing or adjusting entry.
