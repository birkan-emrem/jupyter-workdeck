import json
from pathlib import Path

import pytest

from jupyter_workdeck.operations import (
    atomic_write,
    delete,
    diff_backup,
    list_backups,
    list_trash,
    restore_from_trash,
)
from jupyter_workdeck.preview import preview_file
from jupyter_workdeck.security import (
    SecurityContext,
    WorkdeckSecurityError,
    authorize,
    validate_filename,
)
from jupyter_workdeck.tree import list_dir


def ctx(root: Path, actions: bool = True) -> SecurityContext:
    return SecurityContext(root, allow_actions=actions, editor=True)


def test_parent_traversal_is_blocked(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    with pytest.raises(WorkdeckSecurityError):
        authorize(tmp_path / ".." / outside.name, "preview", ctx(tmp_path))


def test_workdeck_internal_is_hidden_from_tree_and_normal_preview(tmp_path):
    (tmp_path / "visible.txt").write_text("ok", encoding="utf-8")
    internal = tmp_path / ".jupyter-workdeck" / "backups"
    internal.mkdir(parents=True)
    (internal / "secret-index.json").write_text("[]", encoding="utf-8")
    listing = list_dir(tmp_path, ctx(tmp_path, actions=False))
    assert ".workdeck" not in {item["name"] for item in listing["items"]}
    with pytest.raises(WorkdeckSecurityError):
        preview_file(internal / "secret-index.json", ctx(tmp_path, actions=False))


def test_sensitive_file_is_listed_blocked_and_not_editable(tmp_path):
    env = tmp_path / ".env"
    env.write_text("API_KEY=fake", encoding="utf-8")
    assert ".env" not in [f["name"] for f in list_dir(tmp_path, ctx(tmp_path, actions=True))["items"]]
    listing = list_dir(tmp_path, ctx(tmp_path, actions=True), show_hidden=True)
    item = next(i for i in listing["items"] if i["name"] == ".env")
    assert item["blocked"] is True
    assert item["editable"] is False
    with pytest.raises(WorkdeckSecurityError):
        preview_file(env, ctx(tmp_path, actions=False))


def test_symlink_escape_preview_and_write_are_blocked(tmp_path):
    outside = tmp_path.parent / "outside-secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    with pytest.raises(WorkdeckSecurityError):
        preview_file(link, ctx(tmp_path, actions=False))
    with pytest.raises(WorkdeckSecurityError):
        atomic_write(link, "new", ctx(tmp_path, actions=True))


def test_validate_filename_blocks_cross_platform_bad_names():
    for name in ["../x", "a/b", "CON", "NUL.txt", "trailing.", "trailing "]:
        with pytest.raises(WorkdeckSecurityError):
            validate_filename(name)


def test_large_preview_is_limited(tmp_path):
    p = tmp_path / "large.txt"
    p.write_text("x" * 2000, encoding="utf-8")
    small_ctx = SecurityContext(tmp_path, allow_actions=False, max_preview_bytes=100)
    data = preview_file(p, small_ctx)
    assert data["kind"] == "metadata"
    assert "too large" in data["message"].lower()


def test_tampered_trash_metadata_is_ignored_or_blocked(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("a", encoding="utf-8")
    c = ctx(tmp_path, actions=True)
    result = delete(p, c)
    assert list_trash(c)["entries"]
    index = tmp_path / ".jupyter-workdeck" / "trash" / ".jupyter-workdeck-trash-index.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    data[0]["original_path"] = "../escape.txt"
    index.write_text(json.dumps(data), encoding="utf-8")
    assert list_trash(c)["entries"] == []
    with pytest.raises(WorkdeckSecurityError):
        restore_from_trash(result["trash_id"], c)


def test_tampered_backup_checksum_is_blocked(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("one", encoding="utf-8")
    c = ctx(tmp_path, actions=True)
    atomic_write(p, "two", c)
    entries = list_backups(p, c)["entries"]
    assert entries
    index = tmp_path / ".jupyter-workdeck" / "backups" / ".jupyter-workdeck-backup-index.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    data[0]["sha256"] = "0" * 64
    index.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(WorkdeckSecurityError):
        diff_backup(p, c, data[0]["id"])
