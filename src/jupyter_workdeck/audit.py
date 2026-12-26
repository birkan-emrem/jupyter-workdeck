from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .security import private_append_fd, recovery_directory


def _safe_rel(root: Path, path: Path) -> str:
    try:
        return str(path.resolve(strict=False).relative_to(root.resolve(strict=True)))
    except Exception:
        return path.name


def _atomic_append_jsonl(log: Path, rec: dict[str, Any]) -> None:
    # Use O_APPEND so concurrent Workdeck outputs do not interleave seek/write.
    fd = private_append_fd(log)
    try:
        line = json.dumps(rec, default=str, sort_keys=True, ensure_ascii=False) + "\n"
        os.write(fd, line.encode("utf-8", errors="replace"))
    finally:
        os.close(fd)


def audit(root: Path, action: str, path: Path, **extra: Any) -> None:
    """Small local activity log, not a tamper-proof security audit.

    The log intentionally stores paths relative to the Workdeck root where
    possible and never stores file contents.
    """
    try:
        root = Path(root)
        d = recovery_directory(root)
        clean_extra = {}
        for k, v in extra.items():
            if k in {"content", "text", "body", "token", "capability"}:
                continue
            clean_extra[k] = str(v) if isinstance(v, Path) else v
        rec = {
            "time": time.time(),
            "action": str(action),
            "path": _safe_rel(root, Path(path)),
            **clean_extra,
        }
        _atomic_append_jsonl(d / "activity.jsonl", rec)
    except Exception:
        pass
