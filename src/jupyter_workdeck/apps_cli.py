from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from .apps_catalog import (
    CATALOG_SCHEMA_VERSION,
    availability,
    conda_executable,
    get_manifest,
    load_catalog,
    remove_user_manifest,
    set_user_manifest_enabled,
    upsert_user_manifest,
    user_catalog_entries,
    validate_manifest,
)
from .apps_manager import apps_manager


def _print(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def _manifest_from_add(ns: argparse.Namespace) -> dict[str, Any]:
    source = {"local": "system", "host": "system", "conda": "conda", "module": "module"}[ns.source]
    manifest: dict[str, Any] = {
        "id": ns.app_id,
        "title": ns.title,
        "description": ns.description or "",
        "category": ns.category or "Other",
        "source": source,
        "command": [ns.command, *(ns.argument or [])],
        "icon": ns.icon or "",
        "window_class": ns.window_class or "",
        "working_directory": ns.working_directory or "",
        "enabled": True,
        "metadata": {
            "window_policy": ns.window_policy,
            "desktop_background": ns.desktop_background,
            "startup_grace_seconds": ns.startup_grace,
            "window_margin": ns.window_margin,
            "graphics_profile": ns.graphics_profile,
            "viewer_default": ns.viewer_default,
        },
    }
    if ns.framebuffer_width is not None:
        manifest["metadata"]["framebuffer_width"] = ns.framebuffer_width
    if ns.framebuffer_height is not None:
        manifest["metadata"]["framebuffer_height"] = ns.framebuffer_height
    if source == "conda":
        manifest["conda_env"] = ns.environment
    elif source == "module":
        manifest["modules"] = list(ns.module or [])
    return manifest


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--id", dest="app_id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--command", required=True, help="Executable name or absolute path; shell fragments are not accepted")
    parser.add_argument("--argument", action="append", default=[], help="One structured command argument; repeat as needed")
    parser.add_argument("--description", default="")
    parser.add_argument("--category", default="Other")
    parser.add_argument("--icon", default="")
    parser.add_argument("--window-class", default="")
    parser.add_argument("--window-policy", choices=["preserve-and-center", "maximize-once", "preserve", "fit-viewer", "maximize", "center", "fit-or-center"], default="preserve-and-center")
    parser.add_argument("--desktop-background", default="auto")
    parser.add_argument("--startup-grace", type=float, default=2.0)
    parser.add_argument("--window-margin", type=int, choices=range(0, 257), default=32)
    parser.add_argument("--graphics-profile", choices=["auto", "software", "host", "virtualgl"], default="auto")
    parser.add_argument("--viewer-default", choices=["fit", "pixel"], default="fit")
    parser.add_argument("--working-directory", default="")
    parser.add_argument("--framebuffer-width", type=int, choices=range(320, 3841), default=None)
    parser.add_argument("--framebuffer-height", type=int, choices=range(220, 2161), default=None)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jupyter_workdeck apps")
    sub = parser.add_subparsers(dest="operation")
    sub.add_parser("catalog")
    sub.add_parser("list")
    sub.add_parser("refresh")
    sub.add_parser("sessions")
    stop = sub.add_parser("stop")
    stop.add_argument("session_id")
    diagnostics = sub.add_parser("diagnostics")
    diagnostics.add_argument("session_id")
    windows = sub.add_parser("windows")
    windows.add_argument("session_id")
    show = sub.add_parser("show")
    show.add_argument("app_id")
    remove = sub.add_parser("remove")
    remove.add_argument("app_id")
    for name in ("enable", "disable", "test"):
        child = sub.add_parser(name)
        child.add_argument("app_id")
    sub.add_parser("validate")
    sub.add_parser("doctor")
    sub.add_parser("environments")
    export = sub.add_parser("export")
    export.add_argument("app_id")
    export.add_argument("path", nargs="?")
    import_parser = sub.add_parser("import")
    import_parser.add_argument("path")

    add = sub.add_parser("add")
    add_sub = add.add_subparsers(dest="source", required=True)
    local = add_sub.add_parser("local", help="Deprecated alias for a Jupyter host executable")
    _add_common(local)
    host = add_sub.add_parser("host", help="Executable available on the Jupyter/OOD host")
    _add_common(host)
    conda = add_sub.add_parser("conda")
    _add_common(conda)
    conda.add_argument("--environment", required=True)
    module = add_sub.add_parser("module")
    _add_common(module)
    module.add_argument("--module", action="append", required=True)
    return parser


def _conda_environments() -> dict[str, Any]:
    executable = conda_executable()
    if not executable:
        return {"ok": False, "provider": "", "environments": [], "message": "Conda, Mamba, or Micromamba was not found"}
    result = subprocess.run(
        [executable, "env", "list", "--json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        return {"ok": False, "provider": executable, "environments": [], "message": (result.stderr or "Environment discovery failed").strip()}
    payload = json.loads(result.stdout or "{}")
    environments = [str(item) for item in payload.get("envs") or []]
    return {"ok": True, "provider": executable, "environments": environments, "names": [Path(item).name for item in environments]}


def main(argv: list[str] | None = None) -> int:
    ns = build_parser().parse_args(argv)
    command = ns.operation or "sessions"
    try:
        if command in {"catalog", "list"}:
            _print(apps_manager.catalog())
            return 0
        if command == "refresh":
            _print(apps_manager.catalog(refresh=True))
            return 0
        if command == "sessions":
            _print(apps_manager.sessions())
            return 0
        if command == "stop":
            result = apps_manager.stop(ns.session_id)
            _print(result)
            return 0 if result.get("ok") else 1
        if command == "diagnostics":
            result = apps_manager.diagnostics(ns.session_id)
            _print(result)
            return 0 if result.get("ok") else 1
        if command == "windows":
            result = apps_manager.windows(ns.session_id)
            _print(result)
            return 0 if result.get("ok") else 1
        if command == "show":
            manifest = get_manifest(ns.app_id)
            _print({"app": manifest.to_dict(), "availability": availability(manifest).to_dict()})
            return 0
        if command == "add":
            manifest = upsert_user_manifest(_manifest_from_add(ns))
            _print({"ok": True, "message": f"Saved {manifest.title}", "app": manifest.to_dict()})
            return 0
        if command == "remove":
            removed = remove_user_manifest(ns.app_id)
            _print({"ok": removed, "removed": removed, "app_id": ns.app_id})
            return 0 if removed else 1
        if command in {"enable", "disable"}:
            changed = set_user_manifest_enabled(ns.app_id, command == "enable")
            _print({"ok": changed, "changed": changed, "app_id": ns.app_id, "enabled": command == "enable"})
            return 0 if changed else 1
        if command == "test":
            manifest = get_manifest(ns.app_id)
            status = availability(manifest)
            _print({"ok": status.available, "app": manifest.to_dict(), "availability": status.to_dict()})
            return 0 if status.available else 1
        if command == "validate":
            manifests, warnings = load_catalog()
            user_errors: list[str] = []
            for entry in user_catalog_entries():
                try:
                    validate_manifest(entry)
                except Exception as error:
                    user_errors.append(str(error))
            _print({"ok": not warnings and not user_errors, "application_count": len(manifests), "warnings": warnings, "user_errors": user_errors})
            return 0 if not warnings and not user_errors else 1
        if command == "doctor":
            _print({"runtime": apps_manager.check(), "catalog": apps_manager.catalog(), "conda": _conda_environments()})
            return 0
        if command == "environments":
            result = _conda_environments()
            _print(result)
            return 0 if result.get("ok") else 1
        if command == "export":
            entries = user_catalog_entries()
            entry = next((item for item in entries if str(item.get("id") or "").lower() == ns.app_id.lower()), None)
            if entry is None:
                raise KeyError(f"User application not found: {ns.app_id}")
            payload = {"schema_version": CATALOG_SCHEMA_VERSION, "apps": [entry]}
            if ns.path:
                Path(ns.path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                _print({"ok": True, "path": str(Path(ns.path).resolve()), "app_id": ns.app_id})
            else:
                _print(payload)
            return 0
        if command == "import":
            payload = json.loads(Path(ns.path).read_text(encoding="utf-8"))
            raw_entries: object = payload.get("apps") if isinstance(payload, dict) else None
            entries = raw_entries if isinstance(raw_entries, list) else [payload]
            saved = [upsert_user_manifest(dict(item)).to_dict() for item in entries if isinstance(item, dict)]
            _print({"ok": True, "imported": saved})
            return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
