from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from jupyter_workdeck import apps_runtime
from jupyter_workdeck.gui_runtime import (
    activate_window_verified,
    executable_status,
    move_window_group_inside_x11,
    visible_windows,
    wait_for_window_manager,
    write_openbox_config,
)
from jupyter_workdeck.gui_runtime.display import managed_display_env
from jupyter_workdeck.gui_runtime.private_display import (
    connect_viewer,
    start_private_display,
    viewer_command,
    viewer_path,
    viewer_ready,
)

REQUIRED = ("xauth", "xhost", "Xvfb", "openbox", "x11vnc", "xprop", "wmctrl", "xdotool")


def _tools() -> dict[str, str]:
    return {name: str(executable_status(name, path=os.environ.get("PATH"))["path"] or "") for name in REQUIRED}


def _wait_for(predicate, timeout: float = 8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    return None


def _wait_for_fixture_windows(display, env, ready, app, openbox, xvfb):
    expected = {"VMD Main", "VMD OpenGL Display", "Choose a molecule"}
    last_titles: set[str] = set()

    def check_processes():
        for name, process in (("Xvfb", xvfb), ("Openbox", openbox), ("fixture", app)):
            if process.poll() is not None:
                pytest.fail(f"{name} exited with status {process.returncode} during window setup")

    def fixture_ready():
        check_processes()
        return ready.exists()

    def snapshot():
        nonlocal last_titles
        check_processes()
        # Count and return the same snapshot, even during reparenting.
        windows = visible_windows(display, env=env)
        last_titles = {str(item.get("title", "")) for item in windows}
        return windows if expected <= last_titles else None

    if not _wait_for(fixture_ready):
        pytest.fail(f"The X11 fixture did not finish mapping its windows on {display}")
    windows = _wait_for(snapshot)
    if windows is None:
        pytest.fail(
            f"X11 window discovery timed out on {display}. "
            f"missing={sorted(expected - last_titles)}, visible={sorted(last_titles)}"
        )
    return windows


def test_window_poll_returns_the_snapshot_with_all_three_titles(tmp_path):
    ready = tmp_path / "ready"
    ready.touch()
    process = Mock()
    process.poll.return_value = None
    complete = [{"title": name} for name in ("VMD Main", "VMD OpenGL Display", "Choose a molecule")]
    unrelated = [*complete[:2], {"title": "helper"}]
    with patch(f"{__name__}.visible_windows", side_effect=[unrelated, complete]) as scan:
        assert _wait_for_fixture_windows(":191", {}, ready, process, process, process) is complete
        assert scan.call_count == 2


@pytest.mark.skipif(sys.platform != "linux", reason="native X11 integration is Linux-only")
def test_xvfb_openbox_x11vnc_two_window_lifecycle(tmp_path: Path) -> None:
    tools = _tools()
    missing = [name for name, value in tools.items() if not value]
    if missing and os.environ.get("WORKDECK_REQUIRE_X11") == "1":
        pytest.fail("Missing native integration tools: " + ", ".join(missing))
    if missing:
        pytest.skip("native integration tools unavailable: " + ", ".join(missing))

    display_number = next(number for number in range(191, 240) if not Path(f"/tmp/.X11-unix/X{number}").exists())
    display = f":{display_number}"
    env = managed_display_env(
        display, updates={"XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_SESSION_TYPE": "x11"},
    )
    config = write_openbox_config(tmp_path / "openbox" / "rc.xml")
    processes: list[subprocess.Popen] = []
    recovered_pids: list[int] = []
    try:
        tmp_path.chmod(0o700)
        xvfb = start_private_display(tools["Xvfb"], display, 1024, 768, tmp_path, tmp_path / "xvfb.log")
        processes.append(xvfb)
        assert _wait_for(lambda: Path(f"/tmp/.X11-unix/X{display_number}").exists())

        # Openbox publishes its EWMH identity before it finishes startup.
        # Wait for its startup hook before the fixture sends its first MapRequest.
        wm_ready = tmp_path / "openbox-ready"
        openbox = subprocess.Popen(
            [
                tools["openbox"], "--sm-disable", "--config-file", str(config),
                "--startup", shlex.join(["touch", str(wm_ready)]),
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        processes.append(openbox)
        _wait_for(lambda: wm_ready.exists() or openbox.poll() is not None)
        assert openbox.poll() is None, f"Openbox exited during startup with status {openbox.returncode}"
        assert wm_ready.exists(), "Openbox did not complete its startup hook"
        wm = wait_for_window_manager(display, env=env, xprop=tools["xprop"], wmctrl=tools["wmctrl"], timeout=6)
        assert wm["ewmh_verified"] is True

        ready = tmp_path / "ready"
        app = subprocess.Popen([sys.executable, str(Path(__file__).with_name("x11_two_window_app.py")), str(ready)], env=env)
        processes.append(app)
        windows = _wait_for_fixture_windows(display, env, ready, app, openbox, xvfb)
        target = next(item for item in windows if item["title"] == "VMD Main")
        group = apps_runtime._application_windows_for_target(windows, target, process_ids=(app.pid,))
        roles = {item["title"]: item["role"] for item in group}
        assert roles["VMD Main"] == "primary"
        assert roles["VMD OpenGL Display"] == "viewport"
        assert roles["Choose a molecule"] == "file-chooser"

        placement = move_window_group_inside_x11(
            display, group, 1024, 768, margin=8, primary_window_id=str(target["id"]),
        )
        assert placement["fully_visible"] is True
        assert placement["raise_order"][-1]["role"] in {"dialog", "file-chooser"}
        focus = activate_window_verified(
            display, str(target["id"]), env=env, wmctrl=tools["wmctrl"], xdotool=tools["xdotool"],
        )
        assert focus["activated"] is True

        openbox.terminate()
        openbox.wait(timeout=3)
        recovery_dir = tmp_path / "workdeck-app-integration"
        recovery_dir.mkdir()
        recovered_state = apps_runtime._recover_window_manager({
            "display": display,
            "runtime_dir": str(recovery_dir),
            "session_id": "integration-recovery",
            "wm_executable": tools["openbox"],
            "wm_pid": openbox.pid,
            "window_manager": {"restart_count": 0},
            "runtime_tools": {
                "xprop": {"path": tools["xprop"]},
                "wmctrl": {"path": tools["wmctrl"]},
            },
            "logs": {"window_manager": str(tmp_path / "recovered-openbox.log")},
            "graphics_profile": "host",
            "processes": {},
        })
        recovered_pid = int(recovered_state.get("wm_pid") or 0)
        assert recovered_pid > 0
        assert recovered_state["window_manager"]["ewmh_verified"] is True
        assert recovered_state["window_manager"]["restart_count"] == 1
        recovered_pids.append(recovered_pid)

        path = viewer_path(tmp_path)
        with (tmp_path / "vnc.log").open("wb") as stream:
            vnc = subprocess.Popen(
                viewer_command(tools["x11vnc"], display, path),
                env=env, stdout=stream, stderr=subprocess.STDOUT,
            )
        processes.append(vnc)
        assert viewer_ready(path, vnc), (tmp_path / "vnc.log").read_text(errors="replace")[-1200:]
        with connect_viewer(path, timeout=4) as client:
            assert client.recv(12).startswith(b"RFB ")
    finally:
        for pid in recovered_pids:
            apps_runtime.terminate_pid(pid)
        # Let each client close its X connection while Xvfb is still running.
        for process in reversed(processes):
            if process.poll() is not None:
                continue
            with suppress(ProcessLookupError):
                process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    process.kill()
                process.wait(timeout=3)
        assert all(not apps_runtime.pid_alive(pid) for pid in recovered_pids)
