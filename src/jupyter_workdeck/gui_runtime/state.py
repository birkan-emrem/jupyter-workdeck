from __future__ import annotations

import contextlib
import hashlib
import json
import os
import socket
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from .._storage import atomic_write_json


def runtime_namespace() -> str:
    """Keep process records local to the node and allocation on shared homes."""
    parts = (socket.gethostname(), os.environ.get("SLURM_CLUSTER_NAME", ""),
             os.environ.get("SLURM_JOB_ID", ""), os.environ.get("PBS_JOBID", ""))
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:24]


def ensure_private_dirs(paths: Iterable[Path]) -> None:
    for path in paths:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            path.chmod(0o700)


def load_json_state(
    path: Path,
    *,
    normalize: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    remove_corrupt: bool = True,
) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state root must be an object")
        normalized = normalize(data) if normalize else dict(data)
        if normalized != data:
            save_json_state(path, normalized)
        return normalized
    except FileNotFoundError:
        return None
    except Exception:
        if remove_corrupt:
            remove_json_state(path)
        return None


def save_json_state(path: Path, data: dict[str, Any]) -> None:
    ensure_private_dirs([path.parent])
    atomic_write_json(path, data)


def remove_json_state(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


__all__ = ["ensure_private_dirs", "load_json_state", "remove_json_state", "save_json_state"]
