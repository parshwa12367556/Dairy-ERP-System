# PostgreSQL Database Backup and Restore

## Backup architecture

Backups use PostgreSQL `pg_dump` custom format. A backup is accompanied by:

- A SHA-256 checksum file.
- JSON metadata containing database name, UTC timestamp, PostgreSQL version,
  Alembic revision, archive size and backup duration.
- Secure local filesystem permissions where supported.

The utility is [database_backup_restore.py](../../backend/scripts/database_backup_restore.py).

## Database names

Allowed source:

- `smb_erp_test`

Allowed restore target:

- `smb_erp_restore_test`

Development and production databases are never accepted by the utility.

## Required utilities

- `pg_dump`
- `pg_restore`
- `psql`
- PostgreSQL 19 or a compatible recovery environment

## Required credentials

Use a dedicated backup account or a migration/test owner with read/backup access.
The application runtime account must not receive superuser privileges.
Passwords must remain in the protected `PGPASSFILE` or secure environment
configuration. Do not put credentials in URLs, metadata or command logs.

## Create a backup

```powershell
cd backend
$env:TEST_DATABASE_URL="postgresql+psycopg://smb_erp_test@127.0.0.1:5432/smb_erp_test"
$env:PGPASSFILE="C:\private\pgpass"
$env:BACKUP_DIR="C:\private\shree-milk-bank\backups"
.\.venv\Scripts\python.exe scripts/database_backup_restore.py backup
```

## Verify a backup

```powershell
.\.venv\Scripts\python.exe scripts/database_backup_restore.py verify `
  "C:\private\shree-milk-bank\backups\smb_erp_test_...backup"
```

Verification checks:

- Archive exists and is non-empty.
- SHA-256 matches the checksum file.
- Metadata database is `smb_erp_test`.
- Metadata checksum matches the archive.
- `pg_restore --list` can inspect the custom archive.

## Restore procedure

An administrator must first create and verify an isolated
`smb_erp_restore_test` database. The target database must be absent before
creation and must never be `smb_erp_dev` or production.

Example restore command:

```powershell
.\.venv\Scripts\python.exe scripts/database_backup_restore.py restore `
  "C:\private\shree-milk-bank\backups\smb_erp_test_...backup" `
  --target-database smb_erp_restore_test
```

After restore:

1. Verify the Alembic revision.
2. Verify critical table counts.
3. Verify organizations and branches.
4. Verify journal debit/credit integrity.
5. Verify collections and settlements.
6. Verify inventory and manufacturing records.
7. Run read-only application health checks.

## Retention

Defaults:

- Daily: 7 retained backups.
- Weekly: 4 retained weekly backups.
- Monthly: 12 retained monthly backups.

Retention protects the latest valid backup and does not delete a valid backup
outside the configured keep window if it is the latest.

```powershell
.\.venv\Scripts\python.exe scripts/database_backup_restore.py retention `
  --daily 7 --weekly 4 --monthly 12
```

## Encryption

No backup encryption was automatically applied in this implementation. If
encrypted storage is required, encrypt the custom-format archive and checksum
outside the utility using an approved enterprise encryption workflow. Off-device
encrypted storage is a deployment requirement.

Do not claim encryption if it was not applied and verified.

## Troubleshooting

- `pg_dump executable not found`: set `PG_DUMP` to the installed utility path.
- `target database mismatch`: verify the target name exactly.
- `checksum mismatch`: do not restore; obtain or regenerate the backup.
- `database or role not found`: verify credentials and target database creation.
- Restore failure: stop and preserve the backup for forensic review.

## Recovery checklist

- Target database name is correct.
- Source backup checksum is valid.
- Custom archive inspection succeeds.
- Restore command exits successfully.
- Alembic head matches the backup metadata.
- Critical record counts are compared.
- Financial journals balance.
- Organization and branch counts are expected.
- Application read-only health checks pass.
