# T010/T011 development result

PostgreSQL 19.0 on port 5432. Alembic `0003_auth_lifecycle` applied to development and isolated
test. Added `auth_challenges`, `auth_throttles`, `permission_snapshots` and `security_audit`.
Added lifecycle state to accounts and sessions. Verified the runtime role can append audit
events and cannot update or delete them or write the permission snapshot.

## Routes and implemented coverage

All paths below use `/api/v1` and are available only with development or test authentication enabled.

| Area | Routes |
|---|---|
| Sessions | POST `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all`; GET `/auth/me` |
| Credential lifecycle | POST `/auth/phone/request`, `/auth/phone/verify`, `/auth/first-login/password`, `/auth/recovery/request`, `/auth/recovery/reset`, `/auth/reauthenticate`, `/auth/password` |
| MFA | POST `/auth/mfa/enroll`, `/auth/mfa/verify`; login accepts one-time recovery codes |
| Authorization and admin | GET `/auth/permissions`, `/admin/roles`; POST `/admin/accounts`, `/admin/accounts/{id}/deactivate` |

Canonical snapshot seeding verified 672 rows and 7,392 values twice without adding custom roles
or action grants. The allowed administration mutations have named source actions. Read checks
implement organization, branch, personal and facility assignments. All 12 scope codes are
recognized in storage; system, department, audit, laboratory, equipment, business account,
route and warehouse evaluation remains denied until its trusted policy and resource service
exist. No business routes or nine V4 restricted-action handlers were enabled.

| Executed coverage | Relevant canonical scenarios |
|---|---|
| Login, invalid and expired JWT, revoked or disabled account | RT001?RT004; SEC001 for signature tampering |
| Privileged MFA, TOTP and refresh replay, simulator first-login prerequisites | RT023, RT024 and RT054; development coverage of RT034; SEC005 for replay |
| Fresh checks, custom role rejection, organization/branch/facility/owner gates, audit insert | RT005, RT006, RT027, RT028 and RT090 at policy or development API level |
| Canonical seed and unknown-action denial | RT092 at policy level |

These are mappings of exercised behaviors, not a full run of the canonical RT or SEC suites.
Business-dependent scenarios remain pending. Reactivation, role and scope mutation APIs and
arbitrary admin session revocation remain closed pending explicit action contracts and
trusted scope ownership. Production phone delivery, recovery, enrollment operations and
release testing remain blocked. No actual business accounts were seeded.

Verification: 14 original tests and 6 added tests passed. Ruff, dependency checks, Alembic
drift checks and all three health routes passed. No Git commit or push was made.
