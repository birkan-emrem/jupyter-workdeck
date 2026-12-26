from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from .._storage import atomic_write_json
from ..constants import JUPYTER_WORKDECK_STATE_DIR
from .state import runtime_namespace


@dataclass(frozen=True)
class ModuleBackend:
    kind: str
    executable: str
    source: str

    def to_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "executable": self.executable, "source": self.source}


class ModuleBackendError(RuntimeError):
    """Raised when the site module implementation cannot be used safely."""


_CACHE_DIR = JUPYTER_WORKDECK_STATE_DIR / "module-cache"
_RELEVANT_BASE_KEYS = (
    "PATH",
    "MODULEPATH",
    "LOADEDMODULES",
    "LMOD_CMD",
    "LMOD_DIR",
    "LMOD_SYSTEM_NAME",
    "MODULESHOME",
    "EESSI_VERSION",
    "EESSI_SOFTWARE_SUBDIR",
)


def _configured_timeout(default: float = 120.0) -> float:
    try:
        value = float(os.environ.get("JUPYTER_WORKDECK_MODULE_LOAD_TIMEOUT", str(default)))
    except Exception:
        value = default
    return max(5.0, min(600.0, value))


def _cache_ttl() -> float:
    try:
        value = float(os.environ.get("JUPYTER_WORKDECK_MODULE_CACHE_TTL", "600"))
    except Exception:
        value = 600.0
    return max(0.0, min(86400.0, value))


def detect_module_backend(environment: Mapping[str, str] | None = None) -> ModuleBackend | None:
    env = dict(environment or os.environ)
    candidates: list[tuple[str, str, str]] = []
    lmod_cmd = str(env.get("LMOD_CMD") or "").strip()
    if lmod_cmd:
        candidates.append(("lmod", lmod_cmd, "LMOD_CMD"))
    modules_home = str(env.get("MODULESHOME") or "").strip()
    if modules_home:
        candidates.append(("environment-modules", str(Path(modules_home) / "bin" / "modulecmd"), "MODULESHOME"))
    for name in ("modulecmd", "lmod"):
        try:
            resolved = shutil.which(name, path=env.get("PATH"))
        except TypeError:  # Small test/site shims may expose the one-argument API.
            resolved = shutil.which(name)
        if resolved:
            candidates.append(("lmod" if name == "lmod" else "environment-modules", resolved, "PATH"))
    candidates.extend(
        [
            ("lmod", "/usr/share/lmod/lmod/libexec/lmod", "common-path"),
            ("lmod", "/usr/share/lmod/lmod/libexec/lmod_cmd", "common-path"),
            ("environment-modules", "/usr/share/Modules/bin/modulecmd", "common-path"),
            ("environment-modules", "/usr/bin/modulecmd", "common-path"),
        ]
    )
    seen: set[str] = set()
    for kind, raw, source in candidates:
        path = str(Path(raw).expanduser())
        if path in seen:
            continue
        seen.add(path)
        if Path(path).is_file() and os.access(path, os.X_OK):
            return ModuleBackend(kind=kind, executable=path, source=source)
    return None


def _cache_key(backend: ModuleBackend, modules: Sequence[str], base: Mapping[str, str]) -> str:
    payload = {
        "backend": backend.to_dict(),
        "runtime": runtime_namespace(),
        "modules": list(modules),
        "base": {key: str(base.get(key) or "") for key in _RELEVANT_BASE_KEYS},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _cache_path(key: str) -> Path:
    return _CACHE_DIR / f"{key}.json"


def _apply_delta(base: Mapping[str, str], payload: Mapping[str, object]) -> dict[str, str]:
    env = dict(base)
    removed = payload.get("removed")
    if isinstance(removed, list):
        for key in removed:
            env.pop(str(key), None)
    changed = payload.get("changed")
    if isinstance(changed, dict):
        for key, value in changed.items():
            env[str(key)] = str(value)
    return env


def _read_cache(key: str, base: Mapping[str, str]) -> dict[str, str] | None:
    ttl = _cache_ttl()
    if ttl <= 0:
        return None
    path = _cache_path(key)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        created = float(payload.get("created_at") or 0)
        if time.time() - created > ttl:
            path.unlink(missing_ok=True)
            return None
        return _apply_delta(base, payload)
    except Exception:
        return None


def _write_cache(key: str, base: Mapping[str, str], resolved: Mapping[str, str], backend: ModuleBackend, modules: Sequence[str]) -> None:
    if _cache_ttl() <= 0:
        return
    changed = {key: value for key, value in resolved.items() if base.get(key) != value}
    removed = sorted(key for key in base if key not in resolved)
    payload = {
        "created_at": time.time(),
        "backend": backend.to_dict(),
        "modules": list(modules),
        "changed": changed,
        "removed": removed,
    }
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(_CACHE_DIR, 0o700)
        path = _cache_path(key)
        atomic_write_json(path, payload)
    except Exception:
        pass


def clear_module_cache() -> None:
    if _CACHE_DIR.is_dir():
        for path in _CACHE_DIR.glob("*.json"):
            try:
                path.unlink()
            except OSError:
                pass


def load_module_environment(
    modules: Sequence[str],
    *,
    base: Mapping[str, str] | None = None,
    timeout: float | None = None,
) -> tuple[dict[str, str], dict[str, object]]:
    environment = dict(base or os.environ)
    backend = detect_module_backend(environment)
    if backend is None:
        raise ModuleBackendError(
            "No direct Lmod or Environment Modules backend was found. "
            "Set LMOD_CMD or MODULESHOME, or place modulecmd on PATH."
        )
    names = tuple(str(value) for value in modules)
    key = _cache_key(backend, names, environment)
    cached = _read_cache(key, environment)
    if cached is not None:
        return cached, {
            "backend": backend.to_dict(),
            "modules": list(names),
            "cached": True,
            "elapsed_seconds": 0.0,
        }
    limit = _configured_timeout() if timeout is None else max(5.0, min(600.0, float(timeout)))
    command = [
        sys.executable,
        "-I", "-S", str(Path(__file__).resolve().parents[1] / "module_helper.py"),
        "--backend-kind",
        backend.kind,
        "--backend",
        backend.executable,
        "--",
        *names,
    ]
    started = time.monotonic()
    try:
        result = subprocess.run(
            command,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=limit,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        elapsed = time.monotonic() - started
        raise ModuleBackendError(
            f"Module load timed out after {elapsed:.1f}s using {backend.kind} "
            f"({backend.executable}). Increase JUPYTER_WORKDECK_MODULE_LOAD_TIMEOUT "
            "when the site module tree or CVMFS cache is slow."
        ) from error
    elapsed = time.monotonic() - started
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise ModuleBackendError(
            f"Could not load modules {', '.join(names)} using {backend.kind} "
            f"({backend.executable}): {(message or 'module backend failed')[-1600:]}"
        )
    resolved: dict[str, str] = {}
    for item in result.stdout.split(b"\0"):
        if not item or b"=" not in item:
            continue
        raw_key, raw_value = item.split(b"=", 1)
        resolved[raw_key.decode("utf-8", errors="replace")] = raw_value.decode("utf-8", errors="replace")
    if not resolved.get("PATH"):
        raise ModuleBackendError("The module backend completed but did not return a PATH value")
    _write_cache(key, environment, resolved, backend, names)
    return resolved, {
        "backend": backend.to_dict(),
        "modules": list(names),
        "cached": False,
        "elapsed_seconds": round(elapsed, 3),
        "timeout_seconds": limit,
    }


def module_backend_diagnostics(environment: Mapping[str, str] | None = None) -> dict[str, object]:
    backend = detect_module_backend(environment)
    return {
        "available": backend is not None,
        "backend": backend.to_dict() if backend else None,
        "load_timeout_seconds": _configured_timeout(),
        "cache_ttl_seconds": _cache_ttl(),
        "cache_directory": str(_CACHE_DIR),
    }


__all__ = [
    "ModuleBackend",
    "ModuleBackendError",
    "clear_module_cache",
    "detect_module_backend",
    "load_module_environment",
    "module_backend_diagnostics",
]
