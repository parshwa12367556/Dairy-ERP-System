# T002-V3 Final Approval Record

**Project:** Shree Milk Bank - Dairy ERP System  
**Task:** T002 - User Roles and Permission Matrix  
**Version:** 3.0  
**Status:** Finalized  
**Date:** 10 December 2026

## Confirmed Decisions

| Item | Final Decision |
|---|---|
| 1. User roles | 12 predefined roles with three primary portals |
| 2. Farmer registration | Main Admin or Branch Manager; Branch Manager is restricted to own branch |
| 3. Farmer login | Farmer ID with registered phone number as initial password |
| 4. Branch login | Branch ID with manager phone number as initial password |
| 5. First-login security | Deferred for later integration |
| 6. Milk collection entry | Branch Manager and authorized Collection Operator |
| 7. Farmer activation | Branch Manager can activate own-branch farmers after verification |
| 8. Payment execution | Main Admin only for all ERP payments |
| 9. Payment authorization | Independent approval and dual authorization; Main Admin executes |
| 10. Backup and restore | Main Admin has complete ERP scope; Branch Manager has assigned-branch scope |
| 11. Branch restoration approval | Branch Manager may restore eligible own-branch records after MFA and server validation |
| 12. Offline farmer registration | Draft is allowed offline; final ID and activation require synchronization |
| 13. Role assignment | One predefined role per employee; custom roles prohibited |
| 14. Additional changes | No additional changes specified |

## Deferred Security Integration

The first-login phone-possession verification and mandatory password-change workflow is not finalized for immediate implementation. It is recorded as a later integration item.

Existing T002 controls remain in effect: MFA for privileged accounts, branch isolation, field-level protection, independent payment approval, audit preservation, encrypted backups, offline device authorization and Main Admin-only payment execution.
