from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AppManifest:
    """Validated server-side definition for one launchable GUI application."""

    app_id: str
    title: str
    description: str
    category: str
    source: str
    command: tuple[str, ...]
    conda_env: str = ""
    modules: tuple[str, ...] = ()
    environment: dict[str, str] = field(default_factory=dict)
    icon: str = ""
    window_class: str = ""
    working_directory: str = ""
    origin: str = "user"
    manifest_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.app_id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "source": self.source,
            "command": list(self.command),
            "conda_env": self.conda_env,
            "modules": list(self.modules),
            "environment_keys": sorted(self.environment),
            "icon": self.icon,
            "window_class": self.window_class,
            "working_directory": self.working_directory,
            "origin": self.origin,
            "manifest_path": self.manifest_path,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class AppAvailability:
    available: bool
    status: str
    message: str
    executable: str = ""
    environment: str = ""
    modules: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": bool(self.available),
            "status": self.status,
            "message": self.message,
            "executable": self.executable,
            "environment": self.environment,
            "modules": list(self.modules),
        }


__all__ = ["AppAvailability", "AppManifest"]
