"""The notebook workspace and its internal panel builders."""

from __future__ import annotations

import warnings
from pathlib import Path

from IPython.display import HTML, display

from .assets import panel_document
from .constants import MAX_EDIT_BYTES, MAX_INSERT_BYTES, VERSION
from .core import _iframe_display_html, _normalize_pin, _resolve_from_cwd
from .design import validate_design
from .diagnostics import identity
from .sessions import SESSION_CLOSE_SCOPE, _default_scopes, create_session


def _panel(
    root: Path,
    scopes: set[str],
    *,
    audience: str = "desktop",
    editor: bool = False,
    actions: bool = False,
) -> dict:
    session, token = create_session(
        root,
        actions=actions,
        editor=editor,
        allow_sensitive=False,
        max_insert_bytes=MAX_INSERT_BYTES,
        max_edit_bytes=MAX_EDIT_BYTES,
        scopes=scopes | {SESSION_CLOSE_SCOPE},
        audience=audience,
    )
    return {
        "safeRoot": str(root),
        "sessionId": session.session_id,
        "capability": token,
        "version": VERSION,
        "apiBase": "/workdeck",
    }


def _show(kind: str, payload: dict, height: int, pin, pin_id: str) -> None:
    frame = _iframe_display_html(
        panel_document(kind, payload),
        height=height,
        kind=kind,
        pin=pin,
        pin_id=pin_id,
        style=payload["style"],
        appearance=payload["appearance"],
        density=payload["density"],
    )
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*Consider using IPython.display.IFrame.*")
        display(HTML(frame))


def _settings(style, appearance, density):
    return dict(
        zip(("style", "appearance", "density"), validate_design(style, appearance, density))
    )


def _jobs_panel(root, controls, refresh, settings):
    data = _panel(root, {"jobs.read"} | ({"jobs.control"} if controls else set()))
    return dict(data, controls=bool(controls), refresh=max(10, int(refresh)), **settings)


def workspace(
    name: str = "My Project",
    path=".",
    *,
    actions=False,
    editor=False,
    jobs_control=False,
    height=760,
    style="auto",
    appearance="auto",
    density="auto",
    pin=False,
    pin_id=None,
    refresh=5,
    watch=True,
    monitor_cells=False,
):
    """Open or resume Workdeck in the current notebook.

    workspace() uses the kernel's working directory and the name "My Project".
    Give a name and a path to identify a specific project. The Files panel
    defaults to read-only. Set actions=True to manage files and editor=True
    to edit text. Jobs require jobs_control=True for scheduler changes.
    Shells and apps always run with the Jupyter account's usual permissions.

    Use monitor_cells=True to collect cell activity for this root in the
    kernel. Opening the same root with monitor_cells=False stops recording.
    Checkpoints save the layout and drafts, not running processes.
    """
    from ._monitor import configure_cell_monitor
    from .apps_ui import build_apps
    from .assets import extract_payload
    from .browser_ui import build_browser
    from .events import workspace_key
    from .security import SecurityContext
    from .terminal_ui import build_terminal_app
    from .ui import build_app

    if not isinstance(name, str) or not name.strip() or len(name) > 96:
        raise ValueError("Enter a workspace name of 1–96 characters.")
    name = name.strip()
    flags = {
        "actions": actions,
        "editor": editor,
        "jobs_control": jobs_control,
        "monitor_cells": monitor_cells,
        "watch": watch,
    }
    for option, value in flags.items():
        if not isinstance(value, bool):
            raise TypeError(f"{option} must be True or False.")
    height = int(height)
    if height <= 0:
        raise ValueError("Workspace height must be positive.")
    refresh = max(3, int(refresh))
    _normalize_pin(pin)
    root, root_info = _resolve_from_cwd(path)
    if not root.is_dir():
        raise NotADirectoryError(root)
    options = _settings(style, appearance, density)
    key = workspace_key(root, f"{name}/{int(bool(editor))}/{int(bool(actions))}")
    owner = _panel(
        root,
        {"workspace.read", "workspace.save", "workspace.key." + key, "files.read"},
        editor=bool(editor),
        actions=bool(actions),
    )
    panels = {}
    ctx = SecurityContext(root, allow_actions=bool(actions), editor=bool(editor))
    desktop = _panel(
        root,
        set(_default_scopes(audience="desktop", actions=actions, editor=editor)),
        editor=bool(editor),
        actions=bool(actions),
    )
    doc = build_app(
        root,
        ctx,
        actions=bool(actions),
        editor=bool(editor),
        session_id=desktop["sessionId"],
        capability_token=desktop["capability"],
        root_input=str(path),
        root_strategy=root_info["root_strategy"],
        root_reason=root_info["reason"],
        literal_root=root_info["literal_root"],
        base_used=root_info["base_used"],
        companion=False,
        defer_listing=True,
        refresh=refresh,
        watch=bool(watch),
        **options,
    )
    panels["desktop"] = panel_document("desktop", {**extract_payload(doc), "managed": True})
    panels["jobs"] = panel_document("jobs", _jobs_panel(root, jobs_control, 30, options))
    for slot in ("terminal", "terminal2", "terminal3"):
        scopes = set(_default_scopes(audience="terminal", actions=True, editor=False))
        scopes.add("workspace.pty." + workspace_key(root, key + slot))
        shell = _panel(root, scopes, audience="terminal", actions=True)
        doc = build_terminal_app(
            root,
            ctx,
            session_id=shell["sessionId"],
            capability_token=shell["capability"],
            stop_on_unload=False,
            **options,
        )
        panels[slot] = panel_document(
            "terminal", {**extract_payload(doc), "managed": True, "slot": slot}
        )
    for kind, html in (("apps", build_apps(**options)), ("browser", build_browser(**options))):
        panels[kind] = panel_document(kind, {**extract_payload(html), "managed": True})
    payload = {
        **options,
        **owner,
        "name": name,
        "panels": panels,
        "editor": bool(editor),
        "actions": bool(actions),
        "jobsControl": bool(jobs_control),
        "kernel": identity(),
    }
    configure_cell_monitor(root, enabled=bool(monitor_cells))
    _show("workspace", payload, height, pin, pin_id or key[:12])
