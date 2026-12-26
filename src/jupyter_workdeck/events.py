"""Small private per-process summaries for a shared kernel/server home."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import time
import uuid
from pathlib import Path
from typing import Any

from ._storage import atomic_write_json as _atomic_write_json
from .constants import JUPYTER_WORKDECK_STATE_DIR

_HOST = socket.gethostname()
_PROCESS = uuid.uuid4().hex


def workspace_key(root: Path, name: str = "") -> str:
    return hashlib.sha256((str(root.resolve()) + "\0" + name).encode()).hexdigest()


def _folder(root: Path) -> Path:
    return JUPYTER_WORKDECK_STATE_DIR / "activity" / workspace_key(root)


def publish(root: Path, kind: str, data: dict[str, Any]) -> None:
    # Each process owns its own file. Never persist PTY input, tokens or cell text.
    try:
        folder = _folder(root)
        file = folder / f"{kind}-{_PROCESS}.json"
        if not data.get("enabled"):
            file.unlink(missing_ok=True)
            return
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        rows = []
        for row in data.get("events" if kind == "cells" else "sessions", []):
            if row.get("type") == "file_action":
                continue
            entry = {
                k: v for k, v in row.items() if k not in {"code_preview", "terminal_id", "files"}
            }
            entry["files"] = {k: v[:16] for k, v in row.get("files", {}).items()}
            entry["source"] = _PROCESS[:10]
            rows.append(entry)
        _atomic_write_json(
            file,
            {
                "updated": time.time(),
                "pid": os.getpid(),
                "host": _HOST,
                "rows": rows,
                "installed": data.get("installed_at", 0),
            },
        )
    except (OSError, ValueError, TypeError):
        # A read-only home should not prevent a cell or a terminal from running.
        return


def others(root: Path, kind: str) -> list[dict[str, Any]]:
    result = []
    try:
        for path in _folder(root).glob(f"{kind}-*.json"):
            if path.stem.endswith(_PROCESS):
                continue
            try:
                if path.stat().st_size > 2_000_000:
                    continue
                obj = json.loads(path.read_text(encoding="utf-8"))
                age = time.time() - float(obj["updated"])
                if age > (86400 if kind == "cells" else 45):
                    path.unlink(missing_ok=True)
                    continue
                if (
                    obj["host"] == _HOST
                    and not Path(f"/proc/{int(obj['pid'])}").exists()
                    and Path("/proc/self").exists()
                ):
                    continue
                result.append(obj)
            except (OSError, ValueError, KeyError, TypeError):
                continue
    except OSError:
        pass
    return result
