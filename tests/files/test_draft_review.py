from jupyter_workdeck.operations import (
    atomic_write,
    list_backups,
    preview_save_diff,
    read_for_editor,
)
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_preview_save_diff_is_non_mutating(tmp_path):
    p = tmp_path / "draft.txt"
    p.write_text("old\n", encoding="utf-8")
    mtime = p.stat().st_mtime
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)

    result = preview_save_diff(p, "new\n", ctx, expected_mtime=mtime)

    assert result["ok"] is True
    assert result["has_changes"] is True
    assert result["conflict"] is False
    assert "-old" in result["diff"]
    assert "+new" in result["diff"]
    assert p.read_text(encoding="utf-8") == "old\n"
    assert list_backups(p, ctx)["entries"] == []


def test_preview_save_diff_detects_disk_conflict(tmp_path):
    p = tmp_path / "conflict.txt"
    p.write_text("opened\n", encoding="utf-8")
    opened_mtime = p.stat().st_mtime
    p.write_text("changed elsewhere\n", encoding="utf-8")
    # Some test filesystems coalesce immediate writes into the same timestamp.
    # The legacy mtime path can only detect a stale edit when the timestamp
    # token changes; current clients use the content revision token instead.
    p.touch()
    p_mtime = opened_mtime + 1.0
    import os
    os.utime(p, (p_mtime, p_mtime))
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)

    result = preview_save_diff(p, "my draft\n", ctx, expected_mtime=opened_mtime)

    assert result["conflict"] is True
    assert "changed on disk" in result["message"]


def test_content_revision_detects_change_even_when_mtime_is_unchanged(tmp_path):
    p = tmp_path / "revision-conflict.txt"
    p.write_text("opened\n", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    opened = read_for_editor(p, ctx)
    original_mtime = p.stat().st_mtime

    p.write_text("changed elsewhere\n", encoding="utf-8")
    import os
    os.utime(p, (original_mtime, original_mtime))

    result = preview_save_diff(
        p,
        "my draft\n",
        ctx,
        expected_revision=opened["revision"],
    )
    assert result["conflict"] is True


def test_build_app_exposes_optional_review_without_mode_flags(tmp_path):
    (tmp_path / "x.txt").write_text("x", encoding="utf-8")
    ctx = SecurityContext(tmp_path, allow_actions=True, editor=True)

    html = build_app(tmp_path, ctx, actions=True, editor=True)

    assert '"reviewBeforeSave"' not in html
    assert '"draftMode"' not in html
    assert "Review changes" in html
    assert "preview_save" in html


def test_review_apply_still_uses_normal_backup_write(tmp_path):
    p = tmp_path / "save.txt"
    p.write_text("old\n", encoding="utf-8")
    mtime = p.stat().st_mtime
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)

    preview = preview_save_diff(p, "new\n", ctx, expected_mtime=mtime)
    assert preview["has_changes"]
    atomic_write(p, "new\n", ctx, expected_mtime=mtime)

    assert p.read_text(encoding="utf-8") == "new\n"
    assert len(list_backups(p, ctx)["entries"]) == 1
