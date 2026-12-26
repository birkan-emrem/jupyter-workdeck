from jupyter_workdeck.constants import VERSION
from jupyter_workdeck.resources import get_session_lens, scan_workspace
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_scan_workspace_counts_and_largest_files(tmp_path):
    (tmp_path / "a.txt").write_text("abc", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("hello world", encoding="utf-8")
    stats = scan_workspace(tmp_path)
    assert stats["files"] == 2
    assert stats["folders"] == 1
    assert stats["size_bytes"] >= 14
    assert stats["largest_files"][0]["relative"] == "sub/b.txt"


def test_session_lens_returns_workspace_disk_and_process(tmp_path):
    (tmp_path / "out.txt").write_text("data", encoding="utf-8")
    ctx = SecurityContext(tmp_path, allow_actions=True, editor=False)
    data = get_session_lens(tmp_path, ctx)
    assert data["ok"] is True
    assert data["version"] == VERSION
    assert data["workspace"]["files"] == 1
    assert "free_bytes" in data["disk"]
    assert "pid" in data["process"]
    assert "psutil_available" in data["process"]


def test_build_app_includes_live_workspace_payload(tmp_path):
    (tmp_path / "x.txt").write_text("x", encoding="utf-8")
    ctx = SecurityContext(tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session=True, watch=True, snapshot=True, refresh=2)
    assert '"sessionLens": true' in html
    assert '"watch": true' in html
    assert '"snapshot": true' in html
    assert "Session Lens Pro" in html
    assert "Live Workspace" in html
