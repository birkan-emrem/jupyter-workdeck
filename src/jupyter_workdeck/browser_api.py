from __future__ import annotations

from typing import Any

API_VERSION = 1
VALID_ACTIONS = {
    "status",
    "check",
    "start",
    "attach",
    "navigate",
    "resize",
    "restart",
    "stop",
}


def _state_name(result: dict[str, Any]) -> str:
    if result.get("running"):
        return "running"
    if result.get("stopped"):
        return "stopped"
    if result.get("ok") is False and (result.get("error") or result.get("missing")):
        return "error"
    return "stopped"


def browser_api_response(result: dict[str, Any], *, route_base: str = "/workdeck") -> dict[str, Any]:
    """Return the stable public v1 browser API envelope."""
    raw = dict(result or {})
    mode = str(raw.get("mode") or raw.get("browser_mode") or "unknown")
    running = bool(raw.get("running"))
    ok = bool(raw.get("ok")) if "ok" in raw else running
    error = None
    if not ok and raw.get("error"):
        error = {
            "code": str(raw.get("error_code") or raw.get("type") or "browser_error"),
            "message": str(raw.get("error")),
        }
    elif not ok and raw.get("missing"):
        error = {
            "code": "browser_dependency_missing",
            "message": str(raw.get("message") or "Browser dependencies are missing"),
            "details": {"missing": list(raw.get("missing") or [])},
        }

    viewer: dict[str, Any] = {
        "renderer": "none",
        "standalone_url": "",
        "rfb_module_path": "browser_proxy/core/rfb.js",
        "websocket_path": "browser_ws",
    }
    if running and mode == "jupyter":
        viewer.update(
            {
                "renderer": "direct-novnc",
                "standalone_url": f"{route_base.rstrip('/')}/browser_client",
            }
        )
    elif running and raw.get("viewer_url"):
        viewer.update(
            {
                "renderer": "iframe",
                "standalone_url": str(raw.get("viewer_url") or ""),
            }
        )

    return {
        "api_version": API_VERSION,
        "ok": ok,
        "state": _state_name(raw),
        "running": running,
        "mode": mode,
        "browser_id": str(raw.get("browser_id") or ""),
        "url": str(raw.get("url") or ""),
        "width": int(raw.get("width") or 0),
        "height": int(raw.get("height") or 0),
        "remote_resized": bool(raw.get("remote_resized")),
        "viewer": viewer,
        "capabilities": {
            "start": not running,
            "attach": running,
            "navigate": running,
            "in_place_navigate": running and bool(raw.get("navigation_available")),
            "restart_at_url": running,
            "resize": running,
            "restart": running,
            "stop": running,
        },
        "message": str(raw.get("message") or ("Browser is running" if running else "Browser is stopped")),
        "error": error,
        "diagnostics": {
            "mode_reason": str(raw.get("mode_reason") or ""),
            "display": str(raw.get("display") or ""),
            "logs": dict(raw.get("logs") or {}),
            "missing": list(raw.get("missing") or []),
            "display_resized": bool(raw.get("display_resized")),
            "firefox_window_resized": bool(raw.get("firefox_window_resized")),
            "resize": dict(raw.get("last_resize") or {}),
            "navigation_method": str(raw.get("last_navigation_method") or ""),
            "navigation_available": bool(raw.get("navigation_available")),
            "navigation_candidates": list(raw.get("navigation_candidates") or []),
            "navigation_window": dict(raw.get("last_navigation_window") or {}),
            "navigation_fallback": str(raw.get("navigation_fallback") or ""),
            "navigation_error": dict(raw.get("navigation_error") or {}),
            "managed_firefox_pid": int(raw.get("managed_firefox_pid") or raw.get("firefox_pid") or 0),
            "managed_firefox_instance_count": int(raw.get("managed_firefox_instance_count") or 0),
        },
    }


__all__ = ["API_VERSION", "VALID_ACTIONS", "browser_api_response"]
