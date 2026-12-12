# T003 Transaction States

**Status:** Finalized workflow baseline.

[Complete workflow specification](T003_Business_Workflows.md)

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
