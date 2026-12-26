import os
import time

import pytest


def test_terminal_builder():
    from jupyter_workdeck.terminal_ui import build_terminal_app
    assert callable(build_terminal_app)


@pytest.mark.skipif(os.name != "posix", reason="PTY terminal backend is POSIX-only for now")
def test_pty_terminal_can_run_command(tmp_path):
    from jupyter_workdeck.terminal_sessions import (
        read_terminal,
        start_terminal,
        stop_terminal,
        write_terminal,
    )

    info = start_terminal(tmp_path, shell="/bin/sh", rows=24, cols=80)
    tid = info["terminal_id"]
    try:
        write_terminal(tid, tmp_path, "printf workdeck-terminal-ok\\n\r")
        deadline = time.time() + 3
        output = ""
        while time.time() < deadline and "workdeck-terminal-ok" not in output:
            output += read_terminal(tid, tmp_path).get("output", "")
            time.sleep(0.05)
        assert "workdeck-terminal-ok" in output
    finally:
        stop_terminal(tid, tmp_path)


def test_terminal_ui_contains_backend_actions(tmp_path):
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.terminal_ui import build_terminal_app

    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_terminal_app(tmp_path, ctx, session_id="sid", capability_token="tok")
    assert "Workdeck Terminal" in html
    assert "terminal_start" in html
    assert "terminal_input" in html
    assert "terminal_read" in html

@pytest.mark.skipif(os.name != "posix", reason="PTY terminal backend is POSIX-only for now")
def test_terminal_status_tracks_file_changes(tmp_path):
    from jupyter_workdeck.terminal_sessions import (
        read_terminal,
        reset_terminal_snapshot,
        start_terminal,
        stop_terminal,
        terminal_status,
        write_terminal,
    )

    info = start_terminal(tmp_path, shell="/bin/sh", rows=24, cols=80)
    tid = info["terminal_id"]
    try:
        write_terminal(tid, tmp_path, "printf hi > terminal_created.txt\n")
        deadline = time.time() + 3
        while time.time() < deadline:
            read_terminal(tid, tmp_path)
            status = terminal_status(tid, tmp_path)
            if status["files"]["created"]:
                break
            time.sleep(0.05)
        status = terminal_status(tid, tmp_path)
        assert status["command_count"] >= 1
        assert any(x["path"] == "terminal_created.txt" for x in status["files"]["created"])
        reset_terminal_snapshot(tid, tmp_path)
        status = terminal_status(tid, tmp_path)
        assert status["files"] == {"created": [], "modified": [], "deleted": []}
    finally:
        stop_terminal(tid, tmp_path)


def test_terminal_ui_exposes_file_tracking_controls(tmp_path):
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.terminal_ui import build_terminal_app

    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_terminal_app(tmp_path, ctx, session_id="sid", capability_token="tok")
    assert "terminal_status" in html
    assert "terminal_reset_snapshot" in html
    assert "Reset files" in html


def test_terminal_status_has_lifecycle_fields(tmp_path):
    from jupyter_workdeck.terminal_sessions import start_terminal, stop_terminal, terminal_status

    info = start_terminal(tmp_path, shell="/bin/sh")
    tid = info["terminal_id"]
    try:
        status = terminal_status(tid, tmp_path)
        assert status["cwd"]
        assert status["uptime_seconds"] >= 0
        assert status["inactive_seconds"] >= 0
    finally:
        stop_terminal(tid, tmp_path)


def test_stop_terminal_is_idempotent(tmp_path):
    from jupyter_workdeck.terminal_sessions import stop_terminal

    result = stop_terminal("missing-terminal", tmp_path)
    assert result["ok"] is True
    assert result["alive"] is False
    assert result["missing"] is True


def test_terminal_ui_has_unload_cleanup_and_cwd_status(tmp_path):
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.terminal_ui import build_terminal_app

    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_terminal_app(tmp_path, ctx, session_id="sid", capability_token="tok")
    assert "stopOnUnload" in html
    assert "pagehide" in html
    assert "cwd" in html
    assert "Same permissions as your normal terminal" in html
