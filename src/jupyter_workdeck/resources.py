from __future__ import annotations

import os
import platform
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from ._monitor import combined_monitor
from .activity import activity_timeline
from .constants import MAX_WORKSPACE_SCAN_ENTRIES, VERSION
from .security import SecurityContext, authorize
from .snapshots import scan, snapshot
from .terminal_sessions import terminal_summary

try:  # optional; do not require a compiled dependency for base installs
    import psutil  # type: ignore
except Exception:  # pragma: no cover - depends on environment
    psutil = None  # type: ignore


def scan_workspace(root: Path, *, max_entries: int = MAX_WORKSPACE_SCAN_ENTRIES, skip_internal: bool = True) -> dict[str, Any]:
    """Take a fresh explicit snapshot. Session polling uses the shared snapshot."""
    return scan(root, max(100, min(int(max_entries), MAX_WORKSPACE_SCAN_ENTRIES)), skip_internal)[0]


def _disk_stats(root: Path) -> dict[str, Any]:
    usage = shutil.disk_usage(root)
    return {
        "total_bytes": int(usage.total),
        "used_bytes": int(usage.used),
        "free_bytes": int(usage.free),
        "percent_used": round((usage.used / usage.total) * 100, 1) if usage.total else None,
    }


def _process_stats() -> dict[str, Any]:
    base: dict[str, Any] = {
        "pid": os.getpid(),
        "python": platform.python_version(),
        "executable": sys.executable,
        "platform": platform.platform(),
        "cwd": str(Path.cwd().resolve()),
        "psutil_available": bool(psutil),
    }
    if psutil is None:
        try:
            load1, load5, load15 = os.getloadavg()
            base["load_avg"] = [round(load1, 2), round(load5, 2), round(load15, 2)]
        except Exception:
            base["load_avg"] = None
        return base

    try:
        proc = psutil.Process(os.getpid())
    except Exception:
        # Some PID-virtualized notebook runners do not expose the Python
        # process through procfs even though it is executing normally.
        proc = None
    base["psutil_process_available"] = proc is not None
    try:
        mem = proc.memory_info() if proc is not None else None
        base["kernel_rss_bytes"] = int(mem.rss) if mem is not None else None
    except Exception:
        base["kernel_rss_bytes"] = None
    try:
        base["kernel_cpu_percent"] = proc.cpu_percent(interval=0.0) if proc is not None else None
    except Exception:
        base["kernel_cpu_percent"] = None
    try:
        base["cpu_percent_total"] = psutil.cpu_percent(interval=0.0)
        base["cpu_percent_per_core"] = psutil.cpu_percent(interval=0.0, percpu=True)
    except Exception:
        base["cpu_percent_total"] = None
        base["cpu_percent_per_core"] = []
    try:
        vm = psutil.virtual_memory()
        base["memory"] = {
            "total_bytes": int(vm.total),
            "available_bytes": int(vm.available),
            "used_bytes": int(vm.used),
            "percent_used": float(vm.percent),
        }
    except Exception:
        base["memory"] = None
    try:
        sw = psutil.swap_memory()
        base["swap"] = {
            "total_bytes": int(sw.total),
            "used_bytes": int(sw.used),
            "free_bytes": int(sw.free),
            "percent_used": float(sw.percent),
        }
    except Exception:
        base["swap"] = None
    return base


def get_session_lens(path: str | Path, ctx: SecurityContext) -> dict[str, Any]:
    """Return btop-style session/workspace stats for the embedded GUI."""
    p = authorize(path, "list", ctx)
    root = p if p.is_dir() else p.parent
    root = root.resolve()
    workspace, _ = snapshot(root)
    cells = combined_monitor(root)
    terminals = terminal_summary(root, shared=True)
    disk = _disk_stats(root)
    process = _process_stats()
    warnings: list[str] = []
    if disk.get("free_bytes", 0) < 2 * 1024**3:
        warnings.append("Disk free space is below 2 GB.")
    if workspace.get("truncated"):
        warnings.append("Workspace scan was truncated; folder is very large.")
    memory = process.get("memory") or {}
    if memory.get("percent_used") and memory["percent_used"] >= 90:
        warnings.append("System memory usage is above 90%.")
    return {
        "ok": True,
        "version": VERSION,
        "mode": {"actions": ctx.allow_actions, "editor": ctx.editor, "allow_sensitive": ctx.allow_sensitive},
        "workspace": workspace,
        "disk": disk,
        "process": process,
        "warnings": warnings,
        "cell_monitor": cells,
        "terminal": terminals,
        "activity": activity_timeline(root, cells=cells, terminals=terminals),
        "timestamp": time.time(),
    }
