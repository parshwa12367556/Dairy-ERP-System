# T004-D REST API architecture

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Publish a versioned OpenAPI contract for REST endpoints. Define typed request and response schemas, scope-aware filtering, stable pagination and structured error responses with correlation IDs. Use explicit commands for approvals, reversals, payment execution and release actions so their guards and audit requirements are visible.

Require idempotency keys for replayable writes and resource versions where concurrent editing matters. Obtain branch and user scope from the authenticated context. Finalize endpoint and status-code contracts by domain in T004.
