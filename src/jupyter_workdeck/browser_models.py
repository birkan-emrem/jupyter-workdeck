from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class BrowserCheck:
    ok: bool
    mode: str
    reason: str
    firefox: str | None
    display: str | None
    websockify: str | None
    xvfb: str | None
    x11vnc: str | None
    novnc: str | None
    xrandr: str | None
    xdotool: str | None
    wmctrl: str | None
    window_manager: str | None
    remote_proxy: bool
    message: str
    missing: list[str]
    recommended_missing: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


__all__ = ["BrowserCheck"]
