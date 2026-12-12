# T003 Module Dependencies

**Status:** Finalized workflow baseline.

[Complete workflow specification](T003_Business_Workflows.md)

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
