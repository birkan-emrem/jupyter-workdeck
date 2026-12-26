from __future__ import annotations

import argparse
import contextlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from .browser_models import BrowserCheck
from .constants import JUPYTER_WORKDECK_STATE_DIR
from .gui_runtime import (
    clamp_framebuffer_size,
    ensure_private_dirs,
    executable_status,
    load_json_state,
    local_novnc_url,
    managed_display_env,
    process_identity,
    process_identity_matches,
    remove_json_state,
    resize_windows_by_class,
    run_quiet,
    save_json_state,
    spawn_logged,
    terminate_managed_pid,
    visible_windows,
)
from .gui_runtime import (
    current_display_size as _current_display_size,
)
from .gui_runtime import (
    executable_any as which_any,
)
from .gui_runtime import (
    find_novnc as _find_novnc,
)
from .gui_runtime import (
    free_display as _runtime_free_display,
)
from .gui_runtime import (
    free_port as _free_port,
)
from .gui_runtime import (
    pid_alive as _pid_alive,
)
from .gui_runtime import (
    resize_display as _runtime_resize_display,
)
from .gui_runtime import (
    tail_text as _tail_text,
)
from .gui_runtime import (
    terminate_pid as _terminate_pid,
)
from .gui_runtime import (
    wait_for_port as _wait_for_port,
)
from .gui_runtime.environment import resolve_gui_mode
from .gui_runtime.private_display import (
    start_private_display,
    viewer_command,
    viewer_path,
    viewer_ready,
)
from .gui_runtime.state import runtime_namespace
from .gui_runtime.viewer_auth import owner_matches

FIREFOX_NAMES = ["firefox", "firefox-esr", "firefox-bin"]
STATE_DIR = JUPYTER_WORKDECK_STATE_DIR / "browser" / runtime_namespace()
BROWSER_STATE_FILE = STATE_DIR / "browser_session.json"
LOGS_DIR = STATE_DIR / "browser_logs"
DEFAULT_URL = "https://google.com"
VALID_MODES = {"auto", "local", "jupyter"}
STATE_SCHEMA_VERSION = 4


class BrowserNavigationError(RuntimeError):
    def __init__(self, message: str, code: str = "browser_navigation_failed") -> None:
        super().__init__(message)
        self.code = code


def _browser_tool(name: str) -> str:
    """Resolve PATH first, then the standard native-tool locations."""
    return str(shutil.which(name) or executable_status(name, path=os.environ.get("PATH")).get("path") or "")



def _resolve_mode(mode: str | None = "auto") -> tuple[str, str]:
    return resolve_gui_mode(mode, environment_variable="JUPYTER_WORKDECK_BROWSER_MODE")


def check(mode: str = "auto") -> BrowserCheck:
    selected, reason = _resolve_mode(mode)
    firefox = which_any(FIREFOX_NAMES)
    display = os.environ.get("DISPLAY")
    websockify = shutil.which("websockify")
    xvfb = shutil.which("Xvfb")
    x11vnc = shutil.which("x11vnc")
    novnc = _find_novnc()
    xrandr = shutil.which("xrandr")
    xdotool = shutil.which("xdotool")
    wmctrl = shutil.which("wmctrl")
    window_manager = next((value for value in (shutil.which("openbox"), shutil.which("fluxbox"), shutil.which("xfwm4")) if value), None)
    missing: list[str] = []
    if not firefox:
        missing.append("firefox")
    missing.extend(name for name in ("xauth", "xhost") if not shutil.which(name))
    if not xvfb:
        missing.append("Xvfb")
    if not x11vnc:
        missing.append("x11vnc")
    if not novnc:
        missing.append("noVNC assets")
    if selected == "local" and not websockify:
        missing.append("websockify")
    ok = not missing
    if ok and selected == "local":
        message = "Workdeck browser prerequisites look ready for local mode. Local mode uses Firefox + Xvfb + x11vnc + websockify + noVNC on 127.0.0.1."
    elif ok:
        message = "Workdeck browser prerequisites look ready for jupyter mode. Jupyter mode uses Workdeck's Jupyter routes /workdeck/browser_client and /workdeck/browser_ws; websockify is not used for embedding."
    else:
        message = "Workdeck browser prerequisites are incomplete: " + ", ".join(missing)
    return BrowserCheck(
        ok=ok,
        mode=selected,
        reason=reason,
        firefox=firefox,
        display=display,
        websockify=websockify,
        xvfb=xvfb,
        x11vnc=x11vnc,
        novnc=novnc,
        xrandr=xrandr,
        xdotool=xdotool,
        wmctrl=wmctrl,
        window_manager=window_manager,
        remote_proxy=(selected == "jupyter"),
        message=message,
        missing=missing,
        recommended_missing=[name for name, value in (("xrandr", xrandr), ("xdotool", xdotool), ("wmctrl", wmctrl), ("window manager", window_manager)) if not value],
    )


def print_check(mode: str = "auto") -> int:
    c = check(mode)
    print("Workdeck browser check")
    print(f"selected mode: {c.mode}")
    print(f"reason:        {c.reason}")
    print(f"remote proxy:  {'yes' if c.remote_proxy else 'no'}")
    print(f"Firefox:       {c.firefox or 'missing'}")
    print(f"DISPLAY:       {c.display or 'not set'}")
    print(f"Xvfb:          {c.xvfb or 'missing'}")
    print(f"x11vnc:        {c.x11vnc or 'missing'}")
    print(f"websockify:    {c.websockify or 'missing'}")
    print(f"noVNC assets:  {c.novnc or 'missing'}")
    print(f"xrandr:        {c.xrandr or 'optional; framebuffer resizing is limited'}")
    print(f"xdotool:       {c.xdotool or 'optional; in-place URL navigation is unavailable and auto reuse will restart Firefox'}")
    print(f"wmctrl:        {c.wmctrl or 'optional; window activation/maximization is limited'}")
    print(f"window manager:{c.window_manager or ' optional; focus behavior may be limited'}")
    print(c.message)
    if c.missing:
        print("\nInstall/enable Firefox + Xvfb + x11vnc + noVNC assets.")
        print("Local mode also needs websockify. Jupyter mode does not use websockify.")
        return 1
    return 0



def _environment_size(name: str) -> int | None:
    raw = str(os.environ.get(name) or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _clamp_browser_size(width: int | None = None, height: int | None = None) -> tuple[int, int]:
    return clamp_framebuffer_size(
        width if width is not None else _environment_size("JUPYTER_WORKDECK_BROWSER_WIDTH"),
        height if height is not None else _environment_size("JUPYTER_WORKDECK_BROWSER_HEIGHT"),
    )


def _ensure_dirs() -> None:
    ensure_private_dirs([STATE_DIR, LOGS_DIR])


def _free_display() -> tuple[int, str]:
    return _runtime_free_display(os.environ.get("JUPYTER_WORKDECK_DISPLAY"))


def _spawn(cmd: list[str], log_path: Path, env: dict[str, str] | None = None) -> subprocess.Popen:
    _ensure_dirs()
    return spawn_logged(cmd, log_path, env=env)


def _resize_display(display: str, width: int, height: int) -> bool:
    return _runtime_resize_display(display, width, height, env=_managed_env(display))














def _resize_firefox_windows(display: str, width: int, height: int) -> bool:
    return resize_windows_by_class(
        display,
        "firefox",
        width,
        height,
        env=_managed_env(display),
    )


def _managed_env(display: str) -> dict[str, str]:
    return managed_display_env(
        display,
        updates={
            "MOZ_DISABLE_SAFE_MODE_KEY": os.environ.get("MOZ_DISABLE_SAFE_MODE_KEY", "1"),
        },
    )










def _capture_processes(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    profile = str(state.get("profile") or "")
    specs: dict[str, dict[str, str]] = {
        "firefox_pid": {"expected_executable": "firefox", "expected_cmdline_contains": profile},
        "vnc_pid": {"expected_executable": "x11vnc"},
        "xvfb_pid": {"expected_executable": "xvfb"},
        "websockify_pid": {"expected_executable": "websockify"},
        "wm_pid": {},
    }
    identities: dict[str, dict[str, Any]] = {}
    for key, options in specs.items():
        pid = state.get(key)
        if not pid:
            continue
        identity = process_identity(
            pid,
            expected_executable=options.get("expected_executable", ""),
            expected_cmdline_contains=options.get("expected_cmdline_contains", ""),
        )
        if identity:
            identities[key] = identity
    return identities


def _normalize_state(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out.setdefault("browser_id", str(uuid.uuid4()))
    if int(out.get("schema_version") or 0) < STATE_SCHEMA_VERSION or not isinstance(out.get("processes"), dict):
        # Only a fresh launch can establish the identities of managed processes.
        out["processes"] = {}
    out["schema_version"] = STATE_SCHEMA_VERSION
    return out


def _load_state() -> dict[str, Any] | None:
    return load_json_state(BROWSER_STATE_FILE, normalize=_normalize_state)


def _save_state(st: dict[str, Any]) -> None:
    save_json_state(BROWSER_STATE_FILE, _normalize_state(st))




def _state_running(st: dict[str, Any] | None) -> bool:
    if not st:
        return False
    required = ["firefox_pid", "vnc_pid", "xvfb_pid"]
    if st.get("mode") == "local":
        required.append("websockify_pid")
    identities = st.get("processes") or {}
    return all(process_identity_matches(st.get(key), identities.get(key)) for key in required)


def _remove_browser_profile(st: dict[str, Any] | None) -> None:
    profile = Path(str((st or {}).get("profile") or ""))
    if not profile.name.startswith("workdeck-firefox-profile-"):
        return
    try:
        profile.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
    except Exception:
        return
    shutil.rmtree(profile, ignore_errors=True)


def _clear_browser_state(st: dict[str, Any] | None, *, terminate: bool) -> None:
    safe_to_remove_profile = True
    if terminate:
        identities = (st or {}).get("processes") or {}
        for key in ["firefox_pid", "websockify_pid", "vnc_pid", "wm_pid", "xvfb_pid"]:
            pid = (st or {}).get(key)
            if not pid or not _pid_alive(pid):
                continue
            if not terminate_managed_pid(pid, identities.get(key)):
                safe_to_remove_profile = False
    if safe_to_remove_profile:
        _remove_browser_profile(st)
    remove_json_state(BROWSER_STATE_FILE)


def _live_browser_state() -> dict[str, Any] | None:
    st = _load_state()
    if not st:
        return None
    if _state_running(st):
        _save_state(st)
        return st
    _clear_browser_state(st, terminate=True)
    return None


def _empty_browser_status(message: str = "No browser session is running") -> dict[str, Any]:
    return {
        "ok": False,
        "running": False,
        "owned_by_current_session": False,
        "owned_by_another_session": False,
        "mode": "unknown",
        "viewer_url": "",
        "url": "",
        "message": message,
    }


def _status_for_owner(st: dict[str, Any], owner_session_id: str | None) -> dict[str, Any]:
    out = dict(st)
    owner = str(out.get("owner_session_id") or "")
    requester = str(owner_session_id or "")
    other = bool(requester and owner and owner != requester)
    out["ok"] = True
    out["running"] = True
    out["owned_by_current_session"] = not other
    out["owned_by_another_session"] = other
    if other:
        out["viewer_url"] = ""
        out["message"] = "A browser is running in another Workdeck panel. Use Attach Running to show it here."
    profile = str(out.get("profile") or "")
    primary_pids = _primary_firefox_pids(profile)
    out["managed_firefox_pid"] = int(out.get("firefox_pid") or 0)
    out["managed_firefox_primary_pids"] = primary_pids
    out["managed_firefox_instance_count"] = len(primary_pids) if primary_pids else (1 if _pid_alive(int(out.get("firefox_pid") or 0)) else 0)
    out["navigation_available"] = bool(shutil.which("xdotool") and _firefox_window_candidates(out))
    out["navigation_candidates"] = _firefox_window_candidates(out)[:5]
    out["restart_at_url_available"] = True
    return out


def _authorize_owner_user(st: dict[str, Any], owner_user: str | None) -> None:
    if owner_user is None:
        return
    supplied = str(owner_user or "")
    expected = str(st.get("owner_user") or "")
    if not expected and supplied:
        st["owner_user"] = supplied
        _save_state(st)
        return
    if not owner_matches(expected, supplied):
        raise PermissionError("Browser session belongs to another authenticated user.")


def stop_browser_session(owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
    st = _live_browser_state()
    if not st:
        return {"ok": True, "stopped": True, "running": False, "message": "No browser session is running"}
    _authorize_owner_user(st, owner_user)
    owner = str(st.get("owner_session_id") or "")
    if owner_session_id and owner and owner != str(owner_session_id):
        raise PermissionError("Browser session belongs to another Workdeck session.")
    _clear_browser_state(st, terminate=True)
    return {"ok": True, "stopped": True, "running": False}


def browser_status(owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
    st = _live_browser_state()
    if not st:
        return _empty_browser_status()
    _authorize_owner_user(st, owner_user)
    return _status_for_owner(st, owner_session_id)


def attach_browser_session(owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
    st = _live_browser_state()
    if not st:
        return _empty_browser_status("No running browser session to attach")
    _authorize_owner_user(st, owner_user)
    if owner_session_id:
        st["owner_session_id"] = str(owner_session_id)
        _save_state(st)
    out = _status_for_owner(st, owner_session_id)
    out["attached"] = True
    out["message"] = "Attached to running Firefox browser session"
    return out


def _primary_firefox_pids(profile: str) -> list[int]:
    """Return Firefox top-level processes explicitly associated with a profile."""
    if not profile or platform.system().lower() != "linux":
        return []
    found: list[int] = []
    proc_root = Path("/proc")
    with contextlib.suppress(Exception):
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                raw = (entry / "cmdline").read_bytes().split(b"\0")
                args = [part.decode("utf-8", errors="replace") for part in raw if part]
            except Exception:
                continue
            if not args or profile not in args:
                continue
            executable = Path(args[0]).name.lower()
            if "firefox" not in executable or "-contentproc" in args:
                continue
            found.append(int(entry.name))
    return sorted(set(found))


def _firefox_window_candidates(st: dict[str, Any]) -> list[dict[str, object]]:
    display = str(st.get("display") or "")
    if not display:
        return []
    primary_pid = int(st.get("firefox_pid") or 0)
    candidates: list[tuple[int, dict[str, object]]] = []
    for window in visible_windows(display, env=_managed_env(display)):
        klass = str(window.get("class") or "").lower()
        title = str(window.get("title") or "").lower()
        pid = int(str(window.get("pid") or 0))
        score = 0
        if pid and pid == primary_pid:
            score += 1000
        if "firefox" in klass:
            score += 400
        if "navigator" in klass:
            score += 250
        if "firefox" in title or "mozilla" in title:
            score += 100
        score += min(200, (int(str(window.get("width") or 0)) * int(str(window.get("height") or 0))) // 10000)
        if score >= 100:
            candidates.append((score, window))
    return [item for _score, item in sorted(candidates, key=lambda pair: pair[0], reverse=True)]


def _xdotool_window_title(xdotool: str, window_id: str, env: dict[str, str]) -> str:
    try:
        completed = subprocess.run(
            [xdotool, "getwindowname", window_id],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
            check=False,
        )
    except Exception:
        return ""
    return str(completed.stdout or "").strip() if completed.returncode == 0 else ""


def _navigate_with_xdotool(url: str, st: dict[str, Any]) -> bool:
    """Activate, focus, navigate, and verify the managed Firefox window."""
    xdotool = _browser_tool("xdotool")
    wmctrl = _browser_tool("wmctrl")
    display = str(st.get("display") or "")
    if not xdotool or not display:
        st["last_navigation_window"] = {
            "navigation_verified": False,
            "failure_stage": "runtime-tool-detection" if not xdotool else "managed-display",
        }
        return False
    env = _managed_env(display)
    candidates = _firefox_window_candidates(st)
    if not candidates:
        try:
            found = subprocess.run(
                [xdotool, "search", "--onlyvisible", "--class", "firefox"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, timeout=3.0, check=False,
            )
            ids = [line.strip() for line in found.stdout.splitlines() if line.strip().isdigit()]
            candidates = [{"id": ids[-1], "class": "firefox", "title": ""}] if ids else []
        except Exception:
            candidates = []
    if not candidates:
        st["last_navigation_window"] = {"navigation_verified": False, "failure_stage": "identify-managed-window"}
        return False
    target = dict(candidates[0])
    target["stages"] = []
    window_id = str(target.get("id") or "")
    if not window_id.isdigit():
        target.update({"navigation_verified": False, "failure_stage": "validate-window-id"})
        st["last_navigation_window"] = target
        return False
    try:
        previous_url = str(st.get("url") or "")
        previous_title = str(target.get("title") or "").strip() or _xdotool_window_title(xdotool, window_id, env)
        activated = False
        activation_method = ""
        if wmctrl:
            activated = run_quiet([wmctrl, "-i", "-a", f"0x{int(window_id):x}"], env=env)
            activation_method = "wmctrl"
            target["stages"].append({"stage": "wmctrl-activate", "ok": activated})
        if not activated:
            activated = run_quiet([xdotool, "windowactivate", "--sync", window_id], env=env)
            activation_method = "xdotool"
            target["stages"].append({"stage": "xdotool-activate", "ok": activated})
        focused = run_quiet([xdotool, "windowfocus", "--sync", window_id], env=env)
        target["stages"].append({"stage": "xdotool-focus", "ok": focused})
        active = subprocess.run(
            [xdotool, "getactivewindow"], env=env, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, timeout=2.0, check=False,
        )
        focus_verified = active.returncode == 0 and str(active.stdout or "").strip() == window_id
        target["stages"].append({"stage": "focus-verification", "ok": focus_verified})
        target["active_window"] = str(active.stdout or "").strip()
        active_commands = (
            [xdotool, "key", "--clearmodifiers", "ctrl+l"],
            [xdotool, "key", "--clearmodifiers", "ctrl+a"],
            [xdotool, "type", "--clearmodifiers", "--delay", "1", url],
            [xdotool, "key", "--clearmodifiers", "Return"],
        )
        success = bool(activated and focused and focus_verified) and all(run_quiet(command, env=env) for command in active_commands)
        target["stages"].append({"stage": "address-entry", "ok": success})
        if not success:
            direct_commands = (
                [xdotool, "key", "--window", window_id, "--clearmodifiers", "ctrl+l"],
                [xdotool, "key", "--window", window_id, "--clearmodifiers", "ctrl+a"],
                [xdotool, "type", "--window", window_id, "--clearmodifiers", "--delay", "1", url],
                [xdotool, "key", "--window", window_id, "--clearmodifiers", "Return"],
            )
            success = all(run_quiet(command, env=env) for command in direct_commands)
            target["stages"].append({"stage": "direct-window-address-entry", "ok": success})
        target["activation_succeeded"] = bool(activated)
        target["activation_method"] = activation_method
        target["focus_succeeded"] = bool(focused)
        target["focus_verified"] = focus_verified
        if not success:
            target["navigation_verified"] = False
            target["verification"] = "input-command-failed"
            target["failure_stage"] = "address-entry"
            st["last_navigation_window"] = target
            return False
        primary_pid = int(st.get("firefox_pid") or 0)
        identity = (st.get("processes") or {}).get("firefox_pid")
        alive_after_input = process_identity_matches(primary_pid, identity) if primary_pid else True
        target["stages"].append({"stage": "firefox-process-verification", "ok": alive_after_input})
        if not alive_after_input:
            target.update({"navigation_verified": False, "verification": "firefox-process-exited", "failure_stage": "firefox-process-verification"})
            st["last_navigation_window"] = target
            return False
        if previous_url == url:
            target["navigation_verified"] = True
            target["verification"] = "same-url"
            st["last_navigation_window"] = target
            return True
        deadline = time.monotonic() + 3.0
        latest_title = previous_title
        while time.monotonic() < deadline:
            latest_title = _xdotool_window_title(xdotool, window_id, env)
            if previous_title and latest_title and latest_title != previous_title:
                target["navigation_verified"] = True
                target["verification"] = "window-title-changed"
                target["previous_title"] = previous_title
                target["current_title"] = latest_title
                st["last_navigation_window"] = target
                return True
            time.sleep(0.15)
        target["navigation_verified"] = False
        target["verification"] = "input-delivered-title-unconfirmed"
        target["previous_title"] = previous_title
        target["current_title"] = latest_title
        st["last_navigation_window"] = target
        return True
    except Exception as error:
        target.update({"navigation_verified": False, "failure_stage": "navigation-exception", "error": str(error)})
        st["last_navigation_window"] = target
        return False



def _open_in_firefox(url: str, st: dict[str, Any]) -> str:
    """Navigate the one managed Firefox instance and return the method used."""
    primary_pid = int(st.get("firefox_pid") or 0)
    firefox_identity = (st.get("processes") or {}).get("firefox_pid")
    if not process_identity_matches(primary_pid, firefox_identity):
        raise RuntimeError("The managed Firefox process identity is no longer valid")
    profile = str(st.get("profile") or "")
    before = set(_primary_firefox_pids(profile))
    success = _navigate_with_xdotool(url, st)
    if not success:
        xdotool = _browser_tool("xdotool")
        code = "browser_navigation_unavailable" if not xdotool else "browser_navigation_failed"
        stage = str((st.get("last_navigation_window") or {}).get("failure_stage") or "unknown")
        raise BrowserNavigationError(
            f"Firefox is still running, but managed X11 navigation failed at stage: {stage}.",
            code,
        )
    activation_method = str((st.get("last_navigation_window") or {}).get("activation_method") or "")
    method = activation_method + "+xdotool" if activation_method else "xdotool-focused"
    time.sleep(0.35)
    after = set(_primary_firefox_pids(profile))
    extras = sorted(pid for pid in after if pid != primary_pid and pid not in before)
    for pid in extras:
        _terminate_pid(pid)
    if extras:
        raise BrowserNavigationError(
            "Firefox navigation attempted to create another managed instance; the extra process was stopped",
            "browser_duplicate_instance",
        )
    if not process_identity_matches(primary_pid, firefox_identity):
        raise BrowserNavigationError(
            "The managed Firefox process exited or changed identity during navigation",
            "browser_process_exited",
        )
    st["last_navigation_method"] = method
    st["last_navigation_at"] = time.time()
    return method



def _start_window_manager(display: str, env: dict[str, str], log_path: Path) -> subprocess.Popen | None:
    configured = str(os.environ.get("JUPYTER_WORKDECK_WINDOW_MANAGER") or "").strip()
    candidates = [configured] if configured else ["openbox", "fluxbox", "xfwm4"]
    for candidate in candidates:
        executable = shutil.which(candidate) if candidate else None
        if not executable:
            continue
        command = [executable]
        name = Path(executable).name.lower()
        if name == "openbox":
            command.append("--sm-disable")
        try:
            process = _spawn(command, log_path, env)
            time.sleep(0.25)
            if _pid_alive(process.pid):
                return process
        except Exception:
            continue
    return None



def open_firefox(url: str | None = None) -> int:
    st = _live_browser_state()
    url = url or DEFAULT_URL
    if st:
        try:
            method = _open_in_firefox(url, st)
        except BrowserNavigationError as error:
            mode = str(st.get("mode") or "auto")
            width = int(st.get("width") or 1280)
            height = int(st.get("height") or 800)
            stop_browser_session()
            restarted = start_browser_session(url, width, height, mode)
            if restarted.get("running"):
                print(f"Restarted Workdeck managed Firefox at {url} after in-place navigation failed: {error}")
                return 0
            print(str(restarted.get("message") or error), file=sys.stderr)
            return 1
        st["url"] = url
        st["last_navigation_method"] = method
        _save_state(st)
        print(f"Opened URL in Workdeck managed Firefox: {url}")
        return 0
    firefox = which_any(FIREFOX_NAMES)
    if not firefox:
        print("Firefox not found on PATH.", file=sys.stderr)
        return 1
    subprocess.Popen([firefox, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Opened Firefox: {url}")
    return 0


def navigate_browser_session(url: str | None = None, *, owner_user: str | None = None) -> dict[str, Any]:
    url = str(url or DEFAULT_URL)
    st = _live_browser_state()
    if not st:
        return _empty_browser_status("No browser session is running")
    _authorize_owner_user(st, owner_user)
    method = _open_in_firefox(url, st)
    st["url"] = url
    st["last_navigation_method"] = method
    _save_state(st)
    out = _status_for_owner(st, None)
    out["message"] = f"Opened {url} via {method}"
    return out


def _local_viewer_url(web_port: int, page: str) -> str:
    return local_novnc_url(web_port, page)


def _jupyter_viewer_url() -> str:
    return f"/workdeck/browser_client?ts={int(time.time() * 1000)}"


def start_browser_session(url: str | None = None, width: int | None = None, height: int | None = None, mode: str = "auto", owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
    url = url or DEFAULT_URL
    width, height = _clamp_browser_size(width, height)
    selected, _reason = _resolve_mode(mode)

    navigation_fallback: dict[str, str] | None = None
    existing = _live_browser_state()
    if existing:
        _authorize_owner_user(existing, owner_user)
        existing_owner = str(existing.get("owner_session_id") or "")
        requester = str(owner_session_id or "")
        if requester and existing_owner and existing_owner != requester:
            out = _status_for_owner(existing, owner_session_id)
            out["ok"] = False
            out["message"] = "A browser session is already owned by another Workdeck panel. Use Attach Running to show it here."
            return out
        if existing.get("mode") == selected:
            try:
                method = _open_in_firefox(url, existing)
            except BrowserNavigationError as error:
                navigation_fallback = {"code": error.code, "message": str(error)}
                stop_browser_session(owner_session_id=owner_session_id, owner_user=owner_user)
            else:
                existing["url"] = url
                existing["last_navigation_method"] = method
                if owner_session_id:
                    existing["owner_session_id"] = str(owner_session_id)
                if owner_user:
                    existing["owner_user"] = str(owner_user)
                _save_state(existing)
                resized = resize_browser_session(width, height, owner_session_id=owner_session_id, owner_user=owner_user)
                refreshed = _live_browser_state() or existing
                out = _status_for_owner(refreshed, owner_session_id)
                out.update({key: value for key, value in resized.items() if key.endswith("_resized")})
                out["message"] = f"Reused {selected} Firefox browser session"
                return out
        else:
            stop_browser_session(owner_session_id=owner_session_id, owner_user=owner_user)

    c = check(selected)
    if not c.ok:
        return {"ok": False, "running": False, "mode": selected, "missing": c.missing, "message": c.message}

    assert c.firefox and c.xvfb and c.x11vnc and c.novnc
    _ensure_dirs()
    _display_num, display = _free_display()
    web_port = _free_port() if selected == "local" else None
    profile = tempfile.mkdtemp(prefix="workdeck-firefox-profile-")
    xvfb_log = LOGS_DIR / "xvfb.log"
    firefox_log = LOGS_DIR / "firefox.log"
    vnc_log = LOGS_DIR / "x11vnc.log"
    web_log = LOGS_DIR / "websockify.log"
    ws_log = LOGS_DIR / "workdeck_ws.log"
    wm_log = LOGS_DIR / "window_manager.log"
    for p in (xvfb_log, firefox_log, vnc_log, web_log, ws_log, wm_log):
        with contextlib.suppress(Exception):
            p.write_text("", encoding="utf-8")

    try:
        vnc_socket = viewer_path(Path(profile))
        xvfb_proc = start_private_display(c.xvfb, display, width, height, Path(profile), xvfb_log)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        _remove_browser_profile({"profile": profile})
        return {"ok": False, "running": False, "mode": selected, "message": f"Could not start private display {display}: {error}", "log": _tail_text(xvfb_log)}

    env = _managed_env(display)
    wm_proc = _start_window_manager(display, env, wm_log)
    firefox_proc = _spawn([c.firefox, "--profile", profile, "--width", str(width), "--height", str(height), url], firefox_log, env)
    time.sleep(1.0)
    if not _pid_alive(firefox_proc.pid):
        if wm_proc:
            _terminate_pid(wm_proc.pid)
        _terminate_pid(xvfb_proc.pid)
        _remove_browser_profile({"profile": profile})
        return {"ok": False, "running": False, "mode": selected, "message": "Firefox exited during startup", "log": _tail_text(firefox_log)}
    # Firefox runs without a window manager in Workdeck's dedicated Xvfb.
    # Give the window time to map, then make it fill the managed display when
    # xdotool is available. The CLI width/height flags above remain the fallback.
    for _ in range(5):
        if _resize_firefox_windows(display, width, height):
            break
        time.sleep(0.15)

    vnc_proc = _spawn([*viewer_command(c.x11vnc, display, vnc_socket), "-noxdamage"], vnc_log, env)
    if not viewer_ready(vnc_socket, vnc_proc):
        for pid in (firefox_proc.pid, vnc_proc.pid, getattr(wm_proc, "pid", None), xvfb_proc.pid):
            _terminate_pid(pid)
        _remove_browser_profile({"profile": profile})
        return {"ok": False, "running": False, "mode": selected, "message": "x11vnc did not become ready", "log": _tail_text(vnc_log)}

    web_proc = None
    if selected == "local":
        assert c.websockify and web_port
        web_proc = _spawn([c.websockify, "--web", c.novnc, "--unix-target", vnc_socket, f"127.0.0.1:{web_port}"], web_log)
        if not _wait_for_port("127.0.0.1", web_port, timeout=8.0):
            for pid in (firefox_proc.pid, vnc_proc.pid, web_proc.pid, getattr(wm_proc, "pid", None), xvfb_proc.pid):
                _terminate_pid(pid)
            _remove_browser_profile({"profile": profile})
            return {"ok": False, "running": False, "mode": selected, "message": "websockify/noVNC did not become ready", "log": _tail_text(web_log)}
        novnc_page = "vnc_lite.html" if (Path(c.novnc) / "vnc_lite.html").exists() else "vnc.html"
        viewer_url = _local_viewer_url(web_port, novnc_page)
        viewer_url_mode = "direct-localhost"
    else:
        novnc_page = "vnc_lite.html"
        viewer_url = _jupyter_viewer_url()
        viewer_url_mode = "workdeck-jupyter"

    state = {
        "schema_version": STATE_SCHEMA_VERSION,
        "browser_id": str(uuid.uuid4()),
        "ok": True,
        "running": True,
        "mode": selected,
        "browser_mode": selected,
        "mode_reason": c.reason,
        "url": url,
        "viewer_url": viewer_url,
        "viewer_url_mode": viewer_url_mode,
        "novnc_page": novnc_page,
        "display": display,
        "width": width,
        "height": height,
        "profile": profile,
        "vnc_socket": vnc_socket,
        "web_port": web_port,
        "firefox_pid": firefox_proc.pid,
        "vnc_pid": vnc_proc.pid,
        "websockify_pid": web_proc.pid if web_proc else None,
        "xvfb_pid": xvfb_proc.pid,
        "wm_pid": wm_proc.pid if wm_proc else None,
        "window_manager": Path(str(wm_proc.args[0] if isinstance(wm_proc.args, (list, tuple)) else wm_proc.args)).name if wm_proc else "",
        "logs": {
            "xvfb": str(xvfb_log),
            "firefox": str(firefox_log),
            "vnc": str(vnc_log),
            "websockify": str(web_log) if web_proc else "",
            "workdeck_ws": str(ws_log),
            "window_manager": str(wm_log) if wm_proc else "",
        },
        "started_at": time.time(),
        "owner_session_id": str(owner_session_id or ""),
        "owner_user": str(owner_user or ""),
        "navigation_fallback": "controlled-restart" if navigation_fallback else "",
        "navigation_error": navigation_fallback or {},
    }
    state["processes"] = _capture_processes(state)
    _save_state(state)
    out = _status_for_owner(state, owner_session_id)
    out["message"] = (
        f"Restarted {selected} Firefox at {url} after in-place navigation was unavailable"
        if navigation_fallback
        else f"Started {selected} Firefox browser session"
    )
    return out

def resize_browser_session(width: int | None = None, height: int | None = None, owner_session_id: str | None = None, owner_user: str | None = None) -> dict[str, Any]:
    width, height = _clamp_browser_size(width, height)
    st = _live_browser_state()
    if not st:
        return {"ok": True, "running": False, "width": width, "height": height, "message": "No browser session is running"}
    _authorize_owner_user(st, owner_user)
    owner = str(st.get("owner_session_id") or "")
    if owner_session_id and owner and owner != str(owner_session_id):
        raise PermissionError("Browser session belongs to another Workdeck session.")

    display = str(st.get("display") or "")
    display_changed = False
    window_changed = False
    if display and _pid_alive(st.get("xvfb_pid")):
        display_changed = _resize_display(display, width, height)
        actual = _current_display_size(display)
        actual_width, actual_height = actual or (width, height)
        window_changed = _resize_firefox_windows(display, actual_width, actual_height)
    else:
        actual_width, actual_height = width, height

    st["width"] = int(actual_width)
    st["height"] = int(actual_height)
    exact = int(actual_width) == width and int(actual_height) == height
    st["last_resize"] = {
        "requested": {"width": width, "height": height},
        "framebuffer": {
            "width": int(actual_width),
            "height": int(actual_height),
            "success": bool(exact),
        },
        "browser_window": {
            "width": int(actual_width) if window_changed else 0,
            "height": int(actual_height) if window_changed else 0,
            "success": bool(window_changed),
        },
    }
    _save_state(st)
    return {
        "ok": True,
        "running": True,
        "width": int(actual_width),
        "height": int(actual_height),
        "remote_resized": bool(exact and (display_changed or window_changed)),
        "display_resized": bool(display_changed),
        "firefox_window_resized": bool(window_changed),
        "last_resize": dict(st["last_resize"]),
    }


def browser_asset_root() -> str | None:
    return _find_novnc()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="python -m jupyter_workdeck browser")
    sub = parser.add_subparsers(dest="cmd")
    p_check = sub.add_parser("check")
    p_check.add_argument("mode", nargs="?", default="auto", choices=sorted(VALID_MODES))
    p_doctor = sub.add_parser("doctor")
    p_doctor.add_argument("mode", nargs="?", default="auto", choices=sorted(VALID_MODES))
    p_start = sub.add_parser("start")
    p_start.add_argument("url", nargs="?", default=DEFAULT_URL)
    p_start.add_argument("--mode", choices=sorted(VALID_MODES), default="auto")
    p_start.add_argument("--width", type=int, default=1280)
    p_start.add_argument("--height", type=int, default=800)
    sub.add_parser("status")
    sub.add_parser("stop")
    p_open = sub.add_parser("open")
    p_open.add_argument("url", nargs="?", default=DEFAULT_URL)
    sub.add_parser("install")
    ns = parser.parse_args(argv)
    if ns.cmd in {None, "check"}:
        return print_check(getattr(ns, "mode", "auto"))
    if ns.cmd == "doctor":
        print(json.dumps({"check": check(ns.mode).to_dict(), "session": browser_status()}, indent=2))
        return 0
    if ns.cmd == "start":
        res = start_browser_session(ns.url, ns.width, ns.height, ns.mode)
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    if ns.cmd == "status":
        print(json.dumps(browser_status(), indent=2))
        return 0
    if ns.cmd == "stop":
        print(json.dumps(stop_browser_session(), indent=2))
        return 0
    if ns.cmd == "open":
        return open_firefox(ns.url)
    if ns.cmd == "install":
        print("Workdeck does not auto-install system browser packages.")
        print("Install Firefox + Xvfb + x11vnc + noVNC assets.")
        print("Local mode also needs websockify. Jupyter mode does not use websockify.")
        return 0
    parser.print_usage()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
