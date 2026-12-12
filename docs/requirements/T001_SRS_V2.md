# **T001-V2 — Expanded Industry-Level Software Requirements Specification**

**Project:** Shree Milk Bank – Dairy ERP System\
**Task ID:** T001-V2\
**Version:** 2.0\
**Phase:** Foundation and Requirement Analysis\
**Date:** 10 December 2026\
**Development approach:** Build from scratch\
**Status:** Finalized

The original [T001 SRS](T001_SRS.md) is the baseline for this expansion. The [final approval record](T001_V2_Final_Approval.md) approves all 32 modules. The [T002 V3 approval record](T002_V3_Final_Approval.md) governs existing authorization. [T002 V4](T002_Roles_and_Permissions_V4.md) defines the approved permissions for the expanded scope.

## **1. Purpose of this revision**

The purpose of T001-V2 is to expand Shree Milk Bank from a conventional dairy management system into a comprehensive industry-level Dairy ERP capable of managing the entire dairy supply chain, from farmer milk collection to finished product distribution and financial accounting.

This specification incorporates:

- All 23 original ERP modules from T001.
- FAT/SNF pricing requirements from T001-A.
- The T002 V3 approval record and the applicable authorization and security controls.
- Nine additional modules identified during the industry requirement gap analysis.
- Additional operational requirements necessary for milk processing, traceability, cold chain management and distribution.

No previously approved business requirements will be intentionally removed.

Original modules

# **23**

New modules

# **+9**

Total modules

# **32**

Approved roles

# **12**

Primary portals

# **3**

Supported languages

# **3**

## **2. Retained approved business requirements**

| Parameter                        | Approved requirement                                       |
| -------------------------------- | ---------------------------------------------------------- |
| Business type                    | Complete dairy with milk processing                        |
| Organization structure           | Central dairy with multiple branches                       |
| Milk types                       | Cow and buffalo                                            |
| Milk pricing                     | FAT and SNF two-axis pricing                               |
| Farmer payment dates             | 3rd, 13th and 23rd of every month                          |
| Payment execution                | Main Admin only, across all payment categories             |
| Payment authorization            | Independent approval and dual authorization                |
| Farmer registration              | Admin or assigned Branch Manager                           |
| Farmer activation                | Admin or assigned Branch Manager after verification        |
| Farmer login                     | Farmer ID and registered phone as initial password         |
| Branch login                     | Branch ID and manager phone as initial password            |
| First-login security integration | Deferred, with production security risk recorded           |
| Role assignment                  | One predefined role per employee                           |
| Custom roles                     | Prohibited                                                 |
| Operating mode                   | Online and offline synchronization                         |
| Accounting                       | Complete double-entry accounting                           |
| Admin backup                     | Complete ERP and individual branches                       |
| Branch backup                    | Assigned branch only                                       |
| Branch restoration               | Own eligible records, with fresh MFA and server validation |
| Languages                        | English, Marathi and Kannada                               |
| Currency                         | Indian Rupee (INR)                                         |
| Time zone                        | Asia/Kolkata                                               |
| Application purpose              | Real dairy business                                        |
| Development tools                | Free and open-source wherever feasible                     |
| Future mobile integration        | Supported through common backend APIs                      |

The original business scope is retained from T001, with the subsequent authorization decisions in T002-V3 taking precedence wherever the older requirements differ.

## **3. Complete dairy business lifecycle**

**Farmer Registration**

Farmer identity, verification, branch and login account.

**Milk Collection Centre**

Milk weighing, FAT/SNF measurement, automatic pricing and receipts.

**Bulk Milk Cooler & Chilling Centre**

Milk pooling, cooling, temperature and storage.

**Milk Transportation**

Tanker loading, dispatch, route and delivery.

**Central Dairy Reception**

Quantity reconciliation and laboratory quality testing.

**Raw Milk Storage**

Silos, batch allocation and source traceability.

**Milk Processing**

Standardization, pasteurization, production recipes and yields.

**Packaging**

Packaging materials, finished batches and labels.

**Cold Chain & Warehouses**

Temperature, expiry, FEFO and inventory movements.

**Sales & Distribution**

Distributors, retailers, household orders and subscriptions.

**Finance & Accounting**

Payments, invoicing, reconciliation, costs and financial statements.

**Central Administration**

Reports, security, audits, backup and organization management.

Quality control, financial accounting, security and batch traceability apply throughout the entire lifecycle.

## **4. Complete 32-module master list**

The modules are grouped by business responsibility. Existing module IDs will remain unchanged to preserve our previous documentation.

## **ERP module catalog**

All 32 modules

**Administration & Security**

7 modules

M01

Authentication & Security

M02

User & Role Management

M03

Branch Management

M18

Notifications

M19

Audit Logs

M20

Backup & Restore

M23

System Configuration

**Milk Procurement & Collection**

7 modules

M04

Farmer Management

M05

Milk Collection

M06

Milk Quality & Laboratory

M07

FAT/SNF Pricing Engine

M08

Farmer Payments

M24

AMCS & Hardware Integration

New

M25

BMC & Chilling Centre Management

New

**Inventory & Procurement**

3 modules

M09

Inventory Management

M10

Supplier Management

M11

Procurement Management

**Production & Quality Traceability**

4 modules

M21

Milk Processing & Production

M26

Batch Traceability & Recall

New

M27

Production Planning & BOM

New

M30

Packaging Management

New

**Logistics & Asset Management**

3 modules

M16

Transport Management

M28

Cold Chain Management

New

M29

Asset & Equipment Maintenance

New

**Sales & Customer Management**

4 modules

M12

Sales & Distribution

M22

Customer Management

M31

Distributor & Retailer Portal

New

M32

Subscription & Home Delivery

New

**Finance, HR & Analytics**

4 modules

M13

Expense Management

M14

Accounting & Finance

M15

Employee Management

M17

Reports & Analytics

# **5. Detailed functional requirements — Existing modules**

## **M01 — Authentication & Security**

**Purpose:** Provide secure authentication across all ERP portals.

| Requirement ID | Functional requirement                                   |
| -------------- | -------------------------------------------------------- |
| FR01.01        | Admin ID-based authentication                            |
| FR01.02        | Branch ID-based authentication                           |
| FR01.03        | Farmer ID-based authentication                           |
| FR01.04        | Restricted staff account authentication                  |
| FR01.05        | Secure password hashing                                  |
| FR01.06        | JWT access and refresh tokens                            |
| FR01.07        | Password reset and verified recovery                     |
| FR01.08        | Mandatory MFA for privileged accounts                    |
| FR01.09        | Account lockout and login rate limiting                  |
| FR01.10        | Session management and revocation                        |
| FR01.11        | Registered device management                             |
| FR01.12        | Time-limited offline authorization                       |
| FR01.13        | Suspicious login monitoring                              |
| FR01.14        | Secure logout                                            |
| FR01.15        | Future first-login verification and password replacement |

Registered phone numbers remain the approved initial credentials for Farmers and Branch Managers. The deferred verification and password replacement workflow must be resolved before production use.

## **M02 ? User & Role Management**

| Requirement ID | Functional requirement |
|---|---|
| FR02.01        | Maintain approved predefined roles.                                 |
| FR02.02        | Assign exactly one role per employee.                               |
| FR02.03        | Prohibit custom roles and privilege escalation.                     |
| FR02.04        | Maintain granular permission codes and branch assignments.          |
| FR02.05        | Enforce personal, branch, department and organization-level access. |
| FR02.06        | Apply field-level access controls to sensitive data.                |
| FR02.07        | Support user activation, deactivation and session revocation.       |
| FR02.08        | Maintain permission assignment history.                             |
| FR02.09        | Enforce separation of duties and independent approvals.             |
| FR02.10        | Support authorized access to all 32 modules.                        |

## **M03 — Branch Management**

**Purpose:** Manage the organizational network of milk collection and dairy facilities.

| Requirement ID | Functional requirement                           |
| -------------- | ------------------------------------------------ |
| FR03.01        | Automatic unique Branch ID generation            |
| FR03.02        | Branch registration by Main Admin                |
| FR03.03        | Branch Manager assignment                        |
| FR03.04        | Branch Manager replacement and access revocation |
| FR03.05        | Morning and evening shift configuration          |
| FR03.06        | Branch capacity and operational details          |
| FR03.07        | Village and collection route associations        |
| FR03.08        | Collection centre classification                 |
| FR03.09        | Chilling centre and facility associations        |
| FR03.10        | Branch-wise collection performance               |
| FR03.11        | Branch expenses and inventory visibility         |
| FR03.12        | Branch activation and deactivation               |

The system should distinguish collection branches, chilling facilities, warehouses and processing facilities rather than assuming that every branch performs all activities.

## **M04 — Farmer Management**

**Purpose:** Maintain complete farmer identity, supply and financial information.

| Requirement ID | Functional requirement                           |
| -------------- | ------------------------------------------------ |
| FR04.01        | Automatic organization-wide unique Farmer ID     |
| FR04.02        | Farmer registration by Main Admin                |
| FR04.03        | Own-branch farmer registration by Branch Manager |
| FR04.04        | Automatic farmer portal account creation         |
| FR04.05 | Main Admin can activate any verified farmer. An assigned Branch Manager can activate a verified farmer in their own branch. |
| FR04.06        | Personal and contact information                 |
| FR04.07        | Protected bank account information               |
| FR04.08        | Cow, buffalo or both milk supply types           |
| FR04.09        | Farmer document management                       |
| FR04.10        | Branch transfer by Main Admin                    |
| FR04.11        | Farmer deactivation and status history           |
| FR04.12        | Milk collection history                          |
| FR04.13        | Farmer payment history                           |
| FR04.14        | Farmer passbook and statements                   |
| FR04.15        | Collection route associations                    |
| FR04.16        | Offline farmer registration drafts               |
| FR04.17        | Duplicate registration prevention                |
| FR04.18        | Profile and bank correction requests             |

### **Additional farmer profile requirements**

| Category          | Information                                     |
| ----------------- | ----------------------------------------------- |
| Identity          | Farmer ID, name, registered phone               |
| Address           | Village, taluka, district, state                |
| Dairy information | Branch, route, supplied milk type               |
| Banking           | Account holder, account number, IFSC, bank name |
| Verification      | Documents and verification status               |
| Account           | Pending, active or inactive                     |
| Financial history | Earnings, advances, deductions and payments     |

## **M05 — Milk Collection Management**

**Purpose:** Digitize every milk collection transaction.

| Requirement ID | Functional requirement                       |
| -------------- | -------------------------------------------- |
| FR05.01        | Morning and evening milk collection          |
| FR05.02        | Farmer lookup by Farmer ID                   |
| FR05.03        | Cow and buffalo milk classification          |
| FR05.04        | Milk quantity recording                      |
| FR05.05        | Manual FAT and SNF entry                     |
| FR05.06        | Automatic readings through AMCS              |
| FR05.07        | CLR-based SNF calculation                    |
| FR05.08        | Automatic milk amount calculation            |
| FR05.09        | Collection acceptance and rejection          |
| FR05.10        | Digital and printable receipts               |
| FR05.11        | Offline collection entry                     |
| FR05.12        | Automatic synchronization                    |
| FR05.13        | Duplicate transaction prevention             |
| FR05.14        | Controlled collection correction             |
| FR05.15        | Daily branch collection summary              |
| FR05.16        | Farmer-wise collection summary               |
| FR05.17        | Operator-wise activity tracking              |
| FR05.18        | Bulk milk collection batch creation          |
| FR05.19        | Shift closing and quantity reconciliation    |
| FR05.20        | Historical rate and calculation preservation |
| FR05.21 | Support controlled milk collection cancellation with recorded reasons, authorization and preservation of the original transaction history. |

### **Collection transaction lifecycle**

Offline records remain provisional until the server validates and accepts them. Finalized collections require controlled corrections rather than destructive editing.

## **M06 — Milk Quality & Laboratory Management**

**Expanded scope:** Quality testing throughout collection, storage, transportation, processing and finished product release.

| Requirement ID | Functional requirement                   |
| -------------- | ---------------------------------------- |
| FR06.01        | FAT percentage recording                 |
| FR06.02        | SNF percentage recording                 |
| FR06.03        | CLR and density                          |
| FR06.04        | Milk temperature                         |
| FR06.05        | Acidity test records                     |
| FR06.06        | Adulteration test records                |
| FR06.07        | Added water test records                 |
| FR06.08        | Antibiotic residue testing records       |
| FR06.09        | Methylene Blue Reduction Test records    |
| FR06.10        | Laboratory sample registration           |
| FR06.11        | Test method and equipment identification |
| FR06.12        | Cow and buffalo quality configurations   |
| FR06.13        | Quality testing at tanker reception      |
| FR06.14        | Raw milk storage quality checks          |
| FR06.15        | Processing quality inspection            |
| FR06.16        | Finished product quality inspection      |
| FR06.17        | Batch quarantine and release             |
| FR06.18        | Quality failure notifications            |
| FR06.19        | Rejection reason management              |
| FR06.20        | Laboratory test history and audit        |

The ERP will record test results and apply approved quality rules. It must not independently declare milk safe based only on FAT and SNF readings.

## **M07 — FAT/SNF Milk Pricing Engine**

The pricing engine will retain the calculation reference provided in T001-A.

### **Primary method — Two-axis pricing**

Under the reference's litre-based calculation convention:

$$
FAT_{value}=\frac{Q\times F\times R_f}{100}
$$

$$
SNF_{value}=\frac{Q\times S\times R_s}{100}
$$

$$
Total=FAT_{value}+SNF_{value}
$$

Where:

| Symbol | Meaning             |
| ------ | ------------------- |
| Q      | Milk quantity       |
| F      | FAT percentage      |
| S      | SNF percentage      |
| Rf     | Applicable FAT rate |
| Rs     | Applicable SNF rate |

### Static pricing example

The illustrative FAT contribution is INR 180.00 and the SNF contribution is INR 212.50. For 10 litres, the total is INR 392.50, or INR 39.25 per litre.

### **Pricing functional requirements**

| Requirement ID | Functional requirement                                   |
| -------------- | -------------------------------------------------------- |
| FR07.01        | Primary FAT/SNF two-axis pricing                         |
| FR07.02        | FAT-only pricing support, subject to production approval |
| FR07.03        | Cow and buffalo rate charts                              |
| FR07.04        | Branch-specific rates                                    |
| FR07.05        | Effective dates and rate versions                        |
| FR07.06        | Independent pricing approval                             |
| FR07.07        | Historical rate preservation                             |
| FR07.08        | Direct SNF and CLR-based calculation                     |
| FR07.09        | Configurable SNF formula                                 |
| FR07.10        | Fixed-precision decimal calculations                     |
| FR07.11        | Approved rounding rules                                  |
| FR07.12        | Authorized bonuses and penalties                         |
| FR07.13        | Offline pricing snapshots                                |
| FR07.14        | Server-side price revalidation                           |
| FR07.15        | Missing-rate and conflicting-rate detection              |
| FR07.16        | Transparent pricing breakdown                            |

The actual mass-versus-volume convention must be approved before production. Milk litres and kilograms must not be treated as physically identical without an explicitly approved business convention.

## **M08 — Farmer Payment Management**

**Purpose:** Manage transparent farmer settlements under centralized payment control.

| Requirement ID | Functional requirement                    |
| -------------- | ----------------------------------------- |
| FR08.01        | Settlements on the 3rd, 13th and 23rd     |
| FR08.02        | Automatic eligible collection calculation |
| FR08.03        | Outstanding farmer balances               |
| FR08.04        | Advances and deductions                   |
| FR08.05        | Configurable settlement cutoffs           |
| FR08.06        | Settlement preparation and verification   |
| FR08.07        | Independent first approval                |
| FR08.08        | Independent second payment authorization  |
| FR08.09        | Main Admin-only payment execution         |
| FR08.10        | Fresh MFA for sensitive payment actions   |
| FR08.11        | Bank, UPI and authorized cash payments    |
| FR08.12        | Payment provider reconciliation           |
| FR08.13        | Partial payment handling                  |
| FR08.14        | Failed and pending payment tracking       |
| FR08.15        | Farmer receipts and statements            |
| FR08.16        | Duplicate payment prevention              |
| FR08.17        | Balanced accounting integration           |
| FR08.18        | Financial reversal and adjustment history |

Every month

# **3**

Payment date

Every month

# **13**

Payment date

Every month

# **23**

Payment date

The approved T002-V3 payment authorization rules remain mandatory, including distinct preparer, first approver, second authorizer and executing Main Admin identities.

## **M09 — Inventory Management**

**Expanded scope:** Raw materials, dairy products, ingredients, packaging materials and operational supplies.

| Requirement ID | Functional requirement             |
| -------------- | ---------------------------------- |
| FR09.01        | Central and branch warehouses      |
| FR09.02        | Product and material master        |
| FR09.03        | Stock receipt and issue            |
| FR09.04        | Branch stock allocation            |
| FR09.05        | Stock transfer                     |
| FR09.06        | Batch and lot tracking             |
| FR09.07        | Manufacturing and expiry dates     |
| FR09.08        | FEFO stock allocation              |
| FR09.09        | Low-stock and expiry alerts        |
| FR09.10        | Damaged and spoiled stock tracking |
| FR09.11        | Stock adjustments and approvals    |
| FR09.12        | Physical stock reconciliation      |
| FR09.13        | Quarantined stock                  |
| FR09.14        | Inventory valuation                |
| FR09.15        | Returnable stock associations      |
| FR09.16        | Inventory movement history         |

Expired, rejected and quarantined stock must not be available for ordinary sales or production allocation.

## **M10 — Supplier Management**

**Purpose:** Manage suppliers and vendor relationships.

| Requirement ID | Functional requirement               |
| -------------- | ------------------------------------ |
| FR10.01        | Supplier registration                |
| FR10.02        | Supplier verification                |
| FR10.03        | Contact and banking information      |
| FR10.04        | Supplier product catalog             |
| FR10.05        | Supplier quotations                  |
| FR10.06        | Supplier purchase history            |
| FR10.07        | Supplier invoices                    |
| FR10.08        | Outstanding supplier balances        |
| FR10.09        | Supplier performance evaluation      |
| FR10.10        | Supplier activation and deactivation |

All supplier payments remain under Main Admin execution control.

## **M11 — Procurement Management**

**Purpose:** Manage the complete purchase lifecycle.

| Requirement ID | Functional requirement               |
| -------------- | ------------------------------------ |
| FR11.01        | Branch purchase requests             |
| FR11.02        | Purchase requisition approval        |
| FR11.03        | Supplier quotation comparison        |
| FR11.04        | Purchase order generation            |
| FR11.05        | Purchase order approval              |
| FR11.06        | Goods Receipt Note (GRN)             |
| FR11.07        | Received material quality inspection |
| FR11.08        | Partial deliveries                   |
| FR11.09        | Purchase invoice matching            |
| FR11.10        | Purchase returns                     |
| FR11.11        | Supplier payable generation          |
| FR11.12        | Main Admin-only supplier payments    |

## **M12 — Sales & Distribution**

**Expanded scope:** Wholesale, retail, distributor and household sales.

| Requirement ID | Functional requirement                 |
| -------------- | -------------------------------------- |
| FR12.01        | Sales order creation                   |
| FR12.02        | Product price lists                    |
| FR12.03        | Customer credit limits                 |
| FR12.04        | Distributor and retailer orders        |
| FR12.05        | Sales invoices                         |
| FR12.06        | Product batch allocation               |
| FR12.07        | FEFO-based dispatch                    |
| FR12.08        | Vehicle loading sheets                 |
| FR12.09        | Distribution route assignment          |
| FR12.10        | Delivery tracking                      |
| FR12.11        | Proof of delivery                      |
| FR12.12        | Sales returns                          |
| FR12.13        | Credit notes                           |
| FR12.14        | Customer refunds                       |
| FR12.15        | Discount and promotional configuration |
| FR12.16        | Sales performance reporting            |

## **M13 — Expense Management**

**Purpose:** Track all business and branch operational costs.

| Requirement ID | Functional requirement            |
| -------------- | --------------------------------- |
| FR13.01        | Expense categories                |
| FR13.02        | Branch expense submissions        |
| FR13.03        | Supporting receipts and documents |
| FR13.04        | Expense approval and rejection    |
| FR13.05        | Fuel and transportation expenses  |
| FR13.06        | Electricity and water expenses    |
| FR13.07        | Machinery maintenance expenses    |
| FR13.08        | Production and packaging expenses |
| FR13.09        | Administrative expenses           |
| FR13.10        | Cost centre associations          |
| FR13.11        | Expense payment status            |
| FR13.12        | Main Admin-only expense payments  |

Branch Managers may submit expenses but cannot approve their own submissions or execute outgoing payments.

## **M14 — Accounting & Finance**

**Purpose:** Maintain complete financial integrity through double-entry accounting.

| Requirement ID | Functional requirement                    |
| -------------- | ----------------------------------------- |
| FR14.01        | Chart of accounts                         |
| FR14.02        | Journal entries                           |
| FR14.03        | General ledger                            |
| FR14.04        | Accounts payable                          |
| FR14.05        | Accounts receivable                       |
| FR14.06        | Cash and bank accounts                    |
| FR14.07        | Trial balance                             |
| FR14.08        | Profit and loss statement                 |
| FR14.09        | Balance sheet                             |
| FR14.10        | Cash flow statement                       |
| FR14.11        | Bank reconciliation                       |
| FR14.12        | Branch-wise accounting                    |
| FR14.13        | Cost centre accounting                    |
| FR14.14        | Production cost calculation               |
| FR14.15        | Inventory valuation integration           |
| FR14.16        | Budget management                         |
| FR14.17        | Tax configuration and reporting           |
| FR14.18        | Financial period closing                  |
| FR14.19        | Financial reversal and adjustment entries |
| FR14.20        | Financial transaction audit trail         |

### **Illustrative accounting entries**

For a milk collection worth ₹392.50:

| Account            | Debit       | Credit      |
| ------------------ | ----------- | ----------- |
| Raw milk inventory | ₹392.50     | —           |
| Farmer payable     | —           | ₹392.50     |
| **Total**          | **₹392.50** | **₹392.50** |

When the payment is successfully verified:

| Account        | Debit       | Credit      |
| -------------- | ----------- | ----------- |
| Farmer payable | ₹392.50     | —           |
| Bank account   | —           | ₹392.50     |
| **Total**      | **₹392.50** | **₹392.50** |

These entries illustrate the accounting concept. The actual chart of accounts, recognition policy, inventory valuation method and tax treatment must be approved before production.

## **M15 — Employee Management**

| Requirement ID | Functional requirement                       |
| -------------- | -------------------------------------------- |
| FR15.01        | Employee registration and unique Employee ID |
| FR15.02        | Employee profile and documents               |
| FR15.03        | Predefined role assignment                   |
| FR15.04        | Branch and department assignment             |
| FR15.05        | Attendance                                   |
| FR15.06        | Shift scheduling                             |
| FR15.07        | Leave management                             |
| FR15.08        | Salary structure                             |
| FR15.09        | Payroll preparation                          |
| FR15.10        | Salary deductions                            |
| FR15.11        | Salary slips                                 |
| FR15.12        | Main Admin-only salary payments              |
| FR15.13        | Employee transfer and deactivation           |

## **M16 — Transport Management**

**Expanded scope:** Raw milk collection routes and finished product distribution routes.

| Requirement ID | Functional requirement         |
| -------------- | ------------------------------ |
| FR16.01        | Vehicle registration           |
| FR16.02        | Driver registration            |
| FR16.03        | Collection route configuration |
| FR16.04        | Delivery route configuration   |
| FR16.05        | Tanker and vehicle capacity    |
| FR16.06        | Milk dispatch records          |
| FR16.07        | Tanker loading records         |
| FR16.08        | Departure and arrival records  |
| FR16.09        | Quantity reconciliation        |
| FR16.10        | Transport temperature records  |
| FR16.11        | Fuel expenses                  |
| FR16.12        | Vehicle maintenance            |
| FR16.13        | Delivery confirmation          |
| FR16.14        | Route-wise profitability       |
| FR16.15        | Route optimization support     |

Route optimization can initially use manually configured routes. Automated optimization and live GPS integration can be implemented later.

## **M17 ? Reports & Analytics**

**Purpose:** Provide operational, management and financial reporting.

| Requirement ID | Report category | Required reports |
|---|---|---|
| FR17.01 | Farmer          | Farmer register, passbook, collection and payment statements |
| FR17.02 | Collection      | Daily, shift-wise, farmer-wise and branch-wise collection    |
| FR17.03 | Quality         | FAT/SNF averages, rejection and laboratory reports           |
| FR17.04 | Pricing         | Rate chart history and pricing breakdown                     |
| FR17.05 | Payments        | Settlement, outstanding and failed payment reports           |
| FR17.06 | Chilling        | BMC capacity, temperature and storage reports                |
| FR17.07 | Transport       | Route performance, dispatch and milk loss                    |
| FR17.08 | Inventory       | Stock, expiry, FEFO, valuation and movement                  |
| FR17.09 | Procurement     | Purchase orders, goods receipts and supplier outstanding     |
| FR17.10 | Production      | Batch, recipe, yield, wastage and cost reports               |
| FR17.11 | Packaging       | Material usage and packaging losses                          |
| FR17.12 | Cold chain      | Temperature excursion and spoilage reports                   |
| FR17.13 | Sales           | Product-wise, customer-wise and distributor-wise sales       |
| FR17.14 | Subscription    | Active, paused, skipped and delivered orders                 |
| FR17.15 | Employees       | Attendance, salary and payroll                               |
| FR17.16 | Accounting      | Ledger, trial balance, P&L, balance sheet and cash flow      |
| FR17.17 | Management      | Branch comparison, route profitability and cost centres      |
| FR17.18 | Security        | Login history, audit activity and backup history             |

| Requirement ID | Reporting capability |
|---|---|
| FR17.19        | Daily, monthly and yearly reporting periods |
| FR17.20        | Authorized PDF and Excel exports            |
| FR17.21        | Date range and branch filtering             |
| FR17.22        | Role-specific dashboards                    |

## **M18 — Notification Management**

| Requirement ID | Functional requirement                  |
| -------------- | --------------------------------------- |
| FR18.01        | In-app notifications                    |
| FR18.02        | Collection receipt notifications        |
| FR18.03        | Farmer payment notifications            |
| FR18.04        | Approval request notifications          |
| FR18.05        | Low-stock alerts                        |
| FR18.06        | Expiry alerts                           |
| FR18.07        | Quality rejection alerts                |
| FR18.08        | Batch quarantine and recall alerts      |
| FR18.09        | Cold chain temperature alerts           |
| FR18.10        | Equipment maintenance reminders         |
| FR18.11        | Subscription and delivery notifications |
| FR18.12        | Branch and organization announcements   |
| FR18.13        | Future SMS, email and push integration  |

External messaging charges and provider requirements must be considered separately.

## **M19 — Audit Logs**

| Requirement ID | Functional requirement                      |
| -------------- | ------------------------------------------- |
| FR19.01        | Record authenticated user identity          |
| FR19.02        | Record action and affected resource         |
| FR19.03        | Record date and time                        |
| FR19.04        | Record branch and device context            |
| FR19.05        | Preserve eligible before-and-after values   |
| FR19.06        | Record approvals and rejections             |
| FR19.07        | Record payment execution activity           |
| FR19.08        | Record pricing modifications                |
| FR19.09        | Record stock and production adjustments     |
| FR19.10        | Record backup and restoration               |
| FR19.11        | Record synchronization conflicts            |
| FR19.12        | Prevent application-user audit modification |
| FR19.13        | Authorized audit search and export          |

Passwords, authentication tokens and other secrets must never appear in audit records.

## **M20 — Backup & Restore**

**Retained scope:** Complete ERP recovery for Main Admin and branch-scoped recovery for Branch Managers.

| Requirement ID | Functional requirement                                 |
| -------------- | ------------------------------------------------------ |
| FR20.01        | Complete ERP backup                                    |
| FR20.02        | Individual branch backup                               |
| FR20.03        | Scheduled backups                                      |
| FR20.04        | Encrypted backup storage                               |
| FR20.05        | Backup integrity verification                          |
| FR20.06        | Backup history                                         |
| FR20.07        | Independent authorization for complete ERP restoration |
| FR20.08        | Own-branch restoration by Branch Manager               |
| FR20.09        | Fresh MFA for restoration                              |
| FR20.10        | Server-side restoration validation                     |
| FR20.11        | Duplicate prevention during restoration                |
| FR20.12        | Preservation of newer transactions                     |
| FR20.13        | Preservation of posted payments and accounting         |
| FR20.14        | Encrypted offline device backups                       |
| FR20.15        | Recovery testing                                       |
| FR20.16        | Configurable backup retention                          |

Branch backups must exclude central accounting, full bank details, Admin credentials and other branches' data. The approved T002-V3 restoration limitations are retained.

## **M21 — Milk Processing & Production**

**Expanded scope:** Complete dairy plant operation.

| Requirement ID | Functional requirement                  |
| -------------- | --------------------------------------- |
| FR21.01        | Raw milk reception                      |
| FR21.02        | Silo and tank registration              |
| FR21.03        | Silo capacity and current quantity      |
| FR21.04        | Raw milk batch allocation               |
| FR21.05        | Milk standardization records            |
| FR21.06        | Pasteurization records                  |
| FR21.07        | Homogenization records where applicable |
| FR21.08        | Production work orders                  |
| FR21.09        | Recipe and BOM integration              |
| FR21.10        | Production batch tracking               |
| FR21.11        | Actual production yield                 |
| FR21.12        | By-product tracking                     |
| FR21.13        | Production loss and wastage             |
| FR21.14        | In-process quality testing              |
| FR21.15        | Finished product inspection             |
| FR21.16        | Packaging integration                   |
| FR21.17        | Production cost calculation             |
| FR21.18        | Cleaning and sanitation records         |
| FR21.19        | Finished goods warehouse transfer       |
| FR21.20        | Production history and traceability     |

### **Configurable dairy product catalog**

Milk

Curd

Paneer

Ghee

Butter

Buttermilk

Flavoured milk

Ice cream

Cream

These are supported product examples. The actual products manufactured by the dairy remain configurable.

## **M22 — Customer Management**

| Requirement ID | Functional requirement                  |
| -------------- | --------------------------------------- |
| FR22.01        | Customer registration                   |
| FR22.02        | Retailer management                     |
| FR22.03        | Distributor management                  |
| FR22.04        | Wholesaler management                   |
| FR22.05        | Institutional customers                 |
| FR22.06        | Household customers                     |
| FR22.07        | Customer contact and delivery addresses |
| FR22.08        | Customer-specific price lists           |
| FR22.09        | Credit limits and outstanding balances  |
| FR22.10        | Customer order history                  |
| FR22.11        | Customer complaints                     |
| FR22.12        | Customer activation and deactivation    |

## **M23 — System Configuration**

| Requirement ID | Functional requirement               |
| -------------- | ------------------------------------ |
| FR23.01        | Dairy organization profile           |
| FR23.02        | Branch and facility settings         |
| FR23.03        | Operating shifts                     |
| FR23.04        | Units of measurement                 |
| FR23.05        | Currency and time zone               |
| FR23.06        | Language configuration               |
| FR23.07        | Farmer payment cycle                 |
| FR23.08        | Receipt and invoice numbering        |
| FR23.09        | Milk quality configuration           |
| FR23.10        | Pricing configuration                |
| FR23.11        | Device and equipment settings        |
| FR23.12        | Notification settings                |
| FR23.13        | Backup settings                      |
| FR23.14        | Financial year and reporting periods |
| FR23.15        | Feature availability configuration   |

# **6. Detailed functional requirements — Nine new industry modules**

These modules represent the major scope expansion introduced in T001-V2.

## **M24 — AMCS & Hardware Integration**

New module · Automated Milk Collection System

**Purpose:** Automatically capture milk measurements from compatible dairy equipment.

**Digital weighing scale**

Milk weight

**Milk analyzer**

FAT, SNF and quality

**Hardware integration service**

Read, validate and normalize device measurements

**Milk Collection & Pricing Engine**

**ERP records**

**Farmer receipt**

| Requirement ID | Functional requirement                  |
| -------------- | --------------------------------------- |
| FR24.01        | Register milk analyzers                 |
| FR24.02        | Register electronic weighing scales     |
| FR24.03        | Register receipt printers               |
| FR24.04        | Branch-wise device assignment           |
| FR24.05        | Compatible device protocol adapters     |
| FR24.06        | Automatic weight capture                |
| FR24.07        | Automatic FAT and SNF capture           |
| FR24.08        | Capture measurement units               |
| FR24.09        | Device connection status                |
| FR24.10        | Invalid reading detection               |
| FR24.11        | Device calibration history              |
| FR24.12        | Manual entry fallback                   |
| FR24.13        | Device reading audit history            |
| FR24.14        | Offline hardware collection support     |
| FR24.15        | Hardware communication failure handling |

**Implementation dependency:** Actual manufacturer, model, communication protocol and device access are required. We can develop a simulator and adapter interface before obtaining physical hardware, but cannot claim device compatibility until tested.

## **M25 — BMC & Chilling Centre Management**

New module · Raw milk cooling and storage

**Purpose:** Manage the cooling and temporary storage of milk before processing.

| Requirement ID | Functional requirement                          |
| -------------- | ----------------------------------------------- |
| FR25.01        | Chilling centre registration                    |
| FR25.02        | Bulk Milk Cooler registration                   |
| FR25.03        | Tank capacity configuration                     |
| FR25.04        | Milk intake from collection branches            |
| FR25.05        | Bulk milk batch creation                        |
| FR25.06        | Milk temperature monitoring                     |
| FR25.07        | Cooling start and completion records            |
| FR25.08        | Current stored milk quantity                    |
| FR25.09        | Cow and buffalo milk segregation where required |
| FR25.10        | Bulk milk quality testing                       |
| FR25.11        | Tanker loading and dispatch                     |
| FR25.12        | Milk quantity reconciliation                    |
| FR25.13        | Cooling failure alerts                          |
| FR25.14        | Tank cleaning and sanitation history            |
| FR25.15        | Chilling centre operational reports             |

### Static chilling centre example

| Facility | Tank capacity | Stored milk | Available capacity | Recorded temperature |
|---|---:|---:|---:|---:|
| BMC-001 | 5,000 L | 3,250 L | 1,750 L | 4.0 C |

Operational temperature limits require an approved dairy quality policy.

## **M26 — Batch Traceability & Recall**

New module · Critical food traceability

**Purpose:** Trace finished products back through production, storage, transport and contributing milk collections.

### **Forward and backward traceability**

Illustrative genealogy. Actual records must support multiple input batches, splitting, mixing, by-products and processing losses.

| Requirement ID | Functional requirement                              |
| -------------- | --------------------------------------------------- |
| FR26.01        | Unique identifiers for all milk and product batches |
| FR26.02        | Link farmer collections to bulk batches             |
| FR26.03        | Link bulk batches to chilling facilities            |
| FR26.04        | Link chilling batches to tanker loads               |
| FR26.05        | Link tanker loads to silo receipts                  |
| FR26.06        | Link silo inputs to production batches              |
| FR26.07        | Link production batches to packaged products        |
| FR26.08        | Link product batches to customer deliveries         |
| FR26.09        | Support batch splitting and merging                 |
| FR26.10        | Forward traceability                                |
| FR26.11        | Backward traceability                               |
| FR26.12        | Batch quarantine                                    |
| FR26.13        | Product recall initiation                           |
| FR26.14        | Affected inventory identification                   |
| FR26.15        | Affected customer identification                    |
| FR26.16        | Recall notifications                                |
| FR26.17        | Product recovery and disposal tracking              |
| FR26.18        | Recall closure and audit history                    |
| FR26.19        | Quantity and material reconciliation                |
| FR26.20        | Traceability report generation                      |

Traceability identifiers must be designed from the beginning of milk collection development. They cannot be safely postponed until the finished product modules are built.

## **M27 — Production Planning & BOM**

New module · Production recipes and resource planning

**Purpose:** Define how dairy products are manufactured and calculate their resource requirements.

| Requirement ID | Functional requirement           |
| -------------- | -------------------------------- |
| FR27.01        | Production recipe creation       |
| FR27.02        | Bill of Materials configuration  |
| FR27.03        | Recipe version management        |
| FR27.04        | Approved recipe activation       |
| FR27.05        | Ingredient quantity requirements |
| FR27.06        | Packaging material requirements  |
| FR27.07        | Expected production yield        |
| FR27.08        | Production planning by date      |
| FR27.09        | Material availability checking   |
| FR27.10        | Production capacity planning     |
| FR27.11        | Production work order generation |
| FR27.12        | Material reservation             |
| FR27.13        | Actual material consumption      |
| FR27.14        | Expected-versus-actual yield     |
| FR27.15        | By-product and wastage records   |
| FR27.16        | Product-wise production cost     |
| FR27.17        | Production variance reports      |

### Static material balance example

A hypothetical batch has 100 kg of inputs, 18 kg of finished product, 80 kg of by-products and 2 kg unaccounted for. The product yield is 18%. Production recipes require operational validation.

## **M28 — Cold Chain Management**

New module · Temperature-controlled storage and transportation

**Purpose:** Monitor storage and transport conditions for perishable dairy products.

| Requirement ID | Functional requirement                    |
| -------------- | ----------------------------------------- |
| FR28.01        | Cold storage facility registration        |
| FR28.02        | Refrigerated vehicle configuration        |
| FR28.03        | Temperature sensor registration           |
| FR28.04        | Manual temperature records                |
| FR28.05        | Automated sensor readings where supported |
| FR28.06        | Product-specific temperature policies     |
| FR28.07        | Temperature history                       |
| FR28.08        | Temperature excursion detection           |
| FR28.09        | Refrigeration failure alerts              |
| FR28.10        | Affected batch identification             |
| FR28.11        | Quarantine affected products              |
| FR28.12        | Cold storage capacity monitoring          |
| FR28.13        | Cold chain incident management            |
| FR28.14        | Authorized quality release                |
| FR28.15        | Cold chain performance reporting          |

### **Example cold storage temperature history**

TemperatureIllustrative upper threshold

3°C4°C5°C6°C7°C06:0008:0010:0012:0014:0016:0018:00

**Example temperature excursion**

The system would flag the affected storage period and associated batches for quality review.

Synthetic readings and illustrative threshold only. Actual limits must be approved for each product and process.

## **M29 — Asset & Equipment Maintenance**

New module · Machinery and returnable assets

**Purpose:** Maintain all dairy equipment, reusable containers and physical operational assets.

| Requirement ID | Functional requirement                 |
| -------------- | -------------------------------------- |
| FR29.01        | Asset registration and unique Asset ID |
| FR29.02        | Machinery categories                   |
| FR29.03        | Equipment location                     |
| FR29.04        | Purchase and warranty information      |
| FR29.05        | Equipment condition                    |
| FR29.06        | Preventive maintenance scheduling      |
| FR29.07        | Breakdown reports                      |
| FR29.08        | Maintenance work orders                |
| FR29.09        | Maintenance costs                      |
| FR29.10        | Spare parts tracking                   |
| FR29.11        | Equipment downtime                     |
| FR29.12        | Calibration scheduling                 |
| FR29.13        | Calibration certificates               |
| FR29.14        | Milk can tracking                      |
| FR29.15        | Milk crate tracking                    |
| FR29.16        | Returnable asset issuance              |
| FR29.17        | Returnable asset return and loss       |
| FR29.18        | Asset transfer                         |
| FR29.19        | Asset retirement and disposal          |
| FR29.20        | Asset maintenance reports              |

### **Asset categories**

| Category                  | Examples                                                      |
| ------------------------- | ------------------------------------------------------------- |
| Milk collection equipment | Analyzers, weighing scales, printers                          |
| Chilling equipment        | Bulk milk coolers, refrigeration equipment                    |
| Processing equipment      | Silos, pasteurizers, processing machinery                     |
| Packaging equipment       | Filling and sealing machines                                  |
| Transport assets          | Tankers and delivery vehicles                                 |
| Returnable assets         | Milk cans, crates and reusable containers                     |
| IT assets                 | Computers, authorized branch devices and networking equipment |

## **M30 — Packaging Management**

New module · Finished product packaging operations

**Purpose:** Track packaging materials, packaged product batches and packaging line performance.

| Requirement ID | Functional requirement             |
| -------------- | ---------------------------------- |
| FR30.01        | Packaging material catalog         |
| FR30.02        | Packaging size configuration       |
| FR30.03        | Packaging work orders              |
| FR30.04        | Packaging line assignment          |
| FR30.05        | Production batch association       |
| FR30.06        | Packaging material issue           |
| FR30.07        | Actual packaging consumption       |
| FR30.08        | Packaging output quantity          |
| FR30.09        | Packaging rejection and wastage    |
| FR30.10        | Finished product batch IDs         |
| FR30.11        | Manufacturing and expiry dates     |
| FR30.12        | Product label information          |
| FR30.13        | Barcode and QR code support        |
| FR30.14        | Packaging quality inspection       |
| FR30.15        | Finished goods stock transfer      |
| FR30.16        | Packaging cost calculation         |
| FR30.17        | Packaging line performance reports |

Actual product labels must be reviewed against applicable requirements before commercial use.

## **M31 — Distributor & Retailer Portal**

New module · B2B customer operations

**Purpose:** Allow approved distributors and retailers to interact with the dairy through restricted self-service functionality.

### **Proposed distributor portal**

Dashboard

Product Catalog

Place Order

Order History

Deliveries

Invoices

Outstanding

Returns

Support

| Requirement ID | Functional requirement            |
| -------------- | --------------------------------- |
| FR31.01        | Distributor account management    |
| FR31.02        | Retailer account management       |
| FR31.03        | Customer-specific product catalog |
| FR31.04        | Authorized price list viewing     |
| FR31.05        | Order placement                   |
| FR31.06        | Daily product indents             |
| FR31.07        | Order confirmation                |
| FR31.08        | Delivery schedule                 |
| FR31.09        | Order status                      |
| FR31.10        | Invoice downloading               |
| FR31.11        | Outstanding balance viewing       |
| FR31.12        | Credit limit visibility           |
| FR31.13        | Return requests                   |
| FR31.14        | Complaint submissions             |
| FR31.15        | Payment receipt viewing           |
| FR31.16        | Own-record access restrictions    |

This is an additional planned portal. Distributor and retailer login roles must be approved through T002-V4 before enabling their access.

## **M32 — Subscription & Home Delivery**

New module · B2C milk subscriptions

**Purpose:** Manage recurring dairy product deliveries to individual households.

| Requirement ID | Functional requirement            |
| -------------- | --------------------------------- |
| FR32.01        | Household customer accounts       |
| FR32.02        | Daily milk subscriptions          |
| FR32.03        | Product and quantity selection    |
| FR32.04        | Morning and evening delivery      |
| FR32.05        | Subscription start and end dates  |
| FR32.06        | Pause subscription                |
| FR32.07        | Skip individual deliveries        |
| FR32.08        | Resume subscription               |
| FR32.09        | Change future delivery quantities |
| FR32.10        | Delivery address management       |
| FR32.11        | Recurring order generation        |
| FR32.12        | Delivery route allocation         |
| FR32.13        | Daily delivery task list          |
| FR32.14        | Proof of delivery                 |
| FR32.15        | Missed delivery handling          |
| FR32.16        | Subscription billing              |
| FR32.17        | Customer credit or wallet ledger  |
| FR32.18        | Customer refund requests          |
| FR32.19        | Customer notifications            |
| FR32.20        | Subscription and delivery reports |

### Static subscription example

A household scheduled for 1 litre per day at INR 55 per litre has a weekly estimate of 7 litres and INR 385.00. Billing uses confirmed deliveries and applicable adjustments. Enable the customer and delivery interfaces in their implementation phases under T002 V4.

# **7. Master portal architecture**

The project retains three approved primary portals and introduces two planned business portals.

**Central Dairy ERP Backend**

Common APIs, PostgreSQL and authorization engine

Admin Portal

Approved

Branch Portal

Approved

Farmer Portal

Approved

Distributor & Retailer Portal

Planned

Household Customer Portal

Planned

Restricted staff interfaces remain supported. Additional portal authentication and role assignments require T002-V4 approval.

## **Portal functionality comparison**

| Functionality           | Admin                   | Branch                  | Farmer         |
| ----------------------- | ----------------------- | ----------------------- | -------------- |
| Organization management | Yes                     | No                      | No             |
| Create branches         | Yes                     | No                      | No             |
| Register farmers        | All branches            | Own branch              | No             |
| Milk collection         | All authorized branches | Own branch              | View own       |
| Quality testing         | Authorized              | Own branch              | View own       |
| Change milk rates       | Controlled              | No                      | No             |
| Farmer settlements      | Authorized              | View status             | View own       |
| Execute payments        | Admin only              | No                      | No             |
| AMCS devices            | Organization            | Own branch devices\*    | No             |
| Chilling centre         | Organization            | Assigned facility\*     | No             |
| Inventory               | Organization            | Own branch              | No             |
| Production              | Authorized              | No by default           | No             |
| Cold chain              | Organization            | Assigned facility\*     | No             |
| Packaging               | Authorized              | No by default           | No             |
| Maintenance             | Organization            | Own facility requests\* | No             |
| Accounting              | Authorized              | No                      | No             |
| Backup                  | Entire ERP              | Own branch              | No             |
| Restoration             | Controlled              | Own eligible data       | No             |
| Reports                 | Organization            | Own branch              | Own statements |

\*New module access is proposed and must be confirmed in T002-V4.

# **8. Expanded business rules**

All original T001 business rules, T001-A pricing controls and T002-V3 security rules remain part of the requirements baseline.

The following additional business rules are proposed for the expanded industry modules.

| ID   | Business rule                                                                                  |
| ---- | ---------------------------------------------------------------------------------------------- |
| BR21 | Every milk collection must be traceable to its contributing farmer.                            |
| BR22 | Automatically captured equipment readings must preserve device identity and measurement units. |
| BR23 | Manual measurements must be distinguishable from automated readings.                           |
| BR24 | Uncalibrated or invalid equipment readings require controlled handling.                        |
| BR25 | Milk storage must not exceed configured equipment capacity.                                    |
| BR26 | Every milk batch must preserve its contributing source records.                                |
| BR27 | Batch mixing and splitting must preserve traceability.                                         |
| BR28 | Milk transport quantities must be reconciled against dispatch and receipt.                     |
| BR29 | Quality-failed batches must be quarantined according to approved rules.                        |
| BR30 | Quarantined batches cannot be used in normal production or sales.                              |
| BR31 | Finished products require applicable quality release before dispatch.                          |
| BR32 | Production must use an approved recipe version.                                                |
| BR33 | Historical recipe versions must remain available.                                              |
| BR34 | Production inputs, outputs and by-products must be recorded.                                   |
| BR35 | Unexplained production quantity differences must be reviewed.                                  |
| BR36 | Packaging must reference an identifiable production batch.                                     |
| BR37 | Expired products cannot be sold through normal operations.                                     |
| BR38 | FEFO allocation must consider only eligible stock.                                             |
| BR39 | Temperature excursions must identify potentially affected batches.                             |
| BR40 | Recall operations must preserve affected stock and customer records.                           |
| BR41 | Returnable asset issues and returns must be recorded.                                          |
| BR42 | Critical stock adjustments require controlled authorization.                                   |
| BR43 | Supplier invoices must be reconciled against applicable purchase and receipt records.          |
| BR44 | Customer credit limits must be enforced under approved business rules.                         |
| BR45 | Subscription order generation must prevent duplicate delivery orders.                          |
| BR46 | Paused and skipped subscriptions must not generate unauthorized deliveries.                    |
| BR47 | Customer billing must reflect confirmed deliveries and authorized adjustments.                 |
| BR48 | Customer refunds must be executed by Main Admin only.                                          |
| BR49 | Posted accounting transactions must have equal debit and credit totals.                        |
| BR50 | Payment retries must not duplicate payments or accounting entries.                             |
| BR51 | Financial period closing must prevent unauthorized retrospective changes.                      |
| BR52 | Stock, milk and financial quantities must use defined units and precision.                     |
| BR53 | All new modules must follow existing branch isolation and RBAC rules.                          |
| BR54 | External integrations must not bypass backend validation.                                      |
| BR55 | Critical processing, inventory and financial records must retain audit history.                |
| BR56 | Product recalls cannot be closed without required reconciliation and authorization.            |
| BR57 | Restoring backups must preserve traceability and posted transactions.                          |
| BR58 | Privileged operations must follow the approved MFA policy.                                     |
| BR59 | All outgoing business payments remain Main Admin-only.                                         |
| BR60 | Any transaction changes affecting approval must invalidate previous authorization.             |

These 40 additional business rules supplement the 20 original T001 rules. They do not replace the separately maintained security and pricing rules.

# **9. Offline and online operation requirements**

Offline operation is a major requirement of our project because milk collection cannot stop whenever internet connectivity fails.

| Operation                           | Offline                   | Online                |
| ----------------------------------- | ------------------------- | --------------------- |
| Previously authorized device access | Limited                   | Yes                   |
| Farmer lookup                       | Cached records            | Yes                   |
| Farmer registration                 | Draft only                | Complete registration |
| Final Farmer ID generation          | No                        | Yes                   |
| Farmer activation                   | No                        | Yes                   |
| Milk collection                     | Yes                       | Yes                   |
| FAT/SNF measurements                | Yes                       | Yes                   |
| Compatible AMCS reading capture     | Yes                       | Yes                   |
| Milk price calculation              | Provisional               | Authoritative         |
| Collection receipt                  | Provisional               | Final                 |
| Chilling temperature recording      | Proposed                  | Yes                   |
| Milk dispatch data capture          | Proposed                  | Yes                   |
| Branch inventory data capture       | Limited drafts            | Yes                   |
| Production planning                 | No by default             | Yes                   |
| Product batch release               | No                        | Yes                   |
| Milk rate modification              | No                        | Authorized            |
| Payment approval                    | No                        | Authorized            |
| Payment execution                   | No                        | Admin only            |
| Accounting posting                  | No                        | Authorized            |
| Local branch backup                 | Encrypted cache and queue | Yes                   |
| Central branch restoration          | No                        | Authorized            |
| Complete ERP restoration            | No                        | Admin, controlled     |
| Role assignment                     | No                        | Authorized            |

### **Synchronization architecture**

**Branch application**

Online and offline operational data capture

**Protected local storage**

Authorized cache, unique operation IDs and pending queue

### **Synchronization engine**

User authorization

Branch validation

Duplicate detection

Rate validation

Record version check

Transaction integrity

**Accepted**

Central database

**Conflict**

Reconciliation queue

An offline device cannot immediately learn that its permissions have been revoked. Time-limited device grants and server-side revalidation remain necessary.

# **10. Non-functional requirements**

## **10.1 Performance and scalability**

The following engineering targets require benchmarking.

The following are proposed initial engineering targets, not measured performance results.

| Requirement             | Proposed target                                     |
| ----------------------- | --------------------------------------------------- |
| Routine API response    | p95 below 500 ms under agreed test load             |
| Pricing calculation     | Low-latency deterministic calculation               |
| Farmer capacity         | Initial test target of 10,000 farmer records        |
| Branch capacity         | Initial test target of 50 branches                  |
| Concurrent users        | Initial test target of 100 active users             |
| Data storage            | Expandable without changing core business logic     |
| Reports                 | Pagination and background processing where required |
| Development environment | Suitable for an 8 GB RAM laptop                     |

These targets must be benchmarked and revised based on actual business requirements and deployment hardware.

## **10.2 Security requirements**

| Security area       | Requirement                                         |
| ------------------- | --------------------------------------------------- |
| Authentication      | Secure JWT-based authentication                     |
| Authorization       | Backend-enforced RBAC                               |
| Privileged accounts | Mandatory MFA                                       |
| Farmer data         | Personal-record isolation                           |
| Branch data         | Branch-level isolation                              |
| Sensitive fields    | Masking and restricted access                       |
| Passwords           | Secure hashing                                      |
| Network             | HTTPS in production                                 |
| Sessions            | Revocable access                                    |
| Payments            | Independent approval and dual authorization         |
| Audit               | Append-only application behavior                    |
| Backups             | Encryption and integrity validation                 |
| Offline devices     | Registered and time-limited authorization           |
| Database            | Transactional integrity and constraints             |
| External devices    | Validated inputs and authorized assignment          |
| Security testing    | Authentication, authorization and integration tests |

## **10.3 Reliability and recovery**

The proposed system must support safe recovery from application crashes, network interruptions, duplicate synchronization, failed payments, device disconnection and database recovery events.

Backup retention, recovery time objective (RTO) and recovery point objective (RPO) must be established using actual dairy operating requirements.

## **10.4 Usability and localization**

| Requirement          | Description                                 |
| -------------------- | ------------------------------------------- |
| Responsive UI        | Desktop, tablet and mobile                  |
| English              | Supported                                   |
| Marathi              | Supported                                   |
| Kannada              | Supported                                   |
| Collection interface | Fast keyboard-friendly entry                |
| Farmer interface     | Simple personal dashboard                   |
| Offline indicators   | Clear connection and synchronization status |
| Accessibility        | Accessible controls, labels and navigation  |
| Error handling       | Clear user-facing validation messages       |
| Printing             | Collection receipts, statements and reports |
| Consistency          | Common design system across portals         |

# **11. Proposed technology architecture**

We will retain the backend-first, database-first development strategy.

**Web frontend**

React + TypeScript

**Future mobile apps**

Common backend APIs

HTTPS / REST API

### **Python Flask — Modular Monolith**

Authentication & RBAC

Milk procurement

Quality & pricing

Inventory & logistics

Production & traceability

Sales & subscriptions

Accounting & payments

Reports & administration

SQLAlchemy ORM

**PostgreSQL Database**

Authoritative ERP data and financial transactions

Hardware adapters

Offline synchronization

Protected file storage

Background jobs

| Layer                  | Proposed technology                         |
| ---------------------- | ------------------------------------------- |
| Frontend               | React + TypeScript                          |
| Build tool             | Vite                                        |
| Styling                | Tailwind CSS                                |
| Backend                | Python Flask                                |
| Database               | PostgreSQL                                  |
| ORM                    | SQLAlchemy                                  |
| Database migration     | Alembic                                     |
| Authentication         | JWT                                         |
| Authorization          | RBAC                                        |
| Offline storage        | IndexedDB, subject to local security design |
| Offline frontend       | Progressive Web App capabilities            |
| API documentation      | OpenAPI                                     |
| Backend testing        | Pytest                                      |
| API testing            | Postman                                     |
| Version control        | Git and GitHub                              |
| IDE                    | VS Code                                     |
| Hardware communication | Device-specific adapters                    |

The final architecture will be established during T004. We should avoid heavy microservice infrastructure during initial development.

# **12. Preliminary database domains**

This is not the final database schema. It identifies the major data entities and relationships required for all 32 modules.

### **Preliminary database domains by module**

Production

Candidate entities within Production

Silos

Recipes

BOM items

Production plans

Work orders

Production batches

Batch inputs

Batch outputs

By-products

Entities do not necessarily correspond one-to-one with physical database tables. Final normalization, relationships and constraints belong to T005 and T006.

The database must support batch genealogy, financial transactions, offline synchronization and branch security from its earliest design.

# **13. External integration requirements**

| Integration          | Purpose                       | Dependency                       |
| -------------------- | ----------------------------- | -------------------------------- |
| Milk analyzer        | FAT and SNF readings          | Actual device model and protocol |
| Electronic scale     | Milk weight                   | Compatible interface             |
| Receipt printer      | Collection receipts           | Printer and driver access        |
| Barcode printer      | Product batch labels          | Compatible printer               |
| Barcode scanner      | Inventory and dispatch        | Device compatibility             |
| Temperature sensor   | BMC and cold chain monitoring | Sensor and gateway access        |
| Bank integration     | Central payment execution     | Supported banking API            |
| UPI/payment provider | Verified payments             | Provider account and credentials |
| SMS                  | Farmer notifications          | Messaging provider               |
| Email                | Statements and alerts         | Email service                    |
| GPS                  | Transport location tracking   | Compatible tracking system       |
| Mobile application   | Farmer and customer services  | Future development               |
| Statutory reporting  | Tax and compliance records    | Applicable requirements          |

Software interfaces and simulated integrations can be developed using free tools. Physical hardware, banking services, hosting and external communications may introduce real costs.

# **14. Expanded security policy**

T001-V2 retains all 46 approved T002-V3 security business rules.

The new modules will additionally require authorization for sensitive actions such as:

| Module | Sensitive operation                                           |
| ------ | ------------------------------------------------------------- |
| M24    | Register device, change device settings and override readings |
| M25    | Modify chilling records and approve quantity differences      |
| M26    | Initiate recall, release quarantined stock and close recall   |
| M27    | Approve recipes and production plans                          |
| M28    | Resolve temperature incidents and release affected batches    |
| M29    | Approve asset disposal and maintenance expenditure            |
| M30    | Finalize packaging batches and adjust material consumption    |
| M31    | Activate customer accounts and modify credit limits           |
| M32    | Adjust customer balances and authorize refunds                |

No permission to execute outgoing payments will be granted to these modules' operational users. Payment execution remains exclusively with Main Admin.

The 12 approved roles yield 384 role-module combinations across 32 modules. The [approved V4 matrix](T002_Permission_Matrix_V4.csv) includes 672 combinations across 21 roles, subject to action-level, field-level and record-level authorization.

# **15. New functional acceptance tests**

These are additional planned acceptance tests for the expanded functionality. The original pricing tests and 54 authorization test cases remain applicable.

| Test ID | Scenario                                                 | Expected result                             |
| ------- | -------------------------------------------------------- | ------------------------------------------- |
| IT001   | Compatible scale provides a valid weight                 | Measurement captured                        |
| IT002   | Analyzer provides FAT and SNF                            | Readings recorded against collection        |
| IT003   | Device disconnects                                       | Manual fallback available                   |
| IT004   | Unauthorized device submits readings                     | Rejected                                    |
| IT005   | Invalid equipment measurement                            | Validation failure                          |
| IT006   | BMC intake exceeds available capacity                    | Blocked or controlled exception             |
| IT007   | Chilling temperature exceeds configured limit            | Quality alert generated                     |
| IT008   | Tanker dispatch quantity differs from receipt            | Reconciliation required                     |
| IT009   | Milk batches are combined                                | All source relationships retained           |
| IT010   | Production uses multiple source batches                  | Full batch genealogy preserved              |
| IT011   | Finished batch is traced backward                        | Contributing records identified             |
| IT012   | Source milk batch is recalled                            | Affected products and deliveries identified |
| IT013   | Quarantined batch is allocated for sale                  | Blocked                                     |
| IT014   | Recipe version is updated                                | Historical version preserved                |
| IT015   | Production input is unavailable                          | Work order allocation blocked               |
| IT016   | Actual production yield differs from expected            | Variance recorded                           |
| IT017   | Expired stock is selected for dispatch                   | Blocked                                     |
| IT018   | Several eligible batches are available                   | Earliest expiry suggested                   |
| IT019   | Temperature excursion affects stored products            | Associated batches flagged                  |
| IT020   | Returnable milk crate is issued                          | Asset movement recorded                     |
| IT021   | Equipment maintenance becomes due                        | Reminder generated                          |
| IT022   | Packaging materials are consumed                         | Inventory updated correctly                 |
| IT023   | Finished packaging batch is created                      | Product genealogy retained                  |
| IT024   | Distributor requests another customer's invoice          | Access denied                               |
| IT025   | Customer exceeds authorized credit limit                 | Controlled denial or approval request       |
| IT026   | Subscription is paused                                   | Future recurring orders suppressed          |
| IT027   | Customer skips a scheduled delivery                      | Delivery excluded                           |
| IT028   | Subscription generation runs twice                       | Duplicate orders prevented                  |
| IT029   | Delivery is confirmed                                    | Billing follows approved delivery rules     |
| IT030   | Branch Manager attempts customer refund                  | Access denied                               |
| IT031   | Payment confirmation is repeated                         | No duplicate financial posting              |
| IT032   | Unbalanced journal entry is submitted                    | Rejected                                    |
| IT033   | Offline transaction is synchronized twice                | One accepted transaction                    |
| IT034   | Branch backup includes another branch's data             | Rejected                                    |
| IT035   | Restoration attempts to overwrite completed transactions | Protected transactions preserved            |
| IT036   | Recall closes without required reconciliation            | Blocked                                     |

These 36 industry-level test scenarios are proposed additions, not completed test results.

# **16. Revised development roadmap**

We will not attempt to build all 32 modules simultaneously. The complete project will be developed in structured phases.

1

**Foundation & Architecture**

Foundation for all modules

Requirements, permissions, workflows, ER diagrams, database schema and development environment.

2

**Core Milk Collection ERP**

M01–M08

Authentication, users, branches, farmers, collection, quality, pricing and farmer settlements.

3

**Procurement & Milk Logistics**

M09, M10, M11, M16, M24, M25

Inventory, suppliers, procurement, transport, hardware and chilling centres.

4

**Production & Traceability**

M21, M26, M27, M30

Milk processing, batch genealogy, recipe management, BOM and packaging.

5

**Cold Chain & Assets**

M28, M29

Cold storage, temperature monitoring, machinery and returnable assets.

6

**Sales & Customer Platforms**

M12, M22, M31, M32

Sales, distribution, customer management, distributor portal and subscriptions.

7

**Finance, HR & System Completion**

M13, M14, M15, M17, M18, M19, M20, M23

Advanced accounting, expenses, employees, reporting, notifications, audit management, backups and settings.

8

**Production Readiness**

All 32 modules

Integration testing, security testing, physical equipment validation, recovery testing and deployment.

**Important sequencing rule:** Basic audit logging, configuration, backup, double-entry posting integrity, offline synchronization and batch traceability identifiers must be available in the core release. Their complete management interfaces may be developed later.

## **17. Definition of completion for every module**

A module will be considered complete only when its requirements, backend functionality, database operations, permissions, frontend integration and tests are complete.

### **Reusable module completion checklist**

0/14

Functional requirements documented

Database tables and relationships implemented

Database constraints and migrations tested

Backend APIs implemented

Business rules validated

Role and branch permissions enforced

API tests passed

Security tests passed

Frontend pages implemented

Frontend and backend integrated

Error and offline behavior tested where applicable

Audit logging implemented

Documentation updated

Changes committed and backed up in GitHub

Apply the checklist when reviewing each module for completion.

# **18. Project documentation structure**

We will maintain versioned requirements and implementation documents inside the project repository.

```
Shree-Milk-Bank/
│
├── docs/
│   ├── requirements/
│   │   ├── T001_SRS.md
│   │   ├── T001_SRS_V2.md
│   │   ├── T001A_Milk_Pricing_Specification.md
│   │   ├── T001R01_Industry_Gap_Analysis.md
│   │   ├── T002_Roles_and_Permissions.md
│   │   ├── T002_Roles_and_Permissions_V4.md
│   │   ├── T002_Permission_Matrix.csv
│   │   ├── T002_Security_Business_Rules.md
│   │   └── references/
│   │
│   ├── workflows/
│   │   ├── milk_collection/
│   │   ├── quality_control/
│   │   ├── payments/
│   │   ├── production/
│   │   ├── inventory/
│   │   └── distribution/
│   │
│   ├── architecture/
│   ├── database/
│   ├── api/
│   ├── integrations/
│   ├── security/
│   ├── testing/
│   ├── deployment/
│   └── task-reports/
│
├── backend/
├── frontend/
├── scripts/
├── tests/
├── .gitignore
├── .env.example
└── README.md
```

The actual folder structure will be finalized and created during T007.

# **19. Pending business requirements and implementation blockers**

Before we implement the corresponding modules, the following information must be collected.

| ID  | Pending information                           | Required module |
| --- | --------------------------------------------- | --------------- |
| P01 | Actual cow and buffalo FAT/SNF rate charts    | M07             |
| P02 | Approved pricing measurement convention       | M05, M07        |
| P03 | Quality acceptance and rejection limits       | M06             |
| P04 | Actual laboratory test procedures             | M06             |
| P05 | Farmer payment cutoff and carry-forward rules | M08             |
| P06 | Advances, deductions and rounding rules       | M08             |
| P07 | Milk analyzer models and protocols            | M24             |
| P08 | Weighing scale models and protocols           | M24             |
| P09 | BMC capacities and cooling policies           | M25             |
| P10 | Milk tanker capacities and collection routes  | M16, M25        |
| P11 | Dairy products manufactured                   | M21             |
| P12 | Approved production recipes and yields        | M27             |
| P13 | Packaging materials and product sizes         | M30             |
| P14 | Product-specific shelf-life requirements      | M09, M30        |
| P15 | Cold chain temperature limits                 | M28             |
| P16 | Machinery and equipment inventory             | M29             |
| P17 | Distributor and retailer business rules       | M31             |
| P18 | Home delivery and subscription rules          | M32             |
| P19 | Tax and statutory accounting requirements     | M14             |
| P20 | Banking/payment provider selection            | M08, M14        |
| P21 | Additional predefined user roles              | T002-V4         |
| P22 | Backup retention and recovery targets         | M20             |
| P23 | First-login security integration              | M01             |
| P24 | Actual staffing for independent approvals     | T002            |
| P25 | Food safety, recall and labeling compliance   | M06, M26, M30   |

These blockers do not prevent system planning and database design. They do prevent us from claiming the respective functionality is ready for real-world dairy operations.

# **20. T001-V2 final scope summary**

## **Expanded ERP requirement baseline**

Total ERP modules

# **32**

Functional requirement entries

# **510**

General business rules

# **60**

Retained security rules

# **46**

Retained authorization tests

# **54**

New industry test scenarios

# **36**

Approved user roles

# **12**

Approved + planned business portals

# **5**

The 510 entries have unique functional requirement IDs, including the M02 and M17 requirements, the explicit reporting capabilities and controlled collection cancellation. The 60 general business rules comprise 20 original T001 rules and 40 supplementary rules.

## 21. Final approval

The [T001 V2 approval record](T001_V2_Final_Approval.md) records AP01 through AP10 and the review corrections. Expanded roles and portal access are approved in T002 V4.

# **22. Updated project master tracker**

**T001**

Original Software Requirements Specification

Finalized

**T001-A**

Milk Pricing Reference Specification

Reference defined

**T001-R01**

Industry Requirement Gap Analysis

Completed

**T002-V3**

User Roles and Permissions

Finalized

**T001-V2**

Expanded 32-module SRS

Finalized

**T002-V4**

Expanded Module Authorization

Finalized

**T003**

Complete Business Workflows

Pending

**T004**

System Architecture

Pending

**T005**

Database ER Diagram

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

## **Final assessment**

With this expanded specification, Shree Milk Bank is now designed to cover the entire dairy supply chain rather than only farmer registration and milk collection.

**Limitations and decisions requiring verification:** The new functional requirements, 40 supplementary business rules, 36 industry acceptance scenarios, performance targets and phased development strategy are proposed specifications. Actual hardware compatibility, production recipes, statutory compliance, tax treatment and operational quality thresholds have not been independently verified. This revision records requirements for future implementation and validation.

The existing T001-A pricing reference and T002-V3 authorization controls are retained. First-login security remains a documented production-release blocker, and the expanded portal permissions require separate approval.

**Next task: T002-V4 — Authorization and Permission Matrix for the nine additional ERP modules.** We will extend the existing authorization model without unnecessarily reopening the decisions already finalized in T002-V3.
