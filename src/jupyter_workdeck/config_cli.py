from __future__ import annotations

import json
import sys
from pathlib import Path

from .constants import VERSION


def _conf_path():
    """Return the Jupyter server-extension config path for the active Python.

    Use ``sys.prefix`` rather than ``CONDA_PREFIX``.  A shell can have Conda
    ``base`` active while a nested ``.venv`` is also active; in that situation
    ``CONDA_PREFIX`` points at Conda but Jupyter launched with ``python -m
    jupyter`` reads the virtualenv's ``sys.prefix`` config directory.
    """
    prefix = Path(sys.prefix)
    return prefix / "etc" / "jupyter" / "jupyter_server_config.d" / "jupyter_workdeck.json"


def _user_path():
    from jupyter_core.paths import jupyter_config_dir

    return Path(jupyter_config_dir()) / "jupyter_server_config.d" / "jupyter_workdeck.json"


def _update_config(path, enabled):
    import os
    import tempfile

    if path.is_symlink():
        raise ValueError(f"Refusing to replace a symlink at {path}. Edit its target directly.")
    if not enabled and not path.exists():
        print("Workdeck server extension config not found")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict) or not isinstance(data.get("ServerApp", {}), dict):
        raise ValueError("Invalid Jupyter configuration. Existing file preserved.")
    server = data.setdefault("ServerApp", {})
    extensions = server.setdefault("jpserver_extensions", {})
    if not isinstance(extensions, dict):
        raise ValueError("Expected jpserver_extensions to be an object. Existing file preserved.")
    if enabled:
        extensions["jupyter_workdeck.server"] = True
    else:
        extensions.pop("jupyter_workdeck.server", None)
        if not extensions:
            server.pop("jpserver_extensions")
        if not server:
            data.pop("ServerApp")
    if not data:
        path.unlink()
    else:
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".workdeck-config-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            if path.exists():
                os.chmod(temp, path.stat().st_mode & 0o777)
            elif path == _conf_path():
                os.chmod(temp, 0o644)
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
    print(
        ("Enabled Workdeck server extension" if enabled else "Removed Workdeck registration")
        + f" in {path}"
    )


def enable(*, user=False):
    _update_config(_user_path() if user else _conf_path(), True)


def disable(*, user=False):
    _update_config(_user_path() if user else _conf_path(), False)


def status(*, user=False):
    path = _user_path() if user else _conf_path()
    print(path)
    print(path.read_text(encoding="utf-8") if path.exists() else "not enabled")


def _host_package_status() -> dict[str, str]:
    """Compare installed host versions with the Linux release test environment."""
    import importlib.metadata
    import re

    result = {}
    for package, reference in {"jupyter_server": (2, 21, 3), "jupyterlab": (4, 7, 0)}.items():
        try:
            version = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result[package] = "not installed in this environment"
            continue
        result[package] = version
        # Treat prereleases and vendor-specific versions as requiring review.
        match = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)", version)
        if not match or tuple(map(int, match.groups())) < reference:
            result[package] += (
                " — Review security updates or site backports before deployment. "
                "Linux test baseline " + ".".join(map(str, reference))
            )
    return result


def collect_diagnostics() -> dict:
    """Return simple environment details for debugging Workdeck root selection."""
    import os
    import platform

    from .diagnostics import package_versions

    return {
        "workdeck_version": VERSION,
        "distribution_versions": package_versions(),
        "host_packages": _host_package_status(),
        "python_executable": sys.executable,
        "python_prefix": sys.prefix,
        "python_base_prefix": getattr(sys, "base_prefix", ""),
        "conda_prefix": os.environ.get("CONDA_PREFIX", ""),
        "config_path": str(_conf_path()),
        "user_config_path": str(_user_path()),
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "process_cwd": str(Path.cwd().resolve()),
        "package_location": str(Path(__file__).resolve().parent),
    }


def print_diagnostics() -> dict:
    data = collect_diagnostics()
    print("Workdeck diagnostics")
    if data["distribution_versions"] and data["distribution_versions"] != [VERSION]:
        print(
            "Warning. Distribution metadata and the imported Workdeck version disagree. Check the package location and environment."
        )
    for key, value in data.items():
        if isinstance(value, (dict, list)):
            rendered = json.dumps(value, indent=2, sort_keys=True)
        else:
            rendered = str(value)
        print(f"  {key}: {rendered}")
    return data


def diagnose_main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args != ["--check-imports"]:
        print("usage: jupyter-workdeck-diagnose [--check-imports]")
        return 2
    print_diagnostics()
    if args:
        from .diagnostics import inspect_server

        result = inspect_server(Path.cwd(), probe=True)
        print("Optional reader checks in a fresh process using this Python")
        for name, value in result["imports"].items():
            print(name, "OK " + value["location"] if value["ok"] else "FAIL " + value["error"])
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "status"
    if cmd == "diagnose":
        return diagnose_main(argv[1:])
    commands = {"enable": enable, "disable": disable, "check": status, "status": status}
    if cmd not in commands or argv[1:] not in ([], ["--user"]):
        print(
            "usage: jupyter-workdeck-config [enable|disable|status|check] [--user] or diagnose [--check-imports]"
        )
        raise SystemExit(2)
    try:
        commands[cmd](user="--user" in argv)
    except (OSError, ValueError) as error:
        print(f"Configuration failed. {error}", file=sys.stderr)
        if isinstance(error, PermissionError) and "--user" not in argv:
            print("For a shared Python, try config " + cmd + " --user", file=sys.stderr)
        return 1
    return 0
