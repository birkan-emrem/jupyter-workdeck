from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from ._storage import atomic_write_json
from .apps_models import AppAvailability, AppManifest
from .constants import JUPYTER_WORKDECK_STATE_DIR
from .gui_runtime import ModuleEnvironmentError, module_environment, validate_module_names
from .gui_runtime.locking import FileOperationLock

CATALOG_SCHEMA_VERSION = 2
SUPPORTED_CATALOG_SCHEMA_VERSIONS = {1, 2}
USER_CATALOG_FILE = JUPYTER_WORKDECK_STATE_DIR / "apps" / "catalog.json"
DEFAULT_ADMIN_CATALOG_DIRS = (Path("/etc/jupyter-workdeck/apps.d"),)
VALID_SOURCES = {"system", "conda", "module"}
VALID_WINDOW_POLICIES = {"preserve-and-center", "maximize-once", "preserve", "fit-viewer", "maximize", "center", "fit-or-center"}
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_ENV_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")

# The built-in catalog is intentionally conservative. Site-specific scientific
# applications belong in administrator or user manifests rather than being
# guessed from every executable visible in PATH.
BUILTIN_MANIFESTS: tuple[dict[str, Any], ...] = ()

# Diagnostic examples are shipped as documentation/examples rather than loaded
# automatically. Scientific sites and users control the visible catalog.



class AppManifestError(ValueError):
    pass


def _text(value: Any, *, field: str, maximum: int, required: bool = False) -> str:
    text = str(value or "").strip()
    if required and not text:
        raise AppManifestError(f"{field} is required")
    if len(text) > maximum:
        raise AppManifestError(f"{field} is too long")
    if "\x00" in text:
        raise AppManifestError(f"{field} contains a null byte")
    return text


def _command(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise AppManifestError("command must be a non-empty argument list")
    args: list[str] = []
    for index, item in enumerate(value):
        arg = _text(item, field=f"command[{index}]", maximum=2048, required=True)
        if "\n" in arg or "\r" in arg:
            raise AppManifestError("command arguments may not contain newlines")
        args.append(arg)
    if len(args) > 64:
        raise AppManifestError("command contains too many arguments")
    return tuple(args)


def _modules(value: Any) -> tuple[str, ...]:
    if value in (None, "", []):
        return ()
    if not isinstance(value, list):
        raise AppManifestError("modules must be a list")
    try:
        return validate_module_names([str(item) for item in value])
    except ValueError as error:
        raise AppManifestError(str(error)) from error


def _environment(value: Any) -> dict[str, str]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise AppManifestError("environment must be an object")
    result: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = str(raw_key or "").strip()
        if not _ENV_KEY_RE.fullmatch(key):
            raise AppManifestError(f"invalid environment variable name: {key!r}")
        val = str(raw_value)
        if "\x00" in val or len(val) > 8192:
            raise AppManifestError(f"environment value for {key} is invalid")
        result[key] = val
    if len(result) > 64:
        raise AppManifestError("environment contains too many variables")
    return result



def _metadata(value: Any) -> dict[str, Any]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise AppManifestError("metadata must be an object")
    result = dict(value)
    policy = str(result.get("window_policy") or "").strip().lower()
    if policy and policy not in VALID_WINDOW_POLICIES:
        raise AppManifestError("metadata.window_policy is invalid")
    if policy:
        result["window_policy"] = policy
    background = str(result.get("desktop_background") or "").strip()
    if background and background.lower() != "auto" and not re.fullmatch(r"#[0-9A-Fa-f]{6}", background):
        raise AppManifestError("metadata.desktop_background must be auto or #RRGGBB")
    if background:
        result["desktop_background"] = background.upper() if background.startswith("#") else "auto"
    for key, minimum, maximum in (("startup_grace_seconds", 0.0, 20.0), ("startup_timeout_seconds", 1.0, 300.0)):
        if key not in result:
            continue
        try:
            number = float(result[key])
        except (TypeError, ValueError) as error:
            raise AppManifestError(f"metadata.{key} must be numeric") from error
        if not minimum <= number <= maximum:
            raise AppManifestError(f"metadata.{key} must be between {minimum:g} and {maximum:g}")
        result[key] = number
    graphics_profile = str(result.get("graphics_profile") or "").strip().lower()
    if graphics_profile and graphics_profile not in {"auto", "software", "host", "virtualgl"}:
        raise AppManifestError("metadata.graphics_profile is invalid")
    if graphics_profile:
        result["graphics_profile"] = graphics_profile
    viewer_default = str(result.get("viewer_default") or "").strip().lower()
    if viewer_default and viewer_default not in {"fit", "pixel"}:
        raise AppManifestError("metadata.viewer_default must be fit or pixel")
    if viewer_default:
        result["viewer_default"] = viewer_default
    for key, minimum, maximum in (("window_margin", 0, 256), ("framebuffer_width", 320, 3840), ("framebuffer_height", 220, 2160)):
        if key not in result:
            continue
        try:
            number = int(result[key])
        except (TypeError, ValueError) as error:
            raise AppManifestError(f"metadata.{key} must be an integer") from error
        if not minimum <= number <= maximum:
            raise AppManifestError(f"metadata.{key} must be between {minimum} and {maximum}")
        result[key] = number
    classes = result.get("window_classes")
    if classes is not None:
        if not isinstance(classes, list) or len(classes) > 16:
            raise AppManifestError("metadata.window_classes must be a list with at most 16 values")
        result["window_classes"] = [
            _text(item, field="metadata.window_classes[]", maximum=128, required=True) for item in classes
        ]
    if "window_title_pattern" in result:
        result["window_title_pattern"] = _text(
            result.get("window_title_pattern"), field="metadata.window_title_pattern", maximum=256
        )
    return result

def _normalize_manifest_shape(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AppManifestError("application manifest must be an object")
    normalized = dict(value)
    launcher = normalized.get("launcher")
    if isinstance(launcher, dict):
        launch_type = str(launcher.get("type") or normalized.get("source") or "system").strip().lower()
        normalized["source"] = "system" if launch_type == "local" else launch_type
        command = launcher.get("command")
        arguments = launcher.get("arguments") or []
        if isinstance(command, str):
            normalized["command"] = [command, *list(arguments if isinstance(arguments, list) else [])]
        elif isinstance(command, list):
            normalized["command"] = [*command, *list(arguments if isinstance(arguments, list) else [])]
        if normalized["source"] == "conda":
            normalized["conda_env"] = launcher.get("environment") or launcher.get("conda_env") or normalized.get("conda_env")
        if normalized["source"] == "module":
            normalized["modules"] = launcher.get("modules") or normalized.get("modules")
    metadata = dict(normalized.get("metadata") or {})
    presentation = normalized.get("presentation")
    if isinstance(presentation, dict):
        for key in ("window_policy", "desktop_background", "startup_timeout_seconds", "startup_grace_seconds", "framebuffer_width", "framebuffer_height", "window_margin", "graphics_profile", "viewer_default"):
            if key in presentation:
                metadata[key] = presentation[key]
    matching = normalized.get("window_matching")
    if isinstance(matching, dict):
        classes = matching.get("classes")
        if isinstance(classes, list) and classes:
            normalized["window_class"] = ",".join(str(item) for item in classes if str(item).strip())
            metadata["window_classes"] = list(classes)
        patterns = matching.get("title_patterns")
        if isinstance(patterns, list) and patterns:
            metadata["window_title_pattern"] = str(patterns[0])
    normalized["metadata"] = metadata
    return normalized


def validate_manifest(value: Any, *, origin: str = "user", manifest_path: str = "") -> AppManifest:
    value = _normalize_manifest_shape(value)
    app_id = _text(value.get("id"), field="id", maximum=64, required=True).lower()
    if not _ID_RE.fullmatch(app_id):
        raise AppManifestError("id must use lowercase letters, digits, dots, underscores, or hyphens")
    source = _text(value.get("source", "system"), field="source", maximum=16, required=True).lower()
    if source not in VALID_SOURCES:
        raise AppManifestError("source must be system, conda, or module")
    conda_env = _text(value.get("conda_env"), field="conda_env", maximum=128)
    modules = _modules(value.get("modules"))
    if source == "conda":
        if not conda_env or not _ENV_RE.fullmatch(conda_env):
            raise AppManifestError("conda manifests require a simple conda_env name")
        if modules:
            raise AppManifestError("modules are only valid for module manifests")
    elif source == "module":
        if not modules:
            raise AppManifestError("module manifests require at least one validated module name")
        if conda_env:
            raise AppManifestError("conda_env is only valid for conda manifests")
    else:
        if conda_env:
            raise AppManifestError("conda_env is only valid for conda manifests")
        if modules:
            raise AppManifestError("modules are only valid for module manifests")
    metadata = _metadata(value.get("metadata"))
    return AppManifest(
        app_id=app_id,
        title=_text(value.get("title"), field="title", maximum=100, required=True),
        description=_text(value.get("description"), field="description", maximum=500),
        category=_text(value.get("category", "Other"), field="category", maximum=60) or "Other",
        source=source,
        command=_command(value.get("command")),
        conda_env=conda_env,
        modules=modules,
        environment=_environment(value.get("environment")),
        icon=_text(value.get("icon"), field="icon", maximum=24),
        window_class=_text(value.get("window_class"), field="window_class", maximum=128),
        working_directory=_text(value.get("working_directory"), field="working_directory", maximum=4096),
        origin=_text(origin, field="origin", maximum=40) or "user",
        manifest_path=_text(manifest_path, field="manifest_path", maximum=4096),
        metadata=dict(metadata),
    )


def _user_catalog_path() -> Path:
    configured = str(os.environ.get("JUPYTER_WORKDECK_APPS_CATALOG") or "").strip()
    return Path(configured).expanduser() if configured else USER_CATALOG_FILE


def _admin_catalog_dirs() -> tuple[Path, ...]:
    configured = str(os.environ.get("JUPYTER_WORKDECK_APPS_ADMIN_CATALOG_DIRS") or "").strip()
    if configured:
        values = [Path(item).expanduser() for item in configured.split(os.pathsep) if item.strip()]
        return tuple(values)
    return DEFAULT_ADMIN_CATALOG_DIRS


def _read_catalog_file(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], []
    except Exception as error:
        return [], [f"Could not read {path}: {error}"]
    if not isinstance(payload, dict):
        return [], [f"{path} must contain a JSON object"]
    if "apps" not in payload and "id" in payload:
        return [payload], []
    schema_version = int(payload.get("schema_version") or 1)
    if schema_version not in SUPPORTED_CATALOG_SCHEMA_VERSIONS:
        return [], [f"{path} uses an unsupported schema_version"]
    apps = payload.get("apps") or []
    if not isinstance(apps, list):
        return [], [f"{path} field apps must be a list"]
    return [item for item in apps if isinstance(item, dict)], []


def _catalog_layers() -> tuple[list[tuple[str, str, list[dict[str, Any]]]], list[str], list[str]]:
    layers: list[tuple[str, str, list[dict[str, Any]]]] = []
    warnings: list[str] = []
    sources: list[str] = []
    for directory in _admin_catalog_dirs():
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            entries, issues = _read_catalog_file(path)
            warnings.extend(issues)
            if entries:
                layers.append(("administrator", str(path), entries))
                sources.append(str(path))
    user_path = _user_catalog_path()
    entries, issues = _read_catalog_file(user_path)
    warnings.extend(issues)
    if entries:
        layers.append(("user", str(user_path), entries))
        sources.append(str(user_path))
    return layers, warnings, sources


def load_catalog() -> tuple[dict[str, AppManifest], list[str]]:
    manifests: dict[str, AppManifest] = {}
    layers, read_warnings, _sources = _catalog_layers()
    warnings: list[str] = list(read_warnings)
    for origin, path, entries in layers:
        for raw in entries:
            if raw.get("enabled") is False:
                continue
            try:
                manifest = validate_manifest(raw, origin=origin, manifest_path=path)
            except AppManifestError as error:
                label = f"{origin} manifest {path}" if path else f"{origin} app manifest"
                warnings.append(f"Ignored invalid {label}: {error}")
                continue
            if manifest.app_id in manifests:
                warnings.append(f"Application id {manifest.app_id!r} from {origin} overrides an earlier manifest")
            manifests[manifest.app_id] = manifest
    return manifests, warnings


def get_manifest(app_id: str) -> AppManifest:
    app_id = str(app_id or "").strip().lower()
    manifests, _warnings = load_catalog()
    try:
        return manifests[app_id]
    except KeyError as error:
        raise KeyError(f"Unknown Workdeck app: {app_id}") from error


def _system_executable(command: str, *, env: dict[str, str] | None = None) -> str | None:
    candidate = Path(command).expanduser()
    if candidate.is_absolute():
        return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None
    return shutil.which(command, path=(env or {}).get("PATH"))


def conda_executable() -> str | None:
    configured = str(os.environ.get("CONDA_EXE") or "").strip()
    if configured and Path(configured).is_file() and os.access(configured, os.X_OK):
        return configured
    return shutil.which("conda") or shutil.which("mamba") or shutil.which("micromamba")


@lru_cache(maxsize=4)
def _conda_environment_names(executable: str) -> frozenset[str]:
    try:
        result = subprocess.run(
            [executable, "env", "list", "--json"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode != 0:
            return frozenset()
        payload = json.loads(result.stdout or "{}")
        paths = payload.get("envs") if isinstance(payload, dict) else []
        names = {Path(str(path)).name for path in paths or [] if str(path)}
        default_prefix = str(payload.get("default_prefix") or "") if isinstance(payload, dict) else ""
        if default_prefix:
            names.add(Path(default_prefix).name)
        names.add("base")
        return frozenset(names)
    except Exception:
        return frozenset()


@lru_cache(maxsize=128)
def _conda_command_path(executable: str, environment: str, command: str) -> str:
    candidate = Path(command).expanduser()
    if candidate.is_absolute():
        return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else ""
    try:
        args = [executable, "run"]
        if not Path(executable).name.startswith("micromamba"):
            args.append("--no-capture-output")
        args.extend(["-n", environment, "sh", "-c", 'command -v -- "$1"', "workdeck", command])
        result = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=12,
            check=False,
        )
        if result.returncode != 0:
            return ""
        value = (result.stdout or "").strip().splitlines()
        return value[-1].strip() if value else ""
    except Exception:
        return ""


def refresh_availability_caches() -> None:
    _conda_environment_names.cache_clear()
    _conda_command_path.cache_clear()
    _module_availability.cache_clear()


@lru_cache(maxsize=64)
def _module_availability(modules: tuple[str, ...], command: str) -> AppAvailability:
    try:
        env = module_environment(modules)
    except (ModuleEnvironmentError, ValueError) as error:
        return AppAvailability(False, "missing-module", str(error), modules=modules)
    executable = _system_executable(command, env=env)
    if not executable:
        return AppAvailability(
            False,
            "missing-command",
            f"Command not found after loading modules {', '.join(modules)}: {command}",
            environment="module",
            modules=modules,
        )
    return AppAvailability(
        True,
        "ready",
        f"Modules {', '.join(modules)} are available",
        executable=executable,
        environment="module",
        modules=modules,
    )


def availability(manifest: AppManifest) -> AppAvailability:
    if manifest.source == "system":
        executable = _system_executable(manifest.command[0])
        if executable:
            return AppAvailability(True, "ready", "Application is available", executable=executable)
        return AppAvailability(False, "missing-command", f"Command not found: {manifest.command[0]}")
    if manifest.source == "module":
        return _module_availability(manifest.modules, manifest.command[0])
    executable = conda_executable()
    if not executable:
        return AppAvailability(False, "missing-conda", "Conda, Mamba, or Micromamba was not found")
    environments = _conda_environment_names(executable)
    if environments and manifest.conda_env not in environments:
        return AppAvailability(
            False,
            "missing-environment",
            f"Conda environment not found: {manifest.conda_env}",
            executable=executable,
            environment=manifest.conda_env,
        )
    resolved_command = _conda_command_path(executable, manifest.conda_env, manifest.command[0])
    if not resolved_command:
        return AppAvailability(
            False,
            "missing-command",
            f"Executable {manifest.command[0]!r} was not found in Conda environment {manifest.conda_env!r}",
            executable=executable,
            environment=manifest.conda_env,
        )
    return AppAvailability(
        True,
        "ready",
        f"{manifest.command[0]} is available in Conda environment {manifest.conda_env}",
        executable=resolved_command,
        environment=manifest.conda_env,
    )


def catalog_response() -> dict[str, Any]:
    manifests, warnings = load_catalog()
    _layers, _read_warnings, sources = _catalog_layers()
    ordered = sorted(manifests.values(), key=lambda item: (item.category.lower(), item.title.lower()))
    # Environment validation can involve cold Conda or CVMFS metadata. Run
    # independent applications concurrently so one slow environment does not
    # serialize the entire initial Apps catalog. Existing lru/module caches still
    # prevent repeated subprocess work.
    workers = max(1, min(4, len(ordered)))
    if ordered:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="workdeck-app-check") as executor:
            results = list(executor.map(availability, ordered))
    else:
        results = []
    apps: list[dict[str, Any]] = []
    for manifest, result in zip(ordered, results):
        item = manifest.to_dict()
        item["availability"] = result.to_dict()
        apps.append(item)
    return {
        "schema_version": CATALOG_SCHEMA_VERSION,
        "apps": apps,
        "categories": sorted({item.category for item in manifests.values()}, key=str.lower),
        "warnings": warnings,
        "catalog_path": str(_user_catalog_path()),
        "catalog_sources": sources,
        "admin_catalog_dirs": [str(path) for path in _admin_catalog_dirs()],
        "supported_sources": sorted(VALID_SOURCES),
        "supported_schema_versions": sorted(SUPPORTED_CATALOG_SCHEMA_VERSIONS),
        "application_count": len(apps),
        "available_count": sum(1 for item in apps if item.get("availability", {}).get("available")),
    }


def _read_user_catalog_payload() -> dict[str, Any]:
    path = _user_catalog_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"schema_version": CATALOG_SCHEMA_VERSION, "apps": []}
    if not isinstance(payload, dict):
        raise AppManifestError(f"{path} must contain a JSON object")
    apps = payload.get("apps")
    if not isinstance(apps, list):
        if "id" in payload:
            apps = [payload]
        else:
            raise AppManifestError(f"{path} field apps must be a list")
    return {"schema_version": CATALOG_SCHEMA_VERSION, "apps": [dict(item) for item in apps if isinstance(item, dict)]}


def _write_user_catalog_payload(payload: dict[str, Any]) -> Path:
    path = _user_catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"schema_version": CATALOG_SCHEMA_VERSION, "apps": list(payload.get("apps") or [])}
    atomic_write_json(path, data)
    return path


def user_catalog_entries() -> list[dict[str, Any]]:
    return list(_read_user_catalog_payload()["apps"])



def public_user_catalog_entries() -> list[dict[str, Any]]:
    """Return user catalog entries without stored environment values or unknown extension data."""
    output: list[dict[str, Any]] = []
    for raw in user_catalog_entries():
        try:
            manifest = validate_manifest(raw, origin="user", manifest_path=str(_user_catalog_path()))
        except AppManifestError:
            continue
        item = manifest.to_dict()
        item["enabled"] = bool(raw.get("enabled", True))
        output.append(item)
    return output



@lru_cache(maxsize=8)
def _catalog_lock(path: Path) -> FileOperationLock:
    return FileOperationLock(path.with_name(path.name + ".lock"))


def upsert_user_manifest(value: dict[str, Any], *, create=False) -> AppManifest:
    with _catalog_lock(_user_catalog_path()).held():
        if create:
            key = str(value.get("id", "")).lower().strip()
            if key in load_catalog()[0] or any(str(row.get("id", "")).lower().strip() == key for row in user_catalog_entries()):
                raise AppManifestError("This application ID already exists. Change it in Advanced settings.")
        return _upsert_user_manifest(value)


def _upsert_user_manifest(value: dict[str, Any]) -> AppManifest:
    if not isinstance(value, dict):
        raise AppManifestError("application manifest must be an object")
    payload = _read_user_catalog_payload()
    requested_id = str(value.get("id") or "").strip().lower()
    previous = next(
        (item for item in payload["apps"] if str(item.get("id") or "").strip().lower() == requested_id),
        {},
    )
    normalized = _normalize_manifest_shape(value)
    previous_normalized = _normalize_manifest_shape(previous) if previous else {}

    # The editor intentionally exposes only safe launcher/presentation fields.
    # Preserve existing values it did not submit, including environment values
    # and future extension keys, without allowing stale nested v2 launcher data
    # to override the newly submitted flat fields.
    for key in ("environment", "working_directory", "icon"):
        if key not in value and key in previous_normalized:
            normalized[key] = previous_normalized[key]
    old_metadata = previous_normalized.get("metadata") or {}
    new_metadata = normalized.get("metadata") or {}
    if isinstance(old_metadata, dict) and isinstance(new_metadata, dict):
        normalized["metadata"] = {**old_metadata, **new_metadata}
    known = {
        "id", "title", "description", "category", "source", "command",
        "conda_env", "modules", "environment", "icon", "window_class",
        "working_directory", "metadata", "launcher", "presentation",
        "window_matching", "enabled",
    }
    for key, item in previous.items():
        if key not in known and key not in normalized:
            normalized[key] = item

    manifest = validate_manifest(normalized, origin="user", manifest_path=str(_user_catalog_path()))
    entries = [item for item in payload["apps"] if str(item.get("id") or "").strip().lower() != manifest.app_id]
    normalized["id"] = manifest.app_id
    normalized["enabled"] = bool(value.get("enabled", previous.get("enabled", True)))
    entries.append(normalized)
    payload["apps"] = sorted(entries, key=lambda item: str(item.get("title") or item.get("id") or "").lower())
    _write_user_catalog_payload(payload)
    refresh_availability_caches()
    return manifest


def remove_user_manifest(app_id: str) -> bool:
    with _catalog_lock(_user_catalog_path()).held():
        return _remove_user_manifest(app_id)


def _remove_user_manifest(app_id: str) -> bool:
    value = str(app_id or "").strip().lower()
    payload = _read_user_catalog_payload()
    before = len(payload["apps"])
    payload["apps"] = [item for item in payload["apps"] if str(item.get("id") or "").strip().lower() != value]
    if len(payload["apps"]) == before:
        return False
    _write_user_catalog_payload(payload)
    refresh_availability_caches()
    return True


def set_user_manifest_enabled(app_id: str, enabled: bool) -> bool:
    with _catalog_lock(_user_catalog_path()).held():
        return _set_user_manifest_enabled(app_id, enabled)


def _set_user_manifest_enabled(app_id: str, enabled: bool) -> bool:
    value = str(app_id or "").strip().lower()
    payload = _read_user_catalog_payload()
    changed = False
    for item in payload["apps"]:
        if str(item.get("id") or "").strip().lower() == value:
            item["enabled"] = bool(enabled)
            changed = True
            break
    if changed:
        _write_user_catalog_payload(payload)
        refresh_availability_caches()
    return changed


__all__ = [
    "AppManifestError",
    "BUILTIN_MANIFESTS",
    "CATALOG_SCHEMA_VERSION",
    "DEFAULT_ADMIN_CATALOG_DIRS",
    "USER_CATALOG_FILE",
    "VALID_SOURCES",
    "VALID_WINDOW_POLICIES",
    "SUPPORTED_CATALOG_SCHEMA_VERSIONS",
    "availability",
    "catalog_response",
    "conda_executable",
    "get_manifest",
    "load_catalog",
    "refresh_availability_caches",
    "validate_manifest",
    "user_catalog_entries",
    "public_user_catalog_entries",
    "upsert_user_manifest",
    "remove_user_manifest",
    "set_user_manifest_enabled",
]
