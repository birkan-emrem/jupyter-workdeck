from __future__ import annotations

import json
from pathlib import Path


def test_terminal_assets_are_bundled_and_websocket_transport_is_registered(tmp_path):
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.terminal_ui import build_terminal_app

    html = build_terminal_app(
        tmp_path,
        SecurityContext(safe_root=tmp_path, allow_actions=True),
        session_id="session",
        capability_token="token",
    )
    server_source = Path("src/jupyter_workdeck/server.py").read_text(encoding="utf-8")

    assert "cdn.jsdelivr.net" not in html
    assert "new WebSocket" in html
    assert "terminal_ws" in html
    assert "HTTP fallback" in html
    assert "Click to focus terminal" in html
    assert "class WorkdeckTerminalWebSocketHandler" in server_source
    assert "terminal_ws_route" in server_source
    assert "await asyncio.to_thread(write_terminal" in server_source
    assert "await asyncio.to_thread(read_terminal" in server_source


def test_apps_frontend_keeps_remote_framebuffer_stable():
    source = Path("src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")

    assert "width: 0, height: 0" in source
    assert "scheduleStartupResizes" not in source
    assert "new ResizeObserver(scheduleLens)" in source
    assert "fullscreenchange" in source
    assert "setTimeout(()=>syncSize(true),100)" not in source
    assert "Resize remote desktop" in source
    assert "disconnectViewer(true)" in source
    assert "state.lifecycle = 'stopping'" in source


def test_window_matching_does_not_fall_back_to_unrelated_visible_window(monkeypatch):
    from jupyter_workdeck.gui_runtime import display

    monkeypatch.setattr(display.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        display,
        "visible_windows",
        lambda *_args, **_kwargs: [
            {"id": "10", "title": "Unrelated Dialog", "class": "Other", "pid": 999, "width": 900, "height": 700}
        ],
    )

    changed, geometry, target, method = display.fit_application_window(
        ":90",
        1280,
        800,
        class_candidates=("PyMOL",),
        title_pattern="PyMOL",
        process_ids=(123,),
    )

    assert changed is False
    assert geometry is None
    assert target is None
    assert method == "no-verified-application-window"


def test_incomplete_app_cleanup_preserves_manageable_state(tmp_path, monkeypatch):
    import jupyter_workdeck.apps_runtime as runtime

    sessions = tmp_path / "sessions"
    logs = tmp_path / "logs"
    sessions.mkdir()
    logs.mkdir()
    monkeypatch.setattr(runtime, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(runtime, "LOGS_DIR", logs)
    monkeypatch.setattr(runtime, "STATE_DIR", tmp_path)
    monkeypatch.setattr(runtime, "pid_alive", lambda pid: bool(pid))
    monkeypatch.setattr(runtime, "terminate_managed_pid", lambda *_args, **_kwargs: False)

    runtime_dir = tmp_path / "workdeck-app-test"
    runtime_dir.mkdir()
    state = {
        "schema_version": runtime.STATE_SCHEMA_VERSION,
        "session_id": "abc123",
        "state": "running",
        "running": True,
        "app_id": "pymol",
        "app_pid": 123,
        "runtime_dir": str(runtime_dir),
        "processes": {"app_pid": {"pid": 123}},
    }

    result = runtime._cleanup_runtime(state, terminate=True)

    assert result["complete"] is False
    assert result["remaining_processes"] == ["app_pid"]
    state_file = sessions / "abc123.json"
    assert state_file.exists()
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["state"] == "cleanup-failed"
    assert saved["cleanup"]["remaining_processes"] == ["app_pid"]
    assert runtime_dir.exists()


def test_apps_lifecycle_calls_run_off_the_tornado_event_loop():
    source = Path("src/jupyter_workdeck/server.py").read_text(encoding="utf-8")

    assert "async def get(self, tail: str" in source
    assert "async def post(self, tail: str" in source
    assert "await asyncio.to_thread(apps_manager.status" in source
    assert "apps_manager.diagnostics, parts[1]" in source
    assert "apps_manager.launch," in source and "await asyncio.to_thread(" in source
    assert "await asyncio.to_thread(apps_manager.resize" in source
    assert "await asyncio.to_thread(apps_manager.restart" in source
    assert "await asyncio.to_thread(apps_manager.stop" in source


def test_app_restart_does_not_launch_a_replacement_after_cleanup_failure(monkeypatch):
    import jupyter_workdeck.apps_runtime as runtime

    state = {
        "session_id": "session-1",
        "app_id": "pymol",
        "mode": "jupyter",
        "width": 1280,
        "height": 800,
        "app": {"metadata": {}},
    }
    launched = []
    monkeypatch.setattr(runtime, "_live_state", lambda _session_id: dict(state))
    monkeypatch.setattr(runtime, "_authorize_owner", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        runtime,
        "stop_app_session",
        lambda *_args, **_kwargs: {
            "ok": False,
            "running": True,
            "state": "cleanup-failed",
            "session_id": "session-1",
        },
    )
    monkeypatch.setattr(
        runtime,
        "launch_app_session",
        lambda *_args, **_kwargs: launched.append(True),
    )

    result = runtime.restart_app_session("session-1")

    assert result["ok"] is False
    assert result["running"] is True
    assert result["error_code"] == "restart-stop-failed"
    assert launched == []


def test_apps_cli_accepts_stable_framebuffer_dimensions():
    from jupyter_workdeck.apps_cli import _manifest_from_add, build_parser

    args = build_parser().parse_args([
        "add", "conda",
        "--id", "pymol-test",
        "--title", "PyMOL",
        "--environment", "demo-tools",
        "--command", "pymol",
        "--framebuffer-width", "1280",
        "--framebuffer-height", "800",
    ])
    manifest = _manifest_from_add(args)

    assert manifest["metadata"]["framebuffer_width"] == 1280
    assert manifest["metadata"]["framebuffer_height"] == 800
