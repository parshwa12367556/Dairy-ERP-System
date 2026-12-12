# T002 V4 Final Approval Record

**Project:** Shree Milk Bank

**Date:** 10 December 2026

**Status:** Finalized for phased implementation

## **1. Approved decisions**

| ID       | Requirement                      | Final decision                                         |
| -------- | -------------------------------- | ------------------------------------------------------ |
| AP-V4-01 | User roles                       | All 21 predefined roles, introduced phase-wise         |
| AP-V4-02 | Distributor authentication       | Secure generated credentials with verified activation  |
| AP-V4-03 | Customer authentication          | Secure generated credentials with verified activation  |
| AP-V4-04 | Employee MFA                     | Mandatory for privileged employees                     |
| AP-V4-05 | Additional offline functionality | Authorized operational drafts with server revalidation |
| AP-V4-06 | Module permissions               | All proposed V4 permissions approved                   |
| AP-V4-07 | Access scopes                    | All 12 approved                                        |
| AP-V4-08 | Authorization corrections        | V4-F01–V4-F09 approved                                 |
| AP-V4-09 | Security business rules          | RB001–RB070 approved                                   |
| AP-V4-10 | Authorization tests              | RT001–RT094 approved as test specifications            |
| AP-V4-11 | Quality release                  | Independent qualified authorization with evidence      |
| AP-V4-12 | Payment security                 | All T002-V3 controls retained                          |
| AP-V4-13 | Earlier requirements             | T001-V2 and T001-A retained                            |

This approval supersedes the approval-pending status of T002-V4. Previously approved V3 security controls remain mandatory.

## **2. Approved authorization corrections**

| Correction | Final approved functionality                                      |
| ---------- | ----------------------------------------------------------------- |
| V4-F01     | Branch Manager reports assigned equipment failures                |
| V4-F02     | Employee submits restricted maintenance requests                  |
| V4-F03     | Maintenance Engineer submits asset disposal requests              |
| V4-F04     | Household Customer downloads own statements                       |
| V4-F05     | Explicit action-level approval authorities                        |
| V4-F06     | Authorized Delivery Agent synchronizes offline delivery drafts    |
| V4-F07     | Independent qualified Quality Inspector releases eligible batches |
| V4-F08     | Distributor submits own-account refund requests                   |
| V4-F09     | Household Customer creates own-account orders through M32         |

These corrections grant only the named operations, not unrestricted access to the associated modules.

## Approved baseline

The approved scope includes 21 predefined roles, five business portals, 12 access scopes, 70 security rules and 94 numbered authorization scenarios. The matrix covers 672 role-module combinations and 7,392 module permission decisions. The nine restricted action grants take effect only where the applicable assignment, policy and record checks pass. Runtime tests executed: zero.

- [Authorization specification](T002_Roles_and_Permissions_V4.md)
- [Permission matrix](T002_Permission_Matrix_V4.csv)
- [Security rules](T002_Security_Business_Rules_V4.md)
- [Authorization scenarios](T002_Authorization_Test_Cases_V4.md)
