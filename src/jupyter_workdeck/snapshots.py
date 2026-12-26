"""One bounded scan per root and polling period, shared by server panels."""

from __future__ import annotations

import os
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from .constants import MAX_WORKSPACE_SCAN_ENTRIES

Signature = dict[str, tuple[int, float]]


class _Root:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.latest: tuple[dict[str, Any], Signature] | None = None
        self.expires = 0.0


@lru_cache(maxsize=12)
def _root(path: Path) -> _Root:
    return _Root()


def invalidate(path: Path) -> None:
    cache = _root(path.resolve())
    with cache.lock:
        cache.expires = 0


def snapshot(path: Path, *, fresh: bool = False) -> tuple[dict[str, Any], Signature]:
    path = path.resolve()
    cache = _root(path)
    with cache.lock:
        if fresh or cache.latest is None or time.monotonic() >= cache.expires:
            cache.latest = scan(path, MAX_WORKSPACE_SCAN_ENTRIES, True)
            cache.expires = time.monotonic() + 1.5
        return cache.latest


def scan(root: Path, limit: int, skip_internal: bool) -> tuple[dict[str, Any], Signature]:
    root = root.resolve()
    signatures: Signature = {}
    folders = 0
    truncated = False
    errors = 0
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if folders + len(signatures) >= limit:
                        truncated = True
                        stack.clear()
                        break
                    if skip_internal and entry.name.startswith("."):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            folders += 1
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            st = entry.stat(follow_symlinks=False)
                            signatures[str(Path(entry.path).relative_to(root))] = (
                                int(st.st_size),
                                float(st.st_mtime),
                            )
                    except OSError:
                        errors += 1
        except OSError:
            errors += 1

    def top(index: int) -> list[dict[str, Any]]:
        ordered = sorted(signatures.items(), key=lambda item: item[1][index], reverse=True)
        return [
            {"path": str(root / key), "relative": key, "size": size, "mtime": mtime}
            for key, (size, mtime) in ordered[:8]
        ]

    return {
        "root": str(root),
        "files": len(signatures),
        "folders": folders,
        "entries_scanned": folders + len(signatures),
        "truncated": truncated,
        "size_bytes": sum(item[0] for item in signatures.values()),
        "largest_files": top(0),
        "newest_files": top(1),
        "scanned_at": time.time(),
        "scan_errors": errors,
    }, signatures
