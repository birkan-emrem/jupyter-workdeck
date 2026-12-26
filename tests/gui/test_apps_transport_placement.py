from __future__ import annotations

from jupyter_workdeck import apps_runtime
from jupyter_workdeck.apps_api import app_session_response
from jupyter_workdeck.gui_runtime.x11_registry import _contained_position
from jupyter_workdeck.server import (
    WorkdeckAppsWebSocketHandler,
    WorkdeckBrowserWebSocketProxyHandler,
    WorkdeckVNCWebSocketProxyHandler,
)


def test_launch_status_refreshes_viewer_readiness(monkeypatch):
    refreshed = {
        "session_id": "abc",
        "app_id": "ovito-demo-tools",
        "app": {"id": "ovito-demo-tools", "title": "OVITO"},
        "running": True,
        "state": "running",
        "mode": "jupyter",
        "viewer_available": True,
        "viewer_state": "ready",
        "vnc_port": 5901,
        "started_at": 1,
    }
    monkeypatch.setattr(apps_runtime, "_refresh_state", lambda state: dict(refreshed))

    result = apps_runtime._launch_status_payload({"session_id": "abc"}, "OVITO")

    assert result["viewer_available"] is True
    assert result["viewer_state"] == "ready"
    assert result["message"] == "Started OVITO"


def test_apps_api_preserves_direct_renderer_while_viewer_starts():
    payload = app_session_response(
        {
            "session_id": "abc",
            "app_id": "vmd-demo-tools",
            "app": {"id": "vmd-demo-tools", "title": "VMD"},
            "running": True,
            "state": "running",
            "mode": "jupyter",
            "viewer_available": False,
            "viewer_state": "starting",
        }
    )

    assert payload["viewer_available"] is False
    assert payload["viewer_state"] == "starting"
    assert payload["viewer"]["renderer"] == "direct-novnc"
    assert payload["viewer"]["websocket_path"] == "ws/abc"


def test_offscreen_vmd_window_is_clamped_inside_framebuffer():
    x, y, fully_visible = _contained_position(
        1335,
        10,
        669,
        884,
        1440,
        900,
        32,
    )

    assert fully_visible is True
    assert x == 739
    assert y == 8
    assert x + 669 <= 1440
    assert y + 884 <= 900


def test_application_region_reports_clipping_fraction():
    region = apps_runtime._application_region_for_windows(
        [],
        {
            "id": "7",
            "pid": 99,
            "class": "VMD",
            "x": 1335,
            "y": 10,
            "width": 669,
            "height": 884,
        },
        process_ids=(99,),
        framebuffer_width=1440,
        framebuffer_height=900,
        margin=0,
    )

    assert region["available"] is True
    assert region["clipped"] is True
    assert region["fully_visible"] is False
    assert 0 < region["visible_fraction"] < 0.2


def test_browser_and_apps_share_one_vnc_proxy():
    assert issubclass(WorkdeckAppsWebSocketHandler, WorkdeckVNCWebSocketProxyHandler)
    assert issubclass(WorkdeckBrowserWebSocketProxyHandler, WorkdeckVNCWebSocketProxyHandler)
