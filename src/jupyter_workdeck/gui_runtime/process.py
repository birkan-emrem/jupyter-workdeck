from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, BinaryIO


def spawn_logged(
    cmd: list[str],
    log_path: Path,
    *,
    env: dict[str, str] | None = None,
    cwd: str | Path | None = None,
) -> subprocess.Popen:
    """Start a detached process group and append stdout/stderr to ``log_path``."""
    log_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle: BinaryIO = log_path.open("ab", buffering=0)
    try:
        return subprocess.Popen(
            cmd,
            stdout=handle,
            stderr=subprocess.STDOUT,
            env=env,
            cwd=str(cwd) if cwd else None,
            start_new_session=True,
        )
    finally:
        handle.close()


def run_quiet(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: float = 3.0,
) -> bool:
    try:
        result = subprocess.run(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
        return result.returncode == 0
    except Exception:
        return False


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        target = int(pid)
    except (TypeError, ValueError):
        return False
    # Linux keeps exited children as zombies until their parent reaps them.
    # A zombie cannot service a Workdeck session and must not keep cleanup in
    # a false ``running`` state merely because ``kill(pid, 0)`` still works.
    stat_path = Path("/proc") / str(target) / "stat"
    if stat_path.is_file():
        try:
            _prefix, separator, remainder = stat_path.read_text(
                encoding="utf-8", errors="replace"
            ).rpartition(") ")
            if separator and remainder.split(maxsplit=1)[0] == "Z":
                return False
        except Exception:
            pass
    try:
        os.kill(target, 0)
        return True
    except OSError:
        return False


def _linux_process_data(pid: int) -> dict[str, Any] | None:
    proc = Path("/proc") / str(pid)
    if not proc.is_dir():
        return None
    try:
        stat_text = (proc / "stat").read_text(encoding="utf-8", errors="replace")
        _prefix, separator, remainder = stat_text.rpartition(") ")
        if not separator:
            return None
        fields = remainder.split()
        # remainder starts at field 3; Linux proc field 22 is index 19 here.
        start_time = int(fields[19])
        executable = os.readlink(proc / "exe")
        cmdline = [
            part.decode("utf-8", errors="replace")
            for part in (proc / "cmdline").read_bytes().split(b"\0")
            if part
        ]
        environment: dict[str, str] = {}
        with contextlib.suppress(Exception):
            for entry in (proc / "environ").read_bytes().split(b"\0"):
                if not entry or b"=" not in entry:
                    continue
                key, value = entry.split(b"=", 1)
                environment[key.decode("utf-8", errors="replace")] = value.decode(
                    "utf-8", errors="replace"
                )
        return {
            "start_time": start_time,
            "executable": executable,
            "cmdline": cmdline,
            "environment": environment,
        }
    except Exception:
        return None


def _psutil_process_data(pid: int) -> dict[str, Any] | None:
    try:
        import psutil

        process = psutil.Process(pid)
        environment: dict[str, str] = {}
        with contextlib.suppress(Exception):
            environment = {str(k): str(v) for k, v in process.environ().items()}
        return {
            "start_time": float(process.create_time()),
            "executable": str(process.exe() or ""),
            "cmdline": [str(value) for value in process.cmdline()],
            "environment": environment,
        }
    except Exception:
        return None


def process_identity(
    pid: int | None,
    *,
    expected_executable: str = "",
    expected_cmdline_contains: str = "",
    expected_environment: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Capture a reusable identity for a managed process.

    A PID alone is not an identity because operating systems reuse PIDs. The
    returned record includes process start time, executable, process group, and
    optional launch markers that can be revalidated before status or signals.
    """
    if not pid_alive(pid):
        return None
    target = int(pid or 0)
    data = _linux_process_data(target) or _psutil_process_data(target)
    if not data or data.get("start_time") in (None, ""):
        return None
    executable = str(data.get("executable") or "")
    cmdline = [str(value) for value in data.get("cmdline") or []]
    expected_executable = str(expected_executable or "").strip().lower()
    if expected_executable:
        executable_text = (Path(executable).name + " " + executable).lower()
        command_text = " ".join(cmdline).lower()
        if expected_executable not in executable_text and expected_executable not in command_text:
            return None
    expected_cmdline_contains = str(expected_cmdline_contains or "")
    if expected_cmdline_contains and expected_cmdline_contains not in cmdline:
        if expected_cmdline_contains not in " ".join(cmdline):
            return None
    expected_environment = {
        str(key): str(value) for key, value in (expected_environment or {}).items()
    }
    environment = data.get("environment") or {}
    for key, value in expected_environment.items():
        if str(environment.get(key, "")) != value:
            return None
    try:
        process_group = int(os.getpgid(target))
    except OSError:
        return None
    return {
        "pid": target,
        "start_time": data["start_time"],
        "executable": executable,
        "process_group": process_group,
        "expected_executable": expected_executable,
        "expected_cmdline_contains": expected_cmdline_contains,
        "expected_environment": expected_environment,
    }


def process_identity_matches(pid: int | None, identity: dict[str, Any] | None) -> bool:
    if not identity or not pid or int(identity.get("pid") or 0) != int(pid):
        return False
    current = process_identity(
        int(pid),
        expected_executable=str(identity.get("expected_executable") or ""),
        expected_cmdline_contains=str(identity.get("expected_cmdline_contains") or ""),
        expected_environment=dict(identity.get("expected_environment") or {}),
    )
    if not current:
        return False
    return (
        str(current.get("start_time")) == str(identity.get("start_time"))
        and str(current.get("executable") or "") == str(identity.get("executable") or "")
        and int(current.get("process_group") or 0) == int(identity.get("process_group") or 0)
    )


def terminate_pid(pid: int | None, *, timeout: float = 2.0) -> bool:
    """Terminate a known-current process group and confirm that it exited.

    Callers handling persisted state should use :func:`terminate_managed_pid`,
    which validates process identity before sending a signal.
    """
    if not pid:
        return True
    target = int(pid)
    if not pid_alive(target):
        return True
    try:
        os.killpg(target, signal.SIGTERM)
    except OSError:
        try:
            os.kill(target, signal.SIGTERM)
        except OSError:
            return not pid_alive(target)
    deadline = time.time() + max(0.0, float(timeout))
    while time.time() < deadline:
        if not pid_alive(target):
            return True
        time.sleep(0.1)
    try:
        os.killpg(target, signal.SIGKILL)
    except OSError:
        with contextlib.suppress(OSError):
            os.kill(target, signal.SIGKILL)
    # SIGKILL is asynchronous. Give the kernel and process parent a short
    # bounded interval to expose the final state before reporting success.
    deadline = time.time() + 0.75
    while time.time() < deadline:
        if not pid_alive(target):
            return True
        time.sleep(0.05)
    return not pid_alive(target)


def terminate_managed_pid(
    pid: int | None,
    identity: dict[str, Any] | None,
    *,
    timeout: float = 2.0,
) -> bool:
    """Terminate only when persisted identity still matches the live process."""
    if not process_identity_matches(pid, identity):
        return False
    return terminate_pid(pid, timeout=timeout)


def tail_text(path: Path, limit: int = 1600) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-int(limit) :]
    except Exception:
        return ""


__all__ = [
    "pid_alive",
    "process_identity",
    "process_identity_matches",
    "run_quiet",
    "spawn_logged",
    "tail_text",
    "terminate_managed_pid",
    "terminate_pid",
]
