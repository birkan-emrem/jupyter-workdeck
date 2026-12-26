import importlib.util

import pytest

from jupyter_workdeck.operations import delete, list_trash, restore_from_trash
from jupyter_workdeck.security import SecurityContext


def test_removed_stale_auth_module():
    assert importlib.util.find_spec("jupyter_workdeck.auth") is None


def test_delete_records_trash_metadata_and_restore(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    source = tmp_path / "notes.txt"
    source.write_text("hello", encoding="utf-8")

    deleted = delete(source, ctx)

    assert not source.exists()
    assert deleted["trash_id"]
    trash = list_trash(ctx)
    assert len(trash["entries"]) == 1
    assert trash["entries"][0]["original_path"] == "notes.txt"

    restored = restore_from_trash(deleted["trash_id"], ctx)

    assert restored["path"] == str(source)
    assert source.read_text(encoding="utf-8") == "hello"
    assert list_trash(ctx)["entries"] == []


def test_restore_requires_new_name_when_original_exists(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    source = tmp_path / "notes.txt"
    source.write_text("old", encoding="utf-8")
    deleted = delete(source, ctx)
    source.write_text("new", encoding="utf-8")

    with pytest.raises(FileExistsError):
        restore_from_trash(deleted["trash_id"], ctx)

    restored = restore_from_trash(deleted["trash_id"], ctx, new_name="notes restored.txt")
    restored_path = tmp_path / "notes restored.txt"
    assert restored["path"] == str(restored_path)
    assert restored_path.read_text(encoding="utf-8") == "old"
    assert source.read_text(encoding="utf-8") == "new"
