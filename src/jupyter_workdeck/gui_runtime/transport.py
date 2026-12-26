from __future__ import annotations

import os
import socket
import time
from pathlib import Path


def free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def wait_for_port(host: str, port: int, timeout: float = 8.0) -> bool:
    deadline = time.time() + float(timeout)
    while time.time() < deadline:
        try:
            with socket.create_connection((host, int(port)), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.15)
    return False


def find_novnc() -> str | None:
    candidates = [
        os.environ.get("JUPYTER_WORKDECK_NOVNC_DIR"),
        os.environ.get("JUPYTER_WORKDECK_NOVNC_ROOT"),
        "/usr/share/novnc",
        "/usr/share/noVNC",
        "/usr/local/share/novnc",
        "/usr/local/share/noVNC",
        "/opt/novnc",
        "/opt/noVNC",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        root = Path(candidate).expanduser()
        if (
            (root / "core" / "rfb.js").exists()
            or (root / "vnc_lite.html").exists()
            or (root / "vnc.html").exists()
        ):
            return str(root)
    return None


def local_novnc_url(web_port: int, page: str) -> str:
    return (
        f"http://127.0.0.1:{int(web_port)}/{page}"
        "?autoconnect=true&resize=scale&path=websockify&show_dot=true"
    )


__all__ = ["find_novnc", "free_port", "local_novnc_url", "wait_for_port"]
