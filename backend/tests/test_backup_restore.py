import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scripts.database_backup_restore as backup


def test_database_name_guards(monkeypatch):
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://runtime@127.0.0.1:5432/smb_erp_dev",
    )
    with pytest.raises(SystemExit):
        backup.safe_test_database(make_url(os.environ["TEST_DATABASE_URL"]))
    with pytest.raises(SystemExit):
        backup.safe_restore_database("smb_erp_test")
    backup.safe_restore_database("smb_erp_restore_test")


def test_create_backup_success(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://smb_erp_test@127.0.0.1:5432/smb_erp_test",
    )
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("PG_DUMP", "pg_dump")
    monkeypatch.setenv("PG_RESTORE", "pg_restore")
    monkeypatch.setenv("PSQL", "psql")
    output = tmp_path / "smb_erp_test_valid.backup"

    def fake_run(command, purpose):
        if purpose == "PostgreSQL backup":
            Path(command[command.index("-f") + 1]).write_bytes(b"synthetic-backup")
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        if purpose == "PostgreSQL version query":
            return SimpleNamespace(returncode=0, stdout=b"PostgreSQL 19.0", stderr=b"")
        if purpose == "Alembic revision query":
            return SimpleNamespace(returncode=0, stdout=b"0041_notification_claim_idx", stderr=b"")
        raise AssertionError(purpose)

    monkeypatch.setattr(backup, "run", fake_run)
    backup.create_backup(output)
    assert output.is_file()
    assert output.stat().st_size > 0
    assert output.with_suffix(output.suffix + ".sha256").is_file()
    metadata = json.loads(output.with_suffix(output.suffix + ".json").read_text())
    assert metadata["database"] == "smb_erp_test"
    assert metadata["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()


def test_backup_command_failure(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://smb_erp_test@127.0.0.1:5432/smb_erp_test",
    )
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))

    def fake_run(command, purpose):
        return SimpleNamespace(returncode=1, stdout=b"", stderr=b"simulated secret-free failure")

    monkeypatch.setattr(backup, "run", lambda command, purpose: (
        (_ for _ in ()).throw(SystemExit(2))
    ))
    monkeypatch.setattr(backup.subprocess, "run", lambda *args, **kwargs: (
        subprocess.CompletedProcess(args[0], 1, b"", b"simulated secret-free failure")
    ))
    with pytest.raises(SystemExit):
        backup.create_backup(tmp_path / "smb_erp_test_failed.backup")


def test_empty_backup_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://smb_erp_test@127.0.0.1:5432/smb_erp_test",
    )
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("PG_DUMP", "pg_dump")
    output = tmp_path / "smb_erp_test_empty.backup"

    def fake_run(command, purpose):
        if purpose == "PostgreSQL backup":
            Path(command[command.index("-f") + 1]).write_bytes(b"")
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        raise AssertionError(purpose)

    monkeypatch.setattr(backup, "run", fake_run)
    with pytest.raises(SystemExit):
        backup.create_backup(output)


def test_checksum_mismatch(monkeypatch, tmp_path):
    archive = tmp_path / "smb_erp_test_test.backup"
    archive.write_bytes(b"archive")
    checksum = archive.with_suffix(archive.suffix + ".sha256")
    checksum.write_text("0" * 64 + "  " + archive.name + "\n")
    archive.with_suffix(archive.suffix + ".json").write_text(
        json.dumps({"database": "smb_erp_test", "sha256": "0" * 64}),
    )
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        backup.verify_backup(str(archive))


def test_duplicate_and_unsafe_restore_target(monkeypatch, tmp_path):
    output = tmp_path / "smb_erp_test_duplicate.backup"
    output.write_bytes(b"archive")
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://smb_erp_test@127.0.0.1:5432/smb_erp_test",
    )
    with pytest.raises(SystemExit):
        backup.safe_restore_database("smb_erp_test")
    with pytest.raises(SystemExit):
        backup.create_backup(output)


def test_retention_preserves_latest(monkeypatch, tmp_path):
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    first = tmp_path / "first.backup"
    latest = tmp_path / "latest.backup"
    first.write_bytes(b"first")
    latest.write_bytes(b"latest")
    for archive in (first, latest):
        archive.with_suffix(archive.suffix + ".sha256").write_text(
            hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name + "\n"
        )
        archive.with_suffix(archive.suffix + ".json").write_text(
            json.dumps({"database": "smb_erp_test"})
        )
    backup.apply_retention(daily=0, weekly=0, monthly=0, directory=str(tmp_path))
    assert latest.is_file()


def test_restore_command_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://smb_erp_test@127.0.0.1:5432/smb_erp_test",
    )
    archive = tmp_path / "smb_erp_test_restore.backup"
    archive.write_bytes(b"synthetic")
    archive.with_suffix(archive.suffix + ".sha256").write_text(
        hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name + "\n"
    )
    archive.with_suffix(archive.suffix + ".json").write_text(
        json.dumps({"database": "smb_erp_test", "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()})
    )

    def fake_run(command, purpose):
        if purpose == "Backup archive inspection":
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        if purpose == "PostgreSQL restore":
            raise SystemExit(2)
        raise AssertionError(purpose)

    monkeypatch.setattr(backup, "run", fake_run)
    with pytest.raises(SystemExit):
        backup.restore_backup(str(archive), "smb_erp_restore_test")


def test_metadata_validation_rejects_wrong_database(monkeypatch, tmp_path):
    archive = tmp_path / "smb_erp_test_metadata.backup"
    archive.write_bytes(b"synthetic")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + ".sha256").write_text(
        checksum + "  " + archive.name + "\n"
    )
    archive.with_suffix(archive.suffix + ".json").write_text(
        json.dumps({"database": "smb_erp_dev", "sha256": checksum})
    )
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        backup.verify_backup(str(archive))
