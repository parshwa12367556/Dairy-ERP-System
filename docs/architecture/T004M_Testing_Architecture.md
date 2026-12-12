# T004-M Testing architecture

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Use Pytest for service, authorization and PostgreSQL integration tests, Vitest for frontend behavior and Playwright for cross-portal journeys. Map tests to the approved 94 authorization, 36 industry acceptance and 25 workflow scenarios, plus the separate pricing suite.

Use a hardware simulator and payment stubs for failure paths. Test concurrency, duplicate replay and restoration against isolated infrastructure. Define fixtures, CI stages and release gates before implementation.
