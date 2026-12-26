from __future__ import annotations

import os
from pathlib import Path

import pytest

import jupyter_workdeck.browser_runtime as browser_runtime
import jupyter_workdeck.terminal_sessions as terminals
from jupyter_workdeck.operations import atomic_write, read_for_editor
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.sessions import create_session, get_session, revoke_session


def test_revision_token_detects_same_mtime_content_change(tmp_path: Path):
    target = tmp_path / "note.txt"
    target.write_text("first", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    opened = read_for_editor(target, ctx)
    original_ns = target.stat().st_mtime_ns
    target.write_text("other", encoding="utf-8")
    os.utime(target, ns=(original_ns, original_ns))
    with pytest.raises(RuntimeError, match="changed on disk"):
        atomic_write(target, "saved", ctx, opened["mtime"], opened["revision"])


def test_revision_token_is_returned_after_save(tmp_path: Path):
    target = tmp_path / "note.txt"
    target.write_text("first", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    opened = read_for_editor(target, ctx)
    result = atomic_write(target, "second", ctx, opened["mtime"], opened["revision"])
    assert isinstance(result["revision"], str)
    prefix, size, digest = result["revision"].split(":", 2)
    assert prefix == "wdrev1"
    assert int(size) == len("second")
    assert len(digest) == 64


def test_session_can_be_revoked(tmp_path: Path):
    sess, token = create_session(tmp_path, actions=False, editor=False, allow_sensitive=False,
                                 max_insert_bytes=100, max_edit_bytes=100, ttl_seconds=120)
    assert get_session(sess.session_id, token).session_id == sess.session_id
    revoke_session(sess.session_id, sess.expires_at)
    with pytest.raises(PermissionError, match="Revoked"):
        get_session(sess.session_id, token)


def test_token_ttl_is_capped(tmp_path: Path):
    sess, _ = create_session(tmp_path, actions=False, editor=False, allow_sensitive=False,
                             max_insert_bytes=100, max_edit_bytes=100, ttl_seconds=99_999)
    assert 0 < sess.expires_at - sess.created_at <= 8 * 60 * 60


def test_terminal_input_limit(monkeypatch):
    class Proc:
        pid = 1
        def poll(self): return None
    term = terminals.TerminalSession("x", Path("/"), "/bin/sh", -1, Proc())
    monkeypatch.setattr(terminals, "MAX_TERMINAL_INPUT_BYTES", 4)
    with pytest.raises(RuntimeError, match="exceeds"):
        term.write("12345")


def test_browser_owner_is_enforced(monkeypatch):
    state = {"owner_session_id": "owner-a", "firefox_pid": 1, "vnc_pid": 2, "xvfb_pid": 3, "mode": "jupyter", "viewer_url": "/workdeck/browser_client"}
    monkeypatch.setattr(browser_runtime, "_load_state", lambda: dict(state))
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: True)
    status = browser_runtime.browser_status(owner_session_id="owner-b")
    assert status["ok"] is True
    assert status["running"] is True
    assert status["owned_by_another_session"] is True
    assert status["owned_by_current_session"] is False
    assert status["viewer_url"] == ""
    with pytest.raises(PermissionError, match="another Workdeck session"):
        browser_runtime.stop_browser_session(owner_session_id="owner-b")
