from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ._monitor import monitor_status
from .terminal_sessions import terminal_summary


def _file_counts(files: dict[str, Any] | None) -> dict[str, int]:
    files = files or {}
    return {
        "created": len(files.get("created") or []),
        "modified": len(files.get("modified") or []),
        "deleted": len(files.get("deleted") or []),
    }


def _first_paths(files: dict[str, Any] | None, limit: int = 6) -> list[str]:
    files = files or {}
    out: list[str] = []
    for key in ("created", "modified", "deleted"):
        prefix = {"created": "+", "modified": "~", "deleted": "-"}[key]
        for rec in files.get(key) or []:
            path = str(rec.get("path") or "")
            if path:
                out.append(f"{prefix} {path}")
            if len(out) >= limit:
                return out
    return out


def _has_file_changes(row: dict[str, Any]) -> bool:
    counts = row.get("file_counts") or {}
    return bool((counts.get("created") or 0) or (counts.get("modified") or 0) or (counts.get("deleted") or 0))


def _matches(row: dict[str, Any], filter_by: str) -> bool:
    f = (filter_by or "all").lower()
    if f == "all":
        return True
    if f in {"cell", "cells"}:
        return row.get("type") == "cell"
    if f in {"terminal", "terminals"}:
        return row.get("type") == "terminal"
    if f in {"file", "files"}:
        return _has_file_changes(row)
    if f in {"error", "errors"}:
        return row.get("status") == "error"
    return True


def _event_summary(row: dict[str, Any]) -> str:
    counts = row.get("file_counts") or {}
    changes = []
    if counts.get("created"):
        changes.append(f"+{counts['created']}")
    if counts.get("modified"):
        changes.append(f"~{counts['modified']}")
    if counts.get("deleted"):
        changes.append(f"-{counts['deleted']}")
    if row.get("type") == "cell":
        dur = row.get("duration_seconds")
        bits = [row.get("status") or "ok"]
        if dur is not None:
            try:
                bits.append(f"{float(dur):.2f}s")
            except Exception:
                pass
        if row.get("memory_delta_bytes") is not None:
            bits.append("memory changed")
        if changes:
            bits.append("files " + " ".join(changes))
        return " · ".join(bits)
    if row.get("type") == "file":
        bits = [row.get("status") or "file"]
        if changes:
            bits.append("files " + " ".join(changes))
        if row.get("summary"):
            bits.append(str(row.get("summary")))
        return " · ".join(bits)
    if row.get("type") == "terminal":
        bits = [row.get("status") or "terminal"]
        if row.get("command_count"):
            bits.append(f"cmds {row.get('command_count')}")
        if changes:
            bits.append("files " + " ".join(changes))
        return " · ".join(bits)
    return ""


def activity_timeline(root: Path | None = None, *, limit: int = 30, filter_by: str = "all", cells: dict | None = None, terminals: dict | None = None) -> dict[str, Any]:
    """Return a unified notebook/terminal activity timeline.

    The timeline combines notebook cell monitor events and terminal session
    summaries into one lightweight structure for Session Lens. Terminal command
    text is not stored. Version 3.8 adds filter metadata and clearer summaries;
    the raw file-change records remain available for the GUI.
    """
    rows: list[dict[str, Any]] = []
    cm = cells if cells is not None else monitor_status()
    for ev in cm.get("events") or []:
        files = ev.get("files") or {}
        counts = _file_counts(files)
        status = str(ev.get("status") or "ok")
        ev_type = str(ev.get("type") or "cell")
        if ev_type == "file_action":
            action = str(ev.get("action") or "file")
            label = f"File {action.replace('_', ' ')}"
            row_type = "file"
        else:
            label = f"Cell {ev.get('execution_count') or '?'}"
            row_type = "cell"
        if status == "error" and ev.get("error"):
            label += f" · {ev.get('error')}"
        rows.append({
            "type": row_type,
            "label": label,
            "status": status,
            "timestamp": ev.get("ended_at") or ev.get("started_at") or 0,
            "started_at": ev.get("started_at"),
            "duration_seconds": ev.get("duration_seconds"),
            "memory_delta_bytes": ev.get("memory_delta_bytes"),
            "cpu_seconds": ev.get("cpu_seconds"),
            "file_counts": counts,
            "files": files,
            "file_preview": _first_paths(files),
            "code_preview": ev.get("code_preview") or "",
            "summary": ev.get("summary") or "",
        })

    tm = terminals if terminals is not None else terminal_summary(root)
    for t in tm.get("sessions") or []:
        files = t.get("files") or {}
        counts = _file_counts(files)
        alive = bool(t.get("alive"))
        rows.append({
            "type": "terminal",
            "label": f"Terminal {str(t.get('terminal_id') or '')[:6]}",
            "status": "running" if alive else "stopped",
            "timestamp": t.get("last_input_at") or t.get("created_at") or 0,
            "started_at": t.get("created_at"),
            "duration_seconds": t.get("uptime_seconds"),
            "idle_seconds": t.get("inactive_seconds"),
            "pid": t.get("pid"),
            "cwd": t.get("cwd"),
            "command_count": t.get("command_count") or 0,
            "file_counts": counts,
            "files": files,
            "file_preview": _first_paths(files),
        })

    rows.sort(key=lambda x: float(x.get("timestamp") or 0), reverse=True)
    for row in rows:
        row["has_file_changes"] = _has_file_changes(row)
        row["summary"] = _event_summary(row)

    filtered = [r for r in rows if _matches(r, filter_by)]
    lim = max(1, min(int(limit), 100))
    return {
        "enabled": bool(rows),
        "events": filtered[:lim],
        "total_events": len(rows),
        "filtered_events": len(filtered),
        "filter": filter_by,
        "filters": ["all", "cells", "terminal", "files", "errors"],
        "cell_events": int(cm.get("cell_events", sum(r["type"]=="cell" for r in rows))),
        "terminal_sessions": int(tm.get("total_sessions") or 0),
        "file_events": sum(1 for r in rows if _has_file_changes(r)),
        "error_events": sum(1 for r in rows if r.get("status") == "error"),
        "timestamp": time.time(),
    }
