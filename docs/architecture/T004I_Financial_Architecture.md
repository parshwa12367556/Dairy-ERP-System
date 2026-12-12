# T004-I Financial transaction architecture

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Implement the four distinct payment identities approved in T002. Bind approvals to a specific settlement version and require fresh MFA for the relevant privileged steps. Only Main Admin executes outgoing payments. Provider verification or authorized cash evidence precedes paid status and one balanced posting.

Use durable payment idempotency identifiers and reconcile uncertain responses before retrying. Keep payment, posting and correction histories traceable. Confirm provider integration, cash evidence, cutoffs, tax treatment and accounting recognition policies before production use.
