from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from .environment import merged_environment
from .process import run_quiet
from .x11_registry import set_root_background_x11, visible_windows_x11, x11_display_size


def clamp_framebuffer_size(
    width: int | None,
    height: int | None,
    *,
    default_width: int = 1280,
    default_height: int = 800,
    minimum_width: int = 320,
    minimum_height: int = 220,
    maximum_width: int = 3840,
    maximum_height: int = 2160,
    width_multiple: int = 4,
    height_multiple: int = 2,
) -> tuple[int, int]:
    try:
        resolved_width = int(width or default_width)
    except Exception:
        resolved_width = int(default_width)
    try:
        resolved_height = int(height or default_height)
    except Exception:
        resolved_height = int(default_height)
    resolved_width = max(minimum_width, min(maximum_width, resolved_width))
    resolved_height = max(minimum_height, min(maximum_height, resolved_height))
    if width_multiple > 1:
        resolved_width -= resolved_width % width_multiple
    if height_multiple > 1:
        resolved_height -= resolved_height % height_multiple
    return max(minimum_width, resolved_width), max(minimum_height, resolved_height)


def free_display(configured: str | None = None) -> tuple[int, str]:
    value = str(configured or "").strip()
    if value:
        if not value.startswith(":"):
            value = ":" + value
        try:
            return int(value.lstrip(":").split(".", 1)[0]), value
        except Exception:
            return 90, value
    for number in range(90, 190):
        socket_path = Path(f"/tmp/.X11-unix/X{number}")  # nosec B108
        lock_path = Path(f"/tmp/.X{number}-lock")  # nosec B108
        if not socket_path.exists() and not lock_path.exists():
            return number, f":{number}"
    number = 200 + (os.getpid() % 200)
    return number, f":{number}"


def managed_display_env(
    display: str,
    *,
    base: dict[str, str] | None = None,
    updates: dict[str, str] | None = None,
    remove: tuple[str, ...] = (
        "WAYLAND_DISPLAY",
        "DBUS_SESSION_BUS_ADDRESS",
        "SESSION_MANAGER",
        "XAUTHORITY",
        "JUPYTER_TOKEN", "JUPYTER_TOKEN_FILE", "JUPYTERHUB_API_TOKEN",
        "JUPYTERHUB_CLIENT_SECRET", "JUPYTERHUB_COOKIE_SECRET",
    ),
) -> dict[str, str]:
    return merged_environment(
        base=base,
        updates={"DISPLAY": display, **dict(updates or {})},
        remove=remove,
    )


def wait_for_x(display: str, timeout: float = 8.0) -> bool:
    try:
        number = int(str(display).lstrip(":").split(".", 1)[0])
    except Exception:
        return False
    socket_path = Path(f"/tmp/.X11-unix/X{number}")  # nosec B108
    deadline = time.time() + float(timeout)
    while time.time() < deadline:
        if socket_path.exists():
            return True
        time.sleep(0.15)
    return False


def current_display_size(display: str, *, env: dict[str, str] | None = None) -> tuple[int, int] | None:
    """Return actual framebuffer dimensions, using Xlib when xrandr is absent."""
    if not display:
        return None
    xrandr = shutil.which("xrandr")
    if xrandr:
        try:
            result = subprocess.run(
                [xrandr, "--current"],
                env=env or managed_display_env(display),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2,
                check=False,
            )
            for line in result.stdout.splitlines():
                if " current " not in line:
                    continue
                current = line.split(" current ", 1)[1].split(",", 1)[0]
                width_text, height_text = current.split(" x ", 1)
                return int(width_text.strip()), int(height_text.strip())
        except Exception:
            pass
    return x11_display_size(display)


def resize_display(display: str, width: int, height: int, *, env: dict[str, str] | None = None) -> bool:
    xrandr = shutil.which("xrandr")
    if not xrandr or not display:
        return False
    runtime_env = env or managed_display_env(display)
    if run_quiet([xrandr, "--fb", f"{width}x{height}"], env=runtime_env):
        return True
    return run_quiet([xrandr, "-s", f"{width}x{height}"], env=runtime_env)



def _window_geometry_details(display: str, window_id: str, *, env: dict[str, str] | None = None) -> dict[str, int] | None:
    xdotool = shutil.which("xdotool")
    if not xdotool or not display or not str(window_id).isdigit():
        return None
    runtime_env = env or managed_display_env(display)
    try:
        result = subprocess.run(
            [xdotool, "getwindowgeometry", "--shell", str(window_id)],
            env=runtime_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            check=False,
        )
        values: dict[str, int] = {}
        for line in result.stdout.splitlines():
            key, separator, value = line.partition("=")
            if separator and key in {"X", "Y", "WIDTH", "HEIGHT", "SCREEN"}:
                try:
                    values[key] = int(value.strip())
                except ValueError:
                    continue
        if values.get("WIDTH") and values.get("HEIGHT"):
            return values
    except Exception:
        return None
    return None


def _window_geometry(display: str, window_id: str, *, env: dict[str, str] | None = None) -> tuple[int, int] | None:
    values = _window_geometry_details(display, window_id, env=env)
    if not values:
        return None
    return int(values["WIDTH"]), int(values["HEIGHT"])


def _xprop_value(
    display: str,
    window_id: str,
    property_name: str,
    *,
    env: dict[str, str] | None = None,
) -> str:
    xprop = shutil.which("xprop")
    if not xprop or not display or not str(window_id):
        return ""
    try:
        result = subprocess.run(
            [xprop, "-id", str(window_id), property_name],
            env=env or managed_display_env(display),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            check=False,
        )
    except Exception:
        return ""
    line = result.stdout.strip()
    _name, separator, value = line.partition("=")
    if separator:
        return value.strip()
    _name, separator, value = line.partition(":")
    return value.strip() if separator else ""


def _xprop_window_pid(
    display: str,
    window_id: str,
    *,
    env: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Resolve an X11 client PID when xdotool cannot provide one.

    Tk, Conda wrappers, and some reparented scientific applications omit the PID
    from xdotool output while still exposing ``_NET_WM_PID`` either on the
    visible window or its ``WM_CLIENT_LEADER``.
    """
    runtime_env = env or managed_display_env(display)
    direct = _xprop_value(display, window_id, "_NET_WM_PID", env=runtime_env)
    match = re.search(r"(?:^|\s)(\d+)(?:\s|$)", direct)
    if match:
        return int(match.group(1)), "xprop-net-wm-pid"
    leader = _xprop_value(display, window_id, "WM_CLIENT_LEADER", env=runtime_env)
    leader_match = re.search(r"0x[0-9a-fA-F]+", leader)
    if leader_match:
        leader_id = str(int(leader_match.group(0), 16))
        inherited = _xprop_value(display, leader_id, "_NET_WM_PID", env=runtime_env)
        inherited_match = re.search(r"(?:^|\s)(\d+)(?:\s|$)", inherited)
        if inherited_match:
            return int(inherited_match.group(1)), "xprop-client-leader"
    return 0, "unavailable"


def window_geometry_by_class(
    display: str,
    window_class: str,
    *,
    env: dict[str, str] | None = None,
) -> tuple[int, int] | None:
    xdotool = shutil.which("xdotool")
    if not xdotool or not display or not window_class:
        return None
    runtime_env = env or managed_display_env(display)
    try:
        result = subprocess.run(
            [xdotool, "search", "--onlyvisible", "--class", window_class],
            env=runtime_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            check=False,
        )
        candidates = [
            geometry
            for window_id in result.stdout.splitlines()
            if (geometry := _window_geometry(display, window_id.strip(), env=runtime_env))
        ]
    except Exception:
        return None
    return max(candidates, key=lambda item: item[0] * item[1]) if candidates else None


def visible_window_geometry(display: str, *, env: dict[str, str] | None = None) -> tuple[int, int] | None:
    xdotool = shutil.which("xdotool")
    if not xdotool or not display:
        return None
    runtime_env = env or managed_display_env(display)
    try:
        result = subprocess.run(
            [xdotool, "search", "--onlyvisible", "--name", "."],
            env=runtime_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            check=False,
        )
        candidates = [
            geometry
            for window_id in result.stdout.splitlines()
            if (geometry := _window_geometry(display, window_id.strip(), env=runtime_env))
        ]
    except Exception:
        return None
    return max(candidates, key=lambda item: item[0] * item[1]) if candidates else None

def resize_windows_by_class(
    display: str,
    window_class: str,
    width: int,
    height: int,
    *,
    env: dict[str, str] | None = None,
) -> bool:
    xdotool = shutil.which("xdotool")
    if not xdotool or not display:
        return False
    runtime_env = env or managed_display_env(display)
    try:
        result = subprocess.run(
            [xdotool, "search", "--onlyvisible", "--class", window_class],
            env=runtime_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            check=False,
        )
        window_ids = [line.strip() for line in result.stdout.splitlines() if line.strip().isdigit()]
    except Exception:
        return False
    changed = False
    for window_id in window_ids:
        moved = run_quiet([xdotool, "windowmove", window_id, "0", "0"], env=runtime_env)
        resized = run_quiet(
            [xdotool, "windowsize", window_id, str(width), str(height)],
            env=runtime_env,
        )
        changed = changed or moved or resized
    return changed


def resize_visible_windows(
    display: str,
    width: int,
    height: int,
    *,
    env: dict[str, str] | None = None,
) -> bool:
    """Move and resize all visible managed-display windows when xdotool exists."""
    xdotool = shutil.which("xdotool")
    if not xdotool or not display:
        return False
    runtime_env = env or managed_display_env(display)
    try:
        result = subprocess.run(
            [xdotool, "search", "--onlyvisible", "--name", "."],
            env=runtime_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            check=False,
        )
        window_ids = [line.strip() for line in result.stdout.splitlines() if line.strip().isdigit()]
    except Exception:
        return False
    changed = False
    for window_id in window_ids:
        moved = run_quiet([xdotool, "windowmove", window_id, "0", "0"], env=runtime_env)
        resized = run_quiet(
            [xdotool, "windowsize", window_id, str(width), str(height)],
            env=runtime_env,
        )
        changed = changed or moved or resized
    return changed


def visible_windows(display: str, *, env: dict[str, str] | None = None) -> list[dict[str, object]]:
    """Return visible X11 windows with title, class, ownership, and geometry.

    The result is deliberately diagnostic-friendly and contains no process
    environment or command-line secrets. PID lookup uses xdotool first and
    safely falls back to xprop for reparented Tk/Qt/OpenGL applications.
    """
    if not display:
        return []
    native = visible_windows_x11(display)
    if native:
        return native
    xdotool = shutil.which("xdotool")
    if not xdotool:
        return []
    runtime_env = env or managed_display_env(display)
    try:
        result = subprocess.run(
            [xdotool, "search", "--onlyvisible", "--name", "."],
            env=runtime_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
            check=False,
        )
    except Exception:
        return []
    windows: list[dict[str, object]] = []
    for raw_id in result.stdout.splitlines():
        window_id = raw_id.strip()
        if not window_id.isdigit():
            continue
        details = _window_geometry_details(display, window_id, env=runtime_env)
        if not details:
            continue

        def read(command: str) -> str:
            try:
                value = subprocess.run(
                    [xdotool, command, window_id],
                    env=runtime_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=2,
                    check=False,
                )
                return value.stdout.strip()
            except Exception:
                return ""

        pid_text = read("getwindowpid")
        pid = int(pid_text) if pid_text.isdigit() else 0
        pid_source = "xdotool" if pid else "unavailable"
        if not pid:
            pid, pid_source = _xprop_window_pid(display, window_id, env=runtime_env)
        windows.append({
            "id": window_id,
            "title": read("getwindowname"),
            "class": read("getwindowclassname"),
            "pid": pid,
            "pid_source": pid_source,
            "x": int(details.get("X", 0)),
            "y": int(details.get("Y", 0)),
            "width": int(details["WIDTH"]),
            "height": int(details["HEIGHT"]),
        })
    return sorted(
        windows,
        key=lambda item: int(str(item["width"])) * int(str(item["height"])),
        reverse=True,
    )


def select_application_window(
    display: str,
    *,
    class_candidates: tuple[str, ...] = (),
    title_pattern: str = "",
    process_ids: tuple[int, ...] = (),
    baseline_window_ids: tuple[str, ...] = (),
    allow_new_hint_match: bool = False,
    env: dict[str, str] | None = None,
) -> dict[str, object] | None:
    """Return the safest matching top-level application window.

    A dynamically refreshed managed process identity is the highest-confidence
    signal. On a dedicated Workdeck display, a unique *new* window with a strong
    class/title match is accepted at medium confidence when PID metadata is
    missing or obscured by Conda/Tk reparenting. Pre-existing windows are never
    selected through this fallback.
    """
    windows = visible_windows(display, env=env)
    if not windows:
        return None
    normalized_classes = tuple(
        value.strip().lower() for value in class_candidates if value and value.strip()
    )
    title_key = str(title_pattern or "").strip().lower()
    allowed_pids = {int(value) for value in process_ids if int(value or 0) > 0}
    baseline = {str(value) for value in baseline_window_ids if str(value)}

    def annotate(item: dict[str, object]) -> dict[str, object]:
        candidate = dict(item)
        cls = str(candidate.get("class") or "").strip().lower()
        title = str(candidate.get("title") or "").strip().lower()
        pid = _object_int(candidate.get("pid"))
        class_match = bool(normalized_classes and any(value in cls for value in normalized_classes))
        title_match = bool(title_key and title_key in title)
        candidate.update({
            "managed_process": bool(pid and pid in allowed_pids),
            "new_window": str(candidate.get("id") or "") not in baseline,
            "class_match": class_match,
            "title_match": title_match,
        })
        return candidate

    candidates = [annotate(item) for item in windows]

    def score(item: dict[str, object]) -> tuple[int, int, int]:
        identity_score = 0
        if item.get("managed_process"):
            identity_score += 100
        if item.get("class_match"):
            identity_score += 12
        if item.get("title_match"):
            identity_score += 6
        if item.get("new_window"):
            identity_score += 2
        area = _object_int(item.get("width")) * _object_int(item.get("height"))
        return identity_score, int(bool(item.get("managed_process"))), area

    managed = [item for item in candidates if item.get("managed_process")]
    if managed:
        selected = dict(max(managed, key=score))
        selected["match_confidence"] = "high"
        selected["match_reason"] = "managed-process"
        return selected

    if allowed_pids and not allow_new_hint_match:
        return None

    hinted = [
        item
        for item in candidates
        if (item.get("class_match") or item.get("title_match"))
        and (not allowed_pids or (allow_new_hint_match and item.get("new_window")))
    ]
    if not hinted:
        return None
    ranked = sorted(hinted, key=score, reverse=True)
    selected = dict(ranked[0])
    selected["match_confidence"] = "medium" if allowed_pids else "hint-only"
    selected["match_reason"] = "new-window-class-title" if allowed_pids else "class-title"
    return selected


def _object_int(value: object, default: int = 0) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return int(default)


def window_contained(window: dict[str, object] | None, width: int, height: int, *, margin: int = 0) -> bool:
    if not window:
        return False
    try:
        x = _object_int(window.get("x"))
        y = _object_int(window.get("y"))
        window_width = _object_int(window.get("width"))
        window_height = _object_int(window.get("height"))
    except Exception:
        return False
    return (
        window_width > 0
        and window_height > 0
        and x >= margin
        and y >= margin
        and x + window_width <= int(width) - margin
        and y + window_height <= int(height) - margin
    )


def fit_application_window(
    display: str,
    width: int,
    height: int,
    *,
    class_candidates: tuple[str, ...] = (),
    title_pattern: str = "",
    maximize: bool = False,
    center_only: bool = False,
    center_fallback: bool = False,
    process_ids: tuple[int, ...] = (),
    baseline_window_ids: tuple[str, ...] = (),
    allow_new_hint_match: bool = False,
    env: dict[str, str] | None = None,
) -> tuple[bool, tuple[int, int] | None, dict[str, object] | None, str]:
    """Maximize once or center a verified application window.

    Workdeck no longer forces native scientific applications to the exact
    framebuffer dimensions. The framebuffer is adapted separately and the
    viewer scales the complete remote desktop.
    """
    xdotool = shutil.which("xdotool")
    if not xdotool or not display:
        return False, None, None, "xdotool-unavailable"
    runtime_env = env or managed_display_env(display)
    target = select_application_window(
        display,
        class_candidates=class_candidates,
        title_pattern=title_pattern,
        process_ids=process_ids,
        baseline_window_ids=baseline_window_ids,
        allow_new_hint_match=allow_new_hint_match,
        env=runtime_env,
    )
    if not target:
        return False, None, None, "no-verified-application-window"
    window_id = str(target["id"])

    def refresh() -> tuple[tuple[int, int] | None, dict[str, object]]:
        details = _window_geometry_details(display, window_id, env=runtime_env) or {}
        updated = dict(target)
        if details:
            updated.update({
                "x": _object_int(details.get("X", updated.get("x", 0))),
                "y": _object_int(details.get("Y", updated.get("y", 0))),
                "width": _object_int(details.get("WIDTH", updated.get("width", 0))),
                "height": _object_int(details.get("HEIGHT", updated.get("height", 0))),
            })
            geometry = (_object_int(updated["width"]), _object_int(updated["height"]))
            return geometry, updated
        # Keep the public helper compatible with older diagnostics/tests that
        # only expose size, while retaining the safest known position.
        geometry = _window_geometry(display, window_id, env=runtime_env)
        if geometry:
            updated["width"], updated["height"] = geometry
            updated.setdefault("x", 0)
            updated.setdefault("y", 0)
            return geometry, updated
        return None, updated

    changed = False
    method = "preserve"
    if maximize and shutil.which("wmctrl"):
        wmctrl = str(shutil.which("wmctrl"))
        hex_id = f"0x{int(window_id):x}"
        changed = run_quiet(
            [wmctrl, "-i", "-r", hex_id, "-b", "add,maximized_vert,maximized_horz"],
            env=runtime_env,
        )
        method = "wmctrl-maximize-once" if changed else "wmctrl-maximize-failed"
        time.sleep(0.15)

    geometry, updated = refresh()
    if not geometry:
        return changed, None, updated, method

    approximately_maximized = bool(
        geometry
        and geometry[0] >= int(width) * 0.9
        and geometry[1] >= int(height) * 0.85
    )
    updated["maximized"] = approximately_maximized
    should_center = (
        center_only
        or not maximize
        or not changed
        or (center_fallback and not approximately_maximized)
    )
    if should_center:
        app_width, app_height = geometry
        x = max(0, (int(width) - app_width) // 2)
        y = max(0, (int(height) - app_height) // 2)
        moved = run_quiet([xdotool, "windowmove", window_id, str(x), str(y)], env=runtime_env)
        changed = changed or moved
        method = f"{method}+center" if method != "preserve" else "center"
        time.sleep(0.1)
        geometry, updated = refresh()
        updated["centered"] = bool(moved)

    updated["contained"] = window_contained(updated, width, height)
    updated["fitted"] = bool(updated["contained"])
    return changed, geometry, updated, method


def set_root_background(display: str, color: str, *, env: dict[str, str] | None = None) -> bool:
    """Set a validated solid root background using Xlib or xsetroot."""
    value = str(color or "").strip()
    if not display or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        return False
    if set_root_background_x11(display, value):
        return True
    xsetroot = shutil.which("xsetroot")
    if not xsetroot:
        return False
    return run_quiet([xsetroot, "-solid", value], env=env or managed_display_env(display))


__all__ = [
    "clamp_framebuffer_size",
    "current_display_size",
    "free_display",
    "fit_application_window",
    "select_application_window",
    "managed_display_env",
    "resize_display",
    "resize_visible_windows",
    "resize_windows_by_class",
    "set_root_background",
    "window_contained",
    "visible_window_geometry",
    "visible_windows",
    "window_geometry_by_class",
    "wait_for_x",
]
