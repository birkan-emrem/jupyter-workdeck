from __future__ import annotations

import asyncio
import atexit
import codecs
import contextlib
import os
import select
import signal
import socket
import struct
import subprocess
import sys

if os.name == "posix":
    import pty
    import termios
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ._monitor import diff_file_snapshots
from .events import others, publish
from .snapshots import invalidate, snapshot

_TERMINALS: dict[str, TerminalSession] = {}


def _terminal_limit(key: str, default: int, minimum: int) -> int:
    try:
        return max(minimum, int(os.environ.get(key, str(default))))
    except ValueError:
        return default


MAX_TERMINALS = _terminal_limit("JUPYTER_WORKDECK_MAX_TERMINALS", 4, 1)
MAX_TERMINAL_INPUT_BYTES = _terminal_limit("JUPYTER_WORKDECK_MAX_TERMINAL_INPUT_BYTES", 65536, 1024)


def _snapshot_files(root: Path) -> dict[str, tuple[int, float]]:
    return snapshot(root, fresh=True)[1]


def _count_commands(data: str) -> int:
    # A real shell prompt is complex. This counts submitted lines only, which is
    # enough for a lightweight personal activity indicator.
    return str(data or "").count("\r") + str(data or "").count("\n")


@dataclass
class TerminalSession:
    id: str
    root: Path
    shell: str
    fd: int
    process: subprocess.Popen
    created_at: float = field(default_factory=time.time)
    last_read_at: float = field(default_factory=time.time)
    files_baseline: dict[str, tuple[int, float]] = field(default_factory=dict)
    slot: str = ""
    launch_dir: Path | None = None
    environment: str = ""
    command_count: int = 0
    bytes_written: int = 0
    last_input_at: float | None = None
    write_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    read_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    decoder: Any = field(
        default_factory=lambda: codecs.getincrementaldecoder("utf-8")("replace"), repr=False
    )
    recent_output: str = field(default="", repr=False)
    output_offset: int = 0
    _readers: dict[asyncio.Event, asyncio.AbstractEventLoop] = field(
        default_factory=dict, repr=False
    )

    def _notify_readers(self) -> None:
        # Called under read_lock. HTTP reads can drain the PTY before the event
        # loop sees readiness, so wake readers of the replay buffer as well.
        for event, loop in self._readers.items():
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(event.set)

    async def wait_for_output(self, offset: int | None) -> None:
        loop = asyncio.get_running_loop()
        ready = asyncio.Event()
        if not self.read_lock.acquire(blocking=False):
            await asyncio.sleep(0.002)
            return
        try:
            if self.fd < 0 or (self.slot and offset is not None and offset != self.output_offset):
                return
            # A selector has one callback per fd. Each viewer needs its own
            # registration, and cancellation must never close the master.
            fd = os.dup(self.fd)
            self._readers[ready] = loop
        finally:
            self.read_lock.release()

        registered = False
        try:
            try:
                loop.add_reader(fd, ready.set)
                registered = True
            except (AttributeError, NotImplementedError, OSError):
                await asyncio.sleep(0.04)
                return
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(ready.wait(), timeout=1.0)
        finally:
            if registered:
                loop.remove_reader(fd)
            os.close(fd)
            with self.read_lock:
                self._readers.pop(ready, None)

    def alive(self) -> bool:
        return self.process.poll() is None

    def cwd(self) -> str:
        """Best-effort current working directory for the shell process."""
        # Linux exposes process cwd through /proc. macOS/other POSIX platforms
        # do not have a portable cheap equivalent, so fall back to the start root.
        proc_cwd = Path(f"/proc/{self.process.pid}/cwd")
        try:
            if proc_cwd.exists():
                return str(proc_cwd.resolve())
        except Exception:
            pass
        return str(self.launch_dir or self.root)

    def uptime_seconds(self) -> float:
        return max(0.0, time.time() - self.created_at)

    def inactive_seconds(self) -> float:
        marker = self.last_input_at or self.last_read_at or self.created_at
        return max(0.0, time.time() - marker)

    def read(self, max_bytes: int = 65536) -> str:
        return self.read_since(max_bytes)[0]

    def read_since(self, max_bytes: int, offset: int | None = None) -> tuple[str, int]:
        # A PTY is consumptive. Give each attached browser its own position in
        # a bounded in-memory stream so two views do not steal each other's bytes.
        with self.read_lock:
            text = self._drain(max_bytes)
            if not self.slot:
                return text, 0
            if text:
                self.recent_output = (self.recent_output + text)[-131072:]
                self.output_offset += len(text)
                self._notify_readers()
            if offset is None:
                return text, self.output_offset
            start = self.output_offset - len(self.recent_output)
            missed = offset < start
            text = self.recent_output[max(0, offset - start) :]
            if missed:
                text = "\r\n[Earlier terminal output expired]\r\n" + text
            return text, self.output_offset

    def replay(self) -> dict:
        with self.read_lock:
            return {"history": self.recent_output[-16384:], "offset": self.output_offset}

    def _drain(self, max_bytes: int) -> str:
        chunks: list[bytes] = []
        remaining = max(1024, min(int(max_bytes), 262144))
        while remaining > 0 and self.fd >= 0:
            try:
                r, _, _ = select.select([self.fd], [], [], 0)
                if not r:
                    break
                data = os.read(self.fd, min(8192, remaining))
                if not data:
                    break
                chunks.append(data)
                remaining -= len(data)
            except OSError:
                break
        self.last_read_at = time.time()
        return self.decoder.decode(b"".join(chunks))

    def write(self, data: str) -> None:
        if not self.alive():
            return
        text = str(data or "")
        raw = text.encode("utf-8", errors="replace")
        if not raw:
            return
        if len(raw) > MAX_TERMINAL_INPUT_BYTES:
            raise RuntimeError(f"Terminal input exceeds {MAX_TERMINAL_INPUT_BYTES} bytes.")
        # Browser input may arrive from multiple HTTP requests. Serialize writes
        # and retry short writes so PTY input order remains deterministic.
        with self.write_lock:
            view = memoryview(raw)
            while view:
                written = os.write(self.fd, view)
                view = view[written:]
            self.bytes_written += len(raw)
            self.command_count += _count_commands(text)
            self.last_input_at = time.time()
            if self.command_count and ("\n" in text or "\r" in text):
                invalidate(self.root)

    def file_changes(self, *, shared: bool = False) -> dict[str, list[dict[str, Any]]]:
        return diff_file_snapshots(
            self.files_baseline or {}, snapshot(self.root, fresh=not shared)[1]
        )

    def reset_file_baseline(self) -> None:
        self.files_baseline = _snapshot_files(self.root)

    def resize(self, rows: int, cols: int) -> None:
        rows = max(8, min(int(rows or 24), 200))
        cols = max(20, min(int(cols or 80), 400))
        try:
            size = struct.pack("HHHH", rows, cols, 0, 0)
            termios.tcsetwinsize(self.fd, (rows, cols))  # type: ignore[attr-defined]
        except Exception:
            try:
                import fcntl

                fcntl.ioctl(self.fd, termios.TIOCSWINSZ, size)
            except Exception:
                return

    def stop(self) -> None:
        try:
            if self.alive():
                try:
                    os.killpg(os.getpgid(self.process.pid), signal.SIGTERM)
                except Exception:
                    self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(os.getpgid(self.process.pid), signal.SIGKILL)
                    except Exception:
                        self.process.kill()
                    self.process.wait(timeout=2)
        finally:
            with self.read_lock:
                fd, self.fd = self.fd, -1
                self._notify_readers()
                if fd >= 0:
                    with contextlib.suppress(OSError):
                        os.close(fd)


def _default_shell() -> str:
    shell = os.environ.get("SHELL") or "/bin/bash"
    if not Path(shell).exists():
        shell = "/bin/sh"
    return shell


_START_LOCK = threading.RLock()


def start_terminal(
    root: Path,
    shell: str | None = None,
    rows: int = 24,
    cols: int = 100,
    *,
    slot: str = "",
    start_dir: Path | None = None,
) -> dict:
    root = root.resolve()
    start_dir = (start_dir or root).resolve(strict=True)
    if not start_dir.is_dir() or not start_dir.is_relative_to(root):
        raise ValueError("Choose a folder inside this workspace.")
    with _START_LOCK:
        for t in list(_TERMINALS.values()):
            if slot and t.slot == slot and t.root == root.resolve() and t.alive():
                t.resize(rows, cols)
                return {
                    "ok": True,
                    "terminal_id": t.id,
                    "pid": t.process.pid,
                    "shell": t.shell,
                    "root": str(t.root),
                    "cwd": t.cwd(),
                    "host": socket.gethostname(),
                    "environment": t.environment,
                    "reused": True,
                    **t.replay(),
                }
        return _launch(root, shell, rows, cols, slot, start_dir)


def _launch(
    root: Path, shell: str | None, rows: int, cols: int, slot: str, start_dir: Path
) -> dict:
    if os.name != "posix":
        raise RuntimeError(
            "Workdeck terminal currently supports macOS, Linux, and WSL. Windows support needs pywinpty."
        )
    cleanup_dead_terminals()
    if len(_TERMINALS) >= MAX_TERMINALS:
        raise RuntimeError(
            f"Workdeck terminal limit reached ({MAX_TERMINALS}). Stop an existing terminal first."
        )
    root = root.expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise RuntimeError(f"Terminal root is not a directory: {root}")
    shell_path = shell or _default_shell()
    if shell and not Path(shell_path).exists():
        raise RuntimeError(f"Shell does not exist: {shell_path}")
    master_fd, slave_fd = pty.openpty()
    env = os.environ.copy()
    for name in ("JUPYTER_TOKEN", "JUPYTER_TOKEN_FILE", "JUPYTERHUB_API_TOKEN",
                 "JUPYTERHUB_CLIENT_SECRET", "JUPYTERHUB_COOKIE_SECRET"):
        env.pop(name, None)
    env.setdefault("TERM", "xterm-256color")
    env.setdefault("COLORTERM", "truecolor")
    env["JUPYTER_WORKDECK_WORKSPACE"] = str(root)
    env["JUPYTER_WORKDECK_TERMINAL"] = "1"
    # Give the child a controlling terminal after setsid, without running
    # a Python preexec_fn in the multithreaded Jupyter server.
    if not os.access(shell_path, os.X_OK) or not Path(shell_path).is_file():
        os.close(master_fd)
        os.close(slave_fd)
        raise RuntimeError("The selected shell is not executable.")
    initial_env = Path(env.get("VIRTUAL_ENV") or env.get("CONDA_DEFAULT_ENV") or sys.prefix).name
    # Export an advisory indicator at a Bash prompt. Never feed shell input to a PTY.
    if Path(shell_path).name == "bash" and not env.get("PROMPT_COMMAND"):
        env["PROMPT_COMMAND"] = (
            r"""printf '\033]777;wd-env:%s\007' "${VIRTUAL_ENV:-${CONDA_DEFAULT_ENV:-system}}" """
        )
    env["PWD"] = str(start_dir)
    bootstrap = (
        "import fcntl,os,sys,termios;"
        "fcntl.ioctl(0,termios.TIOCSCTTY,0);os.execv(sys.argv[1],sys.argv[1:])"
    )
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", bootstrap, shell_path],
            cwd=str(start_dir),
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            env=env,
            start_new_session=True,
            close_fds=True,
        )
    except Exception:
        os.close(master_fd)
        os.close(slave_fd)
        raise
    try:
        os.close(slave_fd)
    except Exception:
        pass
    term_id = uuid.uuid4().hex
    # Prefer DEL (^?) as erase, matching browser Backspace mapping.
    try:
        attrs = termios.tcgetattr(master_fd)
        attrs[6][termios.VERASE] = b"\x7f"
        termios.tcsetattr(master_fd, termios.TCSANOW, attrs)
    except Exception:
        pass
    session = TerminalSession(
        term_id,
        root,
        shell_path,
        master_fd,
        proc,
        slot=slot,
        launch_dir=start_dir,
        environment=initial_env,
        files_baseline=_snapshot_files(root),
    )
    session.resize(rows, cols)
    _TERMINALS[term_id] = session
    _publish_terminals(root)
    return {
        "ok": True,
        "terminal_id": term_id,
        "pid": proc.pid,
        "shell": shell_path,
        "root": str(root),
        "cwd": str(start_dir),
        "host": socket.gethostname(),
        "environment": initial_env,
    }


def active_slots(root: Path, keys: dict[str, str]) -> dict:
    result = {}
    for term in list(_TERMINALS.values()):
        if term.root != root or not term.slot or not term.alive():
            continue
        for label, key in keys.items():
            if term.slot == key:
                result[label] = {"cwd": term.cwd(), "pid": term.process.pid}
    return result


def get_terminal(term_id: str, root: Path | None = None) -> TerminalSession:
    term = _TERMINALS.get(str(term_id))
    if not term:
        raise RuntimeError("Terminal session was not found. Start a new terminal.")
    if root is not None and term.root.resolve() != root.resolve():
        raise RuntimeError("Terminal session does not belong to this Workdeck workspace.")
    return term


def read_terminal(
    term_id: str, root: Path, max_bytes: int = 65536, offset: int | None = None
) -> dict:
    term = get_terminal(term_id, root)
    out, next_offset = term.read_since(max_bytes, offset)
    code = term.process.poll()
    return {
        "ok": True,
        "output": out,
        "offset": next_offset,
        "alive": code is None,
        "returncode": code,
        "pid": term.process.pid,
    }


def write_terminal(term_id: str, root: Path, data: str) -> dict:
    term = get_terminal(term_id, root)
    term.write(str(data or ""))
    return {"ok": True, "alive": term.alive()}


def resize_terminal(term_id: str, root: Path, rows: int, cols: int) -> dict:
    term = get_terminal(term_id, root)
    term.resize(rows, cols)
    return {"ok": True}


def stop_terminal(term_id: str, root: Path) -> dict:
    term = _TERMINALS.get(str(term_id))
    if not term:
        return {"ok": True, "alive": False, "missing": True}
    if term.root.resolve() != root.resolve():
        raise RuntimeError("Terminal session does not belong to this Workdeck workspace.")
    term.stop()
    _TERMINALS.pop(str(term_id), None)
    _publish_terminals(root)
    return {"ok": True, "alive": False, "missing": False}


def terminal_status(term_id: str, root: Path, *, shared: bool = False) -> dict:
    term = get_terminal(term_id, root)
    changes = term.file_changes(shared=shared)
    code = term.process.poll()
    _publish_terminals(root)
    return {
        "ok": True,
        "terminal_id": term.id,
        "alive": code is None,
        "returncode": code,
        "pid": term.process.pid,
        "shell": term.shell,
        "root": str(term.root),
        "cwd": term.cwd(),
        "created_at": term.created_at,
        "uptime_seconds": term.uptime_seconds(),
        "inactive_seconds": term.inactive_seconds(),
        "last_input_at": term.last_input_at,
        "command_count": term.command_count,
        "bytes_written": term.bytes_written,
        "files": changes,
    }


def reset_terminal_snapshot(term_id: str, root: Path) -> dict:
    term = get_terminal(term_id, root)
    term.reset_file_baseline()
    return {"ok": True, "terminal_id": term.id, "reset_at": time.time()}


def terminal_summary(root: Path | None = None, *, shared: bool = False) -> dict:
    sessions = []
    for term in list(_TERMINALS.values()):
        if root is not None and term.root.resolve() != root.resolve():
            continue
        code = term.process.poll()
        try:
            changes = term.file_changes(shared=shared)
        except Exception:
            changes = {"created": [], "modified": [], "deleted": []}
        sessions.append(
            {
                "terminal_id": term.id,
                "alive": code is None,
                "returncode": code,
                "pid": term.process.pid,
                "shell": term.shell,
                "root": str(term.root),
                "cwd": term.cwd(),
                "created_at": term.created_at,
                "uptime_seconds": term.uptime_seconds(),
                "inactive_seconds": term.inactive_seconds(),
                "last_input_at": term.last_input_at,
                "command_count": term.command_count,
                "files": changes,
            }
        )
    if root is not None and shared:
        for peer in others(root, "terminals"):
            sessions.extend(peer["rows"])
    return {"enabled": bool(sessions), "sessions": sessions, "total_sessions": len(sessions)}


def cleanup_dead_terminals(
    max_age_seconds: int = 12 * 60 * 60, idle_seconds: int = 4 * 60 * 60
) -> None:
    """Remove dead, very old, or abandoned terminal sessions.

    This is a notebook convenience feature, not a security boundary. Active
    terminals are left alone unless they have not been read or written for a
    long time.
    """
    now = time.time()
    dead = []
    for term_id, term in list(_TERMINALS.items()):
        too_old = now - term.created_at > max_age_seconds
        abandoned = now - (term.last_read_at or term.created_at) > idle_seconds
        if not term.alive() or too_old or abandoned:
            dead.append(term_id)
    for term_id in dead:
        term = _TERMINALS.pop(term_id, None)
        if term:
            try:
                term.stop()
            except Exception:
                pass


def shutdown_terminals() -> None:
    for term_id, term in list(_TERMINALS.items()):
        try:
            term.stop()
        except Exception:
            pass
        finally:
            _TERMINALS.pop(term_id, None)


atexit.register(shutdown_terminals)


def _publish_terminals(root: Path) -> None:
    rows = [
        {
            "alive": term.alive(),
            "pid": term.process.pid,
            "shell": term.shell,
            "cwd": term.cwd(),
            "command_count": term.command_count,
            "created_at": term.created_at,
            "last_input_at": term.last_input_at,
            "uptime_seconds": term.uptime_seconds(),
            "files": {},
        }
        for term in list(_TERMINALS.values())
        if term.root == root
    ]
    publish(root, "terminals", {"enabled": bool(rows), "sessions": rows})
