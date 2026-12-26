from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence

from .module_backend import ModuleBackendError, load_module_environment


class ModuleEnvironmentError(RuntimeError):
    """Raised when a validated environment-module stack cannot be loaded."""


VALID_GUI_MODES = {"auto", "local", "jupyter"}
_MODULE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+/@:-]{0,127}$")
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


def merged_environment(
    *,
    base: Mapping[str, str] | None = None,
    updates: Mapping[str, str] | None = None,
    remove: Sequence[str] = (),
) -> dict[str, str]:
    env = dict(base or os.environ)
    for key in remove:
        env.pop(str(key), None)
    if updates:
        for raw_key, raw_value in updates.items():
            key = str(raw_key)
            if not _ENV_KEY_RE.fullmatch(key):
                raise ValueError(f"Invalid environment variable name: {key!r}")
            env[key] = str(raw_value)
    return env


def validate_module_names(modules: Sequence[str]) -> tuple[str, ...]:
    values: list[str] = []
    for raw in modules:
        name = str(raw or "").strip()
        if not name or not _MODULE_RE.fullmatch(name):
            raise ValueError(f"Invalid environment module name: {name!r}")
        values.append(name)
    if not values:
        raise ValueError("At least one environment module is required")
    if len(values) > 24:
        raise ValueError("Too many environment modules were requested")
    return tuple(values)


def module_environment(
    modules: Sequence[str],
    *,
    base: Mapping[str, str] | None = None,
    timeout: float | None = None,
) -> dict[str, str]:
    """Return an isolated environment produced by the site module backend.

    Workdeck invokes Lmod or Environment Modules directly through its
    machine-readable Python adapter. It does not start a login shell and does
    not mutate the Jupyter Server process environment.
    """

    names = validate_module_names(modules)
    try:
        env, _diagnostics = load_module_environment(names, base=base, timeout=timeout)
        return env
    except ModuleBackendError as error:
        raise ModuleEnvironmentError(str(error)) from error


def module_stack_available(modules: Sequence[str], *, timeout: float | None = None) -> tuple[bool, str]:
    try:
        module_environment(modules, timeout=timeout)
        return True, "Environment modules are available"
    except (ModuleEnvironmentError, ValueError) as error:
        return False, str(error)

def _proxied() -> bool:
    return any(os.environ.get(key) for key in (
        "JUPYTERHUB_SERVICE_PREFIX", "JUPYTERHUB_USER", "NB_PREFIX",
        "ONDEMAND_VERSION", "OOD_PORT", "OOD_HOST", "OOD_BASE_URL",
    ))


def detect_gui_mode() -> tuple[str, str]:
    return resolve_gui_mode()


def resolve_gui_mode(mode: str | None = "auto", *, environment_variable: str = "") -> tuple[str, str]:
    requested = str(mode or "auto").strip().lower()
    if requested not in VALID_GUI_MODES:
        raise ValueError("GUI mode must be one of: auto, local, jupyter")
    # The server decides whether the optional standalone bridge may be exposed.
    # A browser request alone must never opt a shared host into direct mode.
    if _proxied():
        return "jupyter", "authenticated Jupyter viewer on a proxied host"
    if requested == "jupyter":
        return "jupyter", "requested Jupyter viewer"
    for variable in (environment_variable, "JUPYTER_WORKDECK_GUI_MODE"):
        if variable:
            forced = os.environ.get(variable, "").strip().lower()
            if forced in {"local", "jupyter"}:
                return forced, f"configured by {variable}"
    return "jupyter", "authenticated Jupyter viewer"


__all__ = [
    "ModuleEnvironmentError",
    "VALID_GUI_MODES",
    "detect_gui_mode",
    "merged_environment",
    "module_environment",
    "module_stack_available",
    "resolve_gui_mode",
    "validate_module_names",
]
