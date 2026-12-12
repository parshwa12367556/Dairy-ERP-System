# T002 - User Roles and Permission Matrix

**Project:** Shree Milk Bank - Dairy ERP System  
**Task ID:** T002  
**Phase:** 1 - Foundation  
**Version:** 3.0  
**Status:** Finalized  
**Date:** 10 December 2026

## 1. Confirmed Decisions

| Decision | Confirmed Requirement |
|---|---|
| User roles | Retain all 12 predefined roles |
| Financial and pricing approvals | Mandatory independent approval |
| Role assignment | One role per employee |
| Offline operation | Collection and authorized operational data only |
| Custom roles | Not permitted; use predefined roles only |
| Privileged security | MFA is required for privileged accounts |
| Payment execution | Main Admin only |
| General security | Strong security controls are required for login and every protected operation |

The 12 T001 roles and 23 modules are retained. Employees receive exactly one predefined role. Only explicitly assigned permissions apply.

## 2. Roles

| Role ID | Role | Primary Scope |
|---|---|---|
| R01 | Super Admin / Main Admin | Organization-wide system and security administration |
| R02 | Dairy Manager | Organization-wide dairy operations |
| R03 | Branch Manager | Assigned branch operations |
| R04 | Collection Operator | Assigned branch milk collection |
| R05 | Quality Inspector | Assigned branch quality testing |
| R06 | Accountant | Financial records and approved payment preparation |
| R07 | Inventory Manager | Inventory and warehouse operations |
| R08 | Procurement Officer | Suppliers and procurement |
| R09 | Transport Manager | Vehicles, routes and milk transfers |
| R10 | Employee | Limited assigned operational activities |
| R11 | Farmer | Own personal records |
| R12 | Auditor | Read-only authorized audit access |

## 3. Main Admin Security Requirement

Only R01 Super Admin/Main Admin may execute an actual payment, including farmer settlements, salaries, supplier and purchase payments, transport payments, branch expenses, customer refunds and other disbursements. The accountant may prepare and verify settlements but may not execute payment funds.

The Main Admin may not:

- permanently delete posted financial transactions;
- erase or modify audit history;
- bypass maker-checker approvals;
- approve a sensitive transaction initiated by the same person;
- alter historical approved prices;
- grant permissions beyond approved platform security rules;
- retrieve plaintext credentials or mark failed or unverified payments as paid.

## 4. Access Levels

| Code | Scope |
|---|---|
| L01 | System |
| L02 | Organization |
| L03 | Assigned branch |
| L04 | Department |
| L05 | Personal records |
| L06 | Authorized read-only audit |

## 5. Permission Codes

| Code | Permission |
|---|---|
| C | Create |
| R | Read |
| U | Update |
| D | Delete unposted or draft records only |
| A | Approve |
| J | Reject |
| X | Export |
| V | Reverse |
| S | Synchronize |
| P | Post |
| M | Manage |

All permissions are denied unless explicitly granted. Module permission does not override branch scope, record ownership or transaction state.

## 6. Module Permission Matrix

The module matrix is maintained in `T002_Permission_Matrix.csv`. Unlisted role/module combinations are denied. A module grant permits only the operations explicitly described in this specification. In particular, `post` and `manage` never imply payment execution, restore, or any other independently protected action.

Matrix rules:

- A read permission applies only to authorized records and permitted fields.
- Denied means no module access.
- R02 M08 approval includes only explicitly assigned settlement approval or second payment authorization under section 8. R03 M13 creation and updates cover branch expense submissions; expense approval belongs to an independent authorized manager.
- Branch users are additionally restricted to assigned branches. M11 creation for R03 means procurement requests only. M20 management for R03 means assigned-branch backup operations under section 17, with fresh MFA and server validation for restoration. M04 approval for R03 means direct activation of an eligible own-branch farmer after verification.
- Farmers can only access records linked to their own account.
- Auditors receive read-only access and may not post, approve, change or delete records.
- Posted financial transactions require reversal or correction records, never permanent deletion.
- Accepted collections and audit history cannot be permanently deleted.

### Primary portal comparison

A dash indicates denied access. Backend scope, transaction state, approval requirements apply to every entry.

| Operation | Main Admin | Branch Manager | Farmer |
|---|---|---|---|
| Dashboard | Organization | Own branch | Personal |
| Create branch | Allowed | - | - |
| Deactivate branch | Allowed | - | - |
| Assign branch manager | Allowed | - | - |
| Create farmer | Any branch | Own branch | - |
| Generate farmer login | Automatic on creation | Automatic on creation | - |
| Verify farmer | Independent reviewer only | Independent authorized reviewer only | - |
| View farmers | Any branch | Own branch | Personal |
| Edit farmer details | Allowed | Routine fields | Request |
| Edit bank details | Authorized | Request | Request |
| Transfer farmer | Allowed | Request | - |
| Deactivate farmer | Allowed | Request | - |
| Record milk collection | Allowed | Own branch | - |
| View milk collection | Any branch | Own branch | Personal |
| Correct finalized collection | Controlled | Request or independent approval when assigned | - |
| Enter FAT/SNF | Allowed | Own branch | - |
| Configure milk quality rules | Allowed | - | - |
| Configure milk pricing | Independent approval required | - | - |
| View rate chart | Allowed | Applicable | Applicable |
| Generate collection receipts | Authorized | Authorized | Download own |
| Generate settlements | Authorized | - | - |
| View payment status | Any branch | Own branch | Personal |
| Execute farmer payment | Controlled | - | - |
| Execute supplier payment | Controlled | - | - |
| Execute employee salary | Controlled | - | - |
| Execute expense payment | Controlled | - | - |
| Record expenses | Allowed | Own branch | - |
| Manage inventory | Any branch | Authorized branch stock | - |
| Request procurement | Allowed | Own branch | - |
| Manage purchase orders | Allowed | Request only | - |
| Manage suppliers | Allowed | - | - |
| Manage customers | Allowed | - | - |
| Record milk dispatch | Allowed | Own branch | - |
| Manage vehicles | Allowed | - | - |
| Manage production | Allowed | - | - |
| Manage sales | Allowed | - | - |
| Access accounting | Authorized | - | - |
| Access profit and loss | Authorized | - | - |
| Manage employees | Any branch | Assigned employee view and attendance | - |
| Record attendance | Allowed | Own branch | - |
| Generate reports | Any branch | Own branch | Personal statements |
| Send notifications | Any branch | Restricted recipients | - |
| Offline collection | With authorized device and grant | Own branch with authorized device and grant | - |
| Synchronize data | Authorized | Own branch | - |
| Create backup | ERP or any branch | Own branch | - |
| Restore backup | Controlled ERP or branch restore | Eligible own-branch records | - |
| View activity logs | Any branch | Authorized own branch | - |
| Manage roles | Assign predefined roles only | - | - |
| System settings | Allowed | - | - |
| Change own password | Allowed | Allowed | Allowed |

## 7. Maker-Checker Controls

The creator of a sensitive transaction cannot approve or execute it.

| Operation | Initiator | Independent Approver/Executor |
|---|---|---|
| Farmer activation | Main Admin or assigned Branch Manager registers and verifies | Branch Manager activates own branch; Main Admin activates any branch |
| Milk collection correction | Collection Operator | Branch Manager |
| Quality rejection acceptance | Quality Inspector | Branch Manager |
| FAT/SNF rate configuration | Main Admin | Independent authorized reviewer |
| Rate activation | System | Only after independent approval |
| Settlement generation | Accountant | Dairy Manager |
| Settlement approval | Dairy Manager | Independent Main Admin authorization |
| Payment execution | Main Admin only | Independent dual-authorization process |
| Purchase order | Procurement Officer | Dairy Manager |
| Supplier payment | Accountant | Dairy Manager; Main Admin executes funds |
| Expense approval | Employee/Manager | Independent authorized manager |
| Stock adjustment | Inventory Manager | Dairy Manager |
| Financial journal | Accountant | Independent authorized reviewer |
| Financial reversal | Accountant | Dairy Manager; Main Admin as required |
| Complete ERP restore | Main Admin | Independent authorized Main Admin |
| Branch record restore | Main Admin or assigned Branch Manager | Fresh MFA and server validation |

Payment execution must also require a second verified authorization after the settlement is fully approved.

## 8. Main Admin Payment Workflow

1. System, Accountant or authorized Main Admin prepares farmer settlements for the 3rd, 13th and 23rd of each month.
2. Accountant verifies collections, deductions and outstanding balances.
3. An authorized reviewer independently approves the settlement.
4. Main Admin authenticates with MFA.
5. Main Admin reviews the approved settlement and beneficiary.
6. After independent approval, a specifically authorized R02 Dairy Manager provides the second authorization with fresh MFA. This person must be different from the preparer, first approver and executing Main Admin. Bind both authorizations to the exact payment version. The executing Main Admin must be different from the preparer and both authorizers and must explicitly confirm execution.
7. Verify the result against bank or payment provider confirmation, or authorized cash evidence.
8. Set the payment to paid only after verification. Enforce duplicate prevention on execution and posting.
9. Backend posts the balanced accounting entry.
10. Farmer receives the receipt or notification.

No other role may execute a payment. Failed or unconfirmed transfers remain pending or failed and cannot be reported as paid.

## 9. Branch Isolation

The backend must enforce branch assignment on every query and mutation:

- branch data is allowed only for explicitly assigned branches;
- API parameters cannot bypass branch scope;
- sensitive exports require explicit export permission;
- branch-specific records include farmer, collection, employee and branch expenses;
- organization-wide reports require organization-level authorization.

## 10. Offline Authorization

Offline access may include collection and authorized operational data but must remain limited.

Permitted offline operations:

- view cached data for authorized branches;
- record milk collections and quality readings;
- calculate a provisional amount;
- generate a provisional receipt;
- capture a farmer registration draft on an authorized device; create an encrypted local backup of authorized cached branch records and queued operations. Final ID assignment, account creation and activation require online processing.

Offline operations prohibited:

- farmer approval;
- milk rate modification or approval;
- settlement approval;
- payment execution;
- accounting posting;
- user and permission changes;
- central branch or full ERP restoration;
- any prohibited financial approval.

Offline security rules:

- device must be registered and previously authorized;
- offline authorization expires after a short configurable period;
- cached sensitive fields must be minimized and encrypted;
- offline transactions use unique identifiers;
- when connectivity returns, synchronization revalidates user status, permissions, transaction state, pricing and duplicate records;
- revoked users cannot have unsynchronized transactions silently accepted;
- duplicate transactions are rejected;
- conflicts are quarantined for authorized reconciliation.

## 11. Login and Privileged Account Security

The following controls apply to all accounts:

- password complexity and secure hashing;
- account lockout after repeated failed attempts;
- short-lived access tokens and revocable refresh tokens;
- secure logout and session termination;
- password reset with verified identity;
- rate limiting and abuse detection;
- security event logging;
- detection of suspicious logins.

Privileged accounts, including R01 Main Admin, require MFA. Privileged authentication should use re-authentication for sensitive actions. Password-only authentication is not permitted for privileged roles.

## 12. RBAC Data Model

The final ER and schema tasks will define columns and constraints. Proposed tables are:

- users
- roles
- permissions
- user_roles
- role_permissions
- user_branch_assignments
- user_department_assignments
- farmer_user_links
- user_sessions
- login_attempts
- password_reset_tokens
- registered_devices
- offline_access_grants
- approval_requests
- approval_actions
- audit_logs
- branches
- branch_manager_assignments
- farmers
- mfa_credentials
- backup_records
- restore_requests
- restore_history

## 13. Permission Naming

Permissions follow `module.resource.action`:

```text
auth.session.create
users.account.create
users.account.deactivate
farmers.profile.approve
farmers.bank_details.read
milk.collection.create
milk.collection.request_correction
pricing.rate.create
pricing.rate.approve
payments.settlement.approve
payments.transaction.execute
accounting.journal.post
accounting.journal.reverse
audit.log.read
```

## 14. Backend Authorization Workflow

1. Authenticate the request.
2. Validate account, session and MFA status.
3. Load the user's one predefined role.
4. Load role permissions.
5. Validate the requested permission.
6. Validate branch or personal scope.
7. Validate resource ownership.
8. Validate transaction state.
9. Validate maker-checker and payment rules.
10. Execute the operation atomically.
11. Generate an audit record.
12. Return the appropriate response.

## 15. Portals and account lifecycle

Main Admin uses an Admin ID such as ADM001 and a secure initial password with mandatory MFA. A Branch Manager uses the assigned Branch ID such as BR001. A Farmer uses a Farmer ID such as F000001. Staff use their restricted interfaces and receive only their assigned permissions. The backend generates unique identifiers, including employee IDs such as EMP0001. Branch ID identifies the branch, while sessions and audits identify the current manager. Replacement invalidates the previous manager's branch login, sessions and grants.

Branch Managers and Farmers use their registered phone number as an initial temporary password. Phone-possession verification and mandatory password replacement are approved for later security integration and must not be represented as already implemented in T002. Until integrated, initial credentials must still be securely hashed and protected by account lockout, session controls and verified password recovery. MFA is mandatory for privileged accounts and is proposed for Branch Managers and optional for Farmers.

Main Admin can register farmers in any branch. The backend assigns the Branch Manager's own branch and rejects a conflicting branch supplied by a client. Validate duplicates, generate the Farmer ID centrally, create the pending farmer/account link and apply the approved activation policy before portal access. A Branch Manager may activate an eligible own-branch farmer after required verification. Capture name, registered phone, address, village, state, branch and cow/buffalo/both milk type. Alternate phone is optional. Taluka and district are optional. Collect account holder, bank name, account number and IFSC for bank payments, plus verification documents when required. Record the registration date and actor automatically. Track pending, active and inactive status.

The Farmer Portal provides personal collections by shift, quality results, applied rates, earnings, payment status and schedule, balances, receipts, statements, notifications, profile, password changes and support. Bank information is masked. Profile and bank corrections are requests. Branch Managers may update routine farmer fields and request sensitive changes, transfers and deactivation. Main Admin can transfer or deactivate farmers and make authorized sensitive changes.

## 16. Operational access

Main Admin administers all branches and modules subject to independent approval, transaction state and explicit permissions. The Branch Manager operates the assigned branch, records milk intake and FAT, SNF and CLR results, requests finalized collection corrections, monitors payment status, manages authorized stock, submits procurement and expense requests, records attendance and milk dispatch, exports authorized reports and views authorized activity history. Branch notifications are restricted to authorized recipients. Payment execution, central accounting, global configuration and organization-wide administration are reserved to the relevant explicitly authorized roles.

Main Admin configures cow and buffalo FAT/SNF rates and the approved calculation convention. An independent reviewer approves changes before activation. Branch Managers and Farmers can view applicable rates. The T001-A reference is amount = Q * (F * Rf + S * Rs) / 100, where Q is quantity under the approved litre convention, F and S are percentages and Rf/Rs are the applicable rates. Production use requires confirmation of basis, rates and rounding. Historical approved prices remain immutable.

## 17. Backup and restoration

Main Admin can create, schedule, view and download authorized complete ERP or individual branch backups, configure global settings and carry out controlled restoration. Branch Managers can create, schedule, view, download and restore eligible backups for their assigned branch only. All backups are encrypted. Restores require online authentication, fresh MFA, server validation and audit logging. An assigned Branch Manager can perform an eligible branch restore after these checks. Full ERP restore requires independent Main Admin authorization.

Branch backups cover restricted farmer profile fields, collections, quality results, historical price snapshots, collection receipts, inventory, expenses, attendance, dispatch and the offline queue. Payment history is reference-only. Central accounting, full bank details, admin credentials and other branches are excluded. A branch restore recovers only eligible branch records against current PostgreSQL data. Validate scope, preserve newer transactions and posted financial records, and deduplicate recovered records and queued operations.

## 18. Approved V3 decisions

| Decision | Approved requirement |
|---|---|
| Role structure | Retain 12 predefined roles, three primary portals and one role per employee |
| Initial credentials | Temporary registered-phone password for Branch Managers and Farmers; phone-verification and mandatory password-change integration is deferred for a later implementation phase |
| Farmer activation | Branch Manager may activate an eligible own-branch farmer after verification. Main Admin may activate any eligible farmer |
| Payment execution and authorization | Main Admin execution only, with independent approval and dual authorization. An explicitly authorized Dairy Manager supplies the second authorization under section 8. |
| Branch restore | Assigned Branch Manager, with fresh MFA and server validation. The Branch Manager can complete an eligible restore after the required checks. |
| Offline registration | Allow drafts and finalize online. Allow encrypted local branch backups on authorized devices. |
| Account MFA | Mandatory for Branch Managers and optional for Farmers |
