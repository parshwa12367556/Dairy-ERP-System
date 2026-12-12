# T002 V4 Security Business Rules

**Status:** Approved specification. Runtime validation pending.

## Approved V3 baseline

| ID | Rule |
|---|---|
| RB001 | Every permission is denied by default. |
| RB002 | Every protected API requires authentication. |
| RB003 | Authorization is always enforced on the backend. |
| RB004 | An employee is assigned exactly one predefined role. |
| RB005 | Custom roles are prohibited in the initial system. |
| RB006 | A branch user can access only assigned branches. |
| RB007 | A farmer can access only personal records. |
| RB008 | Bank details and other sensitive fields require field-level protection. |
| RB009 | MFA is mandatory for privileged accounts. |
| RB010 | Main Admin-only MFA authentication is mandatory for payment execution. |
| RB011 | Only R01 Main Admin can execute all payments. |
| RB012 | The person creating a settlement cannot independently approve it. |
| RB013 | A maker cannot approve or execute the same transaction. |
| RB014 | A dual authorization requirement applies to centralized payment execution after independent approval. |
| RB015 | Posted financial transactions cannot be permanently deleted. |
| RB016 | Financial corrections require reversals or audit-preserving adjustments. |
| RB017 | Historical approved milk prices cannot be overwritten. |
| RB018 | Rate changes require independent approval. |
| RB019 | Collection corrections require controlled approval. |
| RB020 | Offline payments, approvals and accounting posts are prohibited. |
| RB021 | Offline authorization is device-bound and time-limited. |
| RB022 | Offline synchronization revalidates users, roles and transactions. |
| RB023 | Revoked sessions and refresh tokens are rejected. |
| RB024 | Duplicate offline transactions are prevented. |
| RB025 | Audit records cannot be modified by application users, including Main Admin. |
| RB026 | Passwords are never stored in plaintext. |
| RB027 | Failed login attempts trigger lockout and security logging. |
| RB028 | Sensitive exports require explicit permission and audit logging. |
| RB029 | Frontend role visibility never grants API access. |
| RB030 | Administrative privileges cannot bypass financial integrity rules. |
| RB031 | Approval requests must bind to the exact transaction version. |
| RB032 | Changed transaction data invalidates earlier approval. |
| RB033 | Unauthorized bank detail access returns denied or masked data. |
| RB034 | Privileged operations require fresh authentication or re-authentication. |
| RB035 | Session revocation takes effect for every protected API. |
| RB036 | The backend generates unique account and branch identifiers and enforces one current manager per branch login. Replacement revokes the former manager?s branch credentials, sessions and grants. |
| RB037 | Farmer creation is permitted for Main Admin across branches and for Branch Managers in their assigned branch. Final creation and activation require a server-side duplicate and authorization check. |
| RB038 | Temporary phone-based credentials require secure hashing and account protection. Phone-possession verification and mandatory password replacement are deferred security integrations unless separately approved for implementation. |
| RB039 | A Branch Manager may only recover eligible records for the assigned branch. Restores require online authentication, fresh MFA, server validation and audit logging. Complete ERP restores require independent authorization. |
| RB040 | Encrypt backups and exclude full bank details, central accounting and admin credentials from branch backups. Payment history may appear as reference data only. |
| RB041 | Branch restoration preserves newer transactions and completed payments and accounting entries. Recoveries and synchronization enforce duplicate prevention. |
| RB042 | Mark payments as paid and post the corresponding transaction only after bank/provider confirmation or authorized cash evidence. Repeated execution requests must not duplicate a payment. |
| RB043 | Offline registration allows drafts only. The server assigns the final Farmer ID and applies activation controls after synchronization. |
| RB044 | The second payment authorization requires an explicitly authorized R02 Dairy Manager with fresh MFA, distinct from the preparer, first approver and executing Main Admin. The executing Main Admin must also be distinct from the preparer and first approver. Both authorizations bind to the exact payment version. |
| RB045 | A Branch Manager may activate an eligible own-branch farmer after verification. Main Admin may activate an eligible farmer in any branch. |
| RB046 | Authorized branch devices may create encrypted local backups of permitted cached records and queue data. Central restoration requires online validation. |

## Approved V4 additions

| ID | Rule |
|---|---|
| RB047 | Access to a facility requires explicit assignment.                                           |
| RB048 | All new modules must deny access by default.                                                 |
| RB049 | Hardware devices must be registered and authorized before submitting data.                   |
| RB050 | Device readings must preserve their measurement source and identity.                         |
| RB051 | Manual reading changes must be attributable and auditable.                                   |
| RB052 | Technical users cannot independently approve their own critical calibration changes.         |
| RB053 | Laboratory Technicians cannot independently authorize final quality release.                 |
| RB054 | Quality release requires applicable evidence and explicit authorization.                     |
| RB055 | Quarantine must block normal sale, dispatch and production consumption.                      |
| RB056 | Recall closure requires authorized review and reconciliation.                                |
| RB057 | Production recipes require independent approval before activation.                           |
| RB058 | Production users cannot overwrite approved historical recipes.                               |
| RB059 | Material adjustments require explicit permission and audit records.                          |
| RB060 | Cold storage users cannot release quarantined batches independently.                         |
| RB061 | Asset disposal requires controlled authorization.                                            |
| RB062 | Maintenance users cannot execute maintenance payments.                                       |
| RB063 | Packaging users cannot override required product quality release.                            |
| RB064 | Distributors and retailers may access only their own business accounts.                      |
| RB065 | Household customers may access only their own subscriptions and records.                     |
| RB066 | Delivery Agents may access only assigned delivery tasks and necessary contact fields.        |
| RB067 | Customers cannot directly modify financial balances or authorize refunds.                    |
| RB068 | Customer credit changes require independent authorization.                                   |
| RB069 | External integrations cannot bypass existing authentication or authorization.                |
| RB070 | All new payment categories must use the approved centralized payment authorization workflow. |

## Final review action controls

The approved [V4-F01 through V4-F09 corrections](T002_Roles_and_Permissions_V4.md) define individually scoped action grants and named approval authorities. Generic module grants provide no authority to bypass resource assignments, independent approval, fresh MFA, qualification checks or offline revalidation.
