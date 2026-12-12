# T004 System Architecture

**Status:** In progress. A and B are ready for detailed review. Twelve workstreams remain initial drafts. Architecture approvals: 0/14.

**Baseline:** [T001 SRS](../requirements/T001_SRS_V2.md), [T002 authorization](../requirements/T002_V4_Final_Approval.md) and [T003 workflow closure](../task-reports/T003_Completion_Report.md).

The proposed system uses React, TypeScript and Vite for localized PWA interfaces, HTTPS and REST for communication, Flask for the modular monolith, and PostgreSQL for authoritative data. SQLAlchemy and Alembic support persistence and schema migration. Modules share business services and scoped authorization. Background workers and adapters handle asynchronous work and integration with payment providers and hardware.

| ID | Workstream | Status |
|---|---|---|
| T004-A | [High-level system architecture](T004A_High_Level_Architecture.md) | Detailed design ready for review |
| T004-B | [Flask modular monolith](T004B_Backend_Architecture.md) | Detailed design ready for review |
| T004-C | [Frontend architecture](T004C_Frontend_Architecture.md) | Initial draft |
| T004-D | [REST API architecture](T004D_API_Architecture.md) | Initial draft |
| T004-E | [Authentication and authorization](T004E_Security_Architecture.md) | Initial draft |
| T004-F | [PostgreSQL data architecture](T004F_Database_Architecture.md) | Initial draft |
| T004-G | [Offline synchronization](T004G_Offline_Synchronization.md) | Initial draft |
| T004-H | [Hardware integration](T004H_Hardware_Integration.md) | Initial draft |
| T004-I | [Financial transaction architecture](T004I_Financial_Architecture.md) | Initial draft |
| T004-J | [Batch genealogy and traceability](T004J_Batch_Traceability.md) | Initial draft |
| T004-K | [Backup and disaster recovery](T004K_Disaster_Recovery.md) | Initial draft |
| T004-L | [Logging, monitoring and error handling](T004L_Logging_and_Monitoring.md) | Initial draft |
| T004-M | [Testing architecture](T004M_Testing_Architecture.md) | Initial draft |
| T004-N | [Deployment architecture](T004N_Deployment_Architecture.md) | Initial draft |

## Cross-cutting design requirements

Define transitions by business entity and enforce guards at mutation time. Group related state changes into atomic transactions. Make payment and offline retries idempotent, coordinate concurrent stock allocation, and preserve many-to-many batch genealogy. Expand secondary flows during module design.

The proposed stack and workstream drafts require architecture approval. Production pricing, hardware, quality policy, staffing and financial procedures remain validation dependencies. Deferred first-login security remains a production-release blocker.


## Proposed architecture decisions

All decisions below remain subject to T004 approval. The stage-one drafts apply these options while preserving approved T001 through T003 controls.

| ID | Decision | Proposed selection | Rationale |
|---|---|---|---|
| ADR001 | Architecture pattern | Modular monolith | Keeps module responsibilities explicit while supporting atomic workflows and lightweight operations. |
| ADR002 | Backend framework | Flask | Supports explicit module routing and application services with a small runtime footprint. |
| ADR003 | Frontend framework | React and TypeScript | Provides a shared typed UI for the five portals and staff interfaces. |
| ADR004 | Database | PostgreSQL | Provides one authoritative transactional store. |
| ADR005 | Persistence | SQLAlchemy and Alembic | Centralizes session handling and versioned schema migrations. |
| ADR006 | API communication | Versioned REST | Makes request contracts explicit across portals and integrations. |
| ADR007 | Authentication | JWT, revocable sessions and MFA | Supports authenticated API requests and privileged-action controls. |
| ADR008 | Authorization | Scoped RBAC and explicit action grants | Enforces T002 role, ownership, facility and action policies. |
| ADR009 | Offline storage | PWA and protected IndexedDB | Supports authorized local drafts and replay on reconnect. |
| ADR010 | Financial integrity | Atomic posting and double-entry ledger | Preserves a consistent relationship between verified payments and accounting. |
| ADR011 | Background processing | PostgreSQL-backed jobs and transactional outbox | Keeps application updates and delivery intent together with a lightweight worker. |
| ADR012 | Hardware integration | Adapters and simulator first | Allows contract testing before equipment validation. |
| ADR013 | Traceability | Many-to-many batch genealogy | Captures splits, merges and transformations. |
| ADR014 | Testing | Pytest, Vitest and Playwright | Covers services, frontend and cross-portal workflows. |
| ADR015 | Recovery | Encrypted backups and controlled restore | Supports scoped recovery with integrity checks and audit. |
| ADR016 | Local environment | Lightweight Windows setup | Supports phased development with minimal background services. |

## Detailed design sequence

| Stage | Workstreams | Deliverable |
|---|---|---|
| 1 | A, B | System boundaries and backend ownership |
| 2 | D, E | API and security contracts |
| 3 | F, I, J | Data integrity, financial processing and genealogy |
| 4 | G, H | Offline protocol and hardware contracts |
| 5 | C | Frontend architecture |
| 6 | K, L | Recovery and observability |
| 7 | M, N | Testing and deployment |
| 8 | Consolidation | T004 approval baseline |
