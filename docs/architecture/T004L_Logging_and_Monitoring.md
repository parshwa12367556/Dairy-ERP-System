# T004-L Logging, monitoring and error handling

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Emit structured logs with correlation IDs that connect API calls, worker jobs and provider requests. Keep application diagnostics separate from immutable audit events. Avoid credentials, tokens, full bank data and sensitive personal fields in telemetry.

Track sync conflicts, payment reconciliation backlog, backup freshness, authorization failures and job failures. Set alerts and escalation ownership after operations confirms thresholds and staffing.
