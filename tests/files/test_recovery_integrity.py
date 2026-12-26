from __future__ import annotations

import os

import pytest

from jupyter_workdeck import operations
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError, authorize


@pytest.fixture
def project(tmp_path):
    return SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink and permissions")
@pytest.mark.parametrize("part", [".jupyter-workdeck", "locks", "backups"])
def test_recovery_rejects_directory_links(project, part):
    root = project.safe_root
    folder = root / "notes"
    folder.mkdir(mode=0o755)
    mode = folder.stat().st_mode
    link = root / ".jupyter-workdeck"
    if part != ".jupyter-workdeck":
        link.mkdir(mode=0o700)
        link = link / part
    link.symlink_to(folder, target_is_directory=True)
    file = root / "item.txt"
    file.write_text("before")
    with pytest.raises(WorkdeckSecurityError):
        operations.atomic_write(file, "after", project)
    assert file.read_text() == "before"
    assert not list(folder.iterdir()) and folder.stat().st_mode == mode


def test_nested_recovery_data_is_private(project):
    with pytest.raises(WorkdeckSecurityError):
        authorize(project.safe_root / "child" / ".jupyter-workdeck" / "activity.jsonl", "read", project)


def test_recovery_protects_unrelated_targets(project):
    first, second = [project.safe_root / name for name in ("notes.txt", "keep.txt")]
    first.write_text("old")
    second.write_text("original")
    operations.atomic_write(first, "new", project)
    backup_id = operations.list_backups(first, project)["entries"][0]["id"]
    with pytest.raises(WorkdeckSecurityError):
        operations.restore_backup(second, project, backup_id)
    with pytest.raises(FileExistsError):
        operations.restore_backup(first, project, backup_id, new_name=second.name)
    assert second.read_text() == "original" and first.read_text() == "new"


@pytest.mark.skipif(os.name != "posix", reason="POSIX filename length")
def test_long_filename_can_be_saved_trashed_and_recovered(project):
    file = project.safe_root / ("n" * 250 + ".txt")
    file.write_text("one")
    operations.atomic_write(file, "two", project)
    item = operations.delete(file, project)
    assert not file.exists()
    operations.restore_from_trash(item["trash_id"], project)
    assert file.read_text() == "two"
