from __future__ import annotations

import asyncio
from pathlib import Path

from jupyter_workdeck import apps_runtime
from jupyter_workdeck.gui_runtime.native_x11 import (
    executable_status,
    resolve_graphics_profile,
    write_openbox_config,
)
from jupyter_workdeck.server import WorkdeckVNCWebSocketProxyHandler, _vnc_pointer_event


def test_apps_state_schema_are() -> None:
    assert apps_runtime.STATE_SCHEMA_VERSION == 10


def test_runtime_detection_separates_visibility_and_executability(tmp_path: Path) -> None:
    binary = tmp_path / "wmctrl"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    binary.chmod(0o755)
    status = executable_status("wmctrl", path="", standard_dirs=(str(tmp_path),))
    assert status == {
        "name": "wmctrl",
        "installed": True,
        "visible": False,
        "executable": True,
        "path": str(binary),
        "visible_path": "",
        "source": "standard-path",
    }
    binary.chmod(0o644)
    status = executable_status("wmctrl", path="", standard_dirs=(str(tmp_path),))
    assert status["installed"] is True
    assert status["executable"] is False


def test_runtime_doctor_marks_display_operations_untested_without_a_session(monkeypatch) -> None:
    monkeypatch.setattr(apps_runtime, "_dependencies", lambda mode: {"ok": True, "mode": mode})
    monkeypatch.setattr(apps_runtime, "list_app_sessions", lambda: [])
    result = apps_runtime.check_app_runtime()
    assert result["managed_displays"] == []
    assert result["operational_status"] == "not tested because no Apps display is active"


def test_graphics_auto_resolves_to_an_explicit_profile() -> None:
    assert resolve_graphics_profile("auto", {"operational": True, "software": True, "renderer": "llvmpipe"})[0] == "software"
    assert resolve_graphics_profile("auto", {"operational": True, "software": False, "renderer": "NVIDIA"})[0] == "host"
    assert resolve_graphics_profile("virtualgl", {}) == ("virtualgl", "explicit manifest profile")


def test_openbox_configuration_is_private_and_isolated(tmp_path: Path) -> None:
    target = write_openbox_config(tmp_path / "openbox" / "rc.xml")
    assert target.stat().st_mode & 0o777 == 0o600
    source = target.read_text(encoding="utf-8")
    assert "<focusNew>yes</focusNew>" in source
    assert "<raiseOnFocus>yes</raiseOnFocus>" in source


def test_vnc_pointer_parser_only_accepts_exact_pointer_frames() -> None:
    packet = bytes((5, 1, 0x01, 0x02, 0x03, 0x04))
    assert _vnc_pointer_event(packet) == (1, 0x0102, 0x0304)
    assert _vnc_pointer_event(packet + b"x") is None
    assert _vnc_pointer_event(bytes((4, 1, 0, 0, 0, 0))) is None


def test_rapid_pointer_motion_flushes_latest_position_before_click() -> None:
    async def scenario() -> list[bytes]:
        handler = object.__new__(WorkdeckVNCWebSocketProxyHandler)
        handler._base64 = False
        handler._write_queue = asyncio.Queue(maxsize=512)
        handler._pending_pointer = None
        handler._pointer_timer = None
        handler._last_pointer_mask = None
        handler._pointer_received = 0
        handler._pointer_coalesced = 0
        for x in range(100):
            packet = bytes((5, 0, (x >> 8) & 0xFF, x & 0xFF, 0, 20))
            await WorkdeckVNCWebSocketProxyHandler.on_message(handler, packet)
        click = bytes((5, 1, 0, 99, 0, 20))
        await WorkdeckVNCWebSocketProxyHandler.on_message(handler, click)
        queued: list[bytes] = []
        while not handler._write_queue.empty():
            queued.append(handler._write_queue.get_nowait())
        return queued

    queued = asyncio.run(scenario())
    assert len(queued) == 3
    assert _vnc_pointer_event(queued[-2]) == (0, 99, 20)
    assert _vnc_pointer_event(queued[-1]) == (1, 99, 20)


def test_vmd_window_roles_cover_control_viewport_and_dialogs() -> None:
    windows = [
        {"id": "10", "title": "VMD Main", "class": "VMD", "pid": 123, "x": 20, "y": 20, "width": 420, "height": 500},
        {"id": "11", "title": "VMD OpenGL Display", "class": "VMD", "pid": 123, "x": 300, "y": 20, "width": 800, "height": 700},
        {"id": "12", "title": "Choose a file", "class": "VMD", "pid": 123, "x": 200, "y": 100, "width": 500, "height": 400, "transient_for": "10", "window_type": "dialog"},
    ]
    target = dict(windows[0], match_confidence="strong", match_reason="title")
    region = apps_runtime._application_region_for_windows(
        windows,
        target,
        process_ids=(123,),
        framebuffer_width=1440,
        framebuffer_height=900,
        margin=8,
    )
    assert region["available"] is True
    assert region["roles"]["primary"] == ["10"]
    assert region["roles"]["viewport"] == ["11"]
    assert region["roles"]["file-chooser"] == ["12"]


def test_release_keeps_runtime_dependencies_unchanged() -> None:
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    assert 'dependencies = ["ipython>=8", "jupyter_server>=2", "python-xlib>=0.33; platform_system == \'Linux\'"]' in text
    assert "xpra" not in text.lower()
