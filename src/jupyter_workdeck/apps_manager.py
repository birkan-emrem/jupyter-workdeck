from __future__ import annotations

from typing import Any

from .apps_catalog import (
    availability,
    catalog_response,
    public_user_catalog_entries,
    refresh_availability_caches,
    remove_user_manifest,
    set_user_manifest_enabled,
    upsert_user_manifest,
    validate_manifest,
)
from .apps_runtime import (
    STATE_DIR,
    app_session_diagnostics,
    app_session_status,
    app_session_windows,
    check_app_runtime,
    launch_app_session,
    list_app_sessions,
    resize_app_session,
    restart_app_session,
    stop_app_session,
)
from .gui_runtime import FileOperationLock


class AppsManager:
    """Lifecycle and catalog boundary for Workdeck-managed GUI applications."""

    def __init__(self) -> None:
        self._operation_lock = FileOperationLock(STATE_DIR / "apps.lock")

    def catalog(self, *, refresh: bool = False) -> dict[str, Any]:
        with self._operation_lock.held():
            if refresh:
                refresh_availability_caches()
            return catalog_response()

    def user_entries(self) -> list[dict[str, Any]]:
        with self._operation_lock.held():
            return public_user_catalog_entries()

    def validate_user_app(self, manifest: dict[str, Any]) -> dict[str, Any]:
        with self._operation_lock.held():
            checked = validate_manifest(manifest, origin="user", manifest_path="[validation]")
            status = availability(checked)
            return {
                "ok": bool(status.available),
                "app": checked.to_dict(),
                "availability": status.to_dict(),
                "message": status.message,
            }

    def save_user_app(self, manifest: dict[str, Any], *, create=False) -> dict[str, Any]:
        with self._operation_lock.held():
            saved = upsert_user_manifest(manifest, create=create)
            return {"ok": True, "app": saved.to_dict(), "catalog": catalog_response()}

    def remove_user_app(self, app_id: str) -> dict[str, Any]:
        with self._operation_lock.held():
            removed = remove_user_manifest(app_id)
            return {"ok": removed, "removed": removed, "app_id": app_id, "catalog": catalog_response()}

    def set_user_app_enabled(self, app_id: str, enabled: bool) -> dict[str, Any]:
        with self._operation_lock.held():
            changed = set_user_manifest_enabled(app_id, enabled)
            return {"ok": changed, "changed": changed, "app_id": app_id, "enabled": bool(enabled), "catalog": catalog_response()}

    def sessions(self, *, owner_user: str | None = None) -> list[dict[str, Any]]:
        with self._operation_lock.held():
            return list_app_sessions(owner_user=owner_user)

    def status(self, session_id: str, *, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return app_session_status(session_id, owner_user=owner_user)

    def check(self, app_id: str = "", mode: str = "auto") -> dict[str, Any]:
        with self._operation_lock.held():
            return check_app_runtime(app_id, mode)

    def launch(
        self,
        app_id: str,
        *,
        mode: str = "auto",
        width: int = 0,
        height: int = 0,
        working_directory: str = "",
        owner_user: str = "",
        appearance: str = "system",
        desktop_background: str = "",
        open_file: str = "",
    ) -> dict[str, Any]:
        with self._operation_lock.held():
            return launch_app_session(
                app_id,
                mode=mode,
                width=width,
                height=height,
                working_directory=working_directory,
                owner_user=owner_user,
                appearance=appearance,
                desktop_background=desktop_background,
                **({"open_file": open_file} if open_file else {}),
            )

    def resize(self, session_id: str, width: int, height: int, *, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return resize_app_session(session_id, width, height, owner_user=owner_user)

    def restart(self, session_id: str, *, width: int = 0, height: int = 0, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return restart_app_session(session_id, width=width, height=height, owner_user=owner_user)

    def stop(self, session_id: str, *, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return stop_app_session(session_id, owner_user=owner_user)

    def diagnostics(self, session_id: str, *, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return app_session_diagnostics(session_id, owner_user=owner_user)

    def windows(self, session_id: str, *, owner_user: str | None = None) -> dict[str, Any]:
        with self._operation_lock.held():
            return app_session_windows(session_id, owner_user=owner_user)


apps_manager = AppsManager()

__all__ = ["AppsManager", "apps_manager"]
