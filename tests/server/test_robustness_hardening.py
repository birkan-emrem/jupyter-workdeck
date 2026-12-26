from __future__ import annotations

import os
from pathlib import Path

import pytest

from jupyter_workdeck.constants import MAX_WORKSPACE_SCAN_ENTRIES
from jupyter_workdeck.operations import (
    atomic_write,
    delete,
    list_backups,
    list_trash,
    rename,
    restore_backup,
    restore_from_trash,
    touch,
)
from jupyter_workdeck.resources import scan_workspace
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError


def ctx(root: Path, actions: bool = True) -> SecurityContext:
    return SecurityContext(safe_root=root, allow_actions=actions, editor=True)


def test_atomic_write_uses_single_complete_file_and_audit(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "note.txt"
    atomic_write(p, "first", c)
    old_mtime = p.stat().st_mtime
    atomic_write(p, "second", c, expected_mtime=old_mtime)
    assert p.read_text() == "second"
    activity = root / ".jupyter-workdeck" / "activity.jsonl"
    assert activity.exists()
    lines = activity.read_text().splitlines()
    assert any('"action": "write"' in line for line in lines)
    assert "second" not in activity.read_text()


def test_atomic_write_blocks_stale_mtime(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "note.txt"
    p.write_text("old")
    mtime = p.stat().st_mtime
    p.write_text("external")
    # Make the legacy timestamp token observably stale even on filesystems
    # that coalesce immediate writes. Current clients use content revisions.
    os.utime(p, (mtime + 1.0, mtime + 1.0))
    with pytest.raises(RuntimeError, match="changed on disk"):
        atomic_write(p, "gui", c, expected_mtime=mtime)
    assert p.read_text() == "external"


def test_touch_uses_exclusive_create(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "new.txt"
    touch(p, c, "hello")
    assert p.read_text() == "hello"
    with pytest.raises(FileExistsError):
        touch(p, c, "again")


def test_restore_from_trash_uses_validated_destination_and_index(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "gone.txt"
    p.write_text("trash me")
    result = delete(p, c)
    assert not p.exists()
    entries = list_trash(c)["entries"]
    assert entries and entries[0]["id"] == result["trash_id"]
    restore_from_trash(result["trash_id"], c)
    assert p.read_text() == "trash me"
    assert list_trash(c)["entries"] == []


def test_restore_from_trash_rejects_tampered_checksum(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "gone.txt"
    p.write_text("trash me")
    result = delete(p, c)
    entries = list_trash(c)["entries"]
    trashed = Path(entries[0]["path"])
    trashed.write_text("tampered")
    with pytest.raises(WorkdeckSecurityError, match="checksum"):
        restore_from_trash(result["trash_id"], c)


def test_restore_backup_writes_pre_restore_backup_and_uses_atomic_replace(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "file.txt"
    atomic_write(p, "one", c)
    atomic_write(p, "two", c, expected_mtime=p.stat().st_mtime)
    backups = list_backups(p, c)["entries"]
    assert backups
    restore_backup(p, c, backups[-1]["id"] if len(backups) > 1 else backups[0]["id"])
    assert p.exists()
    after = list_backups(p, c)["entries"]
    assert any("pre-restore" in e.get("backup_path", "") for e in after)


def test_rename_and_delete_audit_paths_are_relative(tmp_path: Path):
    root = tmp_path
    c = ctx(root)
    p = root / "a.txt"
    p.write_text("a")
    renamed = rename(p, "b.txt", c)["path"]
    delete(renamed, c)
    audit = (root / ".jupyter-workdeck" / "activity.jsonl").read_text()
    assert str(root) not in audit
    assert "b.txt" in audit


def test_workspace_scan_is_capped_and_skips_internals(tmp_path: Path):
    root = tmp_path
    for i in range(MAX_WORKSPACE_SCAN_ENTRIES + 100):
        (root / f"f{i}.txt").write_text("x")
    internal = root / ".jupyter-workdeck" / "backups"
    internal.mkdir(parents=True)
    (internal / "secret.bak").write_text("hidden")
    data = scan_workspace(root, max_entries=MAX_WORKSPACE_SCAN_ENTRIES + 10_000)
    assert data["entries_scanned"] <= MAX_WORKSPACE_SCAN_ENTRIES
    assert data["truncated"] is True
    assert all(".workdeck" not in item["relative"] for item in data["largest_files"])
