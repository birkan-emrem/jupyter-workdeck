from __future__ import annotations

from typing import Any

from .browser_runtime import (
    STATE_DIR,
    attach_browser_session,
    browser_status,
    check,
    navigate_browser_session,
    resize_browser_session,
    start_browser_session,
    stop_browser_session,
)
from .gui_runtime import FileOperationLock


class BrowserManager:
    """Single lifecycle boundary for Workdeck's managed Firefox session."""

    def __init__(self) -> None:
        self._operation_lock = FileOperationLock(STATE_DIR / "browser_session.lock")

    def check(self, mode: str = "auto") -> dict[str, Any]:
        return check(mode).to_dict()

    def status(self, *, owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return browser_status(owner_session_id=owner_session_id, owner_user=owner_user)

    def start(
        self,
        url: str,
        width: int = 0,
        height: int = 0,
        mode: str = "auto",
        *,
        owner_session_id: str | None = None,
        owner_user: str | None = None,
    ) -> dict[str, Any]:
        with self._operation_lock.held():
            return start_browser_session(
                url,
                width,
                height,
                mode,
                owner_session_id=owner_session_id,
                owner_user=owner_user,
            )

    def attach(self, *, owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return attach_browser_session(owner_session_id=owner_session_id, owner_user=owner_user)

    def navigate(
        self,
        url: str,
        *,
        reuse: str = "auto",
        owner_user: str | None = None,
    ) -> dict[str, Any]:
        strategy = str(reuse or "auto").strip().lower()
        if strategy not in {"auto", "navigate", "restart"}:
            raise ValueError("reuse must be one of: auto, navigate, restart")
        with self._operation_lock.held():
            current = browser_status(owner_user=owner_user)
            if not current.get("running"):
                return start_browser_session(url, mode="auto", owner_user=owner_user)
            if strategy != "restart":
                try:
                    result = navigate_browser_session(url, owner_user=owner_user)
                    result["reuse_strategy"] = strategy
                    return result
                except Exception as error:
                    if strategy == "navigate":
                        raise
                    navigation_error = {
                        "code": str(getattr(error, "code", "browser_navigation_failed")),
                        "message": str(error),
                    }
            else:
                navigation_error = {"code": "browser_restart_requested", "message": "Controlled restart requested"}
            target_mode = str(current.get("mode") or "auto")
            target_width = int(current.get("width") or 1280)
            target_height = int(current.get("height") or 800)
            stop_browser_session(owner_user=owner_user)
            restarted = start_browser_session(
                url,
                target_width,
                target_height,
                target_mode,
                owner_user=owner_user,
            )
            restarted["reuse_strategy"] = strategy
            restarted["navigation_fallback"] = "controlled-restart"
            restarted["navigation_error"] = navigation_error
            if restarted.get("running"):
                restarted["message"] = f"Restarted Firefox at {url} after in-place navigation was unavailable"
            return restarted

    def resize(
        self,
        width: int,
        height: int,
        *,
        owner_session_id: str | None = None,
        owner_user: str | None = None,
    ) -> dict[str, Any]:
        with self._operation_lock.held():
            return resize_browser_session(
                width,
                height,
                owner_session_id=owner_session_id,
                owner_user=owner_user,
            )

    def stop(self, *, owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return stop_browser_session(owner_session_id=owner_session_id, owner_user=owner_user)

    def restart(
        self,
        url: str | None = None,
        width: int = 0,
        height: int = 0,
        mode: str = "auto",
        *,
        owner_session_id: str | None = None,
        owner_user: str | None = None,
    ) -> dict[str, Any]:
        with self._operation_lock.held():
            current = browser_status(owner_session_id=owner_session_id, owner_user=owner_user)
            target_url = str(url or current.get("url") or "https://google.com")
            target_mode = str(mode or current.get("mode") or "auto")
            target_width = int(width or current.get("width") or 1280)
            target_height = int(height or current.get("height") or 800)
            stop_browser_session(owner_session_id=owner_session_id, owner_user=owner_user)
            return start_browser_session(
                target_url,
                target_width,
                target_height,
                target_mode,
                owner_session_id=owner_session_id,
                owner_user=owner_user,
            )


browser_manager = BrowserManager()

__all__ = ["BrowserManager", "browser_manager"]
