# T004-E Authentication and authorization

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Apply the approved T002 V4 role, scope and action checks centrally, with independent identity and record-state guards enforced in each sensitive service. Use short-lived JWT access tokens and revocable sessions. Require fresh MFA for privileged actions under the approved policy. Verify distributor and household account activation using secure generated credentials.

Revalidate all offline submissions and record security events without credentials or financial secrets. Deferred first-login verification and password replacement remain a production-release gate for phone-based initial credentials. Token storage, recovery and deployment configurations require design review.
