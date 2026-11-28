import json
import sqlite3
from types import SimpleNamespace

import pytest

from app.runtime import active_tasks, missing_dependencies, source_fingerprint


def test_dependency_sync_detects_missing_and_changed_pins_offline(tmp_path, monkeypatch):
    from importlib import metadata
    (tmp_path / "requirements.lock").write_text("# fixture\nfirst==1.0\nchanged==2.0\nmissing==3.0\n")
    def installed(name):
        if name == "missing":
            raise metadata.PackageNotFoundError(name)
        return "1.0"
    monkeypatch.setattr(metadata, "version", installed)
    assert missing_dependencies(tmp_path) == ["changed", "missing"]


def test_dependency_sync_verifies_pinned_archive_from_installed_metadata(tmp_path, monkeypatch):
    from importlib import metadata

    source = "https://example.org/pt.zip"
    digest = "a" * 64
    lock = tmp_path / "requirements.lock"
    lock.write_text(f"pan-bie-qi @ {source}#sha256={digest} # archive\n")
    receipt = {"url": source, "archive_info": {"hashes": {"sha256": digest}}}
    monkeypatch.setattr(
        metadata, "distribution",
        lambda _name: SimpleNamespace(read_text=lambda _file: json.dumps(receipt)),
    )
    assert missing_dependencies(tmp_path) == []
    receipt["archive_info"]["hashes"]["sha256"] = "b" * 64
    assert missing_dependencies(tmp_path) == ["pan-bie-qi"]
    lock.write_text(f"pan-bie-qi @ {source}\n")
    with pytest.raises(ValueError, match="pinned by SHA-256"):
        missing_dependencies(tmp_path)


def test_source_fingerprint_changes_with_code_or_lock_but_not_private_data(tmp_path):
    (tmp_path / "app").mkdir()
    code = tmp_path / "app/main.py"
    code.write_text("first")
    lock = tmp_path / "requirements.lock"
    lock.write_text("first")
    first = source_fingerprint(tmp_path)
    (tmp_path / "private.db").write_text("synthetic")
    assert source_fingerprint(tmp_path) == first
    code.write_text("second")
    second = source_fingerprint(tmp_path)
    assert second != first
    lock.write_text("second")
    assert source_fingerprint(tmp_path) != second


def test_active_tasks_reads_only_counts_and_does_not_create_missing_database(tmp_path):
    assert active_tasks(tmp_path) == 0
    assert list(tmp_path.iterdir()) == []
    with sqlite3.connect(tmp_path / "xinxin.sqlite3") as db:
        db.execute("CREATE TABLE runs(status TEXT)")
        db.executemany("INSERT INTO runs VALUES(?)", [(status,) for status in ["queued", "running", "cancelling", "completed", "failed"]])
    assert active_tasks(tmp_path) == 3
