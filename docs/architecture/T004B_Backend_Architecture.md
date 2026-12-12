# T004-B Flask modular monolith

**Status:** Detailed design ready for review

[Architecture overview](T004_System_Architecture.md) | [High-level architecture](T004A_High_Level_Architecture.md)

## Application structure

The application factory configures Flask, database sessions, request context, error mapping and shared authorization, then registers domain blueprints. Blueprints validate payload shape and dispatch to application services. Services authorize the action against the target record and scope, enforce lifecycle rules and control the unit of work. Repositories encapsulate data access. Provider and device adapters remain at the integration boundary.

This is a proposed package layout for T007. Module internals can stay flat until they need further separation.

```text
backend/
  app/
    __init__.py
    platform/       # Configuration, DB session, request context, job runner
    modules/        # Domain packages listed below
    integrations/   # Payment, hardware and notification adapters
  migrations/
  tests/
```

## Business module ownership

| Module and workflow | Capability | Proposed package | Owns |
|---|---|---|---|
| M01 / WF01 | Authentication & Security | `security` | Identity, sessions, recovery, MFA and device grants |
| M02 / WF02 | User & Role Management | `access_control` | Predefined roles, action grants and scope assignments |
| M03 / WF03 | Branch Management | `branches` | Branches and current manager assignments |
| M04 / WF04 | Farmer Management | `farmers` | Farmer profile, verification, activation and transfers |
| M05 / WF05 | Daily Milk Collection | `collection` | Shift intake, receipts, corrections and cancellations |
| M06 / WF06 | Milk Quality & Laboratory | `quality` | Readings, evidence, holds and qualified release |
| M07 / WF07 | FAT/SNF Pricing | `pricing` | Effective rate versions and payable calculations |
| M08 / WF08 | Farmer Payments | `payments` | Settlements and centralized payment lifecycle |
| M09 / WF09 | Inventory Management | `inventory` | Stock, allocations, transfers and valuation inputs |
| M10 / WF10 | Supplier Management | `suppliers` | Supplier master and eligibility |
| M11 / WF11 | Procurement Management | `procurement` | Requisitions, purchase orders and receipts |
| M12 / WF12 | Sales & Distribution | `sales` | Order fulfillment, dispatch and returns |
| M13 / WF13 | Expense Management | `expenses` | Expense claims, evidence and approval |
| M14 / WF14 | Accounting & Finance | `accounting` | Journals, ledger, posting and reversals |
| M15 / WF15 | Employee Management | `employees` | Staff records, attendance and payroll inputs |
| M16 / WF16 | Transport Management | `transport` | Vehicles, routes, trips and dispatch |
| M17 / WF17 | Reports & Analytics | `reporting` | Scoped reports and exports |
| M18 / WF18 | Notification Management | `notifications` | Delivery preferences, templates and dispatch history |
| M19 / WF19 | Audit Logs | `audit` | Protected audit events and authorized reads |
| M20 / WF20 | Backup & Restore | `recovery` | Backup metadata, restore request and reconciliation |
| M21 / WF21 | Milk Processing & Production | `production` | Production runs, yield and material movements |
| M22 / WF22 | Customer Management | `customers` | Customer master records and commercial profiles |
| M23 / WF23 | System Configuration | `configuration` | Versioned ERP settings and policy references |
| M24 / WF24 | AMCS & Hardware Integration | `amcs` | Device registration, reading ingestion and simulator |
| M25 / WF25 | BMC & Chilling Centre Management | `chilling` | BMC intake, storage and reconciliation |
| M26 / WF26 | Batch Traceability & Recall | `traceability` | Batch genealogy, quarantine linkage and recall |
| M27 / WF27 | Production Planning & Bill of Materials | `production_planning` | Recipes, BOM versions, schedules and plans |
| M28 / WF28 | Cold Chain Management | `cold_chain` | Temperature history, excursion and incident evidence |
| M29 / WF29 | Asset & Equipment Maintenance | `maintenance` | Assets, inspection, work orders and disposal requests |
| M30 / WF30 | Packaging Management | `packaging` | Packaging work orders, output lots and labels |
| M31 / WF31 | Distributor & Retailer Portal | `distributor_portal` | Distributor account actions and scoped self-service workflows |
| M32 / WF32 | Subscription & Home Delivery | `subscriptions` | Subscriptions, own-account orders and delivery confirmation |

## Module interaction rules

- Each module owns writes to its records. Other modules call the owning service, use an authorized query contract, or consume an event.
- Application services receive actor identity, action, scope, request ID and relevant resource version. Workers carry a scoped service identity and original operation reference. Sensitive human approvals remain bound to the actual person and version.
- A workflow coordinating several modules owns the transaction and calls participant services in the same database session. Participant services may flush but leave commit to the coordinator. An error rolls back the unit of work.
- Cross-module queries use scoped projections. Reports and portals may read approved views of inventory, collections or accounting but do not own those records.
- Dependencies point from workflow orchestration toward owning services. Domain packages do not import peer routes or commit inside another module's transaction. Shared infrastructure supplies session, auth context and transport primitives without owning domain rules.
- Audit records for successful mutations and outbox entries are written with the domain transaction. Failed attempts use separate security logging where required.

| Use case | Coordinator | Synchronous collaborators | After commit |
|---|---|---|---|
| Finalize milk intake | M05 | M03 branch scope, M04 farmer, M06 quality, M07 rate snapshot, M19 audit | M18 receipt notification |
| Reserve and fulfill an order | M12 | M09 eligibility and stock reservation, M22 account, M19 audit | Dispatch and portal updates |
| Finalize production or packaging | M21 or M30 | M06 release policy, M09 material movement, M26 genealogy, M19 audit | Update reports and notifications |
| Verify an outgoing payment | M08 | M14 posting, M19 audit | M18 receipt after verified posting |
| Submit distributor or household orders | M31 or M32 | M12 order operation, M22 account, M09 availability when required | Customer status update |

## PostgreSQL-backed jobs and outbox

1. A domain mutation commits its business records, audit entry and durable outbox entry together. Scheduled jobs use a stable logical key per schedule occurrence.
2. A separate worker claims eligible jobs in a short transaction with a bounded lease. It performs external work outside the claim transaction, then records the result and releases the lease.
3. Jobs carry a type, entity reference, correlation ID, deduplication key, state, attempt count, availability time and lease expiry. Expired leases permit recovery, so handlers must tolerate redelivery.
4. Transient failures reschedule with bounded backoff. Permanent failures or exhausted retries enter a review state with sanitized diagnostics. Audit operator replay and preserve the logical job key.
5. External payment calls reuse a durable provider idempotency key where supported. An ambiguous provider result enters reconciliation; worker retries cannot create a new execution intent or initiate another transfer without resolving the original.

Detailed worker claim SQL, scheduling, retention and tuning belong to T004-F and T004-N. The initial design assumes at-least-once delivery and domain-level deduplication.

## Review criteria

Verify all 32 module owners, coordinator transaction boundaries, scope checks across portal entry points and worker execution, recoverable job leases, and rollback behavior where several module records change together. T004-D and T004-E will define contracts and policy primitives next. T004-F will detail concurrency, constraints and persistence rules.
