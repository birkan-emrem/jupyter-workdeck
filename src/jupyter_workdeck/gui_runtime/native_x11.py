from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterable, Mapping

STANDARD_EXECUTABLE_DIRS = (
    "/usr/bin",
    "/usr/local/bin",
    "/bin",
    "/usr/X11R6/bin",
)


def executable_status(
    name: str,
    *,
    path: str | None = None,
    standard_dirs: Iterable[str] = STANDARD_EXECUTABLE_DIRS,
) -> dict[str, object]:
    """Resolve one runtime tool without silently changing the launch PATH."""

    raw = str(name or "").strip()
    visible_path = ""
    executable_on_path = ""
    try:
        executable_on_path = str(shutil.which(raw, path=path) or "")
    except Exception:
        executable_on_path = ""

    requested = Path(raw).expanduser() if raw else Path()
    if raw and requested.parent == Path("."):
        for directory in str(path if path is not None else os.environ.get("PATH") or "").split(os.pathsep):
            candidate = Path(directory or ".") / raw
            if candidate.is_file():
                visible_path = str(candidate)
                break
    if not visible_path:
        visible_path = executable_on_path

    candidates: list[tuple[Path, str]] = []
    if raw:
        if requested.is_absolute() or requested.parent != Path("."):
            candidates.append((requested, "configured-path"))
        if executable_on_path:
            candidates.append((Path(executable_on_path), "PATH"))
        if requested.parent == Path("."):
            candidates.extend((Path(directory) / raw, "standard-path") for directory in standard_dirs)

    installed_path = ""
    resolved_path = ""
    source = "unavailable"
    seen: set[str] = set()
    for candidate, candidate_source in candidates:
        text = str(candidate)
        if text in seen:
            continue
        seen.add(text)
        if candidate.is_file() and not installed_path:
            installed_path = text
        if candidate.is_file() and os.access(candidate, os.X_OK):
            resolved_path = text
            source = candidate_source
            break

    return {
        "name": raw,
        "installed": bool(installed_path or resolved_path),
        "visible": bool(visible_path),
        "executable": bool(resolved_path),
        "path": resolved_path or installed_path,
        "visible_path": visible_path,
        "source": source,
    }


def runtime_tool_inventory(
    names: Iterable[str],
    *,
    path: str | None = None,
) -> dict[str, dict[str, object]]:
    return {str(name): executable_status(str(name), path=path) for name in names}


def execution_context() -> dict[str, str]:
    return {
        "host": socket.getfqdn() or socket.gethostname(),
        "python": sys.executable,
        "path": str(os.environ.get("PATH") or ""),
    }


def _run(
    command: list[str],
    *,
    env: Mapping[str, str] | None = None,
    timeout: float = 3.0,
) -> dict[str, object]:
    started = time.monotonic()
    try:
        result = subprocess.run(
            command,
            env=dict(env) if env is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=max(0.2, float(timeout)),
            check=False,
        )
        return {
            "ok": result.returncode == 0,
            "returncode": int(result.returncode),
            "stdout": result.stdout[-4000:].strip(),
            "stderr": result.stderr[-4000:].strip(),
            "elapsed_seconds": round(time.monotonic() - started, 3),
        }
    except Exception as error:
        return {
            "ok": False,
            "returncode": None,
            "stdout": "",
            "stderr": str(error),
            "elapsed_seconds": round(time.monotonic() - started, 3),
        }


def _xlib_window_manager_status(display: str) -> dict[str, object]:
    status: dict[str, object] = {
        "display": display,
        "running": False,
        "ewmh_verified": False,
        "supporting_window": "",
        "name": "",
        "pid": 0,
        "probe": "python-xlib",
    }
    connection = None
    try:
        from Xlib import X
        from Xlib import display as xdisplay

        connection = xdisplay.Display(display)
        root = connection.screen().root
        supporting_atom = connection.intern_atom("_NET_SUPPORTING_WM_CHECK")
        root_property = root.get_full_property(supporting_atom, X.AnyPropertyType)
        root_values = list(getattr(root_property, "value", []) or [])
        if not root_values:
            status["reason"] = "ewmh-root-property-missing"
            return status
        supporting_id = int(root_values[0])
        supporting = connection.create_resource_object("window", supporting_id)
        self_property = supporting.get_full_property(supporting_atom, X.AnyPropertyType)
        self_values = list(getattr(self_property, "value", []) or [])
        self_reference = bool(self_values and int(self_values[0]) == supporting_id)
        name_property = supporting.get_full_property(connection.intern_atom("_NET_WM_NAME"), X.AnyPropertyType)
        raw_name = getattr(name_property, "value", b"") if name_property else b""
        if isinstance(raw_name, bytes):
            status["name"] = raw_name.decode("utf-8", errors="replace").rstrip("\0")
        pid_property = supporting.get_full_property(connection.intern_atom("_NET_WM_PID"), X.AnyPropertyType)
        pid_values = list(getattr(pid_property, "value", []) or [])
        status.update(
            {
                "running": True,
                "ewmh_verified": self_reference,
                "supporting_window": f"0x{supporting_id:x}",
                "self_reference": self_reference,
                "pid": int(pid_values[0]) if pid_values else 0,
                "reason": "verified" if self_reference else "supporting-window-not-self-referencing",
            }
        )
    except Exception as error:
        status.update({"reason": "python-xlib-probe-failed", "error": str(error)})
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
    return status


def window_manager_status(
    display: str,
    *,
    env: Mapping[str, str],
    xprop: str = "",
    wmctrl: str = "",
) -> dict[str, object]:
    """Verify the EWMH root/supporting-window handshake on one display."""

    xprop_path = str(xprop or executable_status("xprop", path=env.get("PATH"))["path"] or "")
    wmctrl_path = str(wmctrl or executable_status("wmctrl", path=env.get("PATH"))["path"] or "")
    status: dict[str, object] = {
        "display": str(display or ""),
        "running": False,
        "ewmh_verified": False,
        "supporting_window": "",
        "name": "",
        "pid": 0,
        "probe": "xprop",
    }
    if not display:
        status["reason"] = "missing-display"
        return status
    if not xprop_path:
        return _xlib_window_manager_status(display)

    root = _run([xprop_path, "-root", "_NET_SUPPORTING_WM_CHECK"], env=env)
    status["root_probe"] = root
    root_ids = re.findall(r"0x[0-9A-Fa-f]+", str(root.get("stdout") or ""))
    if not root.get("ok") or not root_ids:
        fallback = _xlib_window_manager_status(display)
        fallback["xprop_probe"] = root
        return fallback
    supporting = root_ids[0].lower()
    status["supporting_window"] = supporting
    details = _run(
        [xprop_path, "-id", supporting, "_NET_SUPPORTING_WM_CHECK", "_NET_WM_NAME", "_NET_WM_PID"],
        env=env,
    )
    status["supporting_probe"] = details
    detail_text = str(details.get("stdout") or "")
    supporting_ids = re.findall(r"0x[0-9A-Fa-f]+", detail_text)
    self_reference = bool(supporting_ids and supporting_ids[0].lower() == supporting)
    name_match = re.search(r"_NET_WM_NAME[^=]*=\s*(?:\"([^\"]*)\"|(.*))", detail_text)
    pid_match = re.search(r"_NET_WM_PID[^=]*=\s*(\d+)", detail_text)
    status["name"] = str((name_match.group(1) or name_match.group(2) or "").strip()) if name_match else ""
    status["pid"] = int(pid_match.group(1)) if pid_match else 0
    status["self_reference"] = self_reference

    if wmctrl_path:
        wmctrl_probe = _run([wmctrl_path, "-m"], env=env)
        status["wmctrl_probe"] = wmctrl_probe
        if not status["name"]:
            wm_name = re.search(r"^Name:\s*(.+)$", str(wmctrl_probe.get("stdout") or ""), re.MULTILINE)
            if wm_name:
                status["name"] = wm_name.group(1).strip()

    status["running"] = bool(details.get("ok"))
    status["ewmh_verified"] = bool(details.get("ok") and self_reference)
    status["reason"] = "verified" if status["ewmh_verified"] else "supporting-window-not-self-referencing"
    return status


def wait_for_window_manager(
    display: str,
    *,
    env: Mapping[str, str],
    xprop: str = "",
    wmctrl: str = "",
    timeout: float = 5.0,
) -> dict[str, object]:
    deadline = time.monotonic() + max(0.5, float(timeout))
    latest: dict[str, object] = {}
    while time.monotonic() < deadline:
        latest = window_manager_status(display, env=env, xprop=xprop, wmctrl=wmctrl)
        if latest.get("ewmh_verified"):
            return latest
        time.sleep(0.1)
    return latest or {
        "display": display,
        "running": False,
        "ewmh_verified": False,
        "reason": "window-manager-timeout",
    }


def probe_x11_tools(
    display: str,
    *,
    env: Mapping[str, str],
    tools: Mapping[str, Mapping[str, object]],
) -> dict[str, dict[str, object]]:
    commands = {
        "xrandr": ["--current"],
        "xprop": ["-root", "_NET_SUPPORTING_WM_CHECK"],
        "wmctrl": ["-m"],
        "xdotool": ["getactivewindow"],
    }
    output: dict[str, dict[str, object]] = {}
    for name, arguments in commands.items():
        item = dict(tools.get(name) or executable_status(name, path=env.get("PATH")))
        executable = str(item.get("path") or "")
        probe = _run([executable, *arguments], env=env) if executable else {"ok": False, "stderr": "executable unavailable"}
        item["operational"] = bool(probe.get("ok"))
        item["display"] = display
        item["probe"] = probe
        output[name] = item
    return output


def probe_graphics(
    *,
    env: Mapping[str, str],
    glxinfo: str = "",
) -> dict[str, object]:
    executable = str(glxinfo or executable_status("glxinfo", path=env.get("PATH"))["path"] or "")
    result: dict[str, object] = {
        "available": bool(executable),
        "operational": False,
        "executable": executable,
        "display": str(env.get("DISPLAY") or ""),
        "renderer": "",
        "vendor": "",
        "version": "",
        "direct_rendering": None,
        "software": None,
    }
    if not executable:
        result["reason"] = "glxinfo-unavailable"
        return result
    probe = _run([executable, "-B"], env=env, timeout=8.0)
    text = "\n".join((str(probe.get("stdout") or ""), str(probe.get("stderr") or "")))
    patterns = {
        "renderer": r"(?:OpenGL renderer string|Device):\s*(.+)",
        "vendor": r"OpenGL vendor string:\s*(.+)",
        "version": r"OpenGL version string:\s*(.+)",
        "direct": r"direct rendering:\s*(yes|no)",
    }
    for key in ("renderer", "vendor", "version"):
        match = re.search(patterns[key], text, re.IGNORECASE)
        if match:
            result[key] = match.group(1).strip()
    direct = re.search(patterns["direct"], text, re.IGNORECASE)
    if direct:
        result["direct_rendering"] = direct.group(1).lower() == "yes"
    renderer = str(result.get("renderer") or "").lower()
    result["software"] = bool(renderer and any(value in renderer for value in ("llvmpipe", "softpipe", "swrast", "software rasterizer")))
    result["operational"] = bool(probe.get("ok") and (result["renderer"] or result["version"]))
    result["probe"] = probe
    result["reason"] = "verified" if result["operational"] else "glx-probe-failed"
    return result


def resolve_graphics_profile(requested: str, probe: Mapping[str, object]) -> tuple[str, str]:
    value = str(requested or "auto").strip().lower()
    if value in {"software", "host", "virtualgl"}:
        return value, "explicit manifest profile"
    if probe.get("operational") and probe.get("software"):
        return "software", f"GLX resolved to software renderer: {probe.get('renderer') or 'unknown'}"
    if probe.get("operational"):
        return "host", f"GLX resolved to host renderer: {probe.get('renderer') or 'unknown'}"
    return "host", "GLX probe unavailable; preserving the Jupyter host graphics environment"


def write_openbox_config(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<openbox_config xmlns=\"http://openbox.org/3.4/rc\">
  <focus><focusNew>yes</focusNew><followMouse>no</followMouse><raiseOnFocus>yes</raiseOnFocus></focus>
  <placement><policy>Smart</policy><center>yes</center><monitor>Primary</monitor></placement>
  <desktops><number>1</number><firstdesk>1</firstdesk></desktops>
  <applications><application class=\"*\"><focus>yes</focus></application></applications>
</openbox_config>
""",
        encoding="utf-8",
    )
    os.chmod(path, 0o600)
    return path


def activate_window_verified(
    display: str,
    window_id: str | int,
    *,
    env: Mapping[str, str],
    wmctrl: str = "",
    xdotool: str = "",
) -> dict[str, object]:
    raw_id = str(window_id or "")
    if not raw_id.isdigit():
        return {"requested": raw_id, "activated": False, "focused": False, "verified": False, "stage": "invalid-window-id"}
    numeric_id = int(raw_id)
    wmctrl_path = str(wmctrl or executable_status("wmctrl", path=env.get("PATH"))["path"] or "")
    xdotool_path = str(xdotool or executable_status("xdotool", path=env.get("PATH"))["path"] or "")
    activated = False
    method = ""
    if wmctrl_path:
        activated = bool(_run([wmctrl_path, "-i", "-a", f"0x{numeric_id:x}"], env=env).get("ok"))
        method = "wmctrl"
    if not activated and xdotool_path:
        activated = bool(_run([xdotool_path, "windowactivate", "--sync", raw_id], env=env).get("ok"))
        method = "xdotool-windowactivate"
    focused = False
    if xdotool_path:
        focused = bool(_run([xdotool_path, "windowfocus", "--sync", raw_id], env=env).get("ok"))
    time.sleep(0.05)
    active_window = ""
    verified = False
    if xdotool_path:
        check = _run([xdotool_path, "getactivewindow"], env=env)
        active_window = str(check.get("stdout") or "").strip()
        verified = bool(check.get("ok") and active_window == raw_id)
    return {
        "requested": raw_id,
        "activated": activated,
        "focused": focused,
        "verified": verified,
        "active_window": active_window,
        "method": method,
        "stage": "verified" if verified else ("focus-unverified" if activated or focused else "activation-failed"),
    }


__all__ = [
    "STANDARD_EXECUTABLE_DIRS",
    "activate_window_verified",
    "executable_status",
    "execution_context",
    "probe_graphics",
    "probe_x11_tools",
    "resolve_graphics_profile",
    "runtime_tool_inventory",
    "wait_for_window_manager",
    "window_manager_status",
    "write_openbox_config",
]
