# T004-N Deployment architecture

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Keep local development lightweight with the frontend, Flask API and PostgreSQL. Define distinct development, test and production configurations. Production requires TLS, managed secrets, backed-up data, controlled migrations, health checks and monitoring.

Document how deployments and database migrations are reviewed, rolled out and recovered. Select hosting, worker process supervision and backup storage after verifying capacity, cost and operational constraints.
