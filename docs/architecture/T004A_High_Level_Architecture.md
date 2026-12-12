# T004-A High-level system architecture

**Status:** Detailed design ready for review

[Architecture overview](T004_System_Architecture.md) | [Backend design](T004B_Backend_Architecture.md)

## System boundary

Shree Milk Bank runs as a modular monolith around one authoritative PostgreSQL database. Five portals serve Main Admin, Branch Manager, Farmer, Distributor/Retailer and Household Customer. Employees use restricted staff interfaces through the same application and authorization model.

| Boundary | Responsibility | Communication and authority |
|---|---|---|
| Browser | React, TypeScript, Vite, Tailwind CSS, three-language UI and PWA | HTTPS JSON API. Protected IndexedDB stores only approved cached data and queued drafts. |
| Web ingress | TLS termination, request limits and request identifiers | Routes approved traffic to Flask. Detailed deployment configuration belongs to T004-N. |
| Flask API | Authentication, session checks, scoped action authorization, input validation and error translation | Calls module application services. Browser-supplied actor and scope values carry no authority. |
| Business modules | Entity lifecycle rules, permissions, calculations and atomic mutations | Use public module services and integration events under the backend ownership map. |
| PostgreSQL | Durable domain records, constraints, sessions, audit, idempotency, jobs and outbox | Application and worker use scoped database credentials. PostgreSQL decides authoritative outcomes. |
| Worker | Post-commit notifications, payment reconciliation, integration delivery and scheduled processing | Uses the same module services and policy controls. Runs separately from request handling. |
| Integration adapters | Hardware readings, payment provider requests and results, notifications | Authenticate and validate external inputs. Record provenance and handle retries under domain rules. |
| Recovery and operations | Encrypted backups, controlled restore, audit and telemetry | Privileged operations follow T002 V4. Operational logs exclude secrets and sensitive payment data. |

## End-to-end flows

| Flow | Commit boundary and failure behavior |
|---|---|
| Online milk collection | Authorize branch and device scope, validate quality and resolve effective pricing. Commit the authoritative collection, linked records and audit in one unit. Queue notifications after commit. |
| Offline replay | Accept a scoped draft with a unique operation ID and expected resource version. Revalidate device, actor, policy and current data before committing. Return the original outcome for an accepted replay and route conflicts to review. |
| Stock allocation | Check facility, batch eligibility, expiry and quality hold, then reserve inside a transaction that protects available quantity from concurrent requests. |
| Outgoing payment | Require four distinct identities across preparation, first approval, second authorization and Main Admin execution. Bind approval to the record version. Commit the execution intent before external submission. Reconcile uncertain outcomes before retrying and post only verified results. |
| Batch genealogy | Finalized production and packaging operations record input and output lot relationships with quantities so the system can trace splits, merges and recalls in both directions. |
| Branch recovery | Preview eligible records, verify scope and integrity, require fresh MFA, and preserve newer data, completed payments and accounting entries. Full recovery follows independent authorization. |

## Local development and deployment boundaries

| Concern | Initial design |
|---|---|
| Local workstation | Windows and VS Code. Python virtual environment, Node.js/npm, local PostgreSQL and optional separate worker. |
| Hardware | Simulator first. Confirm protocols and calibration with physical devices before release. |
| Infrastructure | Docker optional locally. PostgreSQL-backed jobs and outbox initially. Redis and Kubernetes are outside the initial footprint. |
| Environments | Separate development, test and production secrets, data and provider credentials. |
| Production | HTTPS, supervised API and worker, controlled migrations, encrypted backup storage and monitoring. T004-N will select the deployment topology. |

## Architecture validation and handoff

- T004-D and T004-E define versioned API contracts, error handling, session and MFA behavior, scope and permission enforcement.
- T004-F, T004-I and T004-J design database constraints, payment reconciliation and batch genealogy. T005 and T006 specify the ER and physical schema.
- T004-G and T004-H define offline replay and device integration contracts. T004-C uses those contracts to design the portal experience.
- T004-K through T004-N define recovery, telemetry, verification and deployment.

Performance targets require benchmarking. Pricing, staffing, provider capabilities, hardware, quality policies and recovery targets require operational validation. Deferred first-login verification and password replacement remain a production-release blocker.
