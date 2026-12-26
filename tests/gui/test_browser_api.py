from pathlib import Path

from jupyter_workdeck.browser_api import API_VERSION, VALID_ACTIONS, browser_api_response
from jupyter_workdeck.browser_ui import build_browser
from jupyter_workdeck.core import _iframe_display_html

ROOT = Path(__file__).resolve().parents[2]


def test_browser_api_v1_actions_are_dedicated():
    assert API_VERSION == 1
    assert {
        "status",
        "check",
        "start",
        "attach",
        "navigate",
        "resize",
        "restart",
        "stop",
    } == VALID_ACTIONS


def test_jupyter_api_response_selects_direct_novnc():
    response = browser_api_response(
        {
            "ok": True,
            "running": True,
            "mode": "jupyter",
            "browser_id": "browser-1",
            "url": "https://example.com",
            "width": 900,
            "height": 620,
            "viewer_url": "/workdeck/browser_client",
        }
    )
    assert response["state"] == "running"
    assert response["viewer"]["renderer"] == "direct-novnc"
    assert response["viewer"]["websocket_path"] == "browser_ws"


def test_local_api_response_preserves_existing_iframe_url():
    response = browser_api_response(
        {
            "ok": True,
            "running": True,
            "mode": "local",
            "viewer_url": "http://127.0.0.1:12345/vnc_lite.html",
        }
    )
    assert response["viewer"]["renderer"] == "iframe"
    assert response["viewer"]["standalone_url"].startswith("http://127.0.0.1:")


def test_browser_reuses_desktop_pin_wrapper():
    page = build_browser("https://example.com")
    wrapped = _iframe_display_html(page, height=620, kind="browser", pin=True, pin_id="research")
    assert "workdeck-pin-browser-research" in wrapped
    assert "Workdeck Browser" in wrapped
    assert '"kind": "browser"' in wrapped
    assert "width: 920, height: 650" in wrapped


def test_server_registers_standalone_page_and_api_before_workspace_actions():
    server = (ROOT / "src" / "jupyter_workdeck" / "server.py").read_text(encoding="utf-8")
    assert "WorkdeckBrowserHandler" in server
    assert "WorkdeckBrowserAPIHandler" in server
    assert "browser_api_route" in server
    assert server.index("(browser_api_route, WorkdeckBrowserAPIHandler)") < server.index("(action_route, WorkdeckHandler)")
