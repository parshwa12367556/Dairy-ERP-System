# T002 V4 Authorization Test Cases

**Status:** Approved specification. Runtime validation pending.

## Approved V3 baseline

| ID | Scenario | Expected result |
|---|---|---|
| RT001 | Valid login with correct credentials | Authentication succeeds |
| RT002 | Invalid or expired token | HTTP 401 |
| RT003 | Disabled or revoked account | Access denied |
| RT004 | Unauthorized API operation | HTTP 403 |
| RT005 | Branch A user requests Branch B record | HTTP 403 or intentionally hidden 404 |
| RT006 | Farmer requests another farmer statement | HTTP 403 |
| RT007 | Collection operator changes FAT/SNF rate | HTTP 403 |
| RT008 | Collection operator tries final rate approval | HTTP 403 |
| RT009 | Accountant approves own settlement | HTTP 403 |
| RT010 | Dairy Manager executes payment | HTTP 403 |
| RT011 | Main Admin executes unapproved settlement | HTTP 403 |
| RT012 | Main Admin executes approved settlement with fresh MFA and valid second authorization from a separately authorized Dairy Manager | Payment authorized |
| RT013 | Main Admin deletes posted payment | HTTP 403 |
| RT014 | Auditor modifies a record | HTTP 403 |
| RT015 | Authorized offline milk collection | Queued locally |
| RT016 | Offline user attempts payment | HTTP 403 or local denial |
| RT017 | Offline approval attempt | HTTP 403 or local denial |
| RT018 | Duplicate offline transaction synchronized | One accepted posting only |
| RT019 | Revoked user synchronizes pending records | Revalidation and quarantine |
| RT020 | Unauthorized sensitive export | HTTP 403 |
| RT021 | Multiple roles are manually assigned | Assignment denied under one-role policy |
| RT022 | Transaction changes after approval | Approval invalidated |
| RT023 | Privileged account without MFA | Privileged login denied |
| RT024 | Reused revoked refresh token | HTTP 401 |
| RT025 | Expired offline authorization grant | Offline operation denied |
| RT026 | User attempts unauthorized bank detail access | Denied or masked |
| RT027 | Custom role creation attempt | HTTP 403 or feature disabled |
| RT028 | Critical operation succeeds | Audit record generated |
| RT029 | Frontend manually changes role | No additional backend access |
| RT030 | Payment provider reports failed transfer | Payment remains failed or pending |
| RT031 | Main Admin creates a branch and concurrent creations request IDs | Authorized branches created with unique IDs |
| RT032 | Main Admin or Branch Manager registers an eligible farmer within scope | Pending account created with an organization-wide unique Farmer ID |
| RT033 | Branch Manager submits another branch ID during farmer registration | Request denied and no out-of-scope account created |
| RT034 | Farmer or Branch Manager uses the initial phone password | Temporary credential remains protected; later possession verification and password replacement integration is pending |
| RT035 | Branch Manager registers and verifies an eligible own-branch farmer | Activation allowed by Branch Manager; account remains inactive if verification is incomplete |
| RT036 | Branch Manager changes FAT/SNF rates | HTTP 403 |
| RT037 | Branch Manager or Accountant executes any payment category | HTTP 403 |
| RT038 | Main Admin attempts payment without second verified authorization | Execution denied |
| RT039 | Payment execution or confirmation is retried | At most one payment and one accounting posting |
| RT040 | Branch Manager creates and downloads an assigned-branch backup | Authorized encrypted backup excludes prohibited data |
| RT041 | Branch Manager restores eligible own-branch records | Allowed after fresh MFA and validation, with an audit record |
| RT042 | Branch Manager restores another branch or the complete ERP | Denied and no records modified |
| RT043 | Branch restore encounters newer data, duplicates or completed payment and accounting records | Protected records preserved and no duplicates created |
| RT044 | Application user including Main Admin edits or erases audit history | HTTP 403 |
| RT045 | Replaced manager attempts branch login, refresh or synchronization | Access denied and queued records follow revocation handling |
| RT046 | Offline farmer draft is captured | Draft only. Server issues the final ID after successful synchronization and validation. |
| RT047 | Main Admin starts complete ERP restoration without independent authorization | Denied |
| RT048 | Payment preparer, first approver or executing Main Admin attempts to supply the second authorization | Denied |
| RT049 | Dairy Manager supplies second authorization without explicit assignment or fresh MFA | Denied |
| RT050 | Authorized branch device creates an offline backup | Encrypted backup contains only permitted branch cache and queued operations |
| RT051 | Branch Manager attempts central restore offline | Denied |
| RT052 | Branch Manager tries to approve an expense they submitted | Denied |
| RT053 | Branch Manager activates a verified own-branch farmer | Account activated and action audited |
| RT054 | Branch Manager attempts privileged access without MFA | Access denied |

## Approved V4 additions

| ID | Scenario | Expected result |
|---|---|---|
| RT055   | Unregistered AMCS device submits readings                       | Denied                             |
| RT056   | Operator accesses another branch's analyzer                     | Denied                             |
| RT057   | Assigned operator captures valid AMCS readings                  | Allowed                            |
| RT058   | Unauthorized user modifies calibration settings                 | Denied                             |
| RT059   | Branch Manager accesses own BMC                                 | Allowed                            |
| RT060   | Branch Manager accesses unrelated chilling centre               | Denied                             |
| RT061   | Laboratory Technician records authorized test results           | Allowed                            |
| RT062   | Laboratory Technician independently releases product batch      | Denied                             |
| RT063   | Authorized independent quality reviewer releases eligible batch | Allowed                            |
| RT064   | User dispatches quarantined product                             | Denied                             |
| RT065   | Unauthorized employee initiates organization-wide recall        | Denied                             |
| RT066   | Recall closed without required reconciliation                   | Denied                             |
| RT067   | Production Manager creates recipe draft                         | Allowed                            |
| RT068   | Production Manager approves own recipe                          | Denied                             |
| RT069   | User modifies historical approved recipe                        | Denied                             |
| RT070   | Cold Storage Operator records assigned facility temperature     | Allowed                            |
| RT071   | Cold Storage Operator changes approved temperature policy       | Denied                             |
| RT072   | Maintenance Engineer creates work order                         | Allowed                            |
| RT073   | Maintenance Engineer executes supplier payment                  | Denied                             |
| RT074   | Branch Manager disposes of asset without authorization          | Denied                             |
| RT075   | Packaging Supervisor creates assigned packaging batch           | Allowed                            |
| RT076   | Packaging Supervisor bypasses quality release                   | Denied                             |
| RT077   | Distributor places own order                                    | Allowed                            |
| RT078   | Distributor requests another distributor's invoice              | Denied                             |
| RT079   | Distributor attempts to change own credit limit                 | Denied                             |
| RT080   | Household customer pauses own subscription                      | Allowed                            |
| RT081   | Customer accesses another customer's subscription               | Denied                             |
| RT082   | Customer modifies wallet balance directly                       | Denied                             |
| RT083   | Sales Manager executes customer refund                          | Denied                             |
| RT084   | Delivery Agent views assigned delivery                          | Allowed                            |
| RT085   | Delivery Agent views unrelated route                            | Denied                             |
| RT086   | Offline user attempts final product release                     | Denied                             |
| RT087   | Offline delivery record is synchronized twice                   | One accepted delivery confirmation |
| RT088   | Main Admin bypasses required payment authorization              | Denied                             |
| RT089   | Approved Admin payment is executed and verified                 | Allowed                            |
| RT090   | Privileged role accesses another unassigned facility            | Denied                             |
| RT091   | Auditor modifies production record                              | Denied                             |
| RT092   | New role receives an unauthorized module permission             | Denied                             |
| RT093   | Employee assigned multiple predefined roles                     | Denied                             |
| RT094   | Critical new module operation succeeds                          | Audit record generated             |

## Final review acceptance checks

These checks cover approved corrections V4-F01 through V4-F09. They supplement the 94 numbered scenarios.

| Finding | Verify allowed case | Verify denied case |
|---|---|---|
| V4-F01 | R03 reports a failure for assigned equipment | Cross-branch equipment and configuration changes |
| V4-F02 | R10 submits a request for an assigned asset | Listing assets, opening work orders or approving requests |
| V4-F03 | R15 requests disposal of an assigned asset | R15 approves or finalizes their own disposal request |
| V4-F04 | R21 downloads its own M32 statement | Other-account statements and M17 access |
| V4-F05 | Independent approver with the named action and fresh MFA approves an eligible record | Same-person approval, generic approval alone or missing scope |
| V4-F06 | R20 synchronizes an assigned draft once when enabled | Disabled policy, revoked grant, stale assignment and duplicate posting |
| V4-F07 | Separately authorized, qualified R05 releases an eligible batch with evidence | Missing qualification, scope, evidence, fresh MFA or independence |
| V4-F08 | R19 requests a refund for its own eligible invoice | Other-account invoice, self-approval and payment execution |
| V4-F09 | R21 creates an own-account order in M32 | Other-account order, client price override and M12 creation |
