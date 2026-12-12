# T003 Complete Business Workflows

**Version:** 1.0

**Status:** Finalized on 10 December 2026.

**Dependencies:** [T001 V2 SRS](../requirements/T001_SRS_V2.md), T001-A pricing reference, and [T002 V4 approval](../requirements/T002_V4_Final_Approval.md).

## **4. Objectives of T003**

T001 defines what our ERP must contain. T002 defines who can access each functionality. T003 defines exactly how those functionalities work together.

For every business workflow, we will establish the responsible users, inputs, processing steps, authorization checkpoints, transaction states, outputs, exception handling and connections to other modules.

This will provide the foundation for T004 system architecture, T005 entity relationship diagrams and T006 database schema design.

## **5. Master dairy business workflow**

M03, M04

**1. Farmer registration**

Create verified farmer account and assign collection branch.

M05, M06, M24

**2. Daily milk collection**

Capture quantity, FAT, SNF and equipment readings.

M07

**3. Milk pricing**

Apply approved rate version and generate receipt.

M05, M26

**4. Bulk milk collection**

Pool accepted milk and preserve source records.

M25

**5. Chilling centre**

Record intake, cooling, quality and stored quantity.

M16

**6. Transportation**

Load tanker, dispatch and reconcile dairy reception.

M06, M26

**7. Central laboratory**

Inspect incoming milk and release or quarantine batches.

M21

**8. Raw milk storage**

Assign eligible milk batches to silos.

M27

**9. Production planning**

Approve recipe, BOM and material requirements.

M21

**10. Dairy manufacturing**

Process milk, record yield, by-products and wastage.

M30

**11. Packaging**

Package finished products, generate batch labels and quality release.

M09, M28

**12. Warehouse and cold chain**

Store released products with expiry and temperature monitoring.

M12, M22, M31

**13. Sales and distribution**

Process orders, allocate stock and dispatch products.

M32

**14. Household delivery**

Generate subscription orders and confirm deliveries.

**Cross-functional operations**

Payments

Accounting

Security

Audit

Maintenance

Employees

Backup

Analytics

Financial accounting, audit logging, quality control and authorization apply throughout this lifecycle rather than only after sales.

# **6. Business Workflow Catalogue**

All 32 modules will have a corresponding primary workflow identifier. Additional sub-workflows can be introduced without changing these identifiers.

The [workflow catalog](T003_Workflow_Catalog.csv) maps each primary workflow to its module.

# **7. Administration and authentication workflows**

## **WF01 — Authentication & Security**

**Module:** M01\
**Actors:** All authorized users

Open applicable ERP portal

Enter login ID and password

Validate account, credentials and status

Complete MFA where required

Load predefined role and assigned scopes

Generate authenticated session

Redirect to authorized dashboard

| Account        | Login ID          | Initial credential          |
| -------------- | ----------------- | --------------------------- |
| Main Admin     | Admin ID          | Secure password             |
| Branch Manager | Branch ID         | Manager's registered phone  |
| Farmer         | Farmer ID         | Farmer's registered phone   |
| Employee       | Assigned login ID | Secure credential           |
| Distributor    | Distributor ID    | Secure generated credential |
| Retailer       | Retailer ID       | Secure generated credential |
| Customer       | Customer ID       | Secure generated credential |

**Exceptions:** Invalid credentials, locked account, revoked session, missing MFA, disabled account and unauthorized portal access must be rejected.

**Output:** Authenticated session with backend-enforced permissions.

First-login phone-possession verification and mandatory password replacement remain deferred for Farmer and Branch Manager accounts, but must be resolved before production release.

## **WF02 — User & Role Management**

| Stage                    | Processing                                                            |
| ------------------------ | --------------------------------------------------------------------- |
| 1. Account creation      | Authorized Admin creates account                                      |
| 2. Role assignment       | Select one of the 21 predefined roles                                 |
| 3. Scope assignment      | Assign branch, department, facility or other permitted resource scope |
| 4. Permission validation | Check role and action-level grants                                    |
| 5. MFA configuration     | Required for privileged accounts                                      |
| 6. Activation            | Complete applicable account verification                              |
| 7. Session management    | Enable authenticated access                                           |
| 8. Audit                 | Record account and permission changes                                 |

**Business controls:** No custom roles, multiple employee roles or unauthorized privilege escalation. Role changes and account deactivation must invalidate affected access.

## **WF03 — Branch Management**

1

Main Admin creates new branch

2

Enter branch details and operating shifts

3

Generate unique Branch ID

4

Assign current Branch Manager

5

Configure facilities, routes and authorized devices

6

Create branch login account

7

Activate branch

8

Branch Manager accesses own-branch dashboard

| Information     | Required data                                 |
| --------------- | --------------------------------------------- |
| Branch identity | Unique Branch ID and branch name              |
| Location        | Address, village and district                 |
| Management      | Current Branch Manager                        |
| Contact         | Registered contact information                |
| Operations      | Morning and evening shifts                    |
| Facilities      | Collection, chilling and storage associations |
| Equipment       | Assigned AMCS devices                         |
| Status          | Active or inactive                            |

When a manager is replaced, the previous manager's credentials, sessions and offline grants must be revoked.

# **8. Farmer registration and daily milk collection**

## **WF04 — Farmer Management**

**Actors:** Main Admin, Branch Manager and Farmer.

**Main Admin**

Any branch

**Branch Manager**

Own branch only

**Enter farmer information**

Identity, address, phone, milk type and payment details.

**Validate branch and duplicate records**

Backend checks registration eligibility.

**Generate unique Farmer ID**

Organization-wide identifier.

**Create farmer portal account**

Farmer ID and approved initial credential.

**Verify farmer information**

Complete applicable verification requirements.

**Activate farmer**

Admin or authorized own-branch Manager.

**Enable collection and farmer portal**

Farmer becomes eligible for daily milk supply.

### **Farmer account states**

Offline registration creates a draft only. Final Farmer ID generation and activation require synchronization with the central server.

## **WF05 — Daily Milk Collection**

This is the most important operational workflow of our initial ERP release.

**Actors:** Branch Manager, Collection Operator and authorized quality personnel.

**Preconditions:** Active farmer, authorized branch, configured shift and applicable approved pricing and quality policies.

1

**Open collection shift**

Select morning or evening.

2

**Identify farmer**

Search or enter Farmer ID.

3

**Select milk type**

Cow or buffalo.

4

**Capture milk quantity**

Compatible electronic scale or manual entry.

5

**Capture quality readings**

FAT, SNF, CLR and other applicable tests.

6

**Validate milk quality**

Accept, hold or reject using approved rules.

7

**Calculate milk price**

Apply the correct approved rate version.

8

**Confirm collection**

Prevent duplicate records and preserve pricing snapshot.

9

**Generate receipt**

Record quantity, quality, rate and amount.

10

**Assign collection batch**

Preserve traceability to the source farmer.

11

**Update records**

Farmer payable, raw milk quantity and reporting data.

### Static milk collection example

In branch BR001, an illustrative accepted 10-litre collection at INR 39.25 per litre yields a payable of INR 392.50. The backend selects the approved rate version and applies quality checks before finalizing the collection and issuing a receipt.

### **Collection correction and cancellation**

A finalized collection cannot be directly overwritten or permanently deleted.

| Step | Action                                                     |
| ---- | ---------------------------------------------------------- |
| 1    | Authorized user submits correction or cancellation request |
| 2    | Record original transaction and reason                     |
| 3    | Independent authorized reviewer evaluates request          |
| 4    | Approved adjustment or cancellation is applied             |
| 5    | Update eligible stock and financial records consistently   |
| 6    | Preserve original record and complete audit trail          |

If milk has already entered a bulk batch or the farmer has already been paid, the correction must also account for downstream traceability and financial adjustments.

## **WF06 — Milk Quality & Laboratory**

**Register milk or product sample**

Collection, tanker, silo, production or finished product

**Perform applicable quality tests**

Authorized Laboratory Technician or quality personnel

**Record results and evaluate approved limits**

**Eligible**

Independent release

**Uncertain**

Hold and review

**Failed**

Reject or quarantine

The workflow supports FAT, SNF, CLR, temperature, density, acidity, added water, adulteration, MBRT and antibiotic residue records where applicable.

Emergency protective quarantine must not wait for routine approval. Final quality release requires an independently authorized, qualified Quality Inspector and applicable evidence.

Actual acceptance limits and testing methods remain pending.

## **WF07 — FAT/SNF Pricing**

**Actors:** Dairy Manager, Main Admin, authorized independent pricing approver and collection personnel.

| Stage     | Process                                                        |
| --------- | -------------------------------------------------------------- |
| Draft     | Define cow or buffalo pricing chart                            |
| Configure | Set FAT/SNF rates, branch applicability and effective date     |
| Validate  | Check ranges, units, dates and overlapping configurations      |
| Approve   | Independent authorized reviewer approves exact version         |
| Activate  | System activates approved rate at effective time               |
| Calculate | Collection uses applicable historical or current version       |
| Preserve  | Store calculation inputs, version, rounding and output         |
| Replace   | Create a new version rather than modifying old approved prices |

### **Pricing calculation**

$$
Amount=\frac{Q(FR_f+SR_s)}{100}
$$

This is the T001-A illustrative litre-based convention.

For 10 litres of milk with 4% FAT, 8.5% SNF, ₹450 FAT rate and ₹250 SNF rate:

| Component         | Amount      |
| ----------------- | ----------- |
| FAT contribution  | ₹180.00     |
| SNF contribution  | ₹212.50     |
| Total milk amount | **₹392.50** |
| Rate per litre    | **₹39.25**  |

Actual rate values, measurement convention, calculation formula and rounding require approval before live use.

# **9. Farmer payment and centralized financial workflow**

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

# **10. Inventory and procurement workflows**

## **WF09 — Inventory Management**

| Stage     | Business operation                                       |
| --------- | -------------------------------------------------------- |
| Receive   | Record authorized stock receipt                          |
| Inspect   | Verify quantity, batch, expiry and quality               |
| Store     | Assign warehouse and storage location                    |
| Allocate  | Reserve eligible stock for production, branches or sales |
| Issue     | Record stock movement                                    |
| Reconcile | Compare physical and system stock                        |
| Adjust    | Obtain independent approval for critical differences     |
| Report    | Update valuation, expiry and stock availability          |

### Static FEFO allocation example

| Dispatch order | Batch | Expiry | Eligible units |
|---:|---|---|---:|
| 1 | B001 | 11 December 2026 | 120 |
| 2 | B002 | 12 December 2026 | 200 |
| 3 | B003 | 13 December 2026 | 150 |

Expired, rejected and quarantined stock is unavailable for normal allocation.

## **WF10 — Supplier Management**

Supplier registration → document verification → authorized activation → product and quotation management → purchase transactions → outstanding balances → performance review.

Supplier bank information requires field-level protection. Deactivated or unverified suppliers must not be used for unauthorized new purchases.

## **WF11 — Procurement Management**

**Purchase request**

Branch, warehouse or production department identifies material requirement.

**Request approval**

Independent authorized reviewer verifies requirement.

**Supplier selection**

Procurement Officer compares quotations.

**Purchase order**

Create and independently approve order.

**Goods receipt**

Record received quantity and quality inspection.

**Invoice matching**

Reconcile purchase order, goods receipt and supplier invoice.

**Supplier payable**

Accounting records approved outstanding amount.

**Payment**

Centralized Main Admin-only payment workflow.

Partial deliveries, damaged materials, rejected goods, invoice discrepancies and purchase returns require controlled exception workflows.

# **11. Sales, expenses, accounting and employees**

## **WF12 — Sales & Distribution**

| Step | Process                                                 |
| ---- | ------------------------------------------------------- |
| 1    | Receive authorized customer order                       |
| 2    | Validate customer, product, applicable price and credit |
| 3    | Allocate available released stock using FEFO            |
| 4    | Confirm order and delivery schedule                     |
| 5    | Generate loading sheet                                  |
| 6    | Dispatch identified product batches                     |
| 7    | Confirm delivered quantity and proof of delivery        |
| 8    | Generate invoice according to approved billing policy   |
| 9    | Record receivable or verified incoming payment          |
| 10   | Update inventory, accounts and sales reports            |

Returned products must be inspected and classified before any restocking. Refunds require the centralized outgoing payment workflow.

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

## **WF15 — Employee Management**

Employee registration → Employee ID generation → predefined role assignment → branch or department assignment → account activation → attendance and leave recording → payroll preparation → independent verification → Main Admin payment → salary slip generation.

| Employee lifecycle state | Meaning                                   |
| ------------------------ | ----------------------------------------- |
| Pending                  | Registration and verification incomplete  |
| Active                   | Authorized employment and account access  |
| Suspended                | Temporarily restricted access             |
| Transferred              | Assignment changed with preserved history |
| Inactive                 | Employment or authorization ended         |

Employee transfers and deactivation must update applicable scopes and revoke outdated sessions.

# **12. Transport and system operations**

## **WF16 — Transport Management**

1

**Configure vehicle and route**

Capacity, assigned driver and eligible locations.

2

**Prepare dispatch**

Milk batch or finished goods loading records.

3

**Load and verify**

Record loaded quantities and applicable temperature.

4

**Dispatch vehicle**

Track trip and destination.

5

**Receive delivery**

Verify received quantity, batch and condition.

6

**Reconcile differences**

Review losses, shortages, excesses and quality incidents.

7

**Close trip**

Record fuel, expenses and route performance.

## **WF17 — Reports & Analytics**

User selects report → backend validates permission and scope → applies date and branch filters → aggregates authorized records → displays report → optionally generates permitted PDF or Excel export → records sensitive export activity.

Daily, monthly and yearly reporting periods remain mandatory.

## **WF18 — Notification Management**

Business event occurs → determine notification type → resolve eligible recipients → generate notification → deliver through available channel → record delivery status → retry or flag failure when appropriate.

Notifications must not disclose unrelated farmer, customer, financial or branch information.

## **WF19 — Audit Logs**

**Critical business operation**

User identity

Action performed

Resource identifier

Branch and facility

Previous/new values

Timestamp and device

**Protected audit record**

No application user may edit or erase it.

Secrets, passwords, authentication tokens and unnecessarily exposed bank details must not appear in audit records.

## **WF20 — Backup & Restore**

**Main Admin**

Complete ERP or selected branch backup

Organization-wide records

Financial transactions

System configuration

Independently authorized complete recovery

**Branch Manager**

Own branch only

Eligible farmer records

Collection and quality

Branch operational data

Validated branch-scoped recovery

### **Backup creation**

Authorize request → determine allowed scope → exclude prohibited records → create consistent backup → encrypt → verify integrity → record backup metadata and audit event.

### **Restoration**

Select authorized backup → fresh MFA → validate integrity and branch scope → preview eligible recovery changes → detect conflicts and duplicates → independently authorize complete ERP restoration where applicable → apply recovery → verify restored data → audit completion.

Branch restoration must preserve newer records, completed payments, accounting entries and traceability relationships. Central restoration is prohibited offline.

## **WF23 — System Configuration**

Authorized configuration request → validate proposed values → obtain independent approval for sensitive settings → create configuration version → activate at applicable effective time → preserve prior version → audit change.

This applies to operating shifts, pricing policies, quality rules, units, receipt numbering, payment cycles, financial periods, equipment settings and backup policies.

# **13. Milk processing, production and customer master data**

## **WF21 — Milk Processing & Production**

1

**Receive raw milk**

Reconcile incoming tanker quantity and sample records.

2

**Quality inspection**

Hold, reject or independently release eligible incoming milk.

3

**Silo allocation**

Store milk within authorized capacity and segregation rules.

4

**Production work order**

Use approved recipe and planned material requirements.

5

**Material issue**

Reserve and issue eligible milk and ingredients.

6

**Processing operations**

Record standardization, pasteurization and other applicable processes.

7

**Production recording**

Record actual outputs, by-products, wastage and process measurements.

8

**Quality testing**

Perform applicable finished product testing.

9

**Packaging**

Transfer eligible output into authorized packaging workflow.

10

**Cost and stock reconciliation**

Record material consumption, yield and finished product inventory.

Every production batch must preserve its source milk, ingredient lots, approved recipe version, process records, actual output and applicable quality history.

The ERP will record and enforce approved manufacturing procedures; it will not invent food-processing parameters.

## **WF22 — Customer Management**

| Stage               | Process                                                     |
| ------------------- | ----------------------------------------------------------- |
| Registration        | Create customer profile                                     |
| Classification      | Distributor, retailer, wholesaler, institution or household |
| Verification        | Validate applicable customer information                    |
| Account creation    | Generate unique account identifier                          |
| Commercial settings | Assign authorized prices, delivery route and credit terms   |
| Activation          | Enable eligible customer services                           |
| Transactions        | Record orders, invoices, payments and complaints            |
| Account maintenance | Controlled profile changes and deactivation                 |

Customer credit limits and financial balance adjustments require independent authorization.

# **14. Advanced dairy industry workflows**

## **WF24 — AMCS & Hardware Integration**

**Weighing scale**

Milk quantity

**Milk analyzer**

FAT and SNF

**Hardware adapter**

Validate registered device, protocol, readings and units

**Milk collection transaction**

Associate reading with farmer, shift and authorized operator

**Digital and printed receipt**

### **Device failure handling**

| Situation                | System response                                     |
| ------------------------ | --------------------------------------------------- |
| Device disconnected      | Offer authorized manual entry                       |
| Invalid reading          | Reject measurement                                  |
| Unauthorized device      | Block submission                                    |
| Calibration issue        | Flag or restrict measurements under approved policy |
| Network unavailable      | Queue eligible records locally                      |
| Duplicate device message | Prevent duplicate transaction                       |
| Manual override          | Preserve operator identity and reason               |

The initial implementation will use simulated hardware adapters. Actual compatibility requires physical device testing.

## **WF25 — BMC & Chilling Centre Management**

**Actors:** Cold Storage Operator, assigned Branch Manager, Transport Manager and Quality Inspector.

Milk collection batches → validate incoming milk and capacity → record intake → preserve source genealogy → monitor cooling and storage → perform applicable quality checks → authorize eligible tanker loading → dispatch → reconcile remaining milk.

### Static BMC reconciliation example

BMC-001 ends the period with 1,240 L in a 5,000 L tank, leaving 3,760 L available and 24.8% occupied. Validate each intake, dispatch and loss in chronological order against available quantity and capacity.

## **WF26 — Batch Traceability & Recall**

### **Normal traceability workflow**

Illustrative genealogy supporting forward and backward traceability. Actual production can split, merge and transform multiple batches.

### **Product recall workflow**

| Stage                | Required operation                                         |
| -------------------- | ---------------------------------------------------------- |
| Detection            | Identify unsafe, suspect or nonconforming batch            |
| Protection           | Immediately hold or quarantine affected stock              |
| Investigation        | Trace contributing materials and downstream products       |
| Recall authorization | Authorized recall authority initiates applicable recall    |
| Identification       | Identify affected warehouses, deliveries and customers     |
| Notification         | Notify authorized staff and affected recipients            |
| Recovery             | Track returned, recovered and outstanding products         |
| Disposition          | Document authorized disposal or other approved disposition |
| Reconciliation       | Account for all affected quantities                        |
| Closure              | Independent authorized review with quality evidence        |

The system must prevent dispatch or ordinary production consumption of quarantined stock.

## **WF27 — Production Planning & Bill of Materials**

Product selection → create recipe and BOM draft → specify expected yield and ingredients → independent recipe approval → generate production plan → verify available materials and capacity → approve work order → reserve materials → release for production → compare actual output with planned yield.

### **Illustrative production material balance**

Raw material inputs

# **100 kg**

Finished product yield

# **18%**

Finished product

**18 kg**

By-products

**80 kg**

Unaccounted difference

**2 kg**

Hypothetical example only, not an approved dairy manufacturing recipe. Differences require reconciliation.

## **WF28 — Cold Chain Management**

Register facility and sensors → configure approved product temperature policies → capture readings → identify excursions → identify affected stock → place appropriate quality hold → investigate incident → independently authorize disposition → close incident.

### Static cold storage incident example

| Time | Illustrative reading | Illustrative upper threshold | Result |
|---|---:|---:|---|
| 10:00 | 4 C | 5 C | Within range |
| 12:00 | 7 C | 5 C | Excursion detected |
| 14:00 | 4 C | 5 C | Reading returned within range |

Identify batches exposed during the excursion, place affected stock on quality hold and request independent review. The hold remains in effect until an authorized disposition is recorded. Readings and thresholds are illustrative. Actual limits require an approved product quality policy.

## **WF29 — Asset & Equipment Maintenance**

Asset registration → assign branch or facility → configure preventive maintenance schedule → detect scheduled service or failure → submit maintenance request → independent approval → Maintenance Engineer performs work → record parts, costs and downtime → verify completion → return equipment to service.

### **Returnable asset workflow**

| Stage    | Action                                                  |
| -------- | ------------------------------------------------------- |
| Issue    | Assign milk can or crate to branch, vehicle or customer |
| Transfer | Record movement between authorized locations            |
| Return   | Verify returned quantity and condition                  |
| Damage   | Record damaged asset and maintenance requirement        |
| Loss     | Reconcile missing quantity                              |
| Disposal | Submit independent disposal request and authorization   |

All associated outgoing maintenance payments remain Main Admin-only.

## **WF30 — Packaging Management**

1

Receive eligible production batch

2

Create packaging work order

3

Assign packaging line and materials

4

Record actual packaging consumption

5

Record packaged output and wastage

6

Generate unique finished product batch identifiers

7

Assign manufacturing date, expiry and labels

8

Complete packaging quality inspection

9

Obtain independent applicable quality release

10

Transfer released products to warehouse

Packaging Supervisors cannot bypass quality-release requirements. Label content and shelf-life rules remain subject to operational and applicable compliance verification.

# **15. Distributor and customer portal workflows**

## **WF31 — Distributor & Retailer Portal**

1

**Account registration**

Create Distributor or Retailer ID.

2

**Verified activation**

Enable secure generated credentials.

3

**Product selection**

View authorized products and prices.

4

**Order placement**

Submit daily indent or individual order.

5

**Order validation**

Check availability, credit limit and delivery schedule.

6

**Order confirmation**

Allocate eligible product batches.

7

**Dispatch and delivery**

Track own deliveries and confirmation.

8

**Invoice and outstanding**

View personal business account records.

9

**Returns and support**

Submit eligible return or refund requests.

Distributors cannot modify product prices, credit limits, accounting records or another customer's data.

## **WF32 — Subscription & Home Delivery**

**Actors:** Household Customer, Sales Manager, Delivery Agent, Accountant and Main Admin where applicable.

Customer registers and activates account

Select product, quantity and delivery schedule

Validate serviceable address and applicable prices

Activate subscription

Generate eligible recurring orders

Assign delivery route and agent

Allocate and dispatch released stock

Record proof of delivery

Generate billing from confirmed deliveries

Update customer balance and notifications

### Static household subscription example

Seven scheduled deliveries of 1 litre at INR 55 per litre total 7 L and an estimated INR 385 for the week. Invoice confirmed deliveries using approved cutoffs, prices and adjustments.

Duplicate recurring orders must be prevented. Pause, skip and quantity changes apply according to approved cutoff policies. Missed deliveries must not be falsely confirmed for billing.

# **16. Common transaction lifecycle**

To maintain consistency across all 32 modules, we should use standardized transaction states where appropriate.

| Status        | Meaning                                                |
| ------------- | ------------------------------------------------------ |
| Draft         | Information entered but not finalized                  |
| Pending       | Awaiting processing or review                          |
| Submitted     | Sent to authorized workflow                            |
| Under review  | Awaiting authorized evaluation                         |
| Approved      | Required approval completed                            |
| Rejected      | Request denied with reason                             |
| On hold       | Further evidence or reconciliation required            |
| Processing    | Authorized operation in progress                       |
| Completed     | Business operation successfully finalized              |
| Failed        | Operation confirmed unsuccessful                       |
| Cancelled     | Controlled cancellation                                |
| Reversed      | Original posted transaction corrected through reversal |
| Sync pending  | Offline record awaiting server validation              |
| Sync conflict | Offline record requires reconciliation                 |

These are candidate shared states. Each module will use only the states that are appropriate to its business process.

### Entity-specific transition definitions for architecture review

These text sequences capture the key transitions from the workflow descriptions. T004 will complete event, actor, permission and exception definitions for each entity. A state shared with another entity carries no implied transition or authorization.

| Entity | Normal path | Exception or controlled path |
|---|---|---|
| Farmer account | Draft registration to pending verification to active after authorized verification | Offline draft stays local until accepted; authorized deactivation moves an active account to inactive |
| Milk collection | Draft to quality decision to accepted to finalized | Hold returns to quality review; rejection prevents ordinary payable creation. Finalized records require an authorized correction or cancellation record with history preserved. |
| Settlement | Prepared to first approved to second authorized | A material change returns it to review and invalidates both approvals |
| Outgoing payment | Authorized to submitted to verified success to posted | An uncertain provider result enters reconciliation. Confirm failure before allowing an authorized retry. Verified success can post only once. |
| Stock reservation | Requested to reserved to issued | Reject if eligible stock is insufficient. Release or cancel unused reservations through an authorized operation. |
| Offline operation | Local draft to queued to submitted to accepted | Invalid authorization or a stale record version leads to denial or conflict review. An already accepted operation returns its recorded outcome. |
| Product batch | In process to quality review to released | Quality hold or quarantine blocks dispatch until independent qualified release; rejected stock follows controlled disposition |
| Recall | Initiated to affected lots blocked to recovery and reconciliation to authorized closure | Keep the recall open while evidence, stock or consignee reconciliation is unresolved |
| Delivery | Scheduled to dispatched to confirmed to billable | Paused, skipped or failed deliveries require the applicable exception workflow and cannot create a confirmed-delivery charge |

# **17. Complete offline synchronization workflow**

**Internet connection unavailable**

**Validate offline access**

Registered device, valid grant and authorized role.

**Capture permitted operation**

Milk collection, farmer draft or other authorized operational draft.

**Generate unique operation ID**

Prevent duplicate acceptance during retries.

**Store protected local record**

Preserve user, device, scope and original event details.

**Restore connection**

Authenticate and submit pending operations.

**Server-side validation**

Check authorization, duplicates, rates, record versions and business rules.

**Accepted**

Commit authoritative server transaction

**Conflict**

Quarantine or reconcile without silent overwrites

## **Offline operation matrix**

| Operation                     | Offline handling                    |
| ----------------------------- | ----------------------------------- |
| Milk collection               | Provisional capture                 |
| Farmer registration           | Draft only                          |
| AMCS readings                 | Authorized capture                  |
| Quality readings              | Authorized draft                    |
| BMC intake and temperature    | Authorized draft                    |
| Inventory operations          | Eligible drafts                     |
| Transport dispatch            | Authorized draft                    |
| Maintenance inspection        | Authorized draft                    |
| Delivery confirmation         | Assigned delivery draft             |
| Local backup                  | Encrypted permitted cache and queue |
| Farmer activation             | Prohibited                          |
| Final quality release         | Prohibited                          |
| Pricing approval              | Prohibited                          |
| Payment approval or execution | Prohibited                          |
| Financial posting             | Prohibited                          |
| Central restoration           | Prohibited                          |

Additional approved offline operations must still be individually enabled, device-bound, time-limited and revalidated by the server.

# **18. Major inter-module data movement**

This information will become particularly important during T005 database ERD development.

| Source module          | Destination module | Data transferred                             |
| ---------------------- | ------------------ | -------------------------------------------- |
| M01 Authentication     | All modules        | Authenticated identity and session           |
| M02 Roles              | All modules        | Permissions and authorized scopes            |
| M03 Branches           | M04, M05, M24      | Branch identity and assignments              |
| M04 Farmers            | M05 Collections    | Farmer eligibility and identity              |
| M24 Hardware           | M05 Collections    | Device readings and measurement units        |
| M06 Quality            | M05, M21, M26, M30 | Quality decisions and evidence               |
| M07 Pricing            | M05 Collections    | Approved pricing version                     |
| M05 Collections        | M08 Payments       | Eligible farmer earnings                     |
| M05 Collections        | M25 Chilling       | Accepted milk quantities and batch links     |
| M25 Chilling           | M16 Transport      | Tanker load and dispatch records             |
| M16 Transport          | M21 Processing     | Reception quantities and source records      |
| M27 BOM                | M21 Processing     | Approved recipe and production plan          |
| M09 Inventory          | M21, M30           | Eligible material allocation                 |
| M21 Processing         | M30 Packaging      | Production batch and output quantity         |
| M30 Packaging          | M09 Inventory      | Finished product stock                       |
| M28 Cold Chain         | M09, M26           | Temperature incidents and stock holds        |
| M26 Traceability       | M12, M31, M32      | Affected stock and delivery references       |
| M10 Suppliers          | M11 Procurement    | Supplier identity and commercial information |
| M11 Procurement        | M09, M14           | Goods receipts and approved financial events |
| M31 Distributors       | M12 Sales          | Business customer orders                     |
| M32 Subscriptions      | M12, M16           | Recurring orders and delivery tasks          |
| M12 Sales              | M14 Accounting     | Invoices, receivables and cost events        |
| M13 Expenses           | M14 Accounting     | Approved expense records                     |
| M15 Employees          | M14 Accounting     | Payroll financial obligations                |
| M29 Maintenance        | M13, M09           | Costs, spare parts and maintenance events    |
| M08 Payments           | M14 Accounting     | Verified payment events                      |
| All modules            | M17 Reports        | Authorized reporting data                    |
| All modules            | M18 Notifications  | Relevant business events                     |
| All modules            | M19 Audit          | Critical operation history                   |
| All applicable modules | M20 Backup         | Authorized recovery data                     |
| M23 Configuration      | All modules        | Applicable versioned settings                |

These connections describe logical business data movement. They do not require separate microservices.

# **19. Central ERP integration architecture**

Admin

Branch

Farmer

Distributor

Customer

Staff

Authenticated API requests

**Authentication, Authorization & Business Validation**

M01, M02 and all applicable business rules

### **32 interconnected ERP modules**

Farmer & Milk Collection

Pricing & Payments

Quality & Traceability

Inventory & Procurement

Production & Packaging

Transport & Cold Chain

Assets & Maintenance

Sales & Subscriptions

Finance & Employees

Administration & Reporting

**PostgreSQL**

Authoritative data

**Synchronization**

Authorized offline operations

Audit

Backup

Analytics

This is a preliminary logical architecture based on the approved modular-monolith strategy. The actual technical architecture will be finalized during T004.

# **20. Proposed end-to-end business acceptance tests**

The existing 94 authorization tests and 36 industry acceptance scenarios remain retained. T003 introduces additional cross-module workflow scenarios.

| Test ID | End-to-end scenario                          | Expected outcome                                             |
| ------- | -------------------------------------------- | ------------------------------------------------------------ |
| WT001   | Create branch and assign manager             | Authorized branch and login created                          |
| WT002   | Register and activate own-branch farmer      | Unique Farmer ID and eligible account                        |
| WT003   | Capture accepted milk collection             | Receipt, quantity and payable generated                      |
| WT004   | Capture rejected milk                        | No ordinary farmer payable generated                         |
| WT005   | Synchronize offline milk collection twice    | One authoritative collection                                 |
| WT006   | Update milk rate                             | Previous collection amounts preserved                        |
| WT007   | Correct finalized collection                 | Original history and downstream integrity preserved          |
| WT008   | Generate farmer settlement                   | Eligible earnings reconciled                                 |
| WT009   | Execute fully authorized payment             | Verified payment and balanced posting                        |
| WT010   | Payment provider times out                   | Unconfirmed payment reconciled before retry                  |
| WT011   | Transfer milk from branch to chilling centre | Source quantities and genealogy preserved                    |
| WT012   | Receive tanker with quantity difference      | Reconciliation required                                      |
| WT013   | Complete multi-input production batch        | Input/output genealogy preserved                             |
| WT014   | Package eligible production output           | Unique finished product batches created                      |
| WT015   | Allocate expired stock                       | Allocation blocked                                           |
| WT016   | Cold chain excursion                         | Affected stock held under applicable policy                  |
| WT017   | Recall source milk batch                     | Downstream products and deliveries identified                |
| WT018   | Complete supplier procurement                | Inventory and payable reconciled                             |
| WT019   | Complete distributor sale                    | Stock, delivery and invoice linked                           |
| WT020   | Pause customer subscription                  | Eligible future orders suppressed                            |
| WT021   | Confirm household delivery                   | Billing reflects authorized delivered quantity               |
| WT022   | Restore own-branch backup                    | Newer and protected records preserved                        |
| WT023   | Replace Branch Manager                       | Previous credentials and grants revoked                      |
| WT024   | Close financial period                       | Unauthorized retrospective posting blocked                   |
| WT025   | Complete full farmer-to-customer lifecycle   | Traceability, stock, accounting and audit integrity retained |

These 25 scenarios are proposed workflow acceptance tests. They have not been executed.

# **21. Proposed project documentation**

The T003 task should produce the following documentation within our project repository.

```
docs/
├── requirements/
│   ├── T001_SRS_V2.md
│   ├── T001_V2_Final_Approval.md
│   ├── T002_Roles_and_Permissions_V4.md
│   ├── T002_V4_Final_Approval.md
│   ├── T002_Permission_Matrix_V4.csv
│   ├── T002_Security_Business_Rules_V4.md
│   └── T002_Authorization_Test_Cases_V4.md
│
├── workflows/
│   ├── T003_Business_Workflows.md
│   ├── T003_Workflow_Catalog.csv
│   ├── T003_Transaction_States.md
│   ├── T003_Module_Dependencies.md
│   ├── T003_Offline_Synchronization.md
│   ├── T003_Financial_Workflows.md
│   ├── T003_Batch_Traceability.md
│   └── T003_Workflow_Test_Cases.md
│
└── task-reports/
    └── T003_Completion_Report.md
```

These files capture the T003 planning draft and its implementation dependencies.

# **22. Pending workflow implementation dependencies**

We should carry these into their respective implementation tasks rather than repeatedly reopening completed requirements.

| Dependency                                        | Affected workflow       |
| ------------------------------------------------- | ----------------------- |
| Actual FAT/SNF rates and calculation convention   | WF05, WF07              |
| Approved milk quality limits                      | WF06                    |
| Settlement cutoffs, advances and deductions       | WF08                    |
| Payment provider and cash verification procedures | WF08, WF14              |
| Actual independent approval staffing              | All sensitive workflows |
| Hardware models and protocols                     | WF24                    |
| BMC capacity and temperature policies             | WF25                    |
| Food safety and recall procedures                 | WF26                    |
| Actual production recipes and BOM                 | WF21, WF27              |
| Product shelf life and storage policies           | WF09, WF28              |
| Packaging and labeling requirements               | WF30                    |
| Customer credit and subscription policies         | WF31, WF32              |
| Tax and financial recognition rules               | WF14                    |
| Backup retention and recovery targets             | WF20                    |
| Deferred first-login security                     | WF01                    |

# **23. T003 workflow coverage tracker**

## **Workflow drafting coverage**

**32/32**

Administration

4/4 drafted

Milk Collection

6/6 drafted

Inventory & Logistics

6/6 drafted

Finance

3/3 drafted

Production

4/4 drafted

Sales

4/4 drafted

System

5/5 drafted

All modules have initial business workflow definitions. Detailed runtime implementation and testing remain pending.

## **24. T003 completion checklist**

Complete dairy business lifecycle documented

All 32 module workflows drafted

Centralized payment workflow retained

Farmer registration and collection workflows defined

Transaction state model drafted

Offline synchronization workflow drafted

Inter-module dependencies documented

Batch traceability and recall workflow drafted

25 additional workflow acceptance scenarios drafted

Implementation dependencies documented

Repository documentation files created and checked (complete)

Final T003 approval (complete)

**Drafting milestones**

**12/12**

# **25. Updated master project tracker**

## **Phase 1 — Foundation**

# **30%**

**T001**

Software Requirements Specification

Finalized

**T002**

Roles and Permission Matrix V4

Finalized

**T003**

Complete Business Workflows

Finalized

**T004**

System Architecture

In progress

**T005**

Complete Database ER Diagram

Pending

**T006**

Database Schema & Data Dictionary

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

3 of 10 foundation tasks finalized. This is planning progress, not overall software development progress.

## **26. Final task report**

| Area                               | Status       |
| ---------------------------------- | ------------ |
| T002-V4 final approval             | Completed    |
| All 21 predefined roles            | Approved     |
| All 32 ERP modules                 | Approved     |
| All nine authorization corrections | Approved     |
| T003 workflow catalogue            | Finalized    |
| Business workflow coverage         | 32/32        |
| Workflow acceptance scenarios      | 25 approved  |
| Backend implementation             | Not started  |
| Frontend implementation            | Not started  |
| Database implementation            | Not started  |
| Runtime tests                      | Not executed |

**Decisions and limitations:** I introduced the workflow identifiers, candidate transaction states, inter-module dependencies, illustrative accounting entries and 25 workflow acceptance scenarios as part of the T003 draft. These do not supersede your approved T001-V2 or T002-V4 rules. The merged permission CSV was validated against the V3 matrix and the supplied V4 grant tables. Runtime validation remains pending. The documented pricing, hardware, quality, staffing and security dependencies remain open.

## 27. Architecture handoff

The [validation report](../task-reports/T003_Completion_Report.md) records T003-F01 through T003-F09 and the proposed T004 architecture workstreams.

We have completed the initial business workflow design for every module. The next major step is **T004 — System Architecture**, where we will design the technical structure of the complete ERP, including the backend modules, API architecture, offline synchronization engine, security, hardware adapter system and database integration.

## T003 final approval

The [closure report](../task-reports/T003_Completion_Report.md) records the finalized workflow baseline. The [T004 architecture draft](../architecture/T004_System_Architecture.md) carries forward the nine review findings and operational dependencies.
