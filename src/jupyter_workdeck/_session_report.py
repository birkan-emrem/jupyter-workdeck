from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def _fmt_bytes(value: Any) -> str:
    try:
        n = float(value or 0)
    except Exception:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024
        i += 1
    if i == 0:
        return f"{int(n)} {units[i]}"
    return f"{n:.1f} {units[i]}"


def _iso(ts: Any) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))
    except Exception:
        return "n/a"


def _path_list(files: dict[str, Any] | None, *, limit: int = 6) -> list[str]:
    files = files or {}
    rows: list[str] = []
    prefixes = {"created": "+", "modified": "~", "deleted": "-"}
    for bucket in ("created", "modified", "deleted"):
        for item in files.get(bucket) or []:
            if isinstance(item, dict):
                path = str(item.get("path") or item.get("relative") or "")
            else:
                path = str(item)
            if path:
                rows.append(f"{prefixes[bucket]} {path}")
            if len(rows) >= limit:
                return rows
    return rows


def _activity_rows(data: dict[str, Any], *, limit: int = 20) -> list[str]:
    rows: list[str] = []
    for event in ((data.get("activity") or {}).get("events") or [])[: max(0, int(limit))]:
        label = str(event.get("label") or event.get("type") or "event")
        status = str(event.get("status") or "ok")
        summary = str(event.get("summary") or "")
        when = _iso(event.get("timestamp") or event.get("started_at"))
        files = _path_list(event.get("files"), limit=4)
        line = f"- **{label}** — {status} — {when}"
        if summary:
            line += f" — {summary}"
        rows.append(line)
        rows.extend(f"  - `{p}`" for p in files)
    return rows


def render_session_markdown(data: dict[str, Any], *, event_limit: int = 20) -> str:
    """Render a Session Lens payload as a concise Markdown report.

    The Markdown report intentionally uses summaries and file-change paths, not
    captured cell code previews. A raw JSON export can be requested separately
    when maintainers need the complete Session Lens payload.
    """
    workspace = data.get("workspace") or {}
    disk = data.get("disk") or {}
    process = data.get("process") or {}
    memory = process.get("memory") or {}
    monitor = data.get("cell_monitor") or {}
    terminal = data.get("terminal") or {}
    activity = data.get("activity") or {}
    mode = data.get("mode") or {}
    warnings = data.get("warnings") or []
    workspace_changes = data.get("workspace_changes") or {}

    lines = [
        "# Workdeck Session Report",
        "",
        f"Generated: {_iso(data.get('timestamp') or time.time())}",
        f"Workdeck version: {data.get('version', 'unknown')}",
        f"Workspace root: `{workspace.get('root', '')}`",
        "",
        "## Mode",
        "",
        f"- Actions enabled: `{bool(mode.get('actions'))}`",
        f"- Editor enabled: `{bool(mode.get('editor'))}`",
        f"- Sensitive paths allowed: `{bool(mode.get('allow_sensitive'))}`",
        "",
        "## Workspace",
        "",
        f"- Files: {workspace.get('files', 0)}",
        f"- Folders: {workspace.get('folders', 0)}",
        f"- Size: {_fmt_bytes(workspace.get('size_bytes'))}",
        f"- Scan: {'truncated' if workspace.get('truncated') else 'complete'}",
        "",
        "## Activity",
        "",
        f"- Total events: {activity.get('total_events', 0)}",
        f"- Cell events: {activity.get('cell_events', 0)}",
        f"- Terminal sessions: {activity.get('terminal_sessions', 0)}",
        f"- File events: {activity.get('file_events', 0)}",
        f"- Error events: {activity.get('error_events', 0)}",
        "",
        "## Monitor",
        "",
        f"- Enabled: `{bool(monitor.get('enabled'))}`",
        f"- Recorded events: {monitor.get('total_events', 0)}",
        f"- Running cell: `{bool(monitor.get('running'))}`",
        "",
        "## Terminal",
        "",
        f"- Sessions: {terminal.get('total_sessions', 0)}",
        "",
        "## Resources",
        "",
        f"- Disk free: {_fmt_bytes(disk.get('free_bytes'))}",
        f"- Kernel RSS: {_fmt_bytes(process.get('kernel_rss_bytes'))}",
        f"- Memory used: {memory.get('percent_used', 'n/a')}%" if memory else "- Memory used: n/a",
        f"- Python: `{process.get('python', '')}`",
        f"- PID: `{process.get('pid', '')}`",
        "",
    ]

    lines.extend([
        "## Workspace Changes",
        "",
        f"- Added: {len(workspace_changes.get('added') or [])}",
        f"- Modified: {len(workspace_changes.get('modified') or [])}",
        f"- Deleted: {len(workspace_changes.get('deleted') or [])}",
        f"- Size delta: {_fmt_bytes(workspace_changes.get('sizeDelta'))}",
        "",
    ])

    added = workspace_changes.get("added") or []
    modified = workspace_changes.get("modified") or []
    deleted = workspace_changes.get("deleted") or []

    if added or modified or deleted:
        lines.extend(["### Changed Paths", ""])
        for label, marker, records in (
            ("Added", "+", added),
            ("Modified", "~", modified),
            ("Deleted", "-", deleted),
        ):
            if not records:
                continue
            lines.extend([f"#### {label}", ""])
            for record in records[:50]:
                if isinstance(record, dict):
                    changed_path = (
                        record.get("path")
                        or record.get("relative")
                        or record.get("name")
                        or ""
                    )
                else:
                    changed_path = str(record)
                if changed_path:
                    lines.append(f"- `{marker} {changed_path}`")
            if len(records) > 50:
                lines.append(f"- … and {len(records) - 50} more")
            lines.append("")
    else:
        lines.extend([
            "No workspace changes were recorded against the current baseline.",
            "",
        ])

    if warnings:
        lines.extend(["## Warnings", ""])
        lines.extend(f"- {w}" for w in warnings)
        lines.append("")

    rows = _activity_rows(data, limit=event_limit)
    lines.extend(["## Recent Activity", ""])
    if rows:
        lines.extend(rows)
    else:
        lines.append("No recent activity was recorded.")
    lines.append("")

    return "\n".join(lines)


def render_session_json(data: dict[str, Any]) -> str:
    """Render the complete Session Lens payload as stable pretty JSON."""
    return json.dumps(data, indent=2, sort_keys=True, default=str) + "\n"


def build_session_report(data: dict[str, Any], *, format: str = "markdown", event_limit: int = 20) -> dict[str, Any]:
    """Return an exportable Session Lens report without writing to disk."""
    fmt = (format or "markdown").lower().strip()
    if fmt in {"md", "markdown"}:
        text = render_session_markdown(data, event_limit=event_limit)
        return {"ok": True, "format": "markdown", "mime": "text/markdown", "filename": "workdeck_session_report.md", "text": text}
    if fmt == "json":
        text = render_session_json(data)
        return {"ok": True, "format": "json", "mime": "application/json", "filename": "workdeck_session_report.json", "text": text}
    raise ValueError("Session report format must be 'markdown' or 'json'.")


def save_session_report(
    root: str | Path,
    data: dict[str, Any],
    *,
    format: str = "markdown",
    event_limit: int = 20,
) -> dict[str, Any]:
    """Build and save a timestamped Session Report inside the workspace."""
    workspace_root = Path(root).expanduser().resolve()
    if not workspace_root.exists() or not workspace_root.is_dir():
        raise FileNotFoundError(str(workspace_root))

    report = build_session_report(data, format=format, event_limit=event_limit)
    fmt = str(report["format"])
    extension = "json" if fmt == "json" else "md"
    timestamp = time.strftime("%Y-%m-%d-%H%M%S")
    reports_dir = workspace_root / "workdeck-reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    output = reports_dir / f"session-report-{timestamp}.{extension}"
    counter = 2
    while output.exists():
        output = reports_dir / f"session-report-{timestamp}-{counter}.{extension}"
        counter += 1

    text = str(report["text"])
    output.write_text(text, encoding="utf-8")
    return {
        **report,
        "saved": True,
        "path": str(output),
        "relative_path": str(output.relative_to(workspace_root)),
        "filename": output.name,
    }
