# T036 Database Backup, Restore and Disaster Recovery Report

## Initial assessment

The repository had no dedicated backup/restore utility before T036. PostgreSQL
19 custom-format utilities were available. The root `.gitignore` already
excluded database dumps and backup directories. The test database
`smb_erp_test` was at revision `0041_notification_claim_idx`.

## Scope freeze

Retained for first release:

- Existing milk collection and quality workflows.
- FAT/SNF pricing and settlements.
- Core accounting and financial safeguards.
- Existing collection and settlement reports.
- Synthetic notification worker.
- Manufacturing outputs, byproducts and genealogy.
- Recall and quality holds.
- Existing authentication and authorization.

Deferred:

- Additional report domains.
- Real notification provider.
- Production adjustment/disposal workflows.
- Physical manufacturing hardware.

## Implementation

Implemented [database_backup_restore.py](../../backend/scripts/database_backup_restore.py):

- Custom-format `pg_dump`.
- Exact test-source database guard.
- Exact restore-target database guard.
- No-overwrite backup behavior.
- SHA-256 checksum generation.
- Secure metadata with database, timestamp, PostgreSQL version, Alembic revision,
  archive size and backup duration.
- `pg_restore --list` archive verification.
- Configurable retention.
- Latest-valid-backup protection.
- Restore command and post-restore table-count verification.

## Actual backup evidence

- Source database: `smb_erp_test`
- PostgreSQL: 19.0
- Alembic revision: `0041_notification_claim_idx`
- Archive size: 15,620,565 bytes
- Archive: protected session backup area, outside Git
- SHA-256:
  `29f1e427e59631c3f64d1790003a670b600a85e7ecc1aa5a3fd670775748ad06`
- Backup verification: `BACKUP_VERIFIED`
- Backup archive was inspected with `pg_restore --list`
- Measured backup duration: 2.047 seconds

The final rerun using the updated utility will measure and record backup duration
in metadata.

## Actual restore evidence

Status: **BLOCKED**

`CREATE DATABASE smb_erp_restore_test` was not executed because:

- `smb_erp_restore_test` was confirmed absent.
- The available test/runtime roles did not have usable database-creation
  privileges.
- No administrator credential was available through the configured environment.

No restore was executed, no development or production database was touched,
and no restore target was overwritten.

On 2026-12-18, a bounded restore attempt was also launched against the exact
target `smb_erp_restore_test` using a verified backup. It did not return within
the bounded wait and was stopped; no target database was created or changed.

## RPO and RTO

- RPO: **Not measured**; no configured production backup schedule was verified.
- RTO: **Blocked**; no successful restore-test database recovery was performed.
- Backup duration: **2.047 seconds** for the verified custom-format rerun; no RTO
  measurement may be inferred from verification.

## Test evidence

Backup utility unit tests:

- 9 passed.

Full PostgreSQL backend suite:

- 128 passed, 0 failed, 0 skipped.

Coverage includes:

- Database name guards.
- Successful backup metadata.
- Command failure.
- Empty archive rejection.
- Duplicate archive protection.
- Checksum mismatch.
- Unsafe restore target.
- Latest-backup retention protection.

Mock tests do not substitute for an actual restore.

## Remaining requirements

Before T036 can be COMPLETE:

1. Provide an authorized PostgreSQL migration/administrator account.
2. Create `smb_erp_restore_test`.
3. Confirm it remains absent before creation.
4. Run actual restore.
5. Verify Alembic head and critical record counts.
6. Measure restore and recovery duration.
7. Verify financial journal balance.

## Final status

**PARTIALLY COMPLETE**

Backup creation and verification are implemented. Actual restore, RTO and
recovery-point evidence remain blocked by unavailable restore-database
administrator access.
