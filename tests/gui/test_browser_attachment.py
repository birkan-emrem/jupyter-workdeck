from __future__ import annotations

import json
from pathlib import Path

import pytest

import jupyter_workdeck.browser_runtime as browser_runtime


def _state(owner: str = "owner-a", mode: str = "jupyter") -> dict:
    return {
        "ok": True,
        "running": True,
        "owner_session_id": owner,
        "firefox_pid": 101,
        "vnc_pid": 102,
        "xvfb_pid": 103,
        "websockify_pid": 104 if mode == "local" else None,
        "mode": mode,
        "browser_mode": mode,
        "viewer_url": "/workdeck/browser_client?ts=1" if mode == "jupyter" else "http://127.0.0.1:6080/vnc_lite.html",
        "viewer_url_mode": "workdeck-jupyter" if mode == "jupyter" else "direct-localhost",
        "url": "https://google.com",
    }


def _use_state_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, state: dict) -> Path:
    state_file = tmp_path / "browser_session.json"
    state_file.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setattr(browser_runtime, "BROWSER_STATE_FILE", state_file)
    monkeypatch.setattr(browser_runtime, "STATE_DIR", tmp_path)
    monkeypatch.setattr(browser_runtime, "LOGS_DIR", tmp_path / "logs")
    return state_file


def test_dead_state_is_cleaned_before_owner_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    state_file = _use_state_file(monkeypatch, tmp_path, _state())
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: False)
    monkeypatch.setattr(browser_runtime, "_terminate_pid", lambda pid: None)

    status = browser_runtime.browser_status(owner_session_id="owner-b")

    assert status["ok"] is False
    assert status["running"] is False
    assert status["owned_by_another_session"] is False
    assert not state_file.exists()


def test_live_other_owner_is_reported_truthfully(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(browser_runtime, "_load_state", lambda: _state())
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: True)

    status = browser_runtime.browser_status(owner_session_id="owner-b")

    assert status["ok"] is True
    assert status["running"] is True
    assert status["owned_by_current_session"] is False
    assert status["owned_by_another_session"] is True
    assert status["viewer_url"] == ""
    assert "Attach Running" in status["message"]


def test_attach_transfers_owner_and_returns_viewer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    state_file = _use_state_file(monkeypatch, tmp_path, _state())
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: True)

    result = browser_runtime.attach_browser_session(owner_session_id="owner-b")
    saved = json.loads(state_file.read_text(encoding="utf-8"))

    assert result["ok"] is True
    assert result["running"] is True
    assert result["attached"] is True
    assert result["owned_by_current_session"] is True
    assert result["owned_by_another_session"] is False
    assert result["viewer_url"].startswith("/workdeck/browser_client")
    assert saved["owner_session_id"] == "owner-b"


def test_old_owner_cannot_stop_after_attach(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    state_file = _use_state_file(monkeypatch, tmp_path, _state())
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: True)
    monkeypatch.setattr(browser_runtime, "_terminate_pid", lambda pid: None)

    browser_runtime.attach_browser_session(owner_session_id="owner-b")

    with pytest.raises(PermissionError, match="another Workdeck session"):
        browser_runtime.stop_browser_session(owner_session_id="owner-a")

    result = browser_runtime.stop_browser_session(owner_session_id="owner-b")
    assert result["stopped"] is True
    assert not state_file.exists()


def test_start_does_not_silently_reuse_another_owner(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(browser_runtime, "_load_state", lambda: _state())
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: True)
    opened = []
    monkeypatch.setattr(browser_runtime, "_open_in_firefox", lambda url, st: opened.append(url))

    result = browser_runtime.start_browser_session(
        "https://example.com",
        mode="jupyter",
        owner_session_id="owner-b",
    )

    assert result["ok"] is False
    assert result["running"] is True
    assert result["owned_by_another_session"] is True
    assert result["viewer_url"] == ""
    assert opened == []


def test_local_mode_ownership_status_is_preserved(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(browser_runtime, "_load_state", lambda: _state(mode="local"))
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: True)

    status = browser_runtime.browser_status(owner_session_id="owner-a")

    assert status["ok"] is True
    assert status["running"] is True
    assert status["mode"] == "local"
    assert status["owned_by_current_session"] is True
    assert status["viewer_url"].startswith("http://127.0.0.1:")


def test_standalone_frontend_uses_dedicated_attach_api_and_preserves_messages():
    js = Path("src/jupyter_workdeck/frontend/browser.js").read_text(encoding="utf-8")
    server = Path("src/jupyter_workdeck/server.py").read_text(encoding="utf-8")

    assert "async function attach()" in js
    assert "call('attach'" in js
    assert "data.message" in js
    assert "class WorkdeckBrowserAPIHandler" in server
    assert 'action == "attach"' in server
    assert "asyncio.to_thread(browser_manager.attach, owner_user=owner_user)" in server
