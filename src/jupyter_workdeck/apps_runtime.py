from __future__ import annotations

import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .apps_catalog import availability, conda_executable, get_manifest
from .apps_models import AppManifest
from .constants import JUPYTER_WORKDECK_STATE_DIR
from .gui_runtime import (
    activate_window_verified,
    clamp_framebuffer_size,
    current_display_size,
    ensure_private_dirs,
    executable_status,
    execution_context,
    find_novnc,
    fit_application_window,
    free_display,
    free_port,
    load_json_state,
    local_novnc_url,
    managed_display_env,
    merged_environment,
    module_backend_diagnostics,
    module_environment,
    move_window_group_inside_x11,
    pid_alive,
    probe_graphics,
    probe_x11_tools,
    process_identity,
    process_identity_matches,
    remove_json_state,
    resize_display,
    resolve_graphics_profile,
    resolve_gui_mode,
    run_quiet,
    runtime_tool_inventory,
    save_json_state,
    select_application_window,
    set_root_background,
    spawn_logged,
    tail_text,
    terminate_managed_pid,
    terminate_pid,
    visible_windows,
    wait_for_port,
    wait_for_window_manager,
    window_manager_status,
    write_openbox_config,
    x11_registry_available,
)
from .gui_runtime.private_display import (
    connect_viewer,
    start_private_display,
    viewer_command,
    viewer_path,
    viewer_ready,
)
from .gui_runtime.state import runtime_namespace
from .gui_runtime.viewer_auth import owner_matches

STATE_DIR = JUPYTER_WORKDECK_STATE_DIR / "apps"
SESSIONS_DIR = STATE_DIR / "sessions" / runtime_namespace()
LOGS_DIR = STATE_DIR / "logs" / runtime_namespace()
DEFAULT_WIDTH = 1440
DEFAULT_HEIGHT = 900
STATE_SCHEMA_VERSION = 10
KNOWN_WINDOW_CLASSES = {
    "pymol": "PyMOL",
    "paraview": "ParaView",
    "spyder": "Spyder",
    "matlab": "MATLAB",
    "vmd": "VMD",
    "ovito": "OVITO",
    "ovitos": "OVITO",
    "vesta": "VESTA",
    "xmgrace": "Grace",
    "chimerax": "ChimeraX",
}
DESKTOP_BACKGROUNDS = {"light": "#D9DED9", "dark": "#18312E", "system": "#18312E"}


def _recv_exact(connection: socket.socket, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = max(0, int(size))
    while remaining:
        chunk = connection.recv(min(65536, remaining))
        if not chunk:
            raise ConnectionError("VNC server closed during capture probe")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _discard_exact(connection: socket.socket, size: int) -> None:
    remaining = max(0, int(size))
    while remaining:
        chunk = connection.recv(min(65536, remaining))
        if not chunk:
            raise ConnectionError("VNC server closed during framebuffer data")
        remaining -= len(chunk)


def _read_raw_vnc_update(connection: socket.socket, bytes_per_pixel: int) -> int:
    while True:
        message_type = _recv_exact(connection, 1)[0]
        if message_type == 0:
            _padding, rectangles = struct.unpack(">BH", _recv_exact(connection, 3))
            for _index in range(rectangles):
                _x, _y, width, height, encoding = struct.unpack(">HHHHi", _recv_exact(connection, 12))
                if encoding != 0:
                    raise RuntimeError(f"Unexpected VNC encoding {encoding} during raw capture probe")
                _discard_exact(connection, int(width) * int(height) * bytes_per_pixel)
            return int(rectangles)
        if message_type == 2:  # Bell
            continue
        if message_type == 3:  # ServerCutText
            _discard_exact(connection, 3)
            length = struct.unpack(">I", _recv_exact(connection, 4))[0]
            _discard_exact(connection, length)
            continue
        raise RuntimeError(f"Unexpected VNC server message {message_type} during capture probe")


def _probe_xdamage_updates(
    path: str,
    *,
    width: int,
    height: int,
    target: dict[str, object] | None,
    wmctrl: str,
    env: dict[str, str],
) -> dict[str, object]:
    """Request a real incremental VNC frame after a controlled X11 move."""
    result: dict[str, object] = {"operational": False, "mode": "damage", "stage": "connect"}
    if not target or not wmctrl or not str(target.get("id") or "").isdigit():
        result["reason"] = "window-or-wmctrl-unavailable"
        return result
    try:
        with connect_viewer(path) as connection:
            connection.settimeout(2.0)
            version = _recv_exact(connection, 12)
            if not version.startswith(b"RFB "):
                raise RuntimeError("invalid RFB banner")
            connection.sendall(b"RFB 003.008\n")
            count = _recv_exact(connection, 1)[0]
            if count == 0:
                length = struct.unpack(">I", _recv_exact(connection, 4))[0]
                raise RuntimeError(_recv_exact(connection, length).decode("utf-8", errors="replace"))
            security = _recv_exact(connection, count)
            if 1 not in security:
                raise RuntimeError("VNC None security is unavailable on the private display")
            connection.sendall(b"\x01")
            if struct.unpack(">I", _recv_exact(connection, 4))[0] != 0:
                raise RuntimeError("VNC security negotiation failed")
            connection.sendall(b"\x00")
            server_width, server_height = struct.unpack(">HH", _recv_exact(connection, 4))
            pixel_format = _recv_exact(connection, 16)
            bytes_per_pixel = max(1, int(pixel_format[0]) // 8)
            name_length = struct.unpack(">I", _recv_exact(connection, 4))[0]
            _discard_exact(connection, name_length)
            connection.sendall(struct.pack(">BBHi", 2, 0, 1, 0))
            probe_width = min(max(1, int(width)), int(server_width))
            probe_height = min(max(1, int(height)), int(server_height))
            connection.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, probe_width, probe_height))
            result["initial_rectangles"] = _read_raw_vnc_update(connection, bytes_per_pixel)
            connection.sendall(struct.pack(">BBHHHH", 3, 1, 0, 0, probe_width, probe_height))
            window_id = int(str(target.get("id") or "0"))
            x = int(str(target.get("x") or 0))
            y = int(str(target.get("y") or 0))
            window_width = max(1, int(str(target.get("width") or 1)))
            window_height = max(1, int(str(target.get("height") or 1)))
            moved = run_quiet(
                [wmctrl, "-i", "-r", f"0x{window_id:x}", "-e", f"0,{x + 1},{y},{window_width},{window_height}"],
                env=env,
            )
            run_quiet(
                [wmctrl, "-i", "-r", f"0x{window_id:x}", "-e", f"0,{x},{y},{window_width},{window_height}"],
                env=env,
            )
            result["stage"] = "incremental-update"
            result["incremental_rectangles"] = _read_raw_vnc_update(connection, bytes_per_pixel)
            result["operational"] = bool(moved and result["incremental_rectangles"])
            result["reason"] = "verified-frame-update" if result["operational"] else "incremental-frame-empty"
    except Exception as error:
        result.update({"operational": False, "reason": "frame-update-probe-failed", "error": str(error)})
    return result


def _xvfb_canvas_size(width: int, height: int, *, dynamic_resize_available: bool) -> tuple[int, int]:
    """Choose an honest Xvfb canvas size for the available resize backend."""
    if dynamic_resize_available:
        return max(int(width), 1920), max(int(height), 1200)
    return int(width), int(height)


def _window_policy(manifest: AppManifest) -> str:
    value = str(manifest.metadata.get("window_policy") or "preserve-and-center").strip().lower()
    aliases = {
        "fit-or-center": "preserve-and-center",
        "fit-viewer": "preserve-and-center",
        "center": "preserve-and-center",
        "maximize": "maximize-once",
    }
    value = aliases.get(value, value)
    return value if value in {"preserve-and-center", "maximize-once", "preserve"} else "preserve-and-center"


def _graphics_profile(manifest: AppManifest) -> str:
    value = str(manifest.metadata.get("graphics_profile") or "auto").strip().lower()
    return value if value in {"auto", "software", "host", "virtualgl"} else "auto"


def _window_margin(manifest: AppManifest) -> int:
    try:
        value = int(manifest.metadata.get("window_margin") or 32)
    except Exception:
        value = 32
    return max(0, min(256, value))


def _desktop_background(manifest: AppManifest, appearance: str = "system", requested: str = "") -> str:
    value = str(requested or manifest.metadata.get("desktop_background") or "auto").strip()
    if value.lower() == "auto":
        return DESKTOP_BACKGROUNDS.get(str(appearance or "system").lower(), DESKTOP_BACKGROUNDS["system"])
    return value.upper() if re.fullmatch(r"#[0-9A-Fa-f]{6}", value) else DESKTOP_BACKGROUNDS.get(str(appearance or "system").lower(), DESKTOP_BACKGROUNDS["system"])


def _framebuffer_size(manifest: AppManifest, width: int = 0, height: int = 0) -> tuple[int, int]:
    """Resolve a stable remote framebuffer independent of notebook viewer size."""
    metadata = manifest.metadata
    try:
        default_width = int(metadata.get("framebuffer_width") or DEFAULT_WIDTH)
    except Exception:
        default_width = DEFAULT_WIDTH
    try:
        default_height = int(metadata.get("framebuffer_height") or DEFAULT_HEIGHT)
    except Exception:
        default_height = DEFAULT_HEIGHT
    return clamp_framebuffer_size(
        width,
        height,
        default_width=default_width,
        default_height=default_height,
    )


def _process_group_pids(pid: int | None) -> tuple[int, ...]:
    """Best-effort process-group inventory for matching GUI windows safely."""
    try:
        root_pid = int(pid or 0)
        group_id = os.getpgid(root_pid)
    except Exception:
        return (int(pid),) if pid else ()
    members: set[int] = {root_pid}
    proc_root = Path("/proc")
    if proc_root.is_dir():
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            candidate = int(entry.name)
            try:
                if os.getpgid(candidate) == group_id:
                    members.add(candidate)
            except Exception:
                continue
    return tuple(sorted(members))


def _proc_parent_pid(pid: int) -> int:
    """Read one Linux parent PID without exposing command-line data."""
    try:
        raw = (Path("/proc") / str(int(pid)) / "stat").read_text(encoding="utf-8", errors="replace")
        _prefix, separator, suffix = raw.rpartition(")")
        if not separator:
            return 0
        fields = suffix.strip().split()
        return int(fields[1]) if len(fields) > 1 else 0
    except Exception:
        return 0


def _process_tree_pids(root_pid: int | None) -> set[int]:
    """Return descendants even when a launcher creates another process group."""
    try:
        root = int(root_pid or 0)
    except Exception:
        return set()
    if root <= 0:
        return set()
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return {root}
    parents: dict[int, int] = {}
    for entry in proc_root.iterdir():
        if entry.name.isdigit():
            candidate = int(entry.name)
            parents[candidate] = _proc_parent_pid(candidate)
    members = {root}
    changed = True
    while changed:
        changed = False
        for candidate, parent in parents.items():
            if parent in members and candidate not in members:
                members.add(candidate)
                changed = True
    return members


def _session_marker_pids(session_id: str) -> set[int]:
    """Find detached GUI children carrying Workdeck's private session marker."""
    marker = f"JUPYTER_WORKDECK_APP_SESSION_ID={str(session_id or '')}".encode()
    if marker.endswith(b"="):
        return set()
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return set()
    matches: set[int] = set()
    current_uid = os.getuid() if hasattr(os, "getuid") else None
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if current_uid is not None and entry.stat().st_uid != current_uid:
                continue
            values = (entry / "environ").read_bytes().split(b"\0")
        except Exception:
            continue
        if marker in values:
            matches.add(int(entry.name))
    return matches


def _application_process_pids(app_pid: int | None, session_id: str = "") -> tuple[int, ...]:
    """Inventory wrapper, process-group, descendants, and detached marked children."""
    members = set(_process_group_pids(app_pid))
    members.update(_process_tree_pids(app_pid))
    if session_id:
        members.update(_session_marker_pids(session_id))
    return tuple(sorted(value for value in members if value > 0))


def _resolved_window_classes(manifest: AppManifest) -> tuple[str, ...]:
    values: list[str] = []
    explicit = str(manifest.window_class or "").strip()
    if explicit:
        values.extend(part.strip() for part in explicit.split(",") if part.strip())
    command_name = Path(str(manifest.command[0] or "")).name.lower()
    known = KNOWN_WINDOW_CLASSES.get(command_name, "")
    if known:
        values.extend((known, known.lower()))
    metadata_values = manifest.metadata.get("window_classes") or ()
    if isinstance(metadata_values, str):
        metadata_values = [metadata_values]
    if isinstance(metadata_values, (list, tuple)):
        values.extend(str(value).strip() for value in metadata_values if str(value).strip())
    return tuple(dict.fromkeys(values))


def _window_title_pattern(manifest: AppManifest) -> str:
    explicit = str(manifest.metadata.get("window_title_pattern") or "").strip()
    if explicit:
        return explicit
    command_name = Path(str(manifest.command[0] or "")).name.lower()
    # Multi-window VMD sessions should use the control window as primary. The
    # OpenGL display is grouped as a companion and must not hide VMD Main.
    if command_name == "vmd":
        return "VMD Main"
    return KNOWN_WINDOW_CLASSES.get(command_name, manifest.title if command_name == "pymol" else "")


def _resize_application_window(
    display: str,
    *,
    window_classes: tuple[str, ...],
    title_pattern: str,
    policy: str,
    width: int,
    height: int,
    env: dict[str, str],
    process_ids: tuple[int, ...] = (),
) -> tuple[bool, tuple[int, int] | None, str, dict[str, object] | None]:
    if policy == "preserve":
        target = select_application_window(
            display,
            class_candidates=window_classes,
            title_pattern=title_pattern,
            process_ids=process_ids,
            env=env,
        )
        geometry = (int(str(target["width"])), int(str(target["height"]))) if target else None
        return False, geometry, "preserve", target
    changed, geometry, target, method = fit_application_window(
        display,
        width,
        height,
        class_candidates=window_classes,
        title_pattern=title_pattern,
        maximize=policy == "maximize-once",
        center_only=policy == "preserve-and-center",
        center_fallback=policy == "maximize-once",
        process_ids=process_ids,
        env=env,
    )
    return changed, geometry, method, target



def _stable_application_window(
    display: str,
    *,
    window_classes: tuple[str, ...],
    title_pattern: str,
    process_ids_provider: Callable[[], tuple[int, ...]],
    baseline_window_ids: tuple[str, ...],
    env: dict[str, str],
    timeout: float,
) -> tuple[dict[str, object] | None, int, tuple[int, ...]]:
    deadline = time.time() + max(0.5, min(60.0, float(timeout)))
    previous: tuple[object, ...] | None = None
    stable_count = 0
    attempts = 0
    selected: dict[str, object] | None = None
    process_ids: tuple[int, ...] = ()
    while time.time() < deadline:
        attempts += 1
        process_ids = process_ids_provider()
        selected = select_application_window(
            display,
            class_candidates=window_classes,
            title_pattern=title_pattern,
            process_ids=process_ids,
            baseline_window_ids=baseline_window_ids,
            allow_new_hint_match=True,
            env=env,
        )
        if selected:
            signature = (
                selected.get("id"),
                selected.get("x"),
                selected.get("y"),
                selected.get("width"),
                selected.get("height"),
            )
            stable_count = stable_count + 1 if signature == previous else 1
            previous = signature
            if stable_count >= 3:
                return selected, attempts, process_ids
        else:
            previous = None
            stable_count = 0
        time.sleep(0.25)
    return selected, attempts, process_ids


def _window_role(item: dict[str, object], *, target_id: str, selected_ids: set[str]) -> str:
    item_id = str(item.get("id") or "")
    if item_id == target_id:
        return "primary"
    title = str(item.get("title") or "").strip().lower()
    class_name = str(item.get("class") or "").strip().lower()
    transient = str(item.get("transient_for") or "")
    raw_types = item.get("window_types")
    types = {str(value).upper() for value in raw_types} if isinstance(raw_types, (list, tuple, set)) else set()
    if any(value in title for value in ("file chooser", "choose a file", "choose a molecule", "open file", "save file", "select file")):
        return "file-chooser"
    if transient and transient in selected_ids:
        return "dialog"
    if any(value.endswith(("_DIALOG", "_UTILITY")) for value in types):
        return "dialog"
    if any(value in title for value in ("opengl", "viewport", "render view", "display")):
        return "viewport"
    if "console" in title or "terminal" in class_name:
        return "console"
    return "auxiliary"



def _application_windows_for_target(
    windows: list[dict[str, object]],
    target: dict[str, object],
    *,
    process_ids: tuple[int, ...],
) -> list[dict[str, object]]:
    """Return the verified top-level window group for one application.

    All normal-sized windows owned by the managed application process set are
    included, even when toolkits omit ``_NET_WM_WINDOW_TYPE`` or use different
    WM_CLASS values for control and OpenGL windows. Desktop, dock, menu, splash,
    and tiny helper windows remain excluded.
    """
    allowed = {int(value) for value in process_ids if int(value or 0) > 0}
    target_id = str(target.get("id") or "")
    target_pid = int(str(target.get("pid") or 0))
    target_class = str(target.get("class") or "").strip().lower()
    target_leader = str(target.get("client_leader") or "")
    primary = dict(target)
    primary["role"] = "primary"
    selected: list[dict[str, object]] = [primary]
    selected_ids = {target_id}
    for item in windows:
        item_id = str(item.get("id") or "")
        if not item_id or item_id in selected_ids:
            continue
        raw_types = item.get("window_types")
        types = {str(value).upper() for value in raw_types} if isinstance(raw_types, (list, tuple, set)) else set()
        if any(value.endswith(("_DESKTOP", "_DOCK", "_TOOLBAR", "_MENU", "_SPLASH")) for value in types):
            continue
        width = int(str(item.get("width") or 0))
        height = int(str(item.get("height") or 0))
        if width < 80 or height < 50:
            continue
        pid = int(str(item.get("pid") or 0))
        transient = str(item.get("transient_for") or "")
        item_class = str(item.get("class") or "").strip().lower()
        leader = str(item.get("client_leader") or "")
        owned = bool(pid and (pid in allowed or (target_pid and pid == target_pid)))
        same_leader = bool(target_leader and leader and target_leader == leader)
        transient_related = bool(transient and (transient == target_id or transient in selected_ids))
        class_related = bool(target_class and item_class and (item_class == target_class or target_class in item_class or item_class in target_class))
        # Dedicated Workdeck displays contain only session infrastructure and
        # application clients. Managed ownership is therefore sufficient to
        # group VMD-style control/OpenGL windows even with missing type hints.
        related = transient_related or same_leader or owned or (class_related and pid == 0)
        if related:
            related_item = dict(item)
            related_item["role"] = _window_role(
                related_item,
                target_id=target_id,
                selected_ids=selected_ids,
            )
            selected.append(related_item)
            selected_ids.add(item_id)
    return selected


def _application_region_for_windows(
    windows: list[dict[str, object]],
    target: dict[str, object],
    *,
    process_ids: tuple[int, ...],
    framebuffer_width: int,
    framebuffer_height: int,
    margin: int,
) -> dict[str, object]:
    """Return a bounded crop containing the verified application window group."""
    selected = _application_windows_for_target(windows, target, process_ids=process_ids)
    selected_ids = {str(item.get("id") or "") for item in selected if str(item.get("id") or "")}
    target_id = str(target.get("id") or "")
    raw_left = min(int(str(item.get("x") or 0)) for item in selected) - margin
    raw_top = min(int(str(item.get("y") or 0)) for item in selected) - margin
    raw_right = max(int(str(item.get("x") or 0)) + int(str(item.get("width") or 0)) for item in selected) + margin
    raw_bottom = max(int(str(item.get("y") or 0)) + int(str(item.get("height") or 0)) for item in selected) + margin
    left = max(0, raw_left)
    top = max(0, raw_top)
    right = min(int(framebuffer_width), raw_right)
    bottom = min(int(framebuffer_height), raw_bottom)
    raw_width = max(1, raw_right - raw_left)
    raw_height = max(1, raw_bottom - raw_top)
    visible_width = max(0, right - left)
    visible_height = max(0, bottom - top)
    visible_fraction = (visible_width * visible_height) / float(raw_width * raw_height)
    fully_visible = bool(
        raw_left >= 0
        and raw_top >= 0
        and raw_right <= int(framebuffer_width)
        and raw_bottom <= int(framebuffer_height)
    )
    if right <= left or bottom <= top:
        return {
            "available": False, "x": 0, "y": 0,
            "width": framebuffer_width, "height": framebuffer_height,
            "window_ids": [], "fully_visible": False,
            "clipped": True, "visible_fraction": 0.0,
        }
    return {
        "available": True,
        "x": left, "y": top, "width": right - left, "height": bottom - top,
        "window_ids": sorted(selected_ids),
        "main_window_id": target_id,
        "confidence": str(target.get("match_confidence") or ""),
        "reason": str(target.get("match_reason") or ""),
        "fully_visible": fully_visible, "clipped": not fully_visible,
        "visible_fraction": max(0.0, min(1.0, visible_fraction)),
        "windows": [
            {
                "id": str(item.get("id") or ""),
                "title": str(item.get("title") or ""),
                "class": str(item.get("class") or ""),
                "role": str(item.get("role") or "auxiliary"),
                "x": int(str(item.get("x") or 0)),
                "y": int(str(item.get("y") or 0)),
                "width": int(str(item.get("width") or 0)),
                "height": int(str(item.get("height") or 0)),
                "transient_for": str(item.get("transient_for") or ""),
            }
            for item in selected
        ],
        "roles": {
            role: [str(item.get("id") or "") for item in selected if str(item.get("role") or "auxiliary") == role]
            for role in ("primary", "viewport", "dialog", "file-chooser", "console", "auxiliary")
        },
        "updated_at": time.time(),
    }


def _prepare_application_window(
    manifest: AppManifest,
    display: str,
    *,
    width: int,
    height: int,
    env: dict[str, str],
    app_pid: int,
    session_id: str = "",
    baseline_window_ids: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Identify the native application region without resizing its windows."""
    window_classes = _resolved_window_classes(manifest)
    title_pattern = _window_title_pattern(manifest)
    policy = _window_policy(manifest)
    margin = _window_margin(manifest)
    try:
        timeout = float(manifest.metadata.get("startup_timeout_seconds") or 8.0)
    except Exception:
        timeout = 8.0

    marker_scan_at = 0.0
    marker_pids: set[int] = set()

    def process_ids_provider() -> tuple[int, ...]:
        nonlocal marker_scan_at, marker_pids
        members = set(_process_group_pids(app_pid))
        members.update(_process_tree_pids(app_pid))
        now = time.monotonic()
        if session_id and now - marker_scan_at >= 0.75:
            marker_pids = _session_marker_pids(session_id)
            marker_scan_at = now
        members.update(marker_pids)
        return tuple(sorted(value for value in members if value > 0))

    target, attempts, process_ids = _stable_application_window(
        display,
        window_classes=window_classes,
        title_pattern=title_pattern,
        process_ids_provider=process_ids_provider,
        baseline_window_ids=baseline_window_ids,
        env=env,
        timeout=timeout,
    )
    if not target:
        return {
            "changed": False,
            "width": width,
            "height": height,
            "geometry": None,
            "method": "no-verified-application-window",
            "window": None,
            "attempts": attempts,
            "policy": policy,
            "window_classes": window_classes,
            "title_pattern": title_pattern,
            "contained": False,
            "centered": False,
            "framebuffer_resized": False,
            "framebuffer_expanded": False,
            "framebuffer_shrunk": False,
            "process_ids": process_ids,
        }

    process_ids = process_ids_provider()
    windows = visible_windows(display, env=env)
    group = _application_windows_for_target(windows, target, process_ids=process_ids)
    placement = move_window_group_inside_x11(
        display,
        group,
        width,
        height,
        margin=margin,
        primary_window_id=str(target.get("id") or ""),
    )
    focus_result = activate_window_verified(
        display,
        str(target.get("id") or ""),
        env=env,
        wmctrl=str(executable_status("wmctrl", path=env.get("PATH")).get("path") or ""),
        xdotool=str(executable_status("xdotool", path=env.get("PATH")).get("path") or ""),
    )
    windows = visible_windows(display, env=env)
    refreshed_target = next(
        (item for item in windows if str(item.get("id") or "") == str(target.get("id") or "")),
        None,
    )
    if refreshed_target:
        identity = {key: target.get(key) for key in ("match_confidence", "match_reason", "managed_process", "class_match", "title_match", "new_window")}
        target = dict(refreshed_target)
        target.update({key: value for key, value in identity.items() if value is not None})
    app_width = max(1, int(str(target.get("width") or 1)))
    app_height = max(1, int(str(target.get("height") or 1)))
    region = _application_region_for_windows(
        windows,
        target,
        process_ids=process_ids,
        framebuffer_width=width,
        framebuffer_height=height,
        margin=margin,
    )
    contained = bool(placement.get("fully_visible")) or bool(region.get("fully_visible"))
    matched = dict(target)
    matched["contained"] = contained
    matched["fitted"] = False
    matched["centered"] = bool(placement.get("moved"))
    matched["placement"] = placement
    return {
        "changed": False,
        "width": int(width),
        "height": int(height),
        "geometry": (app_width, app_height),
        "method": (
            "application-group-xlib-containment" if len(group) > 1 and placement.get("moved")
            else "application-window-group" if len(group) > 1
            else "application-region-xlib-containment" if placement.get("moved")
            else "application-region"
        ),
        "window": matched,
        "application_region": region,
        "focus": focus_result,
        "attempts": attempts,
        "policy": policy,
        "window_classes": window_classes,
        "title_pattern": title_pattern,
        "contained": contained,
        "centered": bool(placement.get("moved")),
        "framebuffer_resized": False,
        "framebuffer_expanded": False,
        "framebuffer_shrunk": False,
        "process_ids": process_ids,
    }



def _read_supervisor_state(path: str | Path) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return dict(payload) if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _wait_for_supervisor(path: Path, pid: int, timeout: float = 8.0) -> dict[str, Any]:
    deadline = time.time() + max(1.0, float(timeout))
    while time.time() < deadline:
        payload = _read_supervisor_state(path)
        if payload.get("launcher_pid") or payload.get("state"):
            return payload
        if not pid_alive(pid):
            break
        time.sleep(0.1)
    return _read_supervisor_state(path)

def _ensure_dirs() -> None:
    ensure_private_dirs([STATE_DIR, SESSIONS_DIR, LOGS_DIR])


def _session_file(session_id: str) -> Path:
    value = str(session_id or "").strip()
    if not value or any(ch not in "0123456789abcdef-" for ch in value.lower()):
        raise ValueError("Invalid Workdeck Apps session id")
    return SESSIONS_DIR / f"{value}.json"


def _capture_processes(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    session_id = str(state.get("session_id") or "")
    specs = {
        "supervisor_pid": {
            "expected_environment": {"JUPYTER_WORKDECK_APP_SESSION_ID": session_id},
        },
        "app_pid": {
            "expected_environment": {"JUPYTER_WORKDECK_APP_SESSION_ID": session_id},
        },
        "xvfb_pid": {"expected_executable": "xvfb"},
        "vnc_pid": {"expected_executable": "x11vnc"},
        "websockify_pid": {"expected_executable": "websockify"},
        "wm_pid": {"expected_executable": Path(str(state.get("wm_executable") or "")).name},
    }
    identities: dict[str, dict[str, Any]] = {}
    for key, options in specs.items():
        pid = state.get(key)
        if not pid:
            continue
        identity = process_identity(pid, **options)
        if identity:
            identities[key] = identity
    return identities


def _normalize_state(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out.setdefault("session_id", str(uuid.uuid4()))
    out.setdefault("state", "running")
    out.setdefault("application_region", {
        "available": False,
        "x": 0,
        "y": 0,
        "width": int(out.get("width") or DEFAULT_WIDTH),
        "height": int(out.get("height") or DEFAULT_HEIGHT),
    })
    if int(out.get("schema_version") or 0) < STATE_SCHEMA_VERSION or not isinstance(out.get("processes"), dict):
        # Only a fresh launch can establish the identities of managed processes.
        out["processes"] = {}
    out["schema_version"] = STATE_SCHEMA_VERSION
    return out


def _load_state(session_id: str) -> dict[str, Any] | None:
    return load_json_state(_session_file(session_id), normalize=_normalize_state)


def _save_state(state: dict[str, Any]) -> None:
    save_json_state(_session_file(str(state["session_id"])), _normalize_state(state))


def _infrastructure_state(state: dict[str, Any]) -> dict[str, bool]:
    identities = state.get("processes") or {}
    values = {
        "xvfb": process_identity_matches(state.get("xvfb_pid"), identities.get("xvfb_pid")),
        "vnc": process_identity_matches(state.get("vnc_pid"), identities.get("vnc_pid")),
        "websockify": True,
        "window_manager": bool(
            state.get("wm_pid")
            and process_identity_matches(state.get("wm_pid"), identities.get("wm_pid"))
            and (state.get("window_manager") or {}).get("ewmh_verified")
        ),
    }
    if state.get("mode") == "local":
        values["websockify"] = process_identity_matches(state.get("websockify_pid"), identities.get("websockify_pid"))
    values["viewer"] = bool(values["xvfb"] and values["vnc"] and values["websockify"])
    return values


def _refresh_application_region(state: dict[str, Any], process_ids: tuple[int, ...]) -> None:
    display = str(state.get("display") or "")
    if not display or not state.get("width") or not state.get("height"):
        return
    env = _runtime_env(
        display,
        str(state.get("session_id") or ""),
        graphics_profile=str(state.get("graphics_profile") or "auto"),
    )
    windows = visible_windows(display, env=env)
    if not windows:
        return
    target = select_application_window(
        display,
        class_candidates=tuple(str(value) for value in state.get("window_classes") or []),
        title_pattern=str(state.get("window_title_pattern") or ""),
        process_ids=process_ids,
        baseline_window_ids=tuple(str(value) for value in state.get("baseline_window_ids") or []),
        allow_new_hint_match=True,
        env=env,
    )
    if not target:
        current = dict(state.get("application_region") or {})
        if current.get("available"):
            current["stale"] = True
            current["updated_at"] = time.time()
            state["application_region"] = current
        return
    margin = 32
    try:
        margin = int((state.get("app") or {}).get("metadata", {}).get("window_margin") or 32)
    except Exception:
        pass
    group = _application_windows_for_target(windows, target, process_ids=process_ids)
    placement = move_window_group_inside_x11(
        display,
        group,
        int(state.get("width") or DEFAULT_WIDTH),
        int(state.get("height") or DEFAULT_HEIGHT),
        margin=max(0, min(256, margin)),
        primary_window_id=str(target.get("id") or ""),
    )
    windows = visible_windows(display, env=env)
    refreshed_target = next(
        (item for item in windows if str(item.get("id") or "") == str(target.get("id") or "")),
        None,
    )
    if refreshed_target:
        identity = {key: target.get(key) for key in ("match_confidence", "match_reason", "managed_process", "class_match", "title_match", "new_window")}
        target = dict(refreshed_target)
        target.update({key: value for key, value in identity.items() if value is not None})
    region = _application_region_for_windows(
        windows,
        target,
        process_ids=process_ids,
        framebuffer_width=int(state.get("width") or DEFAULT_WIDTH),
        framebuffer_height=int(state.get("height") or DEFAULT_HEIGHT),
        margin=max(0, min(256, margin)),
    )
    state["application_region"] = region
    state["view_mode"] = "application" if region.get("available") else "desktop"
    state["application_process_ids"] = list(process_ids)
    resize = dict(state.get("last_resize") or {})
    app_window = dict(resize.get("application_window") or {})
    app_window.update({
        "matched": True,
        "matched_window": target,
        "width": int(str(target.get("width") or 0)),
        "height": int(str(target.get("height") or 0)),
        "method": (
            "native-x11-window-group-containment" if len(group) > 1 and placement.get("moved")
            else "native-x11-window-group" if len(group) > 1
            else "native-x11-registry-containment" if placement.get("moved")
            else "native-x11-registry"
        ),
        "contained": bool(placement.get("fully_visible")) or bool(region.get("fully_visible")),
        "centered": bool(placement.get("moved")),
        "placement": placement,
        "match_confidence": str(target.get("match_confidence") or ""),
        "match_reason": str(target.get("match_reason") or ""),
        "application_region": region,
    })
    resize["application_window"] = app_window
    state["last_resize"] = resize


def _refresh_state(state: dict[str, Any]) -> dict[str, Any]:
    current = dict(state)
    snapshot = _read_supervisor_state(str(current.get("supervisor_state_path") or ""))
    marker_pids = _session_marker_pids(str(current.get("session_id") or ""))
    marker_pids.discard(int(current.get("supervisor_pid") or 0))
    snapshot_pids = {
        int(value)
        for value in (snapshot.get("application_pids") or snapshot.get("tracked_pids") or [])
        if int(value or 0) > 0 and pid_alive(int(value))
    }
    application_pids = tuple(sorted(marker_pids | snapshot_pids))
    current["supervisor"] = snapshot
    current["launcher_pid"] = int(snapshot.get("launcher_pid") or current.get("launcher_pid") or current.get("app_pid") or 0) or None
    current["launcher_state"] = "running" if snapshot.get("launcher_running") else ("exited" if snapshot.get("launcher_pid") else "unknown")
    current["launcher_returncode"] = snapshot.get("launcher_returncode")
    current["application_pids"] = list(application_pids)
    if application_pids and not pid_alive(current.get("wm_pid")):
        current = _recover_window_manager(current)
    if pid_alive(current.get("wm_pid")) and current.get("display"):
        runtime_env = _runtime_env(
            str(current.get("display") or ""),
            str(current.get("session_id") or ""),
            Path(str(current.get("runtime_dir") or "")),
            graphics_profile=str(current.get("graphics_profile") or "host"),
        )
        wm_live = window_manager_status(
            str(current.get("display") or ""),
            env=runtime_env,
            xprop=str((current.get("runtime_tools") or {}).get("xprop", {}).get("path") or ""),
            wmctrl=str((current.get("runtime_tools") or {}).get("wmctrl", {}).get("path") or ""),
        )
        wm_live["restart_count"] = int((current.get("window_manager") or {}).get("restart_count") or current.get("wm_restart_count") or 0)
        wm_live["executable"] = str(current.get("wm_executable") or "")
        wm_live["config_path"] = str((current.get("window_manager") or {}).get("config_path") or "")
        current["window_manager"] = wm_live
    infrastructure = _infrastructure_state(current)
    current["infrastructure"] = infrastructure
    current["window_manager_state"] = "ready" if infrastructure.get("window_manager") else "degraded"
    supervisor_alive = pid_alive(current.get("supervisor_pid"))
    supervisor_state = str(snapshot.get("state") or "")
    if str(current.get("state") or "") == "cleanup-failed":
        running = bool(application_pids or supervisor_alive)
        state_name = "cleanup-failed"
    elif supervisor_state in {"running", "settling"} or application_pids:
        running = True
        state_name = "running" if supervisor_state != "settling" else "starting"
    elif supervisor_state == "application-exited":
        running = False
        state_name = "application-exited"
    elif supervisor_alive:
        running = True
        state_name = "starting"
    elif current.get("supervisor_pid"):
        running = False
        state_name = "application-exited"
    else:
        # Version 0.1.x live records have no supervisor. Keep status read-only and
        # require a clean restart instead of killing them from a GET request.
        legacy_alive = pid_alive(current.get("app_pid"))
        running = bool(legacy_alive)
        state_name = "legacy-running" if legacy_alive else "legacy-session"
    viewer_age = time.time() - float(current.get("started_at") or time.time())
    if running and not infrastructure.get("viewer"):
        state_name = "starting" if viewer_age < 20.0 else "viewer-degraded"
    current["running"] = bool(running)
    current["viewer_available"] = bool(infrastructure.get("viewer"))
    if infrastructure.get("viewer"):
        current["viewer_state"] = "ready"
    elif running and viewer_age < 20.0:
        current["viewer_state"] = "starting"
    elif running:
        current["viewer_state"] = "degraded"
    else:
        current["viewer_state"] = "stopped"
    current["state"] = state_name
    if infrastructure.get("viewer"):
        _refresh_application_region(current, application_pids)
    current["updated_at"] = time.time()
    _save_state(current)
    return current


def _state_running(state: dict[str, Any] | None) -> bool:
    return bool(state and _refresh_state(state).get("running"))


def _cleanup_runtime(state: dict[str, Any] | None, *, terminate: bool) -> dict[str, Any]:
    current = dict(state or {})
    remaining: list[str] = []
    terminated: list[str] = []
    if terminate:
        identities = current.get("processes") or {}
        supervisor_pid = current.get("supervisor_pid")
        if supervisor_pid and pid_alive(supervisor_pid):
            if terminate_managed_pid(supervisor_pid, identities.get("supervisor_pid"), timeout=4.0):
                terminated.append("supervisor_pid")
            else:
                remaining.append("supervisor_pid")
        legacy_app_pid = current.get("app_pid") if not supervisor_pid else None
        if legacy_app_pid and pid_alive(legacy_app_pid):
            if terminate_managed_pid(legacy_app_pid, identities.get("app_pid"), timeout=4.0):
                terminated.append("app_pid")
            else:
                remaining.append("app_pid")
        # A detached GUI may no longer share the supervisor process group. The
        # private session marker is the authority for these final cleanup steps.
        for pid in sorted(_session_marker_pids(str(current.get("session_id") or ""))):
            if pid == int(supervisor_pid or 0) or not pid_alive(pid):
                continue
            if terminate_pid(pid, timeout=1.5):
                terminated.append(f"application:{pid}")
            else:
                remaining.append(f"application:{pid}")
        for key in ("websockify_pid", "vnc_pid", "wm_pid", "xvfb_pid"):
            pid = current.get(key)
            if not pid or not pid_alive(pid):
                continue
            if terminate_managed_pid(pid, identities.get(key), timeout=1.5):
                terminated.append(key)
            else:
                remaining.append(key)
    else:
        remaining = [
            key
            for key in ("supervisor_pid", "app_pid", "websockify_pid", "vnc_pid", "wm_pid", "xvfb_pid")
            if current.get(key) and pid_alive(current.get(key))
        ]
        remaining.extend(f"application:{pid}" for pid in sorted(_session_marker_pids(str(current.get("session_id") or ""))))

    complete = not remaining
    runtime_dir = Path(str(current.get("runtime_dir") or ""))
    if complete and runtime_dir.name.startswith("workdeck-app-"):
        try:
            runtime_dir.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
        except Exception:
            pass
        else:
            shutil.rmtree(runtime_dir, ignore_errors=True)
    session_id = str(current.get("session_id") or "")
    if complete:
        if session_id:
            remove_json_state(_session_file(session_id))
    elif session_id:
        current["state"] = "cleanup-failed"
        current["running"] = True
        current["cleanup"] = {
            "complete": False,
            "remaining_processes": remaining,
            "terminated_processes": terminated,
            "updated_at": time.time(),
        }
        _save_state(current)
    return {
        "complete": complete,
        "remaining_processes": remaining,
        "terminated_processes": terminated,
        "state": current,
    }


def _live_state(session_id: str) -> dict[str, Any] | None:
    """Load and refresh status without terminating any process."""
    state = _load_state(session_id)
    return _refresh_state(state) if state else None


def session_limit() -> int:
    try:
        value = int(os.environ.get("JUPYTER_WORKDECK_APPS_MAX_SESSIONS", "2"))
    except Exception:
        value = 2
    return max(1, min(8, value))


def _authorize_owner(state: dict[str, Any], owner_user: str | None) -> None:
    if owner_user is None:
        return
    supplied = str(owner_user or "")
    expected = str(state.get("owner_user") or "")
    if not expected and supplied:
        state["owner_user"] = supplied
        _save_state(state)
        return
    if not owner_matches(expected, supplied):
        raise PermissionError("Application session belongs to another authenticated user.")


def list_app_sessions(owner_user: str | None = None) -> list[dict[str, Any]]:
    _ensure_dirs()
    sessions: list[dict[str, Any]] = []
    for state_file in sorted(SESSIONS_DIR.glob("*.json")):
        state = _live_state(state_file.stem)
        if state:
            try:
                _authorize_owner(state, owner_user)
            except PermissionError:
                continue
            sessions.append(_status_payload(state))
    sessions.sort(key=lambda item: float(item.get("started_at") or 0), reverse=True)
    return sessions


def _status_payload(state: dict[str, Any]) -> dict[str, Any]:
    out = dict(state)
    cleanup_failed = str(out.get("state") or "") == "cleanup-failed"
    out["ok"] = not cleanup_failed
    out["running"] = bool(out.get("running"))
    out["viewer_available"] = bool(out.get("viewer_available"))
    out["viewer_state"] = str(
        out.get("viewer_state")
        or ("ready" if out["viewer_available"] else "starting" if out.get("running") else "stopped")
    )
    if cleanup_failed:
        out["message"] = "Application cleanup is incomplete; retry Stop or inspect diagnostics."
        out["error_code"] = "cleanup-failed"
    elif out.get("state") == "application-exited":
        out["message"] = f"{(out.get('app') or {}).get('title') or out.get('app_id') or 'Application'} exited. The viewer remains available for logs and restart."
    elif out.get("state") == "viewer-degraded":
        out["message"] = "The application is running, but the viewer infrastructure is degraded."
    elif out.get("running") and out.get("window_manager_state") == "degraded":
        out["message"] = "The application is running, but its session window manager is degraded. Open diagnostics or restart the session."
    elif out.get("state") == "legacy-session":
        out["message"] = "Restart this Apps session to reconnect the viewer."
    out["session_age"] = max(0, int(time.time() - float(out.get("started_at") or time.time())))
    return out


def app_session_status(session_id: str, owner_user: str | None = None) -> dict[str, Any]:
    state = _live_state(session_id)
    if not state:
        return {
            "ok": False,
            "running": False,
            "viewer_available": False,
            "viewer_state": "stopped",
            "state": "stopped",
            "session_id": str(session_id or ""),
            "message": "Application session was not found",
        }
    _authorize_owner(state, owner_user)
    return _status_payload(state)

def _dependencies(mode: str) -> dict[str, Any]:
    selected, reason = resolve_gui_mode(mode, environment_variable="JUPYTER_WORKDECK_APPS_MODE")
    context = execution_context()
    tools = runtime_tool_inventory(
        ("Xvfb", "x11vnc", "websockify", "xrandr", "xdotool", "xprop", "wmctrl", "openbox", "fluxbox", "xfwm4", "xsetroot", "vglrun", "glxinfo"),
        path=context["path"],
    )
    # Keep ordinary PATH resolution observable and easy to override in site
    # wrappers/tests, then retain the standard-location fallback inventory.
    for name, item in tools.items():
        visible = shutil.which(name)
        if visible:
            item.update({"installed": True, "visible": True, "executable": True, "path": visible, "visible_path": visible, "source": "PATH"})
    xvfb = str(tools["Xvfb"].get("path") or "") or None
    x11vnc = str(tools["x11vnc"].get("path") or "") or None
    novnc = find_novnc()
    websockify = str(tools["websockify"].get("path") or "") or None
    xrandr = str(tools["xrandr"].get("path") or "") or None
    xdotool = str(tools["xdotool"].get("path") or "") or None
    xprop = str(tools["xprop"].get("path") or "") or None
    wmctrl = str(tools["wmctrl"].get("path") or "") or None
    configured_manager = str(os.environ.get("JUPYTER_WORKDECK_APPS_WINDOW_MANAGER") or "").strip()
    manager_name = configured_manager if configured_manager and Path(configured_manager).name.lower() == "openbox" else "openbox"
    manager_statuses = [executable_status(manager_name, path=context["path"])]
    selected_manager = next((item for item in manager_statuses if item.get("executable")), None)
    window_manager = str((selected_manager or {}).get("path") or "") or None
    xsetroot = str(tools["xsetroot"].get("path") or "") or None
    vglrun = str(tools["vglrun"].get("path") or "") or None
    missing: list[str] = []
    missing.extend(name for name in ("xauth", "xhost") if not shutil.which(name))
    if not xvfb:
        missing.append("Xvfb")
    if not x11vnc:
        missing.append("x11vnc")
    if not novnc:
        missing.append("noVNC assets")
    if not window_manager:
        missing.append("Openbox EWMH window manager")
    if selected == "local" and not websockify:
        missing.append("websockify")
    module_backend = module_backend_diagnostics()
    return {
        "ok": not missing,
        "mode": selected,
        "mode_reason": reason,
        "execution_host": context["host"],
        "jupyter_python": context["python"],
        "path": context["path"],
        "tools": tools,
        "xvfb": xvfb,
        "x11vnc": x11vnc,
        "novnc": novnc,
        "websockify": websockify,
        "xrandr": xrandr,
        "xdotool": xdotool,
        "xprop": xprop,
        "wmctrl": wmctrl,
        "window_manager": window_manager,
        "window_manager_candidates": manager_statuses,
        "xsetroot": xsetroot,
        "vglrun": vglrun,
        "x11_registry": {"available": x11_registry_available(), "backend": "python-xlib" if x11_registry_available() else "external-tools-fallback"},
        "module_backend": module_backend,
        "glxinfo": str(tools["glxinfo"].get("path") or "") or None,
        "recommended_missing": [name for name, value in (("xrandr", xrandr), ("wmctrl", wmctrl), ("xprop", xprop), ("xdotool", xdotool), ("xsetroot", xsetroot)) if not value],
        "missing": missing,
        "session_limit": session_limit(),
        "message": "GUI runtime is ready" if not missing else "Missing GUI runtime dependencies: " + ", ".join(missing),
    }


def check_app_runtime(app_id: str = "", mode: str = "auto") -> dict[str, Any]:
    result = _dependencies(mode)
    if not app_id:
        managed_displays: list[dict[str, Any]] = []
        for session in list_app_sessions():
            display = str(session.get("display") or "")
            if not display or not bool(session.get("running")):
                continue
            session_id = str(session.get("session_id") or "")
            runtime_env = _runtime_env(
                display,
                session_id,
                Path(str(session.get("runtime_dir") or "")),
                graphics_profile=str(session.get("graphics_profile") or "host"),
            )
            tools = dict(session.get("runtime_tools") or {})
            probes = probe_x11_tools(display, env=runtime_env, tools=tools)
            manager = window_manager_status(
                display,
                env=runtime_env,
                xprop=str(tools.get("xprop", {}).get("path") or ""),
                wmctrl=str(tools.get("wmctrl", {}).get("path") or ""),
            )
            managed_displays.append(
                {
                    "session_id": session_id,
                    "app_id": str(session.get("app_id") or ""),
                    "display": display,
                    "openbox_running": bool(manager.get("running")),
                    "ewmh_verified": bool(manager.get("ewmh_verified")),
                    "tools": probes,
                }
            )
        result["managed_displays"] = managed_displays
        result["operational_status"] = (
            "checked on active Workdeck displays"
            if managed_displays
            else "not tested because no Apps display is active"
        )
    if app_id:
        manifest = get_manifest(app_id)
        app_check = availability(manifest).to_dict()
        result["app"] = {**manifest.to_dict(), "availability": app_check}
        if not app_check["available"]:
            result["ok"] = False
            result["message"] = app_check["message"]
    return result


def apps_asset_root() -> str | None:
    return find_novnc()


def _launch_base_environment(manifest: AppManifest) -> dict[str, str]:
    base = module_environment(manifest.modules) if manifest.source == "module" else dict(os.environ)
    return merged_environment(base=base, updates=manifest.environment)


def _runtime_env(
    display: str,
    session_id: str,
    runtime_dir: Path | None = None,
    *,
    base: dict[str, str] | None = None,
    graphics_profile: str = "auto",
) -> dict[str, str]:
    source = base or os.environ
    updates = {
        "JUPYTER_WORKDECK_APP_SESSION_ID": session_id,
        "QT_X11_NO_MITSHM": source.get("QT_X11_NO_MITSHM", "1"),
        "QT_QPA_PLATFORM": source.get("QT_QPA_PLATFORM", "xcb"),
        "GDK_BACKEND": source.get("GDK_BACKEND", "x11"),
        "NO_AT_BRIDGE": source.get("NO_AT_BRIDGE", "1"),
    }
    if graphics_profile == "software":
        updates["LIBGL_ALWAYS_SOFTWARE"] = "1"
    elif graphics_profile in {"host", "virtualgl"}:
        updates["LIBGL_ALWAYS_SOFTWARE"] = "0"
    if runtime_dir:
        xdg = runtime_dir / "xdg-runtime"
        temp = runtime_dir / "tmp"
        ensure_private_dirs([xdg, temp])
        updates.update({"XDG_RUNTIME_DIR": str(xdg), "TMPDIR": str(temp)})
    return managed_display_env(display, base=base, updates=updates)


def _launch_command(
    manifest: AppManifest,
    *,
    environment: dict[str, str] | None = None,
    graphics_profile: str | None = None,
) -> list[str]:
    if manifest.source in {"system", "module"}:
        executable = shutil.which(manifest.command[0], path=(environment or {}).get("PATH"))
        if not executable:
            raise RuntimeError(f"Command not found: {manifest.command[0]}")
        command = [executable, *manifest.command[1:]]
    else:
        conda = conda_executable()
        if not conda:
            raise RuntimeError("Conda, Mamba, or Micromamba was not found")
        if Path(conda).name.startswith("micromamba"):
            command = [conda, "run", "-n", manifest.conda_env, *manifest.command]
        else:
            command = [conda, "run", "--no-capture-output", "-n", manifest.conda_env, *manifest.command]
    if str(graphics_profile or _graphics_profile(manifest)) == "virtualgl":
        vglrun = shutil.which("vglrun", path=(environment or {}).get("PATH"))
        if not vglrun:
            raise RuntimeError("VirtualGL profile requested but vglrun was not found")
        command = [vglrun, *command]
    if bool(manifest.metadata.get("dbus_session")):
        dbus_run = shutil.which("dbus-run-session", path=(environment or {}).get("PATH"))
        if dbus_run:
            command = [dbus_run, "--", *command]
    return command


def _working_directory(manifest: AppManifest, override: str = "") -> Path:
    requested = str(override or "").strip()
    if requested and not bool(manifest.metadata.get("allow_working_directory")):
        raise RuntimeError(f"{manifest.title} does not allow a working-directory override")
    value = requested or manifest.working_directory
    if not value:
        return Path.cwd().resolve()
    path = Path(value).expanduser().resolve()
    if not path.exists() or not path.is_dir():
        raise RuntimeError(f"Application working directory does not exist: {path}")
    return path


def _start_window_manager(
    display: str,
    env: dict[str, str],
    log_path: Path,
    *,
    runtime_dir: Path,
    executable: str,
    xprop: str = "",
    wmctrl: str = "",
) -> tuple[object | None, dict[str, object]]:
    manager = str(executable or "")
    diagnostics: dict[str, object] = {
        "executable": manager,
        "display": display,
        "started": False,
        "ewmh_verified": False,
        "restart_count": 0,
    }
    if not manager:
        diagnostics["reason"] = "window-manager-unavailable"
        return None, diagnostics
    manager_env = dict(env)
    config_home = runtime_dir / "xdg-config"
    ensure_private_dirs([config_home])
    manager_env["XDG_CONFIG_HOME"] = str(config_home)
    command = [manager]
    name = Path(manager).name.lower()
    config_path = ""
    if name == "openbox":
        config_path = str(write_openbox_config(runtime_dir / "openbox" / "rc.xml"))
        command.extend(["--sm-disable", "--config-file", config_path])
    elif name == "xfwm4":
        command.append("--replace")
    diagnostics.update({"name": name, "command": command, "config_path": config_path})
    try:
        process = spawn_logged(command, log_path, env=manager_env)
    except Exception as error:
        diagnostics.update({"reason": "window-manager-start-failed", "error": str(error)})
        return None, diagnostics
    status = wait_for_window_manager(
        display,
        env=manager_env,
        xprop=xprop,
        wmctrl=wmctrl,
        timeout=5.0,
    )
    diagnostics.update(status)
    diagnostics.update({"started": pid_alive(process.pid), "pid": process.pid, "environment": {"DISPLAY": display, "XDG_CONFIG_HOME": str(config_home)}})
    if not diagnostics.get("started") or not status.get("ewmh_verified"):
        terminate_pid(process.pid)
        diagnostics["reason"] = str(status.get("reason") or "window-manager-verification-failed")
        return None, diagnostics
    return process, diagnostics


def _recover_window_manager(state: dict[str, Any]) -> dict[str, Any]:
    current = dict(state)
    if pid_alive(current.get("wm_pid")):
        return current
    diagnostics = dict(current.get("window_manager") or {})
    restart_count = int(diagnostics.get("restart_count") or 0)
    if restart_count >= 2 or not current.get("wm_executable"):
        diagnostics.update({"started": False, "ewmh_verified": False, "reason": "restart-limit-reached" if restart_count >= 2 else "window-manager-executable-missing"})
        current["window_manager"] = diagnostics
        return current
    display = str(current.get("display") or "")
    runtime_dir = Path(str(current.get("runtime_dir") or ""))
    log_path = Path(str((current.get("logs") or {}).get("window_manager") or ""))
    if not display or not runtime_dir.name.startswith("workdeck-app-") or not log_path:
        diagnostics.update({"started": False, "ewmh_verified": False, "reason": "window-manager-recovery-state-invalid"})
        current["window_manager"] = diagnostics
        return current
    env = _runtime_env(
        display,
        str(current.get("session_id") or ""),
        runtime_dir,
        graphics_profile=str(current.get("graphics_profile") or "host"),
    )
    process, recovered = _start_window_manager(
        display,
        env,
        log_path,
        runtime_dir=runtime_dir,
        executable=str(current.get("wm_executable") or ""),
        xprop=str((current.get("runtime_tools") or {}).get("xprop", {}).get("path") or ""),
        wmctrl=str((current.get("runtime_tools") or {}).get("wmctrl", {}).get("path") or ""),
    )
    recovered["restart_count"] = restart_count + 1
    recovered["recovered_at"] = time.time()
    current["window_manager"] = recovered
    current["wm_restart_count"] = restart_count + 1
    if process:
        current["wm_pid"] = getattr(process, "pid", None)
        identity = process_identity(
            current.get("wm_pid"),
            expected_executable=Path(str(current.get("wm_executable") or "")).name,
        )
        processes = dict(current.get("processes") or {})
        if identity:
            processes["wm_pid"] = identity
        current["processes"] = processes
    return current


def launch_app_session(
    app_id: str,
    *,
    mode: str = "auto",
    width: int = 0,
    height: int = 0,
    working_directory: str = "",
    owner_user: str = "",
    appearance: str = "system",
    desktop_background: str = "",
    open_file: str = "",
) -> dict[str, Any]:
    manifest = get_manifest(app_id)
    if open_file:
        if manifest.metadata.get("accepts_files") is not True:
            raise ValueError("Enable Open with on a trusted file viewer first.")
        if not Path(open_file).is_absolute() or not Path(open_file).is_file():
            raise ValueError("File no longer available.")

    checked = check_app_runtime(manifest.app_id, mode)
    if not checked.get("ok"):
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "mode": checked.get("mode", "unknown"),
            "missing": checked.get("missing", []),
            "message": checked.get("message", "Application cannot be launched"),
        }
    live = [item for item in list_app_sessions(owner_user=owner_user) if item.get("running")]
    if len(live) >= session_limit():
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": f"Workdeck Apps session limit reached ({session_limit()})",
            "error_code": "session-limit",
        }

    selected = str(checked["mode"])
    width, height = _framebuffer_size(manifest, width, height)
    requested_width, requested_height = width, height
    session_id = str(uuid.uuid4())
    _ensure_dirs()
    session_logs = LOGS_DIR / session_id
    ensure_private_dirs([session_logs])
    runtime_dir = Path(tempfile.mkdtemp(prefix="workdeck-app-"))
    display_number, display = free_display()
    web_port = free_port() if selected == "local" else None
    logs = {
        "xvfb": str(session_logs / "xvfb.log"),
        "window_manager": str(session_logs / "window_manager.log"),
        "app": str(session_logs / "app.log"),
        "vnc": str(session_logs / "x11vnc.log"),
        "websockify": str(session_logs / "websockify.log") if selected == "local" else "",
        "workdeck_ws": str(session_logs / "workdeck_ws.log"),
    }
    for value in logs.values():
        if value:
            Path(value).write_text("", encoding="utf-8")

    dynamic_resize_available = bool(checked.get("xrandr"))
    # Without xrandr the Xvfb screen cannot be reduced after startup. Starting
    # an unconditional 1920x1200 canvas made every noVNC session process far
    # more pixels than the catalog requested and made diagnostics inaccurate.
    xvfb_canvas_width, xvfb_canvas_height = _xvfb_canvas_size(
        width, height, dynamic_resize_available=dynamic_resize_available
    )
    try:
        vnc_socket = viewer_path(runtime_dir)
        xvfb_proc = start_private_display(
            str(checked["xvfb"]), display, xvfb_canvas_width, xvfb_canvas_height,
            runtime_dir, Path(logs["xvfb"]),
        )
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        shutil.rmtree(runtime_dir, ignore_errors=True)
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": f"Could not start private display {display}: {error}",
            "log": tail_text(Path(logs["xvfb"])),
        }

    try:
        base_env = _launch_base_environment(manifest)
        graphics_profile_requested = _graphics_profile(manifest)
        probe_env = _runtime_env(display, session_id, runtime_dir, base=base_env, graphics_profile="auto")
        graphics_probe = probe_graphics(env=probe_env, glxinfo=str(checked.get("glxinfo") or ""))
        graphics_profile, graphics_profile_reason = resolve_graphics_profile(
            graphics_profile_requested,
            graphics_probe,
        )
        env = _runtime_env(display, session_id, runtime_dir, base=base_env, graphics_profile=graphics_profile)
        display_resized_at_start = resize_display(display, width, height, env=env) if dynamic_resize_available else False
        actual_initial_size = current_display_size(display, env=env)
        if actual_initial_size:
            width, height = actual_initial_size
        command = _launch_command(manifest, environment=env, graphics_profile=graphics_profile)
        if open_file:
            command.append(open_file)
        cwd = _working_directory(manifest, working_directory)
    except Exception as error:
        terminate_pid(xvfb_proc.pid)
        shutil.rmtree(runtime_dir, ignore_errors=True)
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": f"Could not prepare {manifest.title}: {error}",
            "error_code": "environment-error",
        }

    background = _desktop_background(manifest, appearance, desktop_background)
    background_applied = set_root_background(display, background, env=env)
    wm_proc, wm_diagnostics = _start_window_manager(
        display,
        env,
        Path(logs["window_manager"]),
        runtime_dir=runtime_dir,
        executable=str(checked.get("window_manager") or ""),
        xprop=str(checked.get("xprop") or ""),
        wmctrl=str(checked.get("wmctrl") or ""),
    )
    if not wm_proc:
        terminate_pid(xvfb_proc.pid)
        shutil.rmtree(runtime_dir, ignore_errors=True)
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": "The session window manager did not publish a verified EWMH desktop",
            "error_code": "window-manager-unavailable",
            "window_manager": wm_diagnostics,
            "log": tail_text(Path(logs["window_manager"])),
        }
    background_applied = set_root_background(display, background, env=env) or background_applied
    baseline_window_ids = tuple(str(item.get("id") or "") for item in visible_windows(display, env=env))
    supervisor_state_path = runtime_dir / "supervisor.json"
    supervisor_command = [
        sys.executable,
        "-I", "-S", str(Path(__file__).with_name("app_supervisor.py")),
        "--state",
        str(supervisor_state_path),
        "--session-id",
        session_id,
        "--cwd",
        str(cwd),
        "--",
        *command,
    ]
    try:
        supervisor_proc = spawn_logged(supervisor_command, Path(logs["app"]), env=env, cwd=cwd)
    except Exception as error:
        for pid in (getattr(wm_proc, "pid", None), xvfb_proc.pid):
            terminate_pid(pid)
        shutil.rmtree(runtime_dir, ignore_errors=True)
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": f"Could not start {manifest.title} supervisor: {error}",
        }
    background_applied = set_root_background(display, background, env=env) or background_applied
    try:
        grace = float(manifest.metadata.get("startup_grace_seconds", 1.0))
    except Exception:
        grace = 1.0
    supervisor_snapshot = _wait_for_supervisor(
        supervisor_state_path, supervisor_proc.pid, timeout=max(3.0, min(20.0, grace + 3.0))
    )
    if not pid_alive(supervisor_proc.pid):
        for pid in (getattr(wm_proc, "pid", None), xvfb_proc.pid):
            terminate_pid(pid)
        shutil.rmtree(runtime_dir, ignore_errors=True)
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": f"{manifest.title} supervisor exited during startup",
            "log": tail_text(Path(logs["app"])),
        }
    time.sleep(max(0.2, min(20.0, grace)))

    placement = _prepare_application_window(
        manifest,
        display,
        width=width,
        height=height,
        env=env,
        app_pid=supervisor_proc.pid,
        session_id=session_id,
        baseline_window_ids=baseline_window_ids,
    )
    width = int(placement["width"])
    height = int(placement["height"])
    resize_attempts = int(placement["attempts"])
    window_geometry = placement["geometry"]
    window_classes = tuple(placement["window_classes"])
    window_title_pattern = str(placement["title_pattern"])
    window_policy = str(placement["policy"])
    resize_method = str(placement["method"])
    matched_window = placement["window"]
    focus_result = activate_window_verified(
        display,
        str((matched_window or {}).get("id") or ""),
        env=env,
        wmctrl=str(checked.get("wmctrl") or ""),
        xdotool=str(checked.get("xdotool") or ""),
    ) if matched_window else {"verified": False, "stage": "no-application-window"}
    background_applied = set_root_background(display, background, env=env) or background_applied

    capture_mode = str(manifest.metadata.get("capture_mode") or os.environ.get("JUPYTER_WORKDECK_X11VNC_CAPTURE") or "auto").strip().lower()
    capture_mode_requested = capture_mode
    if capture_mode == "auto":
        # All applications start on the efficient XDamage path. A real loopback
        # VNC frame probe below can switch this one session to polling.
        capture_mode = "damage"
        capture_mode_reason = "adaptive capture starts with XDamage"
    else:
        capture_mode_reason = "explicit manifest or environment override"
    vnc_command = viewer_command(str(checked["x11vnc"]), display, vnc_socket)
    # XDamage is substantially more efficient for ordinary Qt/Tk/X11 windows.
    # Sites can opt into full polling for OpenGL applications that do not emit
    # usable damage events.
    if capture_mode in {"poll", "noxdamage", "full-poll"}:
        vnc_command.append("-noxdamage")
        capture_mode = "poll"
    else:
        capture_mode = "damage"
    vnc_proc = spawn_logged(vnc_command, Path(logs["vnc"]), env=env)
    if not viewer_ready(vnc_socket, vnc_proc):
        for pid in (supervisor_proc.pid, vnc_proc.pid, getattr(wm_proc, "pid", None), xvfb_proc.pid):
            terminate_pid(pid)
        shutil.rmtree(runtime_dir, ignore_errors=True)
        return {
            "ok": False,
            "running": False,
            "state": "error",
            "app_id": manifest.app_id,
            "message": "x11vnc did not become ready",
            "log": tail_text(Path(logs["vnc"])),
        }
    capture_adaptation: dict[str, object] = {
        "requested": capture_mode_requested,
        "selected": capture_mode,
        "switched": False,
        "probe": "not-run",
    }
    if capture_mode_requested == "auto":
        capture_probe = _probe_xdamage_updates(
            vnc_socket,
            width=width,
            height=height,
            target=matched_window,
            wmctrl=str(checked.get("wmctrl") or ""),
            env=env,
        )
        capture_adaptation["probe"] = capture_probe
        probe_was_possible = bool(matched_window and checked.get("wmctrl"))
        if capture_probe.get("operational"):
            capture_mode_reason = "XDamage retained after a verified incremental framebuffer update"
        elif probe_was_possible:
            terminate_pid(vnc_proc.pid)
            Path(vnc_socket).unlink(missing_ok=True)
            polling_command = [*vnc_command, "-noxdamage"]
            vnc_proc = spawn_logged(polling_command, Path(logs["vnc"]), env=env)
            if not viewer_ready(vnc_socket, vnc_proc):
                for pid in (supervisor_proc.pid, vnc_proc.pid, getattr(wm_proc, "pid", None), xvfb_proc.pid):
                    terminate_pid(pid)
                shutil.rmtree(runtime_dir, ignore_errors=True)
                return {
                    "ok": False,
                    "running": False,
                    "state": "error",
                    "app_id": manifest.app_id,
                    "message": "x11vnc polling fallback did not become ready",
                    "log": tail_text(Path(logs["vnc"])),
                }
            capture_mode = "poll"
            capture_mode_reason = "XDamage frame verification failed; switched this session to polling"
            capture_adaptation.update({"selected": "poll", "switched": True})
        else:
            capture_mode_reason = "XDamage retained; frame verification requires a managed window and wmctrl"

    web_proc = None
    if selected == "local":
        assert web_port is not None
        novnc_page = "vnc_lite.html" if (Path(str(checked["novnc"])) / "vnc_lite.html").exists() else "vnc.html"
        web_proc = spawn_logged(
            [str(checked["websockify"]), "--web", str(checked["novnc"]), "--unix-target", vnc_socket, f"127.0.0.1:{web_port}"],
            Path(logs["websockify"]),
        )
        if not wait_for_port("127.0.0.1", int(web_port), timeout=8.0):
            for pid in (supervisor_proc.pid, vnc_proc.pid, web_proc.pid, getattr(wm_proc, "pid", None), xvfb_proc.pid):
                terminate_pid(pid)
            shutil.rmtree(runtime_dir, ignore_errors=True)
            return {
                "ok": False,
                "running": False,
                "state": "error",
                "app_id": manifest.app_id,
                "message": "websockify/noVNC did not become ready",
                "log": tail_text(Path(logs["websockify"])),
            }
        viewer_url = local_novnc_url(int(web_port), novnc_page)
        viewer_url_mode = "direct-localhost"
    else:
        viewer_url = ""
        viewer_url_mode = "workdeck-jupyter"

    state = {
        "schema_version": STATE_SCHEMA_VERSION,
        "session_id": session_id,
        "app_id": manifest.app_id,
        "app": manifest.to_dict(),
        "state": "running",
        "running": True,
        "mode": selected,
        "mode_reason": checked.get("mode_reason", ""),
        "width": width,
        "height": height,
        "requested_width": requested_width,
        "requested_height": requested_height,
        "dynamic_resize_available": dynamic_resize_available,
        "display_resized_at_start": display_resized_at_start,
        "capture_mode": capture_mode,
        "capture_mode_requested": capture_mode_requested,
        "capture_mode_reason": capture_mode_reason,
        "capture_adaptation": capture_adaptation,
        "display": display,
        "display_number": display_number,
        "vnc_socket": vnc_socket,
        "web_port": web_port,
        "viewer_url": viewer_url,
        "viewer_url_mode": viewer_url_mode,
        "supervisor_pid": supervisor_proc.pid,
        "supervisor_state_path": str(supervisor_state_path),
        "app_pid": int(supervisor_snapshot.get("launcher_pid") or 0) or None,
        "launcher_pid": int(supervisor_snapshot.get("launcher_pid") or 0) or None,
        "application_pids": list(supervisor_snapshot.get("application_pids") or []),
        "xvfb_pid": xvfb_proc.pid,
        "vnc_pid": vnc_proc.pid,
        "websockify_pid": getattr(web_proc, "pid", None),
        "wm_pid": getattr(wm_proc, "pid", None),
        "wm_executable": str(checked.get("window_manager") or ""),
        "window_manager": wm_diagnostics,
        "wm_restart_count": 0,
        "runtime_tools": dict(checked.get("tools") or {}),
        "runtime_dir": str(runtime_dir),
        "working_directory": str(cwd),
        "command_source": manifest.source,
        "modules": list(manifest.modules),
        "environment_keys": sorted(manifest.environment),
        "catalog_origin": manifest.origin,
        "manifest_path": manifest.manifest_path,
        "window_class": window_classes[0] if window_classes else "",
        "window_classes": list(window_classes),
        "window_title_pattern": window_title_pattern,
        "window_policy": window_policy,
        "baseline_window_ids": list(baseline_window_ids),
        "application_region": dict(placement.get("application_region") or {"available": False, "x": 0, "y": 0, "width": width, "height": height}),
        "view_mode": "application" if bool((placement.get("application_region") or {}).get("available")) else "desktop",
        "appearance": str(appearance or "system"),
        "desktop_background": background,
        "desktop_background_applied": bool(background_applied),
        "compatibility_profile": str(manifest.metadata.get("compatibility_profile") or Path(manifest.command[0]).name.lower()),
        "graphics_profile_requested": graphics_profile_requested,
        "graphics_profile": graphics_profile,
        "graphics_profile_reason": graphics_profile_reason,
        "graphics": graphics_probe,
        "logs": logs,
        "started_at": time.time(),
        "owner_user": str(owner_user or ""),
        "last_resize": {
            "requested": {"width": requested_width, "height": requested_height},
            "framebuffer": {"width": width, "height": height, "success": True},
            "application_window": {
                "width": int(window_geometry[0]) if window_geometry else 0,
                "height": int(window_geometry[1]) if window_geometry else 0,
                "success": bool(window_geometry and placement["contained"]),
                "matched": bool(window_geometry),
                "attempts": resize_attempts,
                "method": resize_method,
                "window_class": window_classes[0] if window_classes else "",
                "window_classes": list(window_classes),
                "window_title_pattern": window_title_pattern,
                "matched_window": matched_window or {},
                "fitted": bool(placement["contained"]),
                "contained": bool(placement["contained"]),
                "centered": bool(placement["centered"]),
                "framebuffer_resized": bool(placement["framebuffer_resized"]),
                "framebuffer_expanded": bool(placement["framebuffer_expanded"]),
                "framebuffer_shrunk": bool(placement["framebuffer_shrunk"]),
                "match_confidence": str((matched_window or {}).get("match_confidence") or ""),
                "match_reason": str((matched_window or {}).get("match_reason") or ""),
                "policy": window_policy,
                "focus": focus_result,
            },
            "dependencies": {
                "xrandr": bool(checked.get("xrandr")),
                "xdotool": bool(checked.get("xdotool")),
                "xprop": bool(checked.get("xprop")),
                "wmctrl": bool(checked.get("wmctrl")),
                "window_manager": bool(wm_proc),
                "xsetroot": bool(shutil.which("xsetroot")),
                "desktop_background_applied": bool(background_applied),
            },
        },
    }
    state["processes"] = _capture_processes(state)
    _save_state(state)
    # Include viewer readiness in the same format as status requests.
    return _launch_status_payload(state, manifest.title)


def _launch_status_payload(state: dict[str, Any], title: str) -> dict[str, Any]:
    """Return a canonical post-launch state including viewer readiness."""
    refreshed = _refresh_state(state)
    out = _status_payload(refreshed)
    out["message"] = (
        f"Started {title}"
        if out.get("viewer_available")
        else f"Started {title}; the viewer is still starting"
    )
    return out


def resize_app_session(session_id: str, width: int, height: int, owner_user: str | None = None) -> dict[str, Any]:
    """Explicitly resize only the remote desktop, never the native app window."""
    state = _live_state(session_id)
    if not state:
        return app_session_status(session_id)
    _authorize_owner(state, owner_user)
    width, height = clamp_framebuffer_size(
        width,
        height,
        default_width=int(state.get("width") or DEFAULT_WIDTH),
        default_height=int(state.get("height") or DEFAULT_HEIGHT),
    )
    display_value = str(state.get("display") or "")
    env = _runtime_env(
        display_value,
        session_id,
        graphics_profile=str(state.get("graphics_profile") or "auto"),
    )
    display_resized = resize_display(display_value, width, height, env=env)
    actual = current_display_size(display_value, env=env)
    actual_width, actual_height = actual or (int(state.get("width") or width), int(state.get("height") or height))
    state["requested_width"] = width
    state["requested_height"] = height
    state["width"] = int(actual_width)
    state["height"] = int(actual_height)
    state["last_resize"] = {
        "requested": {"width": width, "height": height},
        "framebuffer": {
            "width": int(actual_width),
            "height": int(actual_height),
            "success": bool(actual == (width, height)),
        },
        "application_window": {
            **dict((state.get("last_resize") or {}).get("application_window") or {}),
            "method": "viewer-region-no-native-resize",
            "native_window_changed": False,
        },
        "dependencies": dict((state.get("last_resize") or {}).get("dependencies") or {}),
    }
    _refresh_application_region(state, tuple(int(value) for value in state.get("application_pids") or []))
    _save_state(state)
    out = _status_payload(_refresh_state(state))
    out["display_resized"] = display_resized
    out["window_resized"] = False
    out["remote_resized"] = bool(display_resized)
    out["message"] = (
        f"Remote desktop resized to {actual_width}×{actual_height}; the native application window was not changed"
        if display_resized
        else "Remote desktop resize was not applied"
    )
    return out

def stop_app_session(session_id: str, owner_user: str | None = None) -> dict[str, Any]:
    state = _live_state(session_id)
    if not state:
        return {
            "ok": True,
            "running": False,
            "state": "stopped",
            "session_id": session_id,
            "message": "Application session is already stopped",
        }
    _authorize_owner(state, owner_user)
    state["state"] = "stopping"
    state["running"] = True
    _save_state(state)
    cleanup = _cleanup_runtime(state, terminate=True)
    if not cleanup["complete"]:
        return {
            "ok": False,
            "running": True,
            "state": "cleanup-failed",
            "session_id": session_id,
            "app_id": state.get("app_id", ""),
            "remaining_processes": cleanup["remaining_processes"],
            "message": "Application cleanup is incomplete; retry Stop or inspect diagnostics.",
            "error_code": "cleanup-failed",
        }
    return {
        "ok": True,
        "running": False,
        "state": "stopped",
        "session_id": session_id,
        "app_id": state.get("app_id", ""),
        "message": "Application session stopped",
    }


def restart_app_session(session_id: str, *, width: int = 0, height: int = 0, owner_user: str | None = None) -> dict[str, Any]:
    state = _live_state(session_id)
    if not state:
        return app_session_status(session_id)
    _authorize_owner(state, owner_user)
    app_id = str(state.get("app_id") or "")
    mode = str(state.get("mode") or "auto")
    target_width = int(width or state.get("width") or DEFAULT_WIDTH)
    target_height = int(height or state.get("height") or DEFAULT_HEIGHT)
    app_metadata = dict((state.get("app") or {}).get("metadata") or {})
    working_directory = str(state.get("working_directory") or "") if app_metadata.get("allow_working_directory") else ""
    appearance = str(state.get("appearance") or "system")
    desktop_background = str(state.get("desktop_background") or "")
    stopped = stop_app_session(session_id, owner_user=owner_user)
    if stopped.get("running") or not stopped.get("ok", False):
        return {
            **stopped,
            "message": "Application restart was cancelled because the existing session could not be stopped safely.",
            "error_code": "restart-stop-failed",
        }
    return launch_app_session(
        app_id,
        mode=mode,
        width=target_width,
        height=target_height,
        working_directory=working_directory,
        owner_user=str(owner_user or state.get("owner_user") or ""),
        appearance=appearance,
        desktop_background=desktop_background,
    )



def _object_list(value: object) -> list[object]:
    return list(value) if isinstance(value, (list, tuple, set)) else []


def app_session_windows(session_id: str, owner_user: str | None = None) -> dict[str, Any]:
    """Return a safe X11 window inventory for one managed Apps session."""
    state = _live_state(session_id)
    if not state:
        return {
            "ok": False,
            "session_id": session_id,
            "message": "Application session state was not found",
            "windows": [],
        }
    _authorize_owner(state, owner_user)
    display = str(state.get("display") or "")
    process_ids = {int(value) for value in state.get("application_pids") or []}
    process_ids.update(_session_marker_pids(session_id))
    process_ids.discard(int(state.get("supervisor_pid") or 0))
    windows = visible_windows(display, env=managed_display_env(display))
    role_by_id = {
        str(item.get("id") or ""): str(item.get("role") or "auxiliary")
        for item in (state.get("application_region") or {}).get("windows", [])
        if isinstance(item, dict)
    }
    safe_windows = [
        {
            "id": str(item.get("id") or ""),
            "pid": int(str(item.get("pid") or 0)),
            "managed_process": int(str(item.get("pid") or 0)) in process_ids,
            "class": str(item.get("class") or ""),
            "title": str(item.get("title") or ""),
            "x": int(str(item.get("x") or 0)),
            "y": int(str(item.get("y") or 0)),
            "width": int(str(item.get("width") or 0)),
            "height": int(str(item.get("height") or 0)),
            "window_types": _object_list(item.get("window_types")),
            "transient_for": str(item.get("transient_for") or ""),
            "registry": str(item.get("registry") or item.get("pid_source") or ""),
            "role": role_by_id.get(str(item.get("id") or ""), "unrelated"),
        }
        for item in windows
    ]
    return {
        "ok": True,
        "session_id": session_id,
        "display": display,
        "application_process_ids": sorted(process_ids),
        "windows": safe_windows,
    }

def app_session_diagnostics(session_id: str, owner_user: str | None = None) -> dict[str, Any]:
    state = _live_state(session_id)
    if not state:
        return {
            "ok": False,
            "session_id": session_id,
            "message": "Application session state was not found",
            "logs": {},
        }
    _authorize_owner(state, owner_user)
    logs: dict[str, Any] = {}
    for name, value in dict(state.get("logs") or {}).items():
        logs[name] = {"path": str(value or ""), "tail": tail_text(Path(value)) if value else ""}
    display = str(state.get("display") or "")
    runtime_env = _runtime_env(
        display,
        session_id,
        Path(str(state.get("runtime_dir") or "")),
        graphics_profile=str(state.get("graphics_profile") or "host"),
    )
    tool_probes = probe_x11_tools(
        display,
        env=runtime_env,
        tools=dict(state.get("runtime_tools") or {}),
    ) if display else {}
    manager = window_manager_status(
        display,
        env=runtime_env,
        xprop=str((state.get("runtime_tools") or {}).get("xprop", {}).get("path") or ""),
        wmctrl=str((state.get("runtime_tools") or {}).get("wmctrl", {}).get("path") or ""),
    ) if display else dict(state.get("window_manager") or {})
    return {
        "ok": True,
        "session_id": session_id,
        "running": _state_running(state),
        "state": state,
        "runtime": {
            **execution_context(),
            "display": display,
            "tools": dict(state.get("runtime_tools") or {}),
            "tool_probes": tool_probes,
            "window_manager": manager,
            "graphics": dict(state.get("graphics") or {}),
            "graphics_profile_requested": str(state.get("graphics_profile_requested") or "auto"),
            "graphics_profile_resolved": str(state.get("graphics_profile") or "host"),
            "graphics_profile_reason": str(state.get("graphics_profile_reason") or ""),
        },
        "logs": logs,
    }


__all__ = [
    "LOGS_DIR",
    "SESSIONS_DIR",
    "STATE_DIR",
    "STATE_SCHEMA_VERSION",
    "_launch_command",
    "app_session_diagnostics",
    "app_session_status",
    "app_session_windows",
    "apps_asset_root",
    "check_app_runtime",
    "launch_app_session",
    "list_app_sessions",
    "resize_app_session",
    "restart_app_session",
    "session_limit",
    "stop_app_session",
]
