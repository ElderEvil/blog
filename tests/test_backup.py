import sqlite3
from contextlib import closing
from pathlib import Path
from textwrap import dedent
from types import ModuleType
from unittest.mock import Mock

import pytest


@pytest.fixture
def backup(tmp_path, monkeypatch):
    # Exercise the actual ConfigMap payload without adding a YAML dependency.
    manifest = Path("k8s/cronjob-backup.yaml").read_text()
    source = dedent(manifest.split("  backup.py: |\n")[1].split("\n---")[0])
    script = ModuleType("backup")
    monkeypatch.setenv("AWS_S3_ENDPOINT_URL", "https://storage.invalid")
    monkeypatch.setenv("BACKUP_BUCKET", "private-test")
    monkeypatch.setenv("AWS_STORAGE_BUCKET_NAME", "media-test")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    exec(compile(source, "backup.py", "exec"), script.__dict__)
    script.DB_PATH = tmp_path / "source.sqlite3"
    return script


def test_uploads_checked_wal_snapshot_and_probes_each_key(backup, tmp_path, monkeypatch):
    client = Mock()
    monkeypatch.setattr(backup.boto3, "client", Mock(return_value=client))
    connection = Mock()
    connection.getresponse.return_value.status = 403
    monkeypatch.setattr(backup, "HTTPSConnection", Mock(return_value=connection))
    with closing(sqlite3.connect(backup.DB_PATH)) as live:
        live.execute("PRAGMA journal_mode=WAL")
        live.execute("CREATE TABLE entries (value)")
        live.execute("INSERT INTO entries VALUES (42)")
        live.commit()
        live.execute("INSERT INTO entries VALUES (99)")
        backup.main()

    uploads = [call.kwargs for call in client.put_object.call_args_list]
    assert len(uploads) == 2
    assert uploads[0]["Key"] != uploads[1]["Key"]
    assert uploads[0]["Body"] == uploads[1]["Body"]
    assert [call.args for call in connection.request.call_args_list] == [
        ("GET", "/private-test/" + u["Key"]) for u in uploads
    ]
    for upload in uploads:
        assert upload["Bucket"] == "private-test"
        assert upload["Key"].startswith("db-backup/")
    restored = tmp_path / "restored.sqlite3"
    restored.write_bytes(uploads[0]["Body"])
    with closing(sqlite3.connect(restored)) as db:
        assert db.execute("SELECT * FROM entries").fetchall() == [(42,)]


@pytest.mark.parametrize("status", [200, 206, 302, 403, 404, 500, None])
def test_only_anonymous_forbidden_passes(backup, monkeypatch, status):
    connection = Mock()
    factory = Mock(return_value=connection)
    monkeypatch.setattr(backup, "HTTPSConnection", factory)
    connection.getresponse.return_value.status = status
    if status is None:
        connection.getresponse.side_effect = TimeoutError
    if status == 403:
        backup.check_private("db-backup/test")
    else:
        with pytest.raises(TimeoutError if status is None else RuntimeError):
            backup.check_private("db-backup/test")
    factory.assert_called_once_with("storage.invalid", timeout=30)
    connection.request.assert_called_once_with("GET", "/private-test/db-backup/test")
    connection.close.assert_called_once()


def test_failed_integrity_check_prevents_upload(backup, monkeypatch):
    client = Mock()
    monkeypatch.setattr(backup.boto3, "client", Mock(return_value=client))
    with closing(sqlite3.connect(backup.DB_PATH)) as db:
        db.execute("CREATE TABLE entries (value INTEGER CHECK(value > 0))")
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute("INSERT INTO entries VALUES (-1)")
        db.commit()
    with pytest.raises(RuntimeError, match="integrity"):
        backup.main()
    client.put_object.assert_not_called()


def test_data_mount_is_writable_for_wal():
    job = Path("k8s/cronjob-backup.yaml").read_text().split("\n---")[1]
    assert "readOnly" not in job
