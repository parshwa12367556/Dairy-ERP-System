import argparse
import hashlib
import json
import os
import subprocess  # nosec B404 - fixed PostgreSQL utility paths, no shell
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

BACKUP_EXT = ".backup"
METADATA_EXT = ".json"
CHECKSUM_EXT = ".sha256"
TEST_DATABASE = "smb_erp_test"
RESTORE_DATABASE = "smb_erp_restore_test"


def fail(message, code=2):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(code)


def database_url(environment="TEST_DATABASE_URL"):
    url = os.getenv(environment)
    if not url:
        fail(f"{environment} is required")
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError, TypeError):
        fail("invalid database URL")
    if parsed.drivername != "postgresql+psycopg":
        fail("database URL must use postgresql+psycopg")
    return parsed


def safe_test_database(parsed):
    database = parsed.database or ""
    if database != TEST_DATABASE or not database.endswith("_test"):
        fail(f"refusing database {database}; expected {TEST_DATABASE}")


def safe_restore_database(database):
    if database != RESTORE_DATABASE or not database.endswith("_restore_test"):
        fail(f"refusing restore target {database}; expected {RESTORE_DATABASE}")


def pg_tools():
    pg_dump = os.getenv("PG_DUMP", r"C:\Program Files\PostgreSQL\19\bin\pg_dump.exe")
    pg_restore = os.getenv("PG_RESTORE", r"C:\Program Files\PostgreSQL\19\bin\pg_restore.exe")
    psql = os.getenv("PSQL", r"C:\Program Files\PostgreSQL\19\bin\psql.exe")
    return pg_dump, pg_restore, psql


def connection_args(parsed):
    args = [
        "-h", parsed.host or "127.0.0.1",
        "-p", str(parsed.port or 5432),
        "-U", parsed.username or "",
        "-d", parsed.database or "",
    ]
    return args


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def backup_directory(value=None):
    path = Path(value or os.getenv("BACKUP_DIR") or "database_backups").resolve()
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except (AttributeError, PermissionError, OSError):
        pass
    return path


def run(command, purpose):
    try:
        result = subprocess.run(command, check=False, capture_output=True)  # nosec B603 - validated executable and argument list
    except FileNotFoundError:
        fail(f"{purpose}: PostgreSQL executable not found")
    except OSError as exc:
        fail(f"{purpose}: unable to execute PostgreSQL utility: {exc}")
    if result.returncode != 0:
        error = result.stderr.decode("utf-8", "replace").strip()
        fail(f"{purpose} failed with exit code {result.returncode}: {error}")
    return result


def pg_version():
    parsed = database_url("TEST_DATABASE_URL")
    _, _, psql = pg_tools()
    result = run(
        [psql, *connection_args(parsed), "-X", "-Atc", "select version();"],
        "PostgreSQL version query",
    )
    return result.stdout.decode("utf-8", "replace").strip()


def alembic_revision(parsed):
    _, _, psql = pg_tools()
    result = run(
        [psql, *connection_args(parsed), "-X", "-Atc",
         "select version_num from alembic_version;"],
        "Alembic revision query",
    )
    return result.stdout.decode("utf-8", "replace").strip()


def create_backup(output=None):
    parsed = database_url()
    safe_test_database(parsed)
    directory = backup_directory()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    token = uuid4().hex[:8]
    base = output if output else directory / f"smb_erp_test_{stamp}_{token}{BACKUP_EXT}"
    archive = Path(base).resolve()
    if archive.suffix != BACKUP_EXT:
        fail(f"backup filename must end with {BACKUP_EXT}")
    if archive.exists():
        fail("backup file already exists; overwrite is prohibited")
    if not archive.parent.exists():
        fail("backup directory does not exist")

    pg_dump, _, _ = pg_tools()
    started = time.monotonic()
    run(
        [pg_dump, "-Fc", "-Z", "9", "-f", str(archive), *connection_args(parsed)],
        "PostgreSQL backup",
    )
    elapsed_seconds = time.monotonic() - started
    if not archive.is_file() or archive.stat().st_size == 0:
        fail("backup file is missing or empty")
    try:
        os.chmod(archive, 0o600)
    except (AttributeError, PermissionError, OSError):
        pass

    checksum = sha256(archive)
    checksum_path = archive.with_suffix(archive.suffix + CHECKSUM_EXT)
    metadata_path = archive.with_suffix(archive.suffix + METADATA_EXT)
    if checksum_path.exists() or metadata_path.exists():
        fail("backup metadata file already exists")
    checksum_path.write_text(checksum + "  " + archive.name + "\n", encoding="ascii")
    metadata = {
        "database": parsed.database,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "postgresql_version": pg_version(),
        "alembic_revision": alembic_revision(parsed),
        "backup_format": "custom",
        "archive_name": archive.name,
        "archive_size_bytes": archive.stat().st_size,
        "sha256": checksum,
        "backup_duration_seconds": round(elapsed_seconds, 3),
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(checksum_path, 0o600)
        os.chmod(metadata_path, 0o600)
    except (AttributeError, PermissionError, OSError):
        pass
    print(json.dumps({
        "archive": str(archive),
        "checksum": str(checksum_path),
        "metadata": str(metadata_path),
        "database": parsed.database,
        "size_bytes": archive.stat().st_size,
        "sha256": checksum,
    }))


def verify_backup(archive_name, output=False):
    directory = backup_directory()
    archive = Path(archive_name).resolve()
    if not str(archive).startswith(str(directory)):
        fail("backup path is outside the configured backup directory")
    if not archive.is_file():
        fail("backup file does not exist")
    checksum_path = archive.with_suffix(archive.suffix + CHECKSUM_EXT)
    metadata_path = archive.with_suffix(archive.suffix + METADATA_EXT)
    if not checksum_path.is_file():
        fail("SHA-256 checksum file is missing")
    if not metadata_path.is_file():
        fail("backup metadata file is missing")
    expected = checksum_path.read_text(encoding="ascii").split()[0]
    actual = sha256(archive)
    if actual != expected:
        fail("backup SHA-256 mismatch")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("database") != TEST_DATABASE:
        fail("backup metadata database mismatch")
    if metadata.get("sha256") != actual:
        fail("backup metadata checksum mismatch")
    pg_dump, pg_restore, _ = pg_tools()
    del pg_dump
    run([pg_restore, "--list", str(archive)], "Backup archive inspection")
    result = {
        "archive": str(archive),
        "database": metadata["database"],
        "sha256": actual,
        "verified": True,
    }
    print(json.dumps(result) if output else "BACKUP_VERIFIED")


def inspect_database(database):
    parsed = database_url("TEST_DATABASE_URL")
    safe_test_database(parsed)
    if database != parsed.database:
        fail("source database mismatch")


def restore_backup(archive_name, target_database=RESTORE_DATABASE):
    safe_restore_database(target_database)
    directory = backup_directory()
    archive = Path(archive_name).resolve()
    if not str(archive).startswith(str(directory)):
        fail("backup path is outside the configured backup directory")
    verify_backup(str(archive))

    source = database_url()
    _, pg_restore, psql = pg_tools()
    parsed_target = source.set(database=target_database)
    args = [pg_restore, "--clean", "--if-exists", "--no-owner",
            "-d", target_database, "-h", parsed_target.host or "127.0.0.1",
            "-p", str(parsed_target.port or 5432), "-U", parsed_target.username or "", str(archive)]
    run(args, "PostgreSQL restore")

    revision = alembic_revision(parsed_target)
    result = run(
        [psql, *connection_args(parsed_target), "-X", "-Atc",
         ("select count(*) from organizations; "
          "select count(*) from branches; "
          "select count(*) from collection_drafts; "
          "select count(*) from journal_entries;")],
        "Restored database verification",
    )
    print(json.dumps({
        "target_database": target_database,
        "alembic_revision": revision,
        "critical_counts": result.stdout.decode("utf-8", "replace").strip().splitlines(),
        "restored": True,
    }))


def apply_retention(daily=7, weekly=4, monthly=12, directory=None):
    if min(daily, weekly, monthly) < 0:
        fail("retention values must be non-negative")
    directory = backup_directory(directory)
    now = datetime.now(UTC)
    archives = sorted(directory.glob(f"*{BACKUP_EXT}"), key=lambda path: path.stat().st_mtime)
    keep = set()
    valid = []
    for archive in archives:
        checksum = archive.with_suffix(archive.suffix + CHECKSUM_EXT)
        metadata = archive.with_suffix(archive.suffix + METADATA_EXT)
        if not checksum.is_file() or not metadata.is_file():
            continue
        try:
            if sha256(archive) != checksum.read_text(encoding="ascii").split()[0]:
                continue
        except (OSError, IndexError):
            continue
        valid.append(archive)
    if not valid:
        print("RETENTION_OK deleted=0")
        return
    keep.add(valid[-1])
    for archive in valid:
        created = datetime.fromtimestamp(archive.stat().st_mtime, UTC)
        age = now - created
        if age <= timedelta(days=daily):
            keep.add(archive)
        if created.weekday() == 6 and age <= timedelta(days=weekly * 7):
            keep.add(archive)
        if created.day == 1 and age <= timedelta(days=monthly * 31):
            keep.add(archive)
    deleted = 0
    for archive in valid:
        if archive not in keep:
            archive.unlink()
            archive.with_suffix(archive.suffix + CHECKSUM_EXT).unlink(missing_ok=True)
            archive.with_suffix(archive.suffix + METADATA_EXT).unlink(missing_ok=True)
            deleted += 1
    print(f"RETENTION_OK deleted={deleted}")


def build_parser():
    parser = argparse.ArgumentParser(description="Safe PostgreSQL backup and restore utility")
    sub = parser.add_subparsers(dest="command", required=True)

    backup = sub.add_parser("backup")
    backup.add_argument("--output")

    verify = sub.add_parser("verify")
    verify.add_argument("archive")

    restore = sub.add_parser("restore")
    restore.add_argument("archive")
    restore.add_argument("--target-database", default=RESTORE_DATABASE)

    retention = sub.add_parser("retention")
    retention.add_argument("--daily", type=int, default=7)
    retention.add_argument("--weekly", type=int, default=4)
    retention.add_argument("--monthly", type=int, default=12)
    retention.add_argument("--directory")
    return parser


def main():
    args = build_parser().parse_args()
    if args.command == "backup":
        create_backup(args.output)
    elif args.command == "verify":
        verify_backup(args.archive)
    elif args.command == "restore":
        restore_backup(args.archive, args.target_database)
    elif args.command == "retention":
        apply_retention(args.daily, args.weekly, args.monthly, args.directory)


if __name__ == "__main__":
    main()
