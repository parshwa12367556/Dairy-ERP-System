# T004-G Offline synchronization

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Use IndexedDB for permitted cached data and queued operation envelopes. Record an operation ID, actor and device identifiers, resource scope and expected version. Use time-limited offline grants. Reauthenticate and revalidate every queued operation on replay, and return the recorded result for an already accepted operation.

Quarantine stale or conflicting edits for authorized reconciliation. Financial approval, final quality release and central restoration remain online. Define local data protection, cache limits, grant expiry and the replay protocol during this workstream.
