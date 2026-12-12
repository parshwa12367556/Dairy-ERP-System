# T001 - Software Requirements Specification

**Project:** Shree Milk Bank - Dairy ERP System  
**Task ID:** T001  
**Phase:** 1 - Foundation  
**Status:** Finalized  
**Start date:** 10 December 2026  
**Development approach:** Build from scratch

## 1. Project Overview

Shree Milk Bank is a centralized, multi-branch dairy ERP for managing the complete dairy business, from farmer registration and milk collection through processing, distribution, accounting and reporting.

### 1.1 Confirmed Business Scope

| Item | Confirmed Requirement |
|---|---|
| Business type | Complete dairy with milk processing |
| Organization structure | Multiple branches |
| Milk types | Cow and buffalo |
| Payment cycle | Payments on the 3rd, 13th and 23rd of each month |
| Pricing method | FAT and SNF based pricing |
| Farmer access | Farmer web portal, with a mobile application planned for future integration |
| Operating mode | Offline and online synchronization |
| Software languages | English, Marathi and Kannada |
| Accounting scope | Complete double-entry accounting |
| Primary purpose | Real dairy business |
| Future integration | Additional capabilities will be integrated later |

## 2. Business Objectives

- Replace manual registers and spreadsheets with a centralized digital system.
- Operate and monitor multiple milk collection branches.
- Automate milk pricing using FAT and SNF based rules.
- Maintain transparent farmer collection and payment records.
- Support milk processing and dairy product production.
- Manage inventory, suppliers, procurement, sales and customers.
- Track employees, attendance, salaries and transport operations.
- Maintain complete accounting records and financial reports.
- Provide role-based dashboards and localized interfaces.
- Protect financial integrity with approvals, audit trails and immutable transaction history.
- Support backup, restoration and recovery verification.

## 3. Complete Dairy Workflow

1. Register and verify a farmer.
2. Assign the farmer to a branch.
3. Record morning or evening milk collection.
4. Record quantity, FAT, SNF, density, temperature and applicable quality checks.
5. Evaluate collection against configured quality rules.
6. Calculate the payable amount using the effective FAT and SNF pricing method.
7. Generate a collection receipt.
8. Transfer milk from collection branches to the central dairy.
9. Allocate milk to inventory or production batches.
10. Process milk into configured dairy products where applicable.
11. Manage distribution, sales and customer credit.
12. Generate payable farmer settlements.
13. Approve and record payments on the 3rd, 13th and 23rd of each month.
14. Post related accounting entries and produce reports.

## 4. Organization and Access Model

The system is organized as a central dairy with multiple branches.

- The central administration controls organization-wide configuration and operations.
- Each branch has one or more assigned employees and a branch manager.
- Branch users may access only authorized data and operations for assigned branches.
- Farmers may access their own collection, quality, payment and statement records through a web portal.
- Future mobile applications must use the same backend APIs and authorization rules.
- Offline operation must retain authorization and transaction integrity until synchronization is successful.

## 5. System Roles

| Role ID | Role | Responsibility |
|---|---|---|
| R01 | Super Admin | Complete system control |
| R02 | Dairy Manager | Overall dairy operations |
| R03 | Branch Manager | Assigned branch management |
| R04 | Collection Operator | Daily milk collection |
| R05 | Quality Inspector | Milk quality testing |
| R06 | Accountant | Payments and financial records |
| R07 | Inventory Manager | Stock and warehouse operations |
| R08 | Procurement Officer | Purchasing and suppliers |
| R09 | Transport Manager | Vehicles and milk transportation |
| R10 | Employee | Assigned operational activities |
| R11 | Farmer | Personal collection and payment records |
| R12 | Auditor | Authorized read-only audit access |

The original multiple-role provision was superseded by T002 V3. Each employee has exactly one predefined role.

## 6. Functional Modules

### 6.1 Release 1.0 - Core Dairy Management

#### M01 - Authentication and Security

- Secure login and logout.
- Password reset and recovery.
- JWT access and refresh token management.
- Failed login protection.
- Account activation and deactivation.
- Password hashing and session management.
- Security activity logs.

#### M02 - User and Role Management

- Create, edit and deactivate users.
- The original custom-role provision was superseded by T002 V3. Custom roles are prohibited.
- Assign granular permissions and branch access.
- Restrict sensitive financial operations.
- Maintain user activity history.

#### M03 - Branch Management

- Create and update branches.
- Generate unique branch codes.
- Assign managers and employees.
- Configure operating shifts.
- Monitor branch collection performance.
- Monitor branch stock and expenses.
- Activate or deactivate branches.

#### M04 - Farmer Management

- Register and verify farmers.
- Generate unique farmer IDs.
- Maintain contact, address and bank information securely.
- Upload verification documents.
- Support approval and rejection workflows.
- Assign farmers to branches.
- Maintain collection and payment history.

#### M05 - Milk Collection Management

- Record morning and evening collections.
- Support cow and buffalo milk.
- Record quantity in litres.
- Record FAT and SNF.
- Prevent duplicate collection entries.
- Support controlled correction and cancellation.
- Generate collection receipts.
- Produce daily branch collection summaries.

#### M06 - Milk Quality Management

- Record FAT, SNF, density and temperature.
- Record acidity and adulteration tests where applicable.
- Configure quality acceptance limits.
- Accept or reject milk with recorded reasons.
- Preserve quality result history.

#### M07 - FAT and SNF Milk Pricing Engine

- Support separate cow and buffalo pricing.
- Support configurable FAT and SNF price charts.
- Support branch-specific pricing.
- Support effective dates and approval workflows.
- Preserve historical price rules.
- Calculate collection amounts automatically using fixed-precision decimals.
- Record every rate change in the audit log.

#### M08 - Farmer Payments

- Create settlements for the 3rd, 13th and 23rd of each month.
- Calculate payable amounts from accepted collections.
- Include previous outstanding balances.
- Support advances and deductions.
- Require payment approval.
- Support cash, bank transfer and UPI records.
- Support partial and complete payments.
- Generate payment receipts and statements.
- Prevent duplicate payments.
- Preserve original and corrected transaction history.

### 6.2 Release 2.0 - Business Operations

- M09 Inventory: warehouses, stock movements, batches, expiry, allocations and low-stock alerts.
- M10 Suppliers: supplier registration, verification and outstanding balances.
- M11 Procurement: requests, orders, goods receipt, invoices and supplier payments.
- M12 Sales: customers, sales orders, invoices, distribution and returns.
- M13 Expenses: categories, branch expenses, approvals and supporting receipts.
- M15 Employees: profiles, attendance, salaries, leave and branch assignment.
- M16 Transport: vehicles, drivers, routes, milk transfers, fuel and maintenance.
- M21 Milk Processing: production batches, dairy products, yield and wastage.
- M22 Customer Management: retailers, wholesalers, distributors and credit.

### 6.3 Release 3.0 - Complete ERP

- M14 Accounting: chart of accounts, journal entries, receivables, payables, ledger, profit and loss, and balance sheet.
- M17 Reports: daily, monthly, yearly and branch reports with PDF and Excel exports.
- M18 Notifications: collection, payment, stock and announcement notifications.
- M19 Audit Logs: complete action, previous-value, updated-value and timestamp history.
- M20 Backup: database backup, restoration, history and recovery verification.
- M23 System Configuration: organization details, units, shifts, payment dates and business rules.

### 6.4 Core Requirements for Release 1.0

Basic audit logging, database constraints, transaction integrity, configuration and tested backups will be available in Release 1.0 even where the full modules are scheduled for later releases.

## 7. Non-Functional Requirements

| Area | Requirement |
|---|---|
| Architecture | Modular monolith |
| Security | RBAC and server-side validation |
| Performance | Routine APIs should target under 500 ms under defined test conditions |
| Scalability | Multiple branches and thousands of farmers |
| Data integrity | Database constraints and atomic transactions |
| Availability | Reliable operation during dairy working hours |
| Usability | Simple and intuitive interfaces |
| Responsiveness | Desktop, tablet and mobile layouts |
| Localization | English, Marathi and Kannada |
| Currency | Indian Rupee (INR) |
| Time zone | Asia/Kolkata |
| Testing | Unit, integration and end-to-end testing |
| Documentation | API, database and user documentation |
| Cost | Free and open-source tools |
| Hardware | Suitable for an 8 GB RAM development laptop |

## 8. Critical Business Rules

| ID | Rule |
|---|---|
| BR01 | Every farmer must have a unique farmer ID. |
| BR02 | Only approved and active farmers can submit normal milk collections. |
| BR03 | Every collection must have a farmer, branch, date and shift. |
| BR04 | Milk quantity must be greater than zero. |
| BR05 | FAT and SNF values must pass configured validation rules. |
| BR06 | Rejected milk must not generate a normal payable amount. |
| BR07 | Historical milk prices must not change when new rates are introduced. |
| BR08 | Financial calculations must use fixed-precision decimal values. |
| BR09 | Unauthorized users cannot modify approved payments. |
| BR10 | Branch users cannot access unauthorized branch data. |
| BR11 | Posted financial transactions cannot be permanently deleted through normal operations. |
| BR12 | Stock transfers must maintain traceable movement records. |
| BR13 | Every critical operation must generate an audit record. |
| BR14 | Duplicate payments must be prevented. |
| BR15 | Financial corrections must preserve original transaction history. |
| BR16 | Sensitive farmer and employee information must be protected. |
| BR17 | Database backups must be tested for successful restoration. |
| BR18 | All critical business rules must be enforced on the backend. |
| BR19 | Farmer settlements must be eligible on the 3rd, 13th and 23rd of each month. |
| BR20 | Offline changes must be uniquely identified and reconciled without duplicate transactions. |

## 9. Offline and Online Synchronization Requirements

- The system must support collection and operational data entry during network interruption.
- Offline records must use unique client identifiers.
- Synchronization must detect and prevent duplicate submissions.
- Conflicting records must remain blocked until they are reviewed.
- Successful synchronization must preserve audit and branch information.
- Financial approvals and postings must be revalidated on the server.
- The system must provide clear synchronization status and retry behavior.

## 10. Confirmation and Open Items

The following items require real dairy data before implementation:

- Exact FAT and SNF pricing formula or rate-chart structure.
- Cow and buffalo quality acceptance limits.
- Rejection thresholds and test requirements.
- Farmer advance and deduction rules.
- Settlement rounding rules.
- Payment cutoff and carry-forward behavior around the 3rd, 13th and 23rd.
- Branch and central-dairy operating shifts.
- Processing products and production yield rules.
- Tax, invoice and statutory accounting requirements.

These open items are documented blockers, not assumptions to implement silently.

## 11. T001 Completion Tracker

- Project objectives defined
- Project scope confirmed
- Organization structure defined
- User roles identified
- Functional requirements drafted
- Non-functional requirements drafted
- Business rules drafted
- Release planning drafted
- Business requirements confirmation recorded
- Final SRS documentation created

**Task status: 100% - SRS finalized**
