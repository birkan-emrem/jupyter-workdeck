from __future__ import annotations

from typing import Any

API_VERSION = 1


def app_session_response(result: dict[str, Any], *, route_base: str = "/workdeck/apps") -> dict[str, Any]:
    raw = dict(result or {})
    running = bool(raw.get("running"))
    viewer_available = bool(raw.get("viewer_available", running))
    viewer_state = str(
        raw.get("viewer_state")
        or ("ready" if viewer_available else "starting" if running else "stopped")
    )
    ok = bool(raw.get("ok")) if "ok" in raw else (running or viewer_available)
    mode = str(raw.get("mode") or "unknown")
    session_id = str(raw.get("session_id") or "")
    viewer: dict[str, Any] = {
        "renderer": "none",
        "standalone_url": "",
        "rfb_module_path": "assets/core/rfb.js",
        "websocket_path": f"ws/{session_id}" if session_id else "",
    }
    if running and mode == "jupyter" and session_id:
        viewer.update(
            {
                "renderer": "direct-novnc",
                "standalone_url": f"{route_base}?session={session_id}",
            }
        )
    elif running and raw.get("viewer_url"):
        viewer.update(
            {
                "renderer": "iframe",
                "standalone_url": str(raw.get("viewer_url") or ""),
            }
        )
    app = dict(raw.get("app") or {})
    error = None
    if not ok:
        error = {
            "code": str(raw.get("error_code") or "apps-error"),
            "message": str(raw.get("message") or "Workdeck Apps request failed"),
            "details": {"missing": list(raw.get("missing") or [])},
        }
    return {
        "api_version": API_VERSION,
        "ok": ok,
        "state": str(raw.get("state") or ("running" if running else "stopped")),
        "running": running,
        "viewer_available": viewer_available,
        "viewer_state": viewer_state,
        "session_id": session_id,
        "app_id": str(raw.get("app_id") or app.get("id") or ""),
        "app": app,
        "mode": mode,
        "width": int(raw.get("width") or 0),
        "height": int(raw.get("height") or 0),
        "session_age": int(raw.get("session_age") or 0),
        "working_directory": str(raw.get("working_directory") or ""),
        "appearance": str(raw.get("appearance") or "system"),
        "desktop_background": str(raw.get("desktop_background") or ""),
        "desktop_background_applied": bool(raw.get("desktop_background_applied")),
        "window_policy": str(raw.get("window_policy") or "preserve-and-center"),
        "view_mode": str(raw.get("view_mode") or "desktop"),
        "application_region": dict(raw.get("application_region") or {}),
        "launcher_state": str(raw.get("launcher_state") or "unknown"),
        "application_pids": list(raw.get("application_pids") or []),
        "modules": list(raw.get("modules") or app.get("modules") or []),
        "catalog_origin": str(raw.get("catalog_origin") or app.get("origin") or ""),
        "viewer": viewer,
        "capabilities": {
            "resize": viewer_available,
            "restart": bool(session_id),
            "stop": bool(session_id),
            "application_view": bool((raw.get("application_region") or {}).get("available")),
            "diagnostics": bool(session_id),
        },
        "message": str(raw.get("message") or ("Application is running" if running else "Application is stopped")),
        "error": error,
        "diagnostics": {
            "display": str(raw.get("display") or ""),
            "mode_reason": str(raw.get("mode_reason") or ""),
            "logs": dict(raw.get("logs") or {}),
            "display_resized": bool(raw.get("display_resized")),
            "window_resized": bool(raw.get("window_resized")),
            "resize": dict(raw.get("last_resize") or {}),
            "supervisor": dict(raw.get("supervisor") or {}),
            "infrastructure": dict(raw.get("infrastructure") or {}),
            "capture_mode": str(raw.get("capture_mode") or ""),
            "requested_framebuffer": {
                "width": int(raw.get("requested_width") or 0),
                "height": int(raw.get("requested_height") or 0),
            },
            "dynamic_resize_available": bool(raw.get("dynamic_resize_available")),
            "display_resized_at_start": bool(raw.get("display_resized_at_start")),
        },
    }


def sessions_response(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "api_version": API_VERSION,
        "ok": True,
        "sessions": [app_session_response(item) for item in sessions],
        "count": len(sessions),
    }


def catalog_api_response(catalog: dict[str, Any]) -> dict[str, Any]:
    return {
        "api_version": API_VERSION,
        "ok": True,
        "schema_version": int(catalog.get("schema_version") or 1),
        "apps": list(catalog.get("apps") or []),
        "categories": list(catalog.get("categories") or []),
        "warnings": list(catalog.get("warnings") or []),
        "catalog_path": str(catalog.get("catalog_path") or ""),
        "catalog_sources": list(catalog.get("catalog_sources") or []),
        "admin_catalog_dirs": list(catalog.get("admin_catalog_dirs") or []),
        "supported_sources": list(catalog.get("supported_sources") or []),
        "supported_schema_versions": list(catalog.get("supported_schema_versions") or []),
        "application_count": int(catalog.get("application_count") or len(catalog.get("apps") or [])),
        "available_count": int(catalog.get("available_count") or 0),
    }


__all__ = ["API_VERSION", "app_session_response", "catalog_api_response", "sessions_response"]
