from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_STOP = False


def _signal_handler(_signum: int, _frame: object) -> None:
    global _STOP
    _STOP = True


def _enable_subreaper() -> bool:
    if sys.platform != "linux":
        return False
    try:
        libc = ctypes.CDLL(None)
        return int(libc.prctl(36, 1, 0, 0, 0)) == 0  # PR_SET_CHILD_SUBREAPER
    except Exception:
        return False


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        stat = (Path("/proc") / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
        _prefix, separator, remainder = stat.rpartition(") ")
        if separator and remainder.split(maxsplit=1)[0] == "Z":
            return False
    except Exception:
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _marker_pids(marker: bytes) -> set[int]:
    root = Path("/proc")
    if not root.is_dir():
        return set()
    current_uid = os.getuid() if hasattr(os, "getuid") else None
    output: set[int] = set()
    for entry in root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if current_uid is not None and entry.stat().st_uid != current_uid:
                continue
            values = (entry / "environ").read_bytes().split(b"\0")
        except Exception:
            continue
        if marker in values:
            output.add(int(entry.name))
    return output


def _descendant_pids(parent_pid: int) -> set[int]:
    """Return live descendants when procfs environment reads are restricted.

    The supervisor is a Linux child subreaper, so any detached launcher child
    is eventually adopted beneath this PID and is safe to treat as belonging
    to the one supervised session.
    """
    root = Path("/proc")
    if parent_pid <= 0 or not root.is_dir():
        return set()
    current_uid = os.getuid() if hasattr(os, "getuid") else None
    parents: dict[int, int] = {}
    for entry in root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if current_uid is not None and entry.stat().st_uid != current_uid:
                continue
            stat = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            _prefix, separator, remainder = stat.rpartition(") ")
            fields = remainder.split()
            if not separator or len(fields) < 2:
                continue
            parents[int(entry.name)] = int(fields[1])
        except Exception:
            continue
    descendants: set[int] = set()
    frontier = {int(parent_pid)}
    while frontier:
        children = {pid for pid, ppid in parents.items() if ppid in frontier and pid not in descendants}
        if not children:
            break
        descendants.update(children)
        frontier = children
    return descendants


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def _terminate(pids: set[int], timeout: float = 3.0) -> list[int]:
    targets = {pid for pid in pids if pid > 0 and pid != os.getpid() and _pid_alive(pid)}
    for pid in targets:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)
    deadline = time.time() + timeout
    while targets and time.time() < deadline:
        targets = {pid for pid in targets if _pid_alive(pid)}
        time.sleep(0.1)
    for pid in targets:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    return sorted(pid for pid in targets if _pid_alive(pid))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Workdeck application session supervisor")
    parser.add_argument("--state", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--cwd", required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise SystemExit("No application command was provided")
    state_path = Path(args.state)
    marker_text = f"JUPYTER_WORKDECK_APP_SESSION_ID={args.session_id}"
    marker = marker_text.encode()
    os.environ["JUPYTER_WORKDECK_APP_SESSION_ID"] = args.session_id
    subreaper = _enable_subreaper()
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)
    started_at = time.time()
    launcher = subprocess.Popen(command, cwd=args.cwd, env=dict(os.environ))
    last_nonempty = time.time()
    launcher_returncode: int | None = None
    while True:
        with contextlib.suppress(ChildProcessError):
            while True:
                waited, status = os.waitpid(-1, os.WNOHANG)
                if waited <= 0:
                    break
                if waited == launcher.pid:
                    launcher_returncode = os.waitstatus_to_exitcode(status)
        if launcher_returncode is None:
            launcher_returncode = launcher.poll()
        pids = _marker_pids(marker)
        if subreaper:
            pids.update(_descendant_pids(os.getpid()))
        pids.discard(os.getpid())
        active = sorted(pid for pid in pids if _pid_alive(pid))
        launcher_running = launcher_returncode is None and _pid_alive(launcher.pid)
        if active:
            last_nonempty = time.time()
        if _STOP:
            remaining = _terminate(set(active) | ({launcher.pid} if launcher_running else set()))
            _atomic_write(
                state_path,
                {
                    "schema_version": 1,
                    "session_id": args.session_id,
                    "supervisor_pid": os.getpid(),
                    "state": "cleanup-failed" if remaining else "stopped",
                    "launcher_pid": launcher.pid,
                    "launcher_running": False,
                    "launcher_returncode": launcher_returncode,
                    "application_pids": remaining,
                    "remaining_pids": remaining,
                    "subreaper": subreaper,
                    "started_at": started_at,
                    "updated_at": time.time(),
                },
            )
            return 1 if remaining else 0
        application_pids = [pid for pid in active if pid != launcher.pid]
        if launcher_running or active:
            state = "running"
        elif time.time() - last_nonempty < 1.5:
            state = "settling"
        else:
            state = "application-exited"
        _atomic_write(
            state_path,
            {
                "schema_version": 1,
                "session_id": args.session_id,
                "supervisor_pid": os.getpid(),
                "state": state,
                "launcher_pid": launcher.pid,
                "launcher_running": launcher_running,
                "launcher_returncode": launcher_returncode,
                "application_pids": application_pids or active,
                "tracked_pids": active,
                "subreaper": subreaper,
                "started_at": started_at,
                "updated_at": time.time(),
            },
        )
        time.sleep(0.4)


if __name__ == "__main__":
    raise SystemExit(main())
