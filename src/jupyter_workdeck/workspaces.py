"""Private, revision-checked checkpoints, scoped to a root and access mode."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from ._storage import atomic_write_json as _atomic_write_json
from .constants import JUPYTER_WORKDECK_STATE_DIR
from .locks import file_lock
from .security import SecurityContext, WorkdeckSecurityError, authorize

TOOLS = ("desktop", "terminal", "terminal2", "terminal3", "browser", "apps", "jobs", "monitor")
MAX_BYTES = 5_000_000


def scoped_name(ctx: SecurityContext, prefix: str = "workspace.key.") -> str:
    for scope in ctx.scopes:
        if scope.startswith(prefix):
            key = scope[len(prefix) :]
            if re.fullmatch(r"[a-f0-9]{64}", key):
                return key
    raise WorkdeckSecurityError("Missing workspace identity.")


def _path(ctx: SecurityContext, value: str, folder: bool = False) -> str:
    requested = Path(value)
    p = authorize(
        requested if requested.is_absolute() else ctx.safe_root / requested,
        "list" if folder else "read",
        ctx,
    )
    return str(p)


def clean_layout(ctx: SecurityContext, data: dict) -> dict[str, Any]:
    first = data.get("first", "desktop")
    second = data.get("second", "")
    layout = data.get("layout", "single")
    if first not in TOOLS or second not in (*TOOLS, "") or first == second:
        raise ValueError("Invalid panel selection.")
    if layout not in {"single", "columns", "rows"}:
        raise ValueError("Invalid layout.")
    if layout == "single" and second:
        raise ValueError("Select split view for two panels.")
    if layout != "single" and not second:
        raise ValueError("Split view needs two panels.")
    files = data.get("files", {})
    if not isinstance(files, dict):
        raise ValueError("Invalid workspace files.")
    tabs = files.get("tabs", [])
    if not isinstance(tabs, list) or len(tabs) > 32:
        raise ValueError("Workspace limit is 32 open files. Close some tabs to resume checkpoints.")
    checked = []
    for tab in tabs:
        if not isinstance(tab, dict):
            raise ValueError("Invalid workspace tab.")
        kind = tab.get("kind")
        if kind not in {"editor", "preview", "untitled"}:
            raise ValueError("Invalid file view.")
        if kind != "preview" and not ctx.editor:
            raise WorkdeckSecurityError("Editor tabs require an editing workspace.")
        path = _path(ctx, tab["path"]) if kind != "untitled" else ""
        entry: dict[str, Any] = {"kind": kind, "path": path, "name": str(tab.get("name", ""))[:255]}
        if "draft" in tab:
            if not ctx.editor or kind == "preview":
                raise WorkdeckSecurityError("Drafts require an editing workspace.")
            draft = tab["draft"]
            if not isinstance(draft, str) or len(draft.encode()) > ctx.max_edit_bytes:
                raise ValueError("A draft exceeds the editor size limit. Save a smaller file.")
            revision = tab.get("revision")
            if kind == "editor" and not re.fullmatch(r"wdrev1:\d+:[a-f0-9]{64}", str(revision)):
                raise ValueError("This draft has no source revision. Save as a new file.")
            entry.update(draft=draft, revision=revision)
        checked.append(entry)
    current = files.get("cwd") or str(ctx.safe_root)
    view = {
        "cwd": _path(ctx, current, True),
        "tabs": checked,
        "active": int(files.get("active", 0)),
    }
    app = str(data.get("app") or "")
    if app and not re.fullmatch(r"[a-fA-F0-9-]{1,64}", app):
        raise ValueError("Invalid GUI session ID.")
    labels, fonts = {}, {}
    for slot in ("terminal", "terminal2", "terminal3"):
        label = str(data.get("labels", {}).get(slot, "")).strip()
        if label:
            if len(label) > 32 or not label.isprintable():
                raise ValueError("Choose a shell name with 1–32 printable characters.")
            labels[slot] = label
        fonts[slot] = max(9, min(28, int(data.get("fonts", {}).get(slot, 13))))
    return {
        "labels": labels,
        "fonts": fonts,
        "rail": bool(data.get("rail", False)),
        "first": first,
        "second": second,
        "layout": layout,
        "ratio": max(25, min(75, int(data.get("ratio", 50)))),
        "app": app,
        "files": view,
        "monitorRefresh": max(3, min(300, int(data.get("monitorRefresh", 10)))),
    }


def _validate_checkpoint(saved: dict, ctx: SecurityContext) -> dict:
    if not isinstance(saved, dict) or type(saved.get("schema")) is not int or saved["schema"] != 1:
        raise ValueError("Unknown workspace format. The existing checkpoint was preserved.")
    if type(saved.get("revision")) is not int or saved["revision"] < 0:
        raise ValueError("Unreadable checkpoint. The original file was preserved.")
    layout = saved.get("state")
    if (
        not isinstance(layout, dict)
        or layout.get("first") not in TOOLS
        or layout.get("second") not in (*TOOLS, "")
    ):
        raise ValueError("Invalid checkpoint panel. The original file was preserved.")
    # Validate shape without requiring that saved paths still exist. A missing
    # source should restore its draft to an untitled buffer in the client.
    files = layout.get("files", {})
    if not isinstance(files, dict) or not isinstance(files.get("cwd", ""), str):
        raise ValueError("Invalid saved folder.")
    tabs = files.get("tabs", [])
    if not isinstance(tabs, list) or len(tabs) > 32:
        raise ValueError("Invalid saved tabs.")
    if any(not isinstance(layout.get(k, {}), dict) for k in ("fonts", "labels")):
        raise ValueError("Invalid saved shell settings.")
    for tab in tabs:
        if (
            not isinstance(tab, dict)
            or not isinstance(tab.get("path"), str)
            or not isinstance(tab.get("name", ""), str)
        ):
            raise ValueError("Invalid saved tab.")
        if tab.get("kind") not in ("untitled", "editor", "preview"):
            raise ValueError("Invalid saved file view.")
        if "draft" in tab and (
            not ctx.editor or tab["kind"] == "preview" or not isinstance(tab["draft"], str)
        ):
            raise ValueError("Invalid saved draft.")
    return saved


def checkpoint(action: str, body: dict, ctx: SecurityContext) -> dict[str, Any]:
    key = scoped_name(ctx)
    directory = JUPYTER_WORKDECK_STATE_DIR / "workspaces"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = directory / (key + ".json")
    with file_lock(SecurityContext(directory), file):
        saved: dict[str, Any] = {"revision": 0, "state": {}, "updated": 0}
        if file.is_symlink() or (file.exists() and not file.is_file()):
            raise ValueError("The checkpoint must be a regular file.")
        if file.exists():
            if file.stat().st_size > MAX_BYTES:
                raise ValueError("Workspace checkpoint exceeds the size limit.")
            try:
                saved = _validate_checkpoint(json.loads(file.read_text(encoding="utf-8")), ctx)
            except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
                raise ValueError(
                    "Unreadable workspace checkpoint. The original file was preserved."
                ) from exc
        if action == "workspace_load":
            return {"ok": True, **saved}
        if action != "workspace_save":
            raise ValueError("Unknown workspace operation.")
        if body.get("revision") != saved["revision"]:
            raise ValueError(
                "A newer checkpoint exists in another window. Keep this window open and save local edits separately."
            )
        data = clean_layout(ctx, body["state"])
        record = {
            "schema": 1,
            "updated": time.time(),
            "revision": int(saved["revision"]) + 1,
            "state": data,
        }
        if len(json.dumps(record, indent=2).encode()) + 2 > MAX_BYTES:
            raise ValueError("Drafts exceed the 5 MB checkpoint limit. Save or close files.")
        _atomic_write_json(file, record)
        return {"ok": True, "updated": record["updated"], "revision": record["revision"]}
