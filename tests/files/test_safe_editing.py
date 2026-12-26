from jupyter_workdeck.operations import atomic_write, diff_backup, list_backups, restore_backup
from jupyter_workdeck.security import SecurityContext


def test_backup_history_diff_and_restore(tmp_path):
    p = tmp_path / "config.txt"
    p.write_text("alpha\n", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)

    atomic_write(p, "beta\n", ctx, expected_mtime=p.stat().st_mtime)
    history = list_backups(p, ctx)
    assert history["ok"] is True
    assert len(history["entries"]) == 1
    assert history["entries"][0]["original_path"] == "config.txt"

    d = diff_backup(p, ctx, history["entries"][0]["id"])
    assert "-alpha" in d["diff"]
    assert "+beta" in d["diff"]

    restored = restore_backup(p, ctx, history["entries"][0]["id"], new_name="config_restored.txt")
    assert restored["ok"] is True
    assert (tmp_path / "config_restored.txt").read_text(encoding="utf-8") == "alpha\n"


def test_restore_backup_over_existing_creates_prerestore_backup(tmp_path):
    p = tmp_path / "notes.md"
    p.write_text("first\n", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    atomic_write(p, "second\n", ctx, expected_mtime=p.stat().st_mtime)
    bid = list_backups(p, ctx)["entries"][0]["id"]
    restore_backup(p, ctx, bid)
    assert p.read_text(encoding="utf-8") == "first\n"
    entries = list_backups(p, ctx)["entries"]
    assert len(entries) >= 2
    assert any("pre-restore" in e.get("backup_path", "") for e in entries)
