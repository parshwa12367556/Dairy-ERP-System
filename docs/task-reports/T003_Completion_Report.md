# T003 Final Validation and Closure Report

**Date:** 10 December 2026

**Status:** Finalized on 10 December 2026.

- [T002 V4 approval](../requirements/T002_V4_Final_Approval.md) covers 21 roles and all nine restricted action corrections.
- [T003 business workflows](../workflows/T003_Business_Workflows.md) cover M01 through M32.
- [Workflow catalog](../workflows/T003_Workflow_Catalog.csv) maps 32 unique workflow IDs to the matching modules.
- [Workflow test cases](../workflows/T003_Workflow_Test_Cases.md) document WT001 through WT025. Runtime execution remains pending.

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

Three of the ten foundation tasks are finalized. T004 is in progress.


## Validation results

Verified 32 workflow definitions against 32 catalog mappings. The test inventory comprises 94 authorization scenarios, 36 industry acceptance scenarios and 25 workflow scenarios, totaling 155. The separate T001-A pricing suite is outside that count. Runtime executions: zero. Reproduced CSV validation against the approved V3 matrix and V4 source tables. All 672 combinations and 7,392 permission values matched, including 123 inherited rows.

## Review corrections and architecture handoff

| ID | Disposition |
|---|---|
| T003-F01 | Replaced exported collection, settlement, FEFO, chilling tank, cold-chain chart and subscription controls with static examples. |
| T003-F02 | Added text transition sequences for key entities to preserve the workflow behavior in the document. T004 will detail transition events and guards. |
| T003-F03 | Keep transition rules separate by entity. Define each allowed transition, actor, guard and failure result during architecture and module design. |
| T003-F04 | Define atomic database boundaries for related collection, stock and ledger updates. Use reliable event delivery where external systems prevent a single transaction. |
| T003-F05 | Persist payment idempotency keys and reconcile uncertain provider outcomes before any retry. Tie verified payment to a single posting. |
| T003-F06 | Protect eligible stock allocation against concurrent reservations with database concurrency controls and quantity constraints. |
| T003-F07 | Revalidate authorizations and record versions during offline replay. Record conflicts for authorized reconciliation without silent overwrite. |
| T003-F08 | Carry many-to-many input-output batch genealogy through T004 architecture, T005 ER design and T006 schema. Record quantities for splits, merges and transformations. |
| T003-F09 | For each secondary flow, specify actors, actions, permissions, exceptions, outputs and acceptance checks during module design. |

## Proposed T004 workstreams

| ID | Architecture component | Priority |
|---|---|---|
| T004-A | High-level system architecture | Critical |
| T004-B | Flask modular monolith and module boundaries | Critical |
| T004-C | React and TypeScript frontend, five portals and restricted staff interfaces | High |
| T004-D | REST API architecture | Critical |
| T004-E | Authentication and authorization | Critical |
| T004-F | PostgreSQL data architecture | Critical |
| T004-G | Offline synchronization | Critical |
| T004-H | Hardware adapters and integration | High |
| T004-I | Financial transaction architecture | Critical |
| T004-J | Batch genealogy and traceability | Critical |
| T004-K | Backup and disaster recovery | Critical |
| T004-L | Logging, monitoring and error handling | High |
| T004-M | Testing architecture | High |
| T004-N | Deployment architecture | High |


## Proposed technical blueprint

Five business portals and restricted staff interfaces share a localized React, TypeScript and Vite frontend with PWA support. The proposed stack uses Tailwind CSS for styling and IndexedDB for authorized offline data. HTTPS and REST connect the frontend to a Flask modular monolith. The API uses OpenAPI, JWT and server-enforced RBAC with scoped action grants.

SQLAlchemy and Alembic support the service and persistence layers. PostgreSQL is the authoritative store. T004 defines the interfaces for hardware adapters, offline synchronization, background jobs, encrypted backups, audit logging and payment providers. The proposed testing tools are Pytest, Vitest and Playwright. Development tooling includes Git, GitHub and VS Code. Library versions, security settings and deployment components remain technical design decisions.

The proposed deliverables are an architecture overview and one design document per workstream, under `docs/architecture/`.

## Approval and release gates

T003 closed with 12 of 12 milestones complete. The 32 workflows, 25 acceptance scenarios and nine review dispositions form the finalized baseline. The [T004 architecture drafts](../architecture/T004_System_Architecture.md) carry forward the technical work.

Actual pricing, quality policies, hardware specifications, staffing and financial procedures remain implementation dependencies. First-login phone verification and mandatory password replacement remain a production-release blocker. Detailed state guards and database constraints are carried into technical design.
