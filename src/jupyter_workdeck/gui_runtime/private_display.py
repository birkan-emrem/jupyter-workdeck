"""Owner-only Linux display and framebuffer transport for managed viewers."""

from __future__ import annotations

import os
import re
import secrets
import socket
import stat
import subprocess
import time
from pathlib import Path

from .display import wait_for_x
from .process import spawn_logged, terminate_pid


def _private_directory(directory: Path) -> bool:
    info = directory.lstat()
    return (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and info.st_mode & 0o077 == 0
    )


def viewer_path(directory: Path) -> str:
    path = directory / "viewer.sock"
    if not directory.is_absolute() or not _private_directory(directory):
        raise ValueError("A private session directory is required.")
    if len(os.fsencode(path)) >= 108:
        raise ValueError("The session path is too long. Set TMPDIR to a shorter private path.")
    return str(path)


def checked_viewer_path(value: str) -> str:
    path = Path(value)
    if path.name != "viewer.sock" or viewer_path(path.parent) != value:
        raise ValueError("Invalid viewer socket path.")
    info = path.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError("Expected a private viewer socket.")
    return value


def start_private_display(
    executable: str, display: str, width: int, height: int, directory: Path, log: Path
) -> subprocess.Popen:
    """Authenticate bootstrap with a cookie, then allow the current Unix user.

    The server's Python Xlib uses the process-wide environment. Restrict access
    by local peer UID so simultaneous displays need no global XAUTHORITY change.
    """
    import pwd

    if not re.fullmatch(r":[0-9]+", display) or not _private_directory(directory):
        raise ValueError("Expected a local display number and private session directory.")
    authority = directory / "display.auth"
    authority.touch(mode=0o600, exist_ok=False)
    env = dict(os.environ, DISPLAY=display, XAUTHORITY=str(authority))
    subprocess.run(
        ["xauth", "-f", str(authority), "source", "-"],
        input=f"add {display} . {secrets.token_hex(16)}\n",
        text=True, capture_output=True, env=env, timeout=5, check=True,
    )
    if not authority.stat().st_size:
        raise RuntimeError("Could not initialize X11 authorization.")
    process = spawn_logged(
        [executable, display, "-screen", "0", f"{width}x{height}x24",
         "-nolisten", "tcp", "-noreset", "-auth", str(authority)], log,
    )
    try:
        if not wait_for_x(display) or process.poll() is not None:
            raise RuntimeError("The private X server did not start.")
        # Another session may have requested the same free display concurrently.
        lock = Path(f"/tmp/.X{int(display[1:])}-lock")  # nosec B108
        if int(lock.read_text().strip()) != process.pid:
            raise RuntimeError("Display already in use. Try starting the application again.")
        user = pwd.getpwuid(os.getuid()).pw_name
        subprocess.run(
            ["xhost", f"+SI:localuser:{user}"], env=env, capture_output=True,
            timeout=8, check=True,
        )
        return process
    except BaseException:
        terminate_pid(process.pid)
        raise


def viewer_command(executable: str, display: str, path: str) -> list[str]:
    return [
        executable, "-norc", "-display", display, "-auth", str(Path(path).with_name("display.auth")),
        "-noremote", "-no6", "-noipv6", "-rfbport", "0", "-unixsock", path,
        "-forever", "-shared", "-nopw",
    ]


def connect_viewer(path: str, timeout: float = 2.0) -> socket.socket:
    address = checked_viewer_path(path)
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        client.settimeout(timeout)
        client.connect(address)
        return client
    except BaseException:
        client.close()
        raise


def viewer_ready(path: str, process: subprocess.Popen, timeout: float = 15.0) -> bool:
    until = time.monotonic() + timeout
    while process.poll() is None and time.monotonic() < until:
        try:
            with connect_viewer(path, timeout=0.5) as client:
                if client.recv(4, socket.MSG_WAITALL) == b"RFB ":
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(0.15)
    return False
