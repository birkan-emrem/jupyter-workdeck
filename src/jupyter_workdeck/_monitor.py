from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from html import escape as _html_escape
from pathlib import Path
from typing import Any

from IPython.core.getipython import get_ipython

from .events import others, publish
from .snapshots import invalidate, snapshot

try:  # optional, same dependency as Session Lens
    import psutil  # type: ignore
except Exception:  # pragma: no cover - environment dependent
    psutil = None  # type: ignore


_MONITOR_EVENT_DIR = ".jupyter-workdeck"
_MONITOR_EVENT_FILE = "monitor_events.jsonl"


def _event_log_path(root: Path) -> Path:
    return root.expanduser().resolve() / _MONITOR_EVENT_DIR / _MONITOR_EVENT_FILE


def _safe_rel(root: Path, path: str | Path) -> str:
    try:
        return str(Path(path).expanduser().resolve().relative_to(root.expanduser().resolve()))
    except Exception:
        return str(path)


def _trim_external_event_log(path: Path, max_lines: int = 500) -> None:
    try:
        if not path.exists() or path.stat().st_size < 512 * 1024:
            return
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    except Exception:
        pass


def record_file_event(root: str | Path, action: str, path: str | Path, *, status: str = "ok", files: dict[str, Any] | None = None, detail: dict[str, Any] | None = None) -> None:
    """Record a Workdeck file operation for monitor/session summaries.

    The notebook kernel and Jupyter server may be different processes. File edits
    are handled by the server extension, while ``monitor_status()`` is usually
    called in the kernel. A tiny JSONL sidecar under ``.jupyter-workdeck`` bridges those
    process boundaries without storing file contents.
    """
    try:
        root_p = Path(root).expanduser().resolve()
        invalidate(root_p)
        now = time.time()
        rel = _safe_rel(root_p, path)
        if files is None:
            files = {"created": [], "modified": [], "deleted": []}
            bucket = "modified"
            if action in {"touch", "mkdir", "duplicate", "restore", "save_as"}:
                bucket = "created"
            elif action in {"delete", "trash"}:
                bucket = "deleted"
            files[bucket].append({"path": rel})
        else:
            normalized = {"created": [], "modified": [], "deleted": []}
            for bucket in normalized:
                for item in files.get(bucket) or []:
                    rec = dict(item) if isinstance(item, dict) else {"path": str(item)}
                    if rec.get("path"):
                        rec["path"] = _safe_rel(root_p, rec["path"])
                    normalized[bucket].append(rec)
            files = normalized
        event = {
            "type": "file_action",
            "source": "workdeck",
            "action": str(action),
            "execution_count": None,
            "started_at": now,
            "ended_at": now,
            "duration_seconds": 0.0,
            "memory_before_bytes": None,
            "memory_after_bytes": None,
            "memory_delta_bytes": None,
            "cpu_seconds": None,
            "status": str(status or "ok"),
            "error": "",
            "files": files,
            "path": rel,
            "code_preview": "",
            "summary": str(action).replace("_", " ").title() + ": " + rel,
        }
        if detail:
            event["detail"] = dict(detail)
        log = _event_log_path(root_p)
        log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")
        _trim_external_event_log(log)
    except Exception:
        # Monitoring must never make a file operation fail.
        pass


def _read_external_events(root: Path, since: float = 0.0, limit: int = 200) -> list[dict[str, Any]]:
    log = _event_log_path(root)
    if not log.exists():
        return []
    events: list[dict[str, Any]] = []
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-max(limit * 3, 50):]
        for line in lines:
            try:
                ev = json.loads(line)
            except Exception:
                continue
            ts = float(ev.get("ended_at") or ev.get("started_at") or 0)
            if ts and ts < since:
                continue
            if isinstance(ev, dict):
                events.append(ev)
    except Exception:
        return []
    events.sort(key=lambda e: float(e.get("ended_at") or e.get("started_at") or 0), reverse=True)
    return events[:limit]


@dataclass
class _RunningCell:
    execution_count: int | None
    started_at: float
    memory_before: int | None
    cpu_before: dict[str, float] | None
    files_before: dict[str, tuple[int, float]] | None
    code_preview: str = ""


@dataclass
class _NotebookMonitor:
    root: Path
    track_files: bool = True
    track_children: bool = False
    capture_code: bool = False
    code_preview_chars: int = 160
    max_events: int = 200
    _running: _RunningCell | None = None
    _events: list[dict[str, Any]] = field(default_factory=list)
    installed_at: float = field(default_factory=time.time)

    def snapshot_files(self) -> dict[str, tuple[int, float]]:
        if not self.track_files:
            return {}
        return snapshot(self.root, fresh=True)[1]

    def memory_bytes(self) -> int | None:
        if psutil is None:
            return None
        try:
            proc = psutil.Process(os.getpid())
            rss = int(proc.memory_info().rss)
            if self.track_children:
                for child in proc.children(recursive=True):
                    try:
                        rss += int(child.memory_info().rss)
                    except Exception:
                        pass
            return rss
        except Exception:
            return None

    def cpu_times(self) -> dict[str, float] | None:
        if psutil is None:
            return None
        try:
            proc = psutil.Process(os.getpid())
            t = proc.cpu_times()
            total_user = float(getattr(t, "user", 0.0))
            total_system = float(getattr(t, "system", 0.0))
            if self.track_children:
                for child in proc.children(recursive=True):
                    try:
                        ct = child.cpu_times()
                        total_user += float(getattr(ct, "user", 0.0))
                        total_system += float(getattr(ct, "system", 0.0))
                    except Exception:
                        pass
            return {"user": total_user, "system": total_system}
        except Exception:
            return None

    def before_cell(self, info: Any = None) -> None:
        execution_count = None
        try:
            ip = get_ipython()
            execution_count = getattr(ip, "execution_count", None)
        except Exception:
            pass
        code_preview = ""
        if self.capture_code:
            raw = str(getattr(info, "raw_cell", "") or "")
            raw = raw.replace("\x00", "")
            code_preview = raw[: max(0, int(self.code_preview_chars))]
        self._running = _RunningCell(
            execution_count=execution_count,
            started_at=time.time(),
            memory_before=self.memory_bytes(),
            cpu_before=self.cpu_times(),
            files_before=self.snapshot_files() if self.track_files else None,
            code_preview=code_preview,
        )

    def after_cell(self, result: Any = None) -> None:
        running = self._running
        self._running = None
        if running is None:
            return
        ended_at = time.time()
        memory_after = self.memory_bytes()
        cpu_after = self.cpu_times()
        files_after = self.snapshot_files() if self.track_files else None
        file_changes = diff_file_snapshots(running.files_before or {}, files_after or {}) if self.track_files else {}
        status = "ok"
        error_name = ""
        try:
            error = getattr(result, "error_in_exec", None) or getattr(result, "error_before_exec", None)
            if error is not None:
                status = "error"
                error_name = error.__class__.__name__
        except Exception:
            pass
        cpu_delta = None
        if running.cpu_before and cpu_after:
            cpu_delta = {
                "user": round(cpu_after.get("user", 0.0) - running.cpu_before.get("user", 0.0), 4),
                "system": round(cpu_after.get("system", 0.0) - running.cpu_before.get("system", 0.0), 4),
            }
        event = {
            "execution_count": running.execution_count,
            "started_at": running.started_at,
            "ended_at": ended_at,
            "duration_seconds": round(ended_at - running.started_at, 4),
            "memory_before_bytes": running.memory_before,
            "memory_after_bytes": memory_after,
            "memory_delta_bytes": (memory_after - running.memory_before) if memory_after is not None and running.memory_before is not None else None,
            "cpu_seconds": cpu_delta,
            "status": status,
            "error": error_name,
            "files": file_changes,
            "code_preview": running.code_preview,
        }
        self._events.append(event)
        if len(self._events) > self.max_events:
            self._events = self._events[-self.max_events :]

        if self is _MONITOR:
            publish(self.root, 'cells', self.summary())

    def summary(self) -> dict[str, Any]:
        cell_events = list(reversed(self._events[-25:]))
        external_events = _read_external_events(self.root, since=self.installed_at, limit=self.max_events)
        events = sorted(
            cell_events + external_events,
            key=lambda e: float(e.get("ended_at") or e.get("started_at") or 0),
            reverse=True,
        )[:25]
        return {
            "enabled": True,
            "root": str(self.root),
            "track_files": self.track_files,
            "track_children": self.track_children,
            "capture_code": self.capture_code,
            "installed_at": self.installed_at,
            "events": events,
            "total_events": len(self._events) + len(external_events),
            "cell_events": len(self._events),
            "file_events": len(external_events),
            "running": self._running is not None,
        }


class _MonitorStatus(dict):
    """Dictionary result that renders cleanly in notebooks."""

    def __repr__(self) -> str:  # useful in terminals/plain Python
        enabled = bool(self.get("enabled"))
        if not enabled:
            return "Workdeck Monitor disabled"
        root = self.get("root", "")
        total = self.get("total_events", 0)
        running = "running" if self.get("running") else "idle"
        tracking = []
        if self.get("track_files"):
            tracking.append("files")
        if self.get("track_children"):
            tracking.append("children")
        if self.get("capture_code"):
            tracking.append("code previews")
        if not tracking:
            tracking.append("cells")
        return (
            "Workdeck Monitor enabled\n"
            f"Root: {root}\n"
            f"Tracking: {', '.join(tracking)}\n"
            f"Events: {total}\n"
            f"Status: {running}"
        )

    def _repr_html_(self) -> str:
        if not self.get("enabled"):
            return (
                "<div style='border:1px solid #b8ad9c;border-radius:6px;padding:10px;"
                "background:#fffaf0;color:#241f1a;font-family:system-ui,sans-serif'>"
                "<b>Workdeck Monitor</b><br>Status: disabled</div>"
            )
        root = _html_escape(str(self.get("root", "")))
        total = _html_escape(str(self.get("total_events", 0)))
        running = "running" if self.get("running") else "idle"
        tracking = ["cells"]
        if self.get("track_files"):
            tracking.append("file changes")
        if self.get("track_children"):
            tracking.append("child processes")
        code = "on" if self.get("capture_code") else "off"
        tracking_text = _html_escape(" + ".join(tracking))
        running_text = _html_escape(running)
        return f"""
        <div style="border:1px solid #9b9281;border-radius:6px;overflow:hidden;background:#fffdf6;color:#241f1a;font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:760px">
          <div style="background:linear-gradient(#eee7d8,#d7d0c0);border-bottom:1px solid #b8ad9c;padding:7px 10px;font-weight:800">Workdeck Monitor</div>
          <div style="padding:10px 12px;display:grid;grid-template-columns:130px 1fr;gap:5px 10px;font-size:13px">
            <div style="font-weight:700;color:#5b5146">Status</div><div>enabled · {running_text}</div>
            <div style="font-weight:700;color:#5b5146">Root</div><div style="font-family:ui-monospace,monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{root}</div>
            <div style="font-weight:700;color:#5b5146">Tracking</div><div>{tracking_text}</div>
            <div style="font-weight:700;color:#5b5146">Code preview</div><div>{code}</div>
            <div style="font-weight:700;color:#5b5146">Recorded events</div><div>{total}</div>
          </div>
          <div style="border-top:1px solid #e2d8c8;padding:7px 10px;color:#6c665f;font-size:12px">Choose Monitor in the workspace to see cell activity.</div>
        </div>
        """


_MONITOR: _NotebookMonitor | None = None
_HOOKS_REGISTERED = False


def diff_file_snapshots(before: dict[str, tuple[int, float]], after: dict[str, tuple[int, float]]) -> dict[str, list[dict[str, Any]]]:
    created: list[dict[str, Any]] = []
    modified: list[dict[str, Any]] = []
    deleted: list[dict[str, Any]] = []
    for path, sig in after.items():
        rec = {"path": path, "size": sig[0], "mtime": sig[1]}
        if path not in before:
            created.append(rec)
        elif before[path] != sig:
            modified.append(rec)
    for path, sig in before.items():
        if path not in after:
            deleted.append({"path": path, "size": sig[0], "mtime": sig[1]})
    return {"created": created[:50], "modified": modified[:50], "deleted": deleted[:50]}


def _pre_run_cell(info: Any = None) -> None:
    if _MONITOR is not None:
        _MONITOR.before_cell(info)


def _post_run_cell(result: Any = None) -> None:
    if _MONITOR is not None:
        _MONITOR.after_cell(result)


def monitor(path: str | Path = ".", *, track_files: bool = True, track_children: bool = False,
            capture_code: bool = False, code_preview_chars: int = 160, max_events: int = 200,
            quiet: bool = False) -> dict[str, Any]:
    """Start a lightweight notebook-wide cell monitor for the current kernel.

    The monitor uses IPython cell hooks, so it can record cells that do not call
    Workdeck. By default it stores timing, memory delta, status, and file changes
    under the selected root. Cell source previews are off by default.
    """
    global _MONITOR, _HOOKS_REGISTERED
    root = Path(path).expanduser()
    if not root.is_absolute():
        root = Path.cwd() / root
    root = root.resolve()
    if root.exists() and root.is_file():
        root = root.parent
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(str(root))
    if _MONITOR is not None:
        publish(_MONITOR.root, 'cells', {})
    _MONITOR = _NotebookMonitor(
        root=root,
        track_files=bool(track_files),
        track_children=bool(track_children),
        capture_code=bool(capture_code),
        code_preview_chars=int(code_preview_chars),
        max_events=max(10, int(max_events)),
    )
    ip = None
    try:
        ip = get_ipython()
    except Exception:
        ip = None
    if ip is not None and not _HOOKS_REGISTERED:
        ip.events.register("pre_run_cell", _pre_run_cell)
        ip.events.register("post_run_cell", _post_run_cell)
        _HOOKS_REGISTERED = True
    data = _MONITOR.summary()
    publish(root, "cells", data)
    return data if quiet else _MonitorStatus(data)


def stop_monitor() -> dict[str, Any]:
    """Disable Workdeck cell recording for new cells in this kernel."""
    global _MONITOR
    if _MONITOR is not None:
        publish(_MONITOR.root, "cells", {})
    _MONITOR = None
    return {"enabled": False}


def monitor_status() -> dict[str, Any]:
    """Return the current cell monitor state for Session Lens."""
    if _MONITOR is None:
        return {"enabled": False, "events": [], "total_events": 0, "running": False}
    return _MONITOR.summary()

def configure_cell_monitor(root: Path, *, enabled: bool) -> None:
    """Keep the same recording on rerun and never stop a different project."""
    if _MONITOR is not None and _MONITOR.root == root:
        if not enabled:
            stop_monitor()
    elif enabled:
        monitor(root, quiet=True)


def combined_monitor(root: Path) -> dict[str, Any]:
    """Combine active kernel summaries and server file events once per root."""
    own = _MONITOR if _MONITOR and _MONITOR.root == root else None
    local = own.summary() if own else {}
    peers = others(root, 'cells')
    events = [e for e in local.get("events", []) if e.get("type") != "file_action"]
    for peer in peers:
        events.extend(peer["rows"])
    count = len(events)
    since = min([m['installed'] for m in peers] + ([own.installed_at] if own else []), default=0)
    files = _read_external_events(root, since=since, limit=50)
    events.extend(files)
    events.sort(key=lambda e: float(e.get("ended_at") or 0), reverse=True)
    return {**local, "root": str(root), "enabled": bool(own or peers), "events":events[:50],
            "total_events":len(events), "cell_events":count, "file_events":len(files),
            "running":bool(local.get("running")), "kernel_count":int(bool(own))+len(peers)}
