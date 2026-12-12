# T002 V4 Expanded Authorization Specification

**Project:** Shree Milk Bank

**Date:** 10 December 2026

**Status:** Finalized for phased implementation.

The [approved merged CSV](T002_Permission_Matrix_V4.csv) combines the [V3 matrix](T002_Permission_Matrix.csv) with the V4 grants. The [approval record](T002_V4_Final_Approval.md) governs phased introduction.

## **6. Task objectives**

T002-V4 will extend the existing authorization system to support the additional nine industry modules without removing previously approved permissions or weakening our security controls.

The main objectives are to define access for production, chilling centres, hardware integration, traceability, cold chain, packaging, maintenance, distributor portals and household subscriptions.

We will also review whether additional predefined roles are necessary for these operations.

## **7. Existing approved user roles**

All 12 previously approved roles will remain unchanged.

| Role ID | Role                | Primary responsibility                    |
| ------- | ------------------- | ----------------------------------------- |
| R01     | Main Admin          | Complete dairy administration             |
| R02     | Dairy Manager       | Organization-wide operations              |
| R03     | Branch Manager      | Assigned branch operations                |
| R04     | Collection Operator | Milk collection                           |
| R05     | Quality Inspector   | Milk and product quality                  |
| R06     | Accountant          | Financial preparation and accounting      |
| R07     | Inventory Manager   | Warehouse and inventory                   |
| R08     | Procurement Officer | Suppliers and purchasing                  |
| R09     | Transport Manager   | Transportation and distribution logistics |
| R10     | Employee            | Restricted assigned activities            |
| R11     | Farmer              | Personal milk and payment records         |
| R12     | Auditor             | Authorized read-only audit                |

The existing authorization model remains deny-by-default, with permissions restricted by branch, ownership and transaction state. 

## **8. Approved additional predefined roles**

Rather than introducing a separate role for every new module, we can reuse existing roles wherever their responsibilities are suitable.

I recommend adding the following nine predefined roles.

### **Approved new roles**

R13

**Production Manager**

Production planning, recipes, BOM, work orders, silos and production batches

Scope: Assigned production facilities

R14

**Laboratory Technician**

Sample registration, laboratory testing and test documentation

Scope: Assigned laboratories

R15

**Maintenance Engineer**

Equipment servicing, calibration, maintenance and breakdown records

Scope: Assigned equipment and facilities

R16

**Packaging Supervisor**

Packaging lines, material consumption, labels and finished product batches

Scope: Assigned packaging facilities

R17

**Cold Storage Operator**

BMC operations, temperature readings and cold storage monitoring

Scope: Assigned chilling and cold storage facilities

R18

**Sales Manager**

Customers, orders, sales, subscriptions and distribution planning

Scope: Assigned sales operations

R19

**Distributor / Retailer**

Orders, invoices, delivery status, balances and return requests

Scope: Own business account

R20

**Delivery Agent**

Delivery schedules, proof of delivery and missed-delivery records

Scope: Assigned delivery tasks

R21

**Household Customer**

Milk subscriptions, deliveries, billing, profile and support

Scope: Own personal account

### **Approved role expansion**

Existing roles

# **12**

Additional roles

# **+9**

Approved total

# **21**

These will be system-defined roles, not user-created custom roles. Every employee will still receive exactly one role.

The additional roles can be introduced in their respective development phases. We do not need to create accounts for all roles during initial milk collection development.

# **9. Expanded portal architecture**

## **Main Admin Portal**

Organization-wide management of all 32 modules

**Branch Portal**

Branch operations

**Farmer Portal**

Personal milk records

**Distributor Portal**

Business customers

**Customer Portal**

Household subscriptions

### **Restricted staff interfaces**

Collection

Laboratory

Production

Packaging

Inventory

Maintenance

Transport

Accounting

Sales

Cold Storage

Delivery

Audit

**Common Flask Backend**

Authentication, granular authorization and PostgreSQL

| Portal                        | Primary role           | Scope                     |
| ----------------------------- | ---------------------- | ------------------------- |
| Admin Portal                  | R01                    | Organization              |
| Branch Portal                 | R03                    | Assigned branch           |
| Farmer Portal                 | R11                    | Personal                  |
| Distributor & Retailer Portal | R19                    | Own business account      |
| Household Customer Portal     | R21                    | Personal                  |
| Staff interfaces              | Other authorized roles | Assigned responsibilities |

The interfaces may share a common frontend application. Separate portals do not require separate databases or backend applications.

# **10. Main Admin — Updated access to all 32 modules**

# **SHREE MILK BANK**

Main Admin navigation — V4

OVERVIEW

Dashboard

MILK PROCUREMENT

Branches

Farmers

Milk Collection

Quality & Laboratory

Milk Pricing

AMCS Devices

BMC & Chilling

PRODUCTION

Milk Processing

Production Planning & BOM

Packaging

Traceability & Recall

INVENTORY & LOGISTICS

Inventory

Suppliers

Procurement

Transport

Cold Chain

Assets & Maintenance

SALES & CUSTOMERS

Sales & Distribution

Customers

Distributors & Retailers

Subscriptions & Delivery

FINANCE & HR

Payment Management

Expenses

Accounting

Employees

SYSTEM MANAGEMENT

Reports

Notifications

User Management

Audit Logs

Backup & Restore

System Configuration

Proposed navigation. Authentication, account management and logout are also available.

## **Main Admin access to new modules**

| Module                    | Admin permissions                                                                       |
| ------------------------- | --------------------------------------------------------------------------------------- |
| M24 – AMCS                | Register devices, assign branches, configure integrations and monitor readings          |
| M25 – BMC                 | Manage chilling facilities, equipment capacity and milk storage                         |
| M26 – Traceability        | View organization-wide genealogy, initiate and manage recalls under approved procedures |
| M27 – Production Planning | Manage recipes, approve eligible plans and monitor production                           |
| M28 – Cold Chain          | Manage facilities, temperature policies and incidents                                   |
| M29 – Assets              | Register assets, manage maintenance and authorize eligible disposal                     |
| M30 – Packaging           | Manage packaging facilities, materials, products and operations                         |
| M31 – Distributor Portal  | Create accounts, manage credit policies and monitor business customers                  |
| M32 – Subscriptions       | Manage subscription policies, customer accounts and deliveries                          |

The Main Admin will retain exclusive authority to execute outgoing payments. Administrative access does not override quality-release requirements, maker-checker approvals or immutable financial records.

# **11. Branch Manager — Updated access**

The Branch Manager receives only those new industry functionalities relevant to their assigned branch.

# **SHREE MILK BANK**

Branch Manager navigation — V4

OVERVIEW

Dashboard

MILK COLLECTION

Farmer Management

Add New Farmer

Milk Collection

Milk Quality

Rate Chart

Farmer Payment Status

AMCS Devices

New

MILK STORAGE & TRANSPORT

BMC & Chilling

New

Batch Traceability

New

Milk Dispatch

Temperature Monitoring

New

BRANCH MANAGEMENT

Branch Inventory

Procurement Requests

Expenses

Employees

Attendance

Equipment Maintenance

New

Milk Cans & Crates

New

REPORTS & DATA

Branch Reports

Notifications

Requests

Synchronization

Backup & Restore

Branch Activity

Facility-specific features are shown only when the branch is authorized to operate that facility type.

## **Branch Manager access to additional modules**

| Module                    | Permitted operations                                                            | Restricted operations                                                  |
| ------------------------- | ------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| M24 – AMCS                | Use assigned devices, view readings and report failures                         | Global device configuration, unauthorized calibration overrides        |
| M25 – BMC                 | Record own-facility intake, temperature, storage and dispatch                   | Manage other chilling centres                                          |
| M26 – Traceability        | View authorized branch batches, report quality incidents and request quarantine | Organization-wide recall closure and unrestricted customer data        |
| M27 – Production Planning | No direct access by default                                                     | Recipe changes, production plan approvals                              |
| M28 – Cold Chain          | Record temperature and report own-facility incidents                            | Change global quality policies or release quarantined products         |
| M29 – Assets              | View own assets, request maintenance, track cans and crates                     | Approve asset disposal or execute maintenance payments                 |
| M30 – Packaging           | No direct access by default                                                     | Central packaging operations                                           |
| M31 – Distributor Portal  | No direct access by default                                                     | Customer accounts, credit limits and distributor management            |
| M32 – Subscriptions       | No direct access by default                                                     | Subscription billing, customer refunds and central delivery management |

### **Previously approved Branch Manager permissions retained**

The Branch Manager can still register and activate verified farmers within their branch, record milk collections, manage authorized branch inventory, submit expenses, view farmer payment status, create backups and restore eligible own-branch records.

Backup restoration continues to require fresh MFA, online authentication and server validation. 

# **12. Complete expanded permission matrix**

## **Permission codes**

| Code | Operation                             |
| ---- | ------------------------------------- |
| C    | Create                                |
| R    | Read                                  |
| U    | Update eligible records               |
| D    | Delete eligible drafts                |
| A    | Approve                               |
| J    | Reject                                |
| X    | Export                                |
| V    | Reverse through controlled adjustment |
| S    | Synchronize                           |
| P    | Post or finalize authorized records   |
| M    | Manage configuration                  |
| —    | Access denied                         |

These permissions are coarse module-level grants. For example, an approval permission does not automatically authorize a user to release quarantined milk or execute a payment.

## **12.1 Existing 12 roles — Additional nine modules**

| Role                    | M24    | M25     | M26    | M27     | M28     | M29     | M30     | M31     | M32     |
| ----------------------- | ------ | ------- | ------ | ------- | ------- | ------- | ------- | ------- | ------- |
| R01 Admin               | CRUAXM | CRUAJXM | CRUAJX | CRUAJXM | CRUAJXM | CRUAJXM | CRUAJXM | CRUAJXM | CRUAJXM |
| R02 Dairy Manager       | RX     | RAX     | CRAX   | RAX     | RAX     | RAX     | RAX     | RAX     | RAX     |
| R03 Branch Manager      | RS     | CRUSX   | CRX    | —       | CRUSX   | CRUX    | —       | —       | —       |
| R04 Collection Operator | CRS    | —       | R      | —       | —       | R       | —       | —       | —       |
| R05 Quality Inspector   | RX     | CRUX    | CRAJX  | R       | CRAJX   | R       | RAX     | —       | —       |
| R06 Accountant          | —      | R       | —      | RX      | —       | RX      | RX      | RX      | RX      |
| R07 Inventory Manager   | —      | RX      | CRUX   | RX      | CRUX    | CRUX    | RX      | —       | —       |
| R08 Procurement Officer | —      | —       | —      | R       | —       | CRUX    | R       | —       | —       |
| R09 Transport Manager   | —      | CRUX    | RX     | —       | CRUSX   | CRUX    | —       | RX      | RX      |
| R10 Employee            | —      | —       | —      | —       | —       | —       | —       | —       | —       |
| R11 Farmer              | —      | —       | —      | —       | —       | —       | —       | —       | —       |
| R12 Auditor             | RX     | RX      | RX     | RX      | RX      | RX      | RX      | RX      | RX      |

All reads and exports remain subject to explicit data scope. Farmers continue to access their personal collection records through M04–M08, not the organization-wide traceability module.

## **12.2 Approved new roles — Additional nine modules**

| Role                       | M24  | M25   | M26  | M27   | M28   | M29  | M30   | M31  | M32  |
| -------------------------- | ---- | ----- | ---- | ----- | ----- | ---- | ----- | ---- | ---- |
| R13 Production Manager     | R    | RX    | CRUX | CRUPX | RX    | CR   | CRUX  | —    | —    |
| R14 Lab Technician         | CRU  | CRU   | CRX  | R     | CRU   | R    | CRU   | —    | —    |
| R15 Maintenance Engineer   | CRUX | RX    | —    | —     | RX    | CRUX | R     | —    | —    |
| R16 Packaging Supervisor   | —    | —     | CRUX | RX    | R     | CR   | CRUPX | —    | —    |
| R17 Cold Storage Operator  | R    | CRUSX | CRX  | —     | CRUSX | CR   | —     | —    | —    |
| R18 Sales Manager          | —    | —     | RX   | —     | RX    | R    | RX    | CRUX | CRUX |
| R19 Distributor / Retailer | —    | —     | —    | —     | —     | —    | —     | CRX  | —    |
| R20 Delivery Agent         | —    | —     | —    | —     | CR    | R    | —     | R    | RU   |
| R21 Household Customer     | —    | —     | —    | —     | —     | —    | —     | —    | CRUX |

## **12.3 Approved new roles — Existing module access**

These grants are necessary because the new roles will also interact with existing ERP modules.

| Role                       | Existing modules and permissions                         |
| -------------------------- | -------------------------------------------------------- |
| R13 Production Manager     | M01:R, M09:CRUX, M11:CR, M17:RX, M18:R, M21:CRUPX        |
| R14 Laboratory Technician  | M01:R, M06:CRUX, M17:RX, M18:R, M21:R                    |
| R15 Maintenance Engineer   | M01:R, M09:R, M11:CR, M13:CR, M16:R, M17:RX, M18:R       |
| R16 Packaging Supervisor   | M01:R, M09:CRUX, M17:RX, M18:R, M21:R                    |
| R17 Cold Storage Operator  | M01:R, M06:CRU, M09:CRUX, M16:CR, M17:RX, M18:R          |
| R18 Sales Manager          | M01:R, M09:RX, M12:CRUX, M16:RX, M17:RX, M18:R, M22:CRUX |
| R19 Distributor / Retailer | M01:R, M12:CRX, M18:R, M22:R                             |
| R20 Delivery Agent         | M01:R, M12:RU, M16:RU, M18:R                             |
| R21 Household Customer     | M01:R, M12:RX, M18:R, M22:R                              |

The CSV defines coarse module grants. Section 18 defines explicit action grants, which may permit the named operation when the corresponding generic module permission is denied. All other requests are denied unless explicitly granted.

## 12.4 Branch Manager example

R03 has scoped access to M24, M25, M26, M28 and M29. The matrix denies R03 direct access to M27 and M30 through M32.

## **12.5 Permission matrix size**

Original T002-V3

**276**

12 roles × 23 modules

Expanded modules, existing roles

**384**

12 roles × 32 modules

Expanded modules and approved roles

**672**

21 roles × 32 modules

The approved CSV contains **672 role-module combinations and 7,392 module-level permission decisions** across the 11 permission categories.

Action-level permissions will provide additional granularity.

# **13. New portal — Distributor & Retailer**

## **Approved login policy**

| Field              | Approved requirement                                     |
| ------------------ | -------------------------------------------------------- |
| Distributor ID     | Automatically generated, e.g. DST00001                   |
| Retailer ID        | Automatically generated, e.g. RTL00001                   |
| Login username     | Generated account ID                                     |
| Initial credential | Secure activation credential                             |
| Registration       | Main Admin or authorized Sales Manager initiates         |
| Activation         | Main Admin or explicitly authorized independent reviewer |
| Account scope      | Own business account                                     |

Unlike the existing Farmer and Branch login decisions, phone-number passwords have not been approved for these additional portals. Secure activation credentials are recommended.

## **Distributor Portal**

Business customer interface

Dashboard

Products

Place Order

Daily Indents

Orders

Deliveries

Invoices

Outstanding

Statements

Return Requests

Notifications

Support

## **Distributor permissions**

| Operation                          | Access              |
| ---------------------------------- | ------------------- |
| View available products            | Allowed             |
| View applicable prices             | Allowed             |
| Place orders                       | Allowed             |
| Submit daily product requirements  | Allowed             |
| View invoices                      | Own invoices only   |
| View outstanding credit            | Own account only    |
| View delivery status               | Own deliveries only |
| Submit return requests             | Allowed             |
| Download statements                | Own statements only |
| Change product prices              | Denied              |
| Increase own credit limit          | Denied              |
| View another distributor's records | Denied              |
| Modify posted invoices             | Denied              |
| Authorize refunds                  | Denied              |
| Access central inventory records   | Denied              |

# **14. New portal — Household Customer**

## **Approved account requirements**

| Field                    | Requirement                                     |
| ------------------------ | ----------------------------------------------- |
| Customer ID              | Automatically generated, e.g. CUS000001         |
| Customer name            | Required                                        |
| Registered mobile number | Required                                        |
| Delivery address         | Required                                        |
| Delivery route           | Assigned by system or authorized staff          |
| Subscription details     | Configurable                                    |
| Authentication           | Secure account activation and verified recovery |

## **Customer Portal**

Milk and dairy product subscriptions

Dashboard

Products

Subscriptions

Delivery Calendar

Pause / Skip

Orders

My Balance

Bills

Delivery Status

Notifications

My Profile

Support

## **Household customer permissions**

| Operation                       | Access                      |
| ------------------------------- | --------------------------- |
| Browse products                 | Allowed                     |
| Create subscription             | Allowed                     |
| Change future delivery quantity | Allowed within cutoff rules |
| Pause subscription              | Allowed                     |
| Skip delivery                   | Allowed within cutoff rules |
| Resume subscription             | Allowed                     |
| Update delivery address         | Controlled                  |
| View delivery history           | Own records                 |
| View billing and balance        | Own records                 |
| Submit complaint                | Allowed                     |
| Request refund                  | Allowed                     |
| Execute refund                  | Denied                      |
| Modify wallet balance directly  | Denied                      |
| Access other customers          | Denied                      |
| Modify product pricing          | Denied                      |

Customers may make incoming payments through an approved payment mechanism in the future. All outgoing refunds and disbursements remain Main Admin-only.

# **15. Sensitive operation approval matrix**

This section establishes approved separation of duties for the additional modules.

| Operation | Initiator | Explicit permission | Eligible authority and scope |
|---|---|---|---|
| AMCS device registration | Authorized Main Admin | `amcs.device.registration.approve` | R01, assigned device and branch |
| Equipment calibration | Maintenance Engineer | `amcs.calibration.review` | R01, technically qualified for the assigned equipment |
| BMC quantity adjustment | Cold Storage Operator or Branch Manager | `chilling.adjustment.approve` | R02, assigned facility |
| Milk quality release | Laboratory Technician records results | `quality.batch.release` | R05, qualified and assigned to the laboratory and affected facility |
| Immediate batch quarantine | Assigned Quality Inspector or authorized automated rule | `traceability.batch.quarantine` | R05 within assigned facility, or an explicitly configured system rule |
| Quarantine release | Quality Inspector submits evidence | `traceability.batch.release` | Separate qualified R05 assigned to the affected facility |
| Product recall initiation | Quality Inspector or Dairy Manager submits request | `traceability.recall.initiate` | R02 or R01 explicitly assigned the affected recall scope |
| Recall closure | Dairy Manager submits reconciliation | `traceability.recall.close` | R01 assigned the recall scope with required quality evidence |
| Recipe activation | Production Manager | `production.recipe.approve` | R02 assigned to the production facility |
| Production plan | Production Manager | `production.plan.approve` | R02 assigned to the production facility |
| Production material adjustment | Production Manager | `production.material_adjustment.approve` | R02 assigned to the production facility |
| Temperature incident disposition | Cold Storage Operator | `coldchain.incident.review` | Qualified R05 assigned to the affected facility. Stock release requires its own authorization. |
| Maintenance request | Branch Manager or Employee | `assets.maintenance.approve` | R02 assigned to the affected facility and asset |
| Asset disposal | Maintenance Engineer | `assets.disposal.approve` | R01 explicitly assigned the affected asset scope |
| Packaging batch finalization | Packaging Supervisor | `packaging.batch.finalize` | R16 for the assigned line after independent qualified R05 release using `quality.batch.release` |
| Distributor activation | Sales Manager | `distributors.account.activate` | R01 assigned the account scope |
| Customer credit limit change | Sales Manager | `distributors.credit_limit.approve` | R02 with financial approval assignment for the account |
| Customer balance adjustment | Accountant | `subscriptions.balance_adjustment.approve` | R02 with financial approval assignment for the account |
| Customer refund | Distributor, household customer or Sales Manager submits request | `payments.refund.approve` | R02 with first-approval authority for the account. Execution follows the V3 four-identity payment workflow. |
| Payment execution | Authorized Main Admin | `payments.transaction.execute` | R01 with approved, version-bound payment and verified independent authorizations under T002 V3 |

**V4-F05 and V4-F07.** Approval requires the named action grant, the eligible role, explicit resource assignment, fresh MFA and an eligible record state. Each approving person must be independent of the initiator. Quality release also requires recorded qualifications, required quality evidence and separate authorization for the specific release. Releasing quarantined stock requires a different person from the evidence submitter. A generic approval grant cannot authorize any listed action.

Emergency quality holds and quarantines must be possible without waiting for routine managerial approval. Releasing blocked stock requires appropriate quality evidence and authorization.

# **16. Central payment control — Retained without changes**

All 32 modules will use a common payment authorization mechanism.

Farmer settlements

Employee salaries

Supplier payments

Transport expenses

Maintenance payments

Branch expenses

Customer refunds

Other disbursements

**Central Payment Engine**

Prepare and validate payment request

**Independent first approval**

Authorized reviewer

**Second authorization**

Separately authorized R02 Dairy Manager with fresh MFA

**Payment execution**

Main Admin only, with fresh MFA

**External confirmation**

Bank/provider confirmation or approved cash evidence

**Accounting posting**

Exactly-once verified transaction posting

The four participating identities — preparer, first approver, second authorizer and executing Main Admin — must remain distinct according to the approved T002-V3 controls.

# **17. Expanded facility-level authorization**

Previously, our system mainly enforced branch-based authorization. With the additional industry modules, we also need facility-based authorization.

| Scope ID | Scope            | Example                                        |
| -------- | ---------------- | ---------------------------------------------- |
| L01      | System           | Authentication and system configuration        |
| L02      | Organization     | All authorized dairy operations                |
| L03      | Branch           | BR001 collection branch                        |
| L04      | Department       | Accounts or procurement department             |
| L05      | Personal         | Individual farmer or customer                  |
| L06      | Audit            | Authorized read-only records                   |
| L07      | Facility         | Chilling centre, production plant or warehouse |
| L08      | Laboratory       | Assigned laboratory                            |
| L09      | Equipment        | Assigned milk analyzer or machinery            |
| L10      | Business account | Distributor or retailer                        |
| L11      | Delivery route   | Assigned delivery tasks                        |
| L12      | Warehouse        | Assigned stock locations                       |

### **Example organizational access boundaries**

**Shree Milk Bank — Organization**

**BR001**

Collection branch

**CH001**

Chilling centre

**PL001**

Processing plant

**WH001**

Warehouse

**LAB001**

Laboratory

**RT001**

Delivery route

Illustrative facility identifiers. Access requires explicit assignment and the relevant operational permission.

A Production Manager assigned to PL001 must not automatically receive access to another production plant. Similarly, a Delivery Agent must not access unrelated customer routes.

# **18. Granular permission naming**

The existing permission format remains unchanged:

```
module.resource.action
```

### Final review corrections for restricted actions

| Finding | Approved action grant | Eligible role and restriction |
|---|---|---|
| V4-F01 | `amcs.equipment_failure.report` | R03 may report a failure for assigned equipment in its branch. No device configuration or calibration changes. |
| V4-F02 | `assets.maintenance.request` | R10 may submit a request against an assigned asset or facility. No asset list access, work-order creation or approval. |
| V4-F03 | `assets.disposal.request` | R15 may submit disposal requests for assigned assets. Approval requires the separate action in section 15. |
| V4-F04 | `subscriptions.statement.download_own` | R21 may download statements linked to its authenticated account through M32. M17 remains denied. |
| V4-F05 | Named approvals in section 15 | Require an explicit action grant and independent assigned authority. |
| V4-F06 | `subscriptions.delivery.sync_draft` | R20 may upload confirmation drafts only when offline delivery is enabled for the assigned device and route. Revalidate device, grant, user, route, delivery assignment, state and unique operation ID on the server. |
| V4-F07 | `quality.batch.release`, `traceability.batch.release` | Qualified R05 with explicit release authorization, assigned facility, evidence and independent review as specified in section 15. |
| V4-F08 | `distributors.refund.request_own` | R19 may submit a refund request tied to its own eligible order or invoice. Approval and execution require distinct grants under the centralized payment workflow. |
| V4-F09 | `subscriptions.order.create_own` | R21 may create eligible own-account product orders through M32 using authorized products and server-calculated pricing. M12 remains read/export only. |

### **Approved additional permission codes**

| Module  | Permission code examples         |
| ------- | -------------------------------- |
| M24     | `amcs.device.register`           |
| M24     | `amcs.reading.capture`           |
| M24     | `amcs.calibration.review`        |
| M25     | `chilling.intake.create`         |
| M25     | `chilling.temperature.record`    |
| M25     | `chilling.adjustment.approve`    |
| M26     | `traceability.batch.read`        |
| M26     | `traceability.batch.quarantine`  |
| M26     | `traceability.batch.release`     |
| M26     | `traceability.recall.initiate`   |
| M26     | `traceability.recall.close`      |
| M27     | `production.recipe.create`       |
| M27     | `production.recipe.approve`      |
| M27     | `production.workorder.finalize`  |
| M28     | `coldchain.temperature.record`   |
| M28     | `coldchain.incident.review`      |
| M29     | `assets.maintenance.request`     |
| M29     | `assets.calibration.record`      |
| M29     | `assets.disposal.approve`        |
| M30     | `packaging.batch.create`         |
| M30     | `packaging.batch.finalize`       |
| M31     | `distributors.order.create`      |
| M31     | `distributors.account.activate`  |
| M31     | `distributors.invoice.read_own`  |
| M32     | `subscriptions.plan.create`      |
| M32     | `subscriptions.plan.pause`       |
| M32     | `subscriptions.delivery.confirm` |
| M32     | `subscriptions.refund.request`   |
| M08/M14 | `payments.transaction.execute`   |

The actual payment execution permission must be granted only to R01 Main Admin, regardless of which module generated the payment request.

## 19. Authorization examples

| Request | Expected decision |
|---|---|
| Branch Manager registers an eligible farmer online within the assigned branch | Allow after authentication and server validation |
| Branch Manager registers a farmer for a different branch | Deny |
| Eligible chilling intake is submitted offline | Queue only after device, role and facility checks under the approved offline policy |
| A payment authorizer is also the preparer | Deny |

# **20. Additional offline permissions**

| Role                  | Approved offline functionality                                  |
| --------------------- | --------------------------------------------------------------- |
| Main Admin            | Authorized operational drafts only                              |
| Branch Manager        | Milk collection, farmer drafts and authorized branch operations |
| Collection Operator   | Milk collection and AMCS readings                               |
| Quality Inspector     | Authorized quality reading capture                              |
| Cold Storage Operator | Temperature readings and eligible intake drafts                 |
| Transport Manager     | Dispatch and transport drafts                                   |
| Maintenance Engineer  | Maintenance inspection drafts                                   |
| Delivery Agent        | Assigned delivery confirmation drafts when offline delivery and the scoped synchronization action are enabled |
| Other roles           | Online by default                                               |

All additional offline permissions must be explicitly enabled after evaluating their data integrity and security implications.

The following operations remain prohibited offline:

- Final farmer account activation.
- Milk pricing approval.
- Payment approval or execution.
- Accounting posting.
- Final product quality release.
- Recipe approval.
- Customer credit-limit approval.
- Financial balance adjustments.
- Central database restoration.
- User and permission changes.

Offline records must be treated as provisional until successfully validated by the central backend.

# **21. Additional security business rules**

The 46 security business rules from T002-V3 remain unchanged. The following 24 additional rules are approved.

| ID    | Security requirement                                                                         |
| ----- | -------------------------------------------------------------------------------------------- |
| RB047 | Access to a facility requires explicit assignment.                                           |
| RB048 | All new modules must deny access by default.                                                 |
| RB049 | Hardware devices must be registered and authorized before submitting data.                   |
| RB050 | Device readings must preserve their measurement source and identity.                         |
| RB051 | Manual reading changes must be attributable and auditable.                                   |
| RB052 | Technical users cannot independently approve their own critical calibration changes.         |
| RB053 | Laboratory Technicians cannot independently authorize final quality release.                 |
| RB054 | Quality release requires applicable evidence and explicit authorization.                     |
| RB055 | Quarantine must block normal sale, dispatch and production consumption.                      |
| RB056 | Recall closure requires authorized review and reconciliation.                                |
| RB057 | Production recipes require independent approval before activation.                           |
| RB058 | Production users cannot overwrite approved historical recipes.                               |
| RB059 | Material adjustments require explicit permission and audit records.                          |
| RB060 | Cold storage users cannot release quarantined batches independently.                         |
| RB061 | Asset disposal requires controlled authorization.                                            |
| RB062 | Maintenance users cannot execute maintenance payments.                                       |
| RB063 | Packaging users cannot override required product quality release.                            |
| RB064 | Distributors and retailers may access only their own business accounts.                      |
| RB065 | Household customers may access only their own subscriptions and records.                     |
| RB066 | Delivery Agents may access only assigned delivery tasks and necessary contact fields.        |
| RB067 | Customers cannot directly modify financial balances or authorize refunds.                    |
| RB068 | Customer credit changes require independent authorization.                                   |
| RB069 | External integrations cannot bypass existing authentication or authorization.                |
| RB070 | All new payment categories must use the approved centralized payment authorization workflow. |

Existing rules

# **46**

New rules

# **24**

Approved total

# **70**

# **22. Additional authorization test cases**

The existing RT001–RT054 tests will be retained.

| Test ID | Scenario                                                        | Expected result                    |
| ------- | --------------------------------------------------------------- | ---------------------------------- |
| RT055   | Unregistered AMCS device submits readings                       | Denied                             |
| RT056   | Operator accesses another branch's analyzer                     | Denied                             |
| RT057   | Assigned operator captures valid AMCS readings                  | Allowed                            |
| RT058   | Unauthorized user modifies calibration settings                 | Denied                             |
| RT059   | Branch Manager accesses own BMC                                 | Allowed                            |
| RT060   | Branch Manager accesses unrelated chilling centre               | Denied                             |
| RT061   | Laboratory Technician records authorized test results           | Allowed                            |
| RT062   | Laboratory Technician independently releases product batch      | Denied                             |
| RT063   | Authorized independent quality reviewer releases eligible batch | Allowed                            |
| RT064   | User dispatches quarantined product                             | Denied                             |
| RT065   | Unauthorized employee initiates organization-wide recall        | Denied                             |
| RT066   | Recall closed without required reconciliation                   | Denied                             |
| RT067   | Production Manager creates recipe draft                         | Allowed                            |
| RT068   | Production Manager approves own recipe                          | Denied                             |
| RT069   | User modifies historical approved recipe                        | Denied                             |
| RT070   | Cold Storage Operator records assigned facility temperature     | Allowed                            |
| RT071   | Cold Storage Operator changes approved temperature policy       | Denied                             |
| RT072   | Maintenance Engineer creates work order                         | Allowed                            |
| RT073   | Maintenance Engineer executes supplier payment                  | Denied                             |
| RT074   | Branch Manager disposes of asset without authorization          | Denied                             |
| RT075   | Packaging Supervisor creates assigned packaging batch           | Allowed                            |
| RT076   | Packaging Supervisor bypasses quality release                   | Denied                             |
| RT077   | Distributor places own order                                    | Allowed                            |
| RT078   | Distributor requests another distributor's invoice              | Denied                             |
| RT079   | Distributor attempts to change own credit limit                 | Denied                             |
| RT080   | Household customer pauses own subscription                      | Allowed                            |
| RT081   | Customer accesses another customer's subscription               | Denied                             |
| RT082   | Customer modifies wallet balance directly                       | Denied                             |
| RT083   | Sales Manager executes customer refund                          | Denied                             |
| RT084   | Delivery Agent views assigned delivery                          | Allowed                            |
| RT085   | Delivery Agent views unrelated route                            | Denied                             |
| RT086   | Offline user attempts final product release                     | Denied                             |
| RT087   | Offline delivery record is synchronized twice                   | One accepted delivery confirmation |
| RT088   | Main Admin bypasses required payment authorization              | Denied                             |
| RT089   | Approved Admin payment is executed and verified                 | Allowed                            |
| RT090   | Privileged role accesses another unassigned facility            | Denied                             |
| RT091   | Auditor modifies production record                              | Denied                             |
| RT092   | New role receives an unauthorized module permission             | Denied                             |
| RT093   | Employee assigned multiple predefined roles                     | Denied                             |
| RT094   | Critical new module operation succeeds                          | Audit record generated             |

Existing tests

# **54**

Additional tests

# **40**

Total approved

# **94**

None of these authorization tests have been executed yet.

# **23. Database authorization design expansion**

The following additional data relationships should be considered during T005 and T006.

| Proposed entity                  | Purpose                                         |
| -------------------------------- | ----------------------------------------------- |
| `facilities`                     | Chilling centres, plants and laboratories       |
| `user_facility_assignments`      | Authorized facility access                      |
| `user_equipment_assignments`     | Authorized equipment access                     |
| `user_warehouse_assignments`     | Warehouse restrictions                          |
| `user_route_assignments`         | Delivery and transportation restrictions        |
| `customer_user_links`            | Customer portal account ownership               |
| `distributor_user_links`         | Distributor account ownership                   |
| `equipment_authorizations`       | Device access controls                          |
| `approval_authority_assignments` | Explicit sensitive-operation approval authority |
| `quality_release_authorizations` | Qualified product-release authority             |
| `offline_scope_grants`           | Restricted offline operation scopes             |
| `role_permission_versions`       | Permission history and controlled versioning    |

These are preliminary entities. Where appropriate, we should consolidate them with the already approved T002-V3 tables instead of creating duplicate authorization structures.

# **24. Final access comparison — Main portals**

| Functionality             | Admin      | Branch     | Farmer   | Distributor | Customer |
| ------------------------- | ---------- | ---------- | -------- | ----------- | -------- |
| Create branches           | Yes        | No         | No       | No          | No       |
| Register farmers          | All        | Own branch | No       | No          | No       |
| Record milk collection    | Yes        | Own branch | No       | No          | No       |
| View milk records         | All        | Own branch | Personal | No          | No       |
| Change milk pricing       | Controlled | No         | No       | No          | No       |
| Manage AMCS               | All        | Restricted | No       | No          | No       |
| Manage BMC                | All        | Assigned   | No       | No          | No       |
| Traceability              | All        | Restricted | No       | No          | No       |
| Production planning       | Yes        | No         | No       | No          | No       |
| Cold chain                | All        | Assigned   | No       | No          | No       |
| Maintenance               | All        | Requests   | No       | No          | No       |
| Packaging                 | Yes        | No         | No       | No          | No       |
| View farmer payments      | All        | Own branch | Personal | No          | No       |
| Execute outgoing payments | Admin only | No         | No       | No          | No       |
| Place product orders      | Authorized | No         | No       | Own         | Own      |
| Manage subscriptions      | All        | No         | No       | No          | Own      |
| View sales invoices       | All        | No         | No       | Own         | Own      |
| Request customer refund   | Yes        | No         | No       | Own         | Own      |
| Execute customer refund   | Controlled | No         | No       | No          | No       |
| View central accounting   | Authorized | No         | No       | No          | No       |
| Backup data               | All        | Own branch | No       | No          | No       |
| Restore data              | Controlled | Own branch | No       | No          | No       |
| View reports              | All        | Own branch | Personal | Personal    | Personal |
| System configuration      | Yes        | No         | No       | No          | No       |

## 25. Final approval

The [V4 approval record](T002_V4_Final_Approval.md) approves phased role introduction, secure generated portal credentials with verified activation, privileged employee MFA, authorized operational drafts with server revalidation, and corrections V4-F01 through V4-F09.

# **26. Updated project master tracker**

## **Phase 1 — Foundation**

**2/10 finalized**

**T001**

Software Requirements Specification — 32 Modules

Finalized

**T001-A**

FAT/SNF Pricing Reference

Reference defined

**T001-R01**

Industry Requirement Gap Analysis

Completed

**T002-V3**

Original Authorization Baseline

Finalized

**T002-V4**

Expanded Authorization & Permission Matrix

Finalized

**T003**

Complete Business Workflows

Drafted

**T004**

System Architecture

Pending

**T005**

Complete Database ER Diagram

Pending

**T006**

Database Schema and Data Dictionary

Pending

**T007**

Project Folder Structure

Pending

**T008**

Backend Environment Setup

Pending

**T009**

PostgreSQL Configuration

Pending

**T010**

Authentication Module

Pending

Progress refers to the ten original foundation tasks. T002 V4 is finalized for phased implementation.

# **27. Final project specification summary**

ERP modules

# **32**

Approved predefined roles

# **21**

Primary business portals

# **5**

General business rules

# **60**

Approved security rules

# **70**

Approved authorization tests

# **94**

Industry acceptance scenarios

# **36**

Role-module combinations

# **672**

Application implementation

**Not started**

## Implementation dependencies

- Staffing must support the four distinct payment workflow identities.
- Hardware compatibility and dairy quality-release procedures require operational validation.
- First-login verification and mandatory password replacement for phone-based initial credentials remain a production-release blocker.
- Production milk pricing, tax treatment, recipes and quality thresholds require operational confirmation.
- Runtime authorization and workflow validation remain implementation work.
