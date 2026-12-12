# Logical ER and initial migration

The catalogue below reuses the T004 logical entities. It is an ownership and relationship proposal,
not the physical schema. A foreign key is many-to-one by default. Declared business uniqueness,
optional references and version histories narrow cardinality. The six migrated tables are
organizations, branches, facilities, farmers, collection drafts and idempotency records. A
draft is deliberately separate from a finalized collection. Scoped composite foreign keys
prevent cross-organization or cross-branch references in this slice. Remaining rows are proposed
for later implementation and do not authorize feature development or permission seeding.

| Owner | Logical entity and PK | FK targets | Invariant |
|---|---|---|---|
| M01 | account / account_id | None | unique account login identity |
| M01 | device_grant / device_grant_id | account,device | expiring revision and action scope; device assignment checked |
| M01 | session / session_id | account | unique refresh token digest; revoke by account or session family |
| M02 | approval_decision / approval_decision_id | approval_request,account | unique decision step; independent eligible actor |
| M02 | approval_request / approval_request_id | account | version-bound reusable approval aggregate; shares T004-E ownership contract |
| M02 | role / role_id | None | unique approved role code |
| M02 | role_assignment / role_assignment_id | account,role | at most one current employee role |
| M02 | scope_assignment / scope_assignment_id | role_assignment | unique scope kind and typed target; explicit assignment |
| M03 | branch / branch_id | None | unique branch code |
| M03 | manager_assignment / manager_assignment_id | branch,account | at most one active manager per branch |
| M04 | farmer / farmer_id | account,branch | unique farmer code; scoped activation |
| M05 | collection / collection_id | farmer,branch,rate_version | unique authoritative operation identity; positive quantity |
| M06 | quality_release / quality_release_id | batch,quality_result | independent qualified release and evidence version |
| M06 | quality_result / quality_result_id | collection | required sample evidence; preserve measurement revisions |
| M07 | rate_version / rate_version_id | None | immutable effective rate; prevent overlapping applicability |
| M08 | payable / payable_id | None | unique typed source event identity; settlement or approved liability |
| M08 | payment_attempt / payment_attempt_id | payment_intent | unique intent and attempt number; unique provider key |
| M08 | payment_evidence / payment_evidence_id | payment_attempt | unique source namespace and event identifier |
| M08 | payment_intent / payment_intent_id | payable,approval_request | unique logical obligation and authorized version |
| M08 | settlement / settlement_id | farmer | unique farmer and business cycle; versioned status |
| M08 | settlement_allocation / settlement_allocation_id | settlement,collection | unique allocated earning or governed partial allocation |
| M09 | reservation / reservation_id | stock_position | positive quantity; guarded availability update |
| M09 | stock_movement / stock_movement_id | batch,stock_position | unique operation reference per movement leg |
| M09 | stock_position / stock_position_id | batch,facility | unique lot and storage location; nonnegative quantity |
| M10 | supplier / supplier_id | None | unique supplier reference |
| M11 | purchase_order / purchase_order_id | supplier | scoped approval and versioned commercial terms |
| M11 | purchase_receipt / purchase_receipt_id | purchase_order,facility | immutable received quantities |
| M12 | sales_order / sales_order_id | customer | one commercial order shared by both customer portals |
| M12 | shipment_line / shipment_line_id | sales_order,batch,dispatch | positive delivered quantity; immutable lot allocation |
| M13 | expense_claim / expense_claim_id | account,branch | submitter and approval authority recorded separately |
| M14 | financial_period / financial_period_id | None | non-overlapping posting periods per book |
| M14 | journal / journal_id | financial_period,journal | unique source posting key; optional reversal reference |
| M14 | journal_line / journal_line_id | journal,ledger_account | one-sided positive amount; journal balances before posting |
| M14 | ledger_account / ledger_account_id | None | unique effective account code |
| M14 | party_balance_entry / party_balance_entry_id | journal_line | immutable advance deduction receivable or payable allocation |
| M15 | attendance / attendance_id | employee | unique employee and approved attendance occurrence |
| M15 | employee / employee_id | account,branch | unique employee identifier and individual account link |
| M16 | dispatch / dispatch_id | branch,facility | scoped route and custody transaction |
| M16 | transport_load / transport_load_id | dispatch,batch | shipment or tanker manifest linkage and evidence |
| M17 | report_export / report_export_id | account | record approved filter scope and expiry |
| M18 | notification / notification_id | account | deduplicated delivery per business event and recipient |
| M19 | audit_event / audit_event_id | account | immutable actor action and version; actor optional only for system events |
| M20 | backup_manifest / backup_manifest_id | branch | scope and integrity metadata; full scope distinguished explicitly |
| M20 | restore_request / restore_request_id | account,branch | branch nullable only for authorized full restore |
| M21 | production_run / production_run_id | recipe_version,facility | approved recipe version and unique run reference |
| M22 | customer / customer_id | account | unique commercial account reference; scoped contacts |
| M23 | setting_version / setting_version_id | None | immutable policy version with effective date |
| M24 | device / device_id | facility,branch | unique equipment assignment and device identity |
| M24 | device_reading / device_reading_id | device,collection | unique source event; collection link optional until correlated |
| M25 | chilling_intake / chilling_intake_id | facility,collection,batch | unique intake event with accepted quantity and unit |
| M25 | facility / facility_id | branch | canonical assigned operating facility and location reference |
| M26 | batch / batch_id | facility | unique lot identity and immutable origin reference |
| M26 | batch_hold / batch_hold_id | batch,recall | versioned hold with explicit release evidence; recall link optional |
| M26 | recall / recall_id | account | scoped recall open until independent authorized closure |
| M26 | recall_affected_lot / recall_affected_lot_id | recall,batch | unique recall lot pair; preserve quantity and closure evidence |
| M26 | transformation / transformation_id | facility | finalized event with positive input and output quantities |
| M26 | transformation_lot / transformation_lot_id | transformation,batch | unique transformation lot and input/output side |
| M27 | recipe_version / recipe_version_id | facility | immutable approved recipe and BOM version |
| M28 | excursion / excursion_id | facility | link affected lot evidence through movement and exposure interval |
| M28 | temperature_reading / temperature_reading_id | device,facility | unique sensor event and capture sequence |
| M29 | asset / asset_id | facility | unique asset reference and current assignment |
| M29 | maintenance_request / maintenance_request_id | asset,account | named action scope and distinct approval |
| M30 | packaging_run / packaging_run_id | production_run,facility | source/output genealogy uses M26 |
| M31 | distributor_profile / distributor_profile_id | customer | separate portal settings for shared commercial account |
| M31 | distributor_refund_request / distributor_refund_request_id | sales_order,customer | own-account request only; execution via M08 |
| M32 | delivery_confirmation / delivery_confirmation_id | subscription,shipment_line | replay-safe confirmation tied to assigned delivery |
| M32 | subscription / subscription_id | customer | scoped effective schedule |

The recovered V4 matrix contains 672 unique role/module rows and eleven Yes/No decisions per
row. No permissions were seeded. Canonical action grants and authentication are separate from
database scope constraints.


## Relationships to refine before later migrations

- M02 permissions bind predefined roles to actions. Branch and facility assignments bind
  an account's effective scope to concrete resources. M03 owns department and location
  references, and M05 owns the shift occurrence linked to finalized collections.
- M01 MFA credentials, challenges and refresh-token families belong to accounts and
  sessions. Device grants connect the session actor, approved device and scoped actions.
- Quality measurements and acceptance link to a collection and the applicable rate
  snapshot. Journal reversals preserve posted history. Finance and stock facts use
  separate exact decimal units and independently reviewed constraints.
- The platform outbox references a committed business event. Background jobs carry a
  durable deduplication key and retry state. Reuse the persistent idempotency capability
  for externally replayable mutating commands.
