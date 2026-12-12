# T003 Workflow Test Cases

**Status:** Finalized workflow baseline.

[Complete workflow specification](T003_Business_Workflows.md)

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

Runtime scenarios executed: zero.
