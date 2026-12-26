from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest


def test_release_boundary_and_x11_dependency():
    import jupyter_workdeck.apps_runtime as runtime

    assert runtime.STATE_SCHEMA_VERSION == 10
    pyproject = Path(__file__).resolve().parents[2].joinpath("pyproject.toml").read_text(encoding="utf-8")
    assert "python-xlib>=0.33" in pyproject


def test_module_backend_invokes_modulecmd_directly_without_login_shell(tmp_path, monkeypatch):
    from jupyter_workdeck.gui_runtime import module_backend

    backend = tmp_path / "modulecmd"
    backend.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "assert sys.argv[1:3] == ['python', 'load']\n"
        "print(\"import os; os.environ['PATH']='/opt/grace/bin:/usr/bin'; "
        "os.environ['LOADEDMODULES']='grace'\")\n",
        encoding="utf-8",
    )
    backend.chmod(0o755)
    monkeypatch.setenv("MODULESHOME", str(tmp_path))
    (tmp_path / "bin").mkdir()
    target = tmp_path / "bin" / "modulecmd"
    target.symlink_to(backend)
    monkeypatch.setenv("JUPYTER_WORKDECK_MODULE_CACHE_TTL", "0")

    resolved, diagnostics = module_backend.load_module_environment(
        ["grace"], base={"PATH": os.environ.get("PATH", ""), "MODULESHOME": str(tmp_path)}, timeout=15
    )

    assert resolved["PATH"].startswith("/opt/grace/bin")
    assert resolved["LOADEDMODULES"] == "grace"
    assert diagnostics["backend"]["kind"] == "environment-modules"
    assert diagnostics["cached"] is False


def test_status_loading_is_read_only(monkeypatch):
    import jupyter_workdeck.apps_runtime as runtime

    state = {"session_id": "abc123", "state": "running", "running": True}
    monkeypatch.setattr(runtime, "_load_state", lambda _session_id: dict(state))
    monkeypatch.setattr(runtime, "_refresh_state", lambda value: value)
    monkeypatch.setattr(
        runtime,
        "_cleanup_runtime",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("GET status must not clean processes")),
    )

    loaded = runtime._live_state("abc123")
    assert loaded == state


def test_application_region_includes_related_dialog_and_excludes_desktop():
    from jupyter_workdeck.apps_runtime import _application_region_for_windows

    main = {"id": "10", "pid": 100, "class": "Ovito", "x": 200, "y": 80, "width": 800, "height": 620,
            "match_confidence": "high", "match_reason": "managed-process"}
    dialog = {"id": "11", "pid": 100, "class": "QMessageBox", "transient_for": "10", "window_types": ["_NET_WM_WINDOW_TYPE_DIALOG"],
              "x": 500, "y": 250, "width": 360, "height": 160}
    desktop = {"id": "1", "pid": 0, "class": "Openbox", "window_types": ["_NET_WM_WINDOW_TYPE_DESKTOP"],
               "x": 0, "y": 0, "width": 1440, "height": 900}

    region = _application_region_for_windows(
        [desktop, main, dialog], main, process_ids=(100,), framebuffer_width=1440, framebuffer_height=900, margin=24
    )

    assert region["available"] is True
    assert region["window_ids"] == ["10", "11"]
    assert region["x"] == 176 and region["y"] == 56
    assert region["width"] == 848 and region["height"] == 668


def test_supervisor_keeps_detached_child_after_launcher_exit(tmp_path):
    if os.environ.get("JUPYTER_WORKDECK_TEST_DETACHED_PROCESSES", "1").strip().lower() in {"0", "false", "no"}:
        pytest.skip("detached-process tests were disabled by the test environment")
    if hasattr(os, "fork"):
        fork_marker = tmp_path / "fork-marker"
        fork_probe = subprocess.run(
            [
                sys.executable,
                "-c",
                    "import ctypes,os,sys,time; ctypes.CDLL(None).prctl(36,1,0,0,0); pid=os.fork(); "
                    f"(time.sleep(2),open({str(fork_marker)!r},'w').write('ok'),os._exit(0)) if pid==0 else None",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        time.sleep(2.4)
        if fork_probe.returncode != 0 or not fork_marker.exists():
            pytest.skip("host process sandbox does not preserve forked child processes")
    child_script = tmp_path / "launcher.py"
    child_script.write_text(
        "import os, subprocess, sys, time\n"
        "if hasattr(os, 'fork'):\n"
        "    if os.fork() == 0:\n"
        "        time.sleep(30)\n"
        "        os._exit(0)\n"
        "else:\n"
        "    subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], env=os.environ.copy())\n",
        encoding="utf-8",
    )
    state_path = tmp_path / "supervisor.json"
    process = subprocess.Popen(
        [
            sys.executable, "-I", "-S",
            str(Path(__file__).resolve().parents[2] / "src/jupyter_workdeck/app_supervisor.py"),
            "--state", str(state_path), "--session-id", "v020-supervisor",
            "--cwd", str(tmp_path), "--", sys.executable, str(child_script),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 8
        payload = {}
        while time.time() < deadline:
            if state_path.exists():
                payload = json.loads(state_path.read_text(encoding="utf-8"))
                if payload.get("launcher_running") is False and payload.get("application_pids"):
                    break
            time.sleep(0.1)
        assert payload.get("state") == "running"
        assert payload.get("launcher_running") is False
        assert payload.get("application_pids")
    finally:
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=10)


def test_module_timeout_message_explains_site_override(monkeypatch):
    from jupyter_workdeck.gui_runtime import module_backend

    backend = module_backend.ModuleBackend("lmod", "/fake/lmod", "test")
    monkeypatch.setattr(module_backend, "detect_module_backend", lambda _environment=None: backend)
    monkeypatch.setattr(module_backend, "_read_cache", lambda *_args: None)
    monkeypatch.setattr(
        module_backend.subprocess,
        "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(subprocess.TimeoutExpired(["helper"], 30)),
    )
    with pytest.raises(module_backend.ModuleBackendError) as caught:
        module_backend.load_module_environment(["grace"], base={"PATH": "/usr/bin"}, timeout=30)
    assert "JUPYTER_WORKDECK_MODULE_LOAD_TIMEOUT" in str(caught.value)
