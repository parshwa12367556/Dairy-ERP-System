# T002 - Authorization Test Cases

| Test ID | Scenario | Expected Result |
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
