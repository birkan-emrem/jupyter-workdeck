from __future__ import annotations

import hashlib
import inspect
from pathlib import Path

import pytest

import jupyter_workdeck.browser_runtime as browser_runtime
from jupyter_workdeck import workspace
from jupyter_workdeck.operations import atomic_write, read_for_editor
from jupyter_workdeck.security import SecurityContext

ROOT = Path(__file__).resolve().parents[2]


def test_workspace_public_api_uses_optional_review_action_not_mode_flags():
    parameters = inspect.signature(workspace).parameters
    assert "review_before_save" not in parameters
    assert "draft" not in parameters
    source = (ROOT / "src/jupyter_workdeck/frontend/desktop.js").read_text(encoding="utf-8")
    assert "onclick='reviewActive()'" in source
    assert "The normal Save button writes directly" in source
    assert "reviewBeforeSave" not in source
    assert "draftMode" not in source


def test_revision_is_opaque_string_and_legacy_mapping_ignores_rounded_mtime(tmp_path: Path):
    target = tmp_path / "note.txt"
    target.write_text("first", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    opened = read_for_editor(target, ctx)
    assert isinstance(opened["revision"], str)
    digest = hashlib.sha256(b"first").hexdigest()
    legacy = {"mtime_ns": 1.7000000001234568e18, "size": 5, "sha256": digest}
    result = atomic_write(target, "second", ctx, opened["mtime"], legacy)
    assert result["revision"].startswith("wdrev1:6:")
    assert target.read_text(encoding="utf-8") == "second"


def test_terminal_live_design_updates_do_not_rerender_terminal_mount():
    source = (ROOT / "src/jupyter_workdeck/frontend/terminal.js").read_text(encoding="utf-8")
    subscribe = source.split("WorkdeckUIShell.subscribe(change=>", 1)[1].split("})}render();startTerm();", 1)[0]
    assert "render()" not in subscribe
    assert "applyUi()" in subscribe
    assert "syncUiControls" in source
    assert "term.open(document.getElementById('screen'))" in source


def test_firefox_navigation_targets_existing_window_without_new_instance(monkeypatch):
    states = iter(([101], [101]))
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: pid == 101)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: pid == 101)
    monkeypatch.setattr(browser_runtime, "_primary_firefox_pids", lambda profile: list(next(states)))
    monkeypatch.setattr(browser_runtime, "_navigate_with_xdotool", lambda url, state: True)
    monkeypatch.setattr(browser_runtime.time, "sleep", lambda seconds: None)

    method = browser_runtime._open_in_firefox(
        "https://example.com",
        {"firefox_pid": 101, "profile": "/tmp/workdeck-profile", "display": ":91"},
    )
    assert method == "xdotool-focused"


def test_firefox_navigation_stops_an_accidental_extra_instance(monkeypatch):
    states = iter(([101], [101, 202]))
    stopped: list[int] = []
    monkeypatch.setattr(browser_runtime, "_pid_alive", lambda pid: pid == 101)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda pid, identity: pid == 101)
    monkeypatch.setattr(browser_runtime, "_primary_firefox_pids", lambda profile: list(next(states)))
    monkeypatch.setattr(browser_runtime, "_navigate_with_xdotool", lambda url, state: True)
    monkeypatch.setattr(browser_runtime.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(browser_runtime, "_terminate_pid", stopped.append)

    with pytest.raises(RuntimeError, match="another managed instance"):
        browser_runtime._open_in_firefox(
            "https://example.com",
            {"firefox_pid": 101, "profile": "/tmp/workdeck-profile", "display": ":91"},
        )
    assert stopped == [202]


def test_browser_frontend_keeps_pending_url_until_navigation_succeeds():
    source = (ROOT / "src/jupyter_workdeck/frontend/browser.js").read_text(encoding="utf-8")
    block = source.split("if (data.running && state.pendingInitialUrl", 1)[1].split("} else if (!data.running", 1)[0]
    assert "inPlaceNavigationUnavailable()" in block
    assert "await call('navigate'" in block
    assert "if (navigated && navigated.running)" in block
    assert block.index("state.pendingInitialUrl = ''") > block.index("if (navigated && navigated.running)")
