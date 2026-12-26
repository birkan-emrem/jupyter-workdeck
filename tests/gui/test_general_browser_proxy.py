from pathlib import Path

from jupyter_server.base.handlers import APIHandler, JupyterHandler

from jupyter_workdeck.server import (
    WorkdeckBrowserClientHandler,
    WorkdeckBrowserClientJSHandler,
    WorkdeckBrowserProxyHandler,
    WorkdeckBrowserWebSocketProxyHandler,
    WorkdeckHandler,
)

ROOT = Path(__file__).resolve().parents[2]


def test_browser_resources_use_non_api_jupyter_handlers():
    for handler in (
        WorkdeckBrowserClientHandler,
        WorkdeckBrowserClientJSHandler,
        WorkdeckBrowserProxyHandler,
    ):
        assert handler.__bases__ == (JupyterHandler,)
        assert not issubclass(handler, APIHandler)


def test_websocket_handler_does_not_override_tornado_log_hook(tmp_path):
    assert "_log" not in WorkdeckBrowserWebSocketProxyHandler.__dict__
    from jupyter_workdeck.server import WorkdeckVNCWebSocketProxyHandler
    assert "_ws_log" in WorkdeckVNCWebSocketProxyHandler.__dict__

    handler = WorkdeckBrowserWebSocketProxyHandler.__new__(
        WorkdeckBrowserWebSocketProxyHandler
    )
    handler._log_path = tmp_path / "workdeck_ws.log"
    handler._ws_log("bridge test")

    assert "bridge test" in handler._log_path.read_text(encoding="utf-8")


def test_json_workspace_handler_remains_an_api_handler():
    assert issubclass(WorkdeckHandler, APIHandler)


def test_generic_workspace_api_contains_no_browser_lifecycle_actions():
    server = (ROOT / "src" / "jupyter_workdeck" / "server.py").read_text(encoding="utf-8")
    generic = server[server.index("class WorkdeckHandler"):server.index("class WorkdeckBrowserHandler")]

    for action in (
        "browser_open",
        "browser_start",
        "browser_attach",
        "browser_stop",
        "browser_resize",
        "browser_status",
    ):
        assert f"action == '{action}'" not in generic
    assert "open_firefox" not in server
    assert "_browser_proxy_viewer_url" not in server
    assert "_browser_api_base" not in server
