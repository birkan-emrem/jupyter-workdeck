from __future__ import annotations

import json
from pathlib import Path

import pytest

import jupyter_workdeck.apps_catalog as apps_catalog
import jupyter_workdeck.browser_runtime as browser_runtime
from jupyter_workdeck.apps_catalog import validate_manifest
from jupyter_workdeck.browser_api import browser_api_response
from jupyter_workdeck.browser_manager import BrowserManager
from jupyter_workdeck.browser_ui import build_browser
from jupyter_workdeck.gui_runtime import display as display_runtime


def test_browser_payload_accepts_reuse_strategy():
    html = build_browser("https://example.com/?a=1&b=2", reuse="restart")
    assert '"reuse": "restart"' in html
    assert r"https://example.com/?a=1\u0026b=2" in html
    with pytest.raises(ValueError, match="reuse"):
        build_browser("https://example.com", reuse="invalid")


def test_browser_api_keeps_navigation_available_with_restart_fallback():
    response = browser_api_response({"ok": True, "running": True, "mode": "jupyter", "navigation_available": False})
    assert response["capabilities"]["navigate"] is True
    assert response["capabilities"]["in_place_navigate"] is False
    assert response["capabilities"]["restart_at_url"] is True


def test_browser_manager_auto_restarts_when_navigation_fails(monkeypatch):
    manager = BrowserManager()
    current = {"ok": True, "running": True, "mode": "jupyter", "width": 1200, "height": 700}
    monkeypatch.setattr("jupyter_workdeck.browser_manager.browser_status", lambda **kwargs: current)
    monkeypatch.setattr("jupyter_workdeck.browser_manager.navigate_browser_session", lambda *args, **kwargs: (_ for _ in ()).throw(browser_runtime.BrowserNavigationError("focus failed", "browser_navigation_failed")))
    stopped = []
    monkeypatch.setattr("jupyter_workdeck.browser_manager.stop_browser_session", lambda **kwargs: stopped.append(True) or {"ok": True})
    monkeypatch.setattr("jupyter_workdeck.browser_manager.start_browser_session", lambda url, width, height, mode, **kwargs: {"ok": True, "running": True, "url": url, "width": width, "height": height, "mode": mode})
    result = manager.navigate("https://second.example", reuse="auto")
    assert stopped == [True]
    assert result["navigation_fallback"] == "controlled-restart"
    assert result["url"] == "https://second.example"


def test_browser_manager_navigate_strategy_does_not_restart(monkeypatch):
    manager = BrowserManager()
    monkeypatch.setattr("jupyter_workdeck.browser_manager.browser_status", lambda **kwargs: {"running": True, "mode": "jupyter"})
    monkeypatch.setattr("jupyter_workdeck.browser_manager.navigate_browser_session", lambda *args, **kwargs: (_ for _ in ()).throw(browser_runtime.BrowserNavigationError("focus failed")))
    monkeypatch.setattr("jupyter_workdeck.browser_manager.stop_browser_session", lambda **kwargs: pytest.fail("must not restart"))
    with pytest.raises(browser_runtime.BrowserNavigationError):
        manager.navigate("https://second.example", reuse="navigate")


def test_firefox_window_candidates_prioritize_managed_pid(monkeypatch):
    monkeypatch.setattr(browser_runtime, "visible_windows", lambda *args, **kwargs: [
        {"id": "10", "pid": 99, "class": "Navigator.Firefox", "title": "Other Firefox", "width": 1800, "height": 900},
        {"id": "20", "pid": 42, "class": "Navigator.Firefox", "title": "Managed Firefox", "width": 900, "height": 600},
    ])
    result = browser_runtime._firefox_window_candidates({"display": ":91", "firefox_pid": 42})
    assert result[0]["id"] == "20"


def test_fit_application_window_centers_when_resize_is_rejected(monkeypatch):
    monkeypatch.setattr(display_runtime.shutil, "which", lambda name: f"/usr/bin/{name}" if name in {"xdotool", "wmctrl"} else None)
    monkeypatch.setattr(display_runtime, "visible_windows", lambda *args, **kwargs: [{"id": "7", "class": "PyMOL", "title": "PyMOL", "width": 800, "height": 500, "x": 0, "y": 0}])
    geometries = iter([{"X": 0, "Y": 0, "WIDTH": 800, "HEIGHT": 500}, {"X": 0, "Y": 0, "WIDTH": 800, "HEIGHT": 500}, {"X": 250, "Y": 100, "WIDTH": 800, "HEIGHT": 500}])
    monkeypatch.setattr(display_runtime, "_window_geometry_details", lambda *args, **kwargs: next(geometries, {"X": 250, "Y": 100, "WIDTH": 800, "HEIGHT": 500}))
    commands = []
    monkeypatch.setattr(display_runtime, "run_quiet", lambda command, **kwargs: commands.append(command) or True)
    monkeypatch.setattr(display_runtime.time, "sleep", lambda seconds: None)
    changed, geometry, target, method = display_runtime.fit_application_window(
        ":91", 1300, 700, class_candidates=("PyMOL",), maximize=True, center_fallback=True
    )
    assert changed is True
    assert geometry == (800, 500)
    assert target and target["centered"] is True and target["contained"] is True
    assert method.endswith("+center")
    assert ["/usr/bin/xdotool", "windowmove", "7", "250", "100"] in commands


def test_root_background_rejects_unvalidated_values(monkeypatch):
    monkeypatch.setattr(display_runtime.shutil, "which", lambda name: "/usr/bin/xsetroot")
    called = []
    monkeypatch.setattr(display_runtime, "run_quiet", lambda command, **kwargs: called.append(command) or True)
    assert display_runtime.set_root_background(":91", "#18312E") is True
    assert display_runtime.set_root_background(":91", "black; touch /tmp/no") is False
    assert called == [["/usr/bin/xsetroot", "-solid", "#18312E"]]


def test_catalog_has_no_automatic_diagnostic_apps(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(tmp_path / "catalog.json"))
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_ADMIN_CATALOG_DIRS", str(tmp_path / "admin"))
    manifests, warnings = apps_catalog.load_catalog()
    assert manifests == {}
    assert warnings == []
    assert apps_catalog.BUILTIN_MANIFESTS == ()


def test_schema_v2_conda_manifest_normalizes_presentation_and_window_matching():
    manifest = validate_manifest({
        "id": "pymol-demo-tools",
        "title": "PyMOL",
        "launcher": {"type": "conda", "environment": "demo-tools", "command": "pymol", "arguments": ["-q"]},
        "presentation": {"window_policy": "fit-or-center", "desktop_background": "auto", "startup_grace_seconds": 4},
        "window_matching": {"classes": ["PyMOL", "pymol"], "title_patterns": ["PyMOL"]},
    })
    assert manifest.source == "conda"
    assert manifest.conda_env == "demo-tools"
    assert manifest.command == ("pymol", "-q")
    assert manifest.metadata["window_policy"] == "fit-or-center"
    assert manifest.window_class == "PyMOL,pymol"


def test_user_catalog_update_preserves_hidden_environment_and_unknown_fields(monkeypatch, tmp_path: Path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema_version": 2, "apps": [{
        "id": "private-tool", "title": "Private Tool", "source": "system", "command": ["tool"],
        "environment": {"LICENSE_SERVER": "secret-host"}, "site_extension": {"queue": "gpu"},
        "metadata": {"existing": True, "window_policy": "preserve"}
    }]}), encoding="utf-8")
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(path))
    apps_catalog.upsert_user_manifest({
        "id": "private-tool", "title": "Renamed Tool", "source": "system", "command": ["tool"],
        "metadata": {"window_policy": "fit-or-center"}
    })
    stored = json.loads(path.read_text(encoding="utf-8"))["apps"][0]
    assert stored["environment"] == {"LICENSE_SERVER": "secret-host"}
    assert stored["site_extension"] == {"queue": "gpu"}
    assert stored["metadata"]["existing"] is True
    assert stored["metadata"]["window_policy"] == "fit-or-center"


def test_manifest_presentation_metadata_is_strictly_validated():
    with pytest.raises(apps_catalog.AppManifestError, match="window_policy"):
        validate_manifest({
            "id": "bad-policy",
            "title": "Bad Policy",
            "source": "system",
            "command": ["tool"],
            "metadata": {"window_policy": "float-anywhere"},
        })
    with pytest.raises(apps_catalog.AppManifestError, match="desktop_background"):
        validate_manifest({
            "id": "bad-background",
            "title": "Bad Background",
            "source": "system",
            "command": ["tool"],
            "metadata": {"desktop_background": "black; touch /tmp/no"},
        })


def test_public_user_catalog_omits_environment_values_and_extension_data(monkeypatch, tmp_path: Path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema_version": 2, "apps": [{
        "id": "private-tool",
        "title": "Private Tool",
        "source": "system",
        "command": ["tool"],
        "environment": {"LICENSE_SERVER": "secret-host"},
        "site_extension": {"queue": "gpu"},
    }]}), encoding="utf-8")
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(path))
    entries = apps_catalog.public_user_catalog_entries()
    assert entries[0]["environment_keys"] == ["LICENSE_SERVER"]
    assert "environment" not in entries[0]
    assert "site_extension" not in entries[0]


def test_apps_dependency_report_includes_wmctrl(monkeypatch):
    available = {
        "Xvfb": "/usr/bin/Xvfb",
        "x11vnc": "/usr/bin/x11vnc",
        "xrandr": "/usr/bin/xrandr",
        "xdotool": "/usr/bin/xdotool",
        "wmctrl": "/usr/bin/wmctrl",
        "openbox": "/usr/bin/openbox",
        "xsetroot": "/usr/bin/xsetroot",
    }
    monkeypatch.setattr("jupyter_workdeck.apps_runtime.shutil.which", lambda name: available.get(name))
    monkeypatch.setattr("jupyter_workdeck.apps_runtime.find_novnc", lambda: "/opt/novnc")
    result = __import__("jupyter_workdeck.apps_runtime", fromlist=["_dependencies"])._dependencies("jupyter")
    assert result["wmctrl"] == "/usr/bin/wmctrl"
    assert "wmctrl" not in result["recommended_missing"]


def test_xdotool_navigation_records_unconfirmed_title_without_false_failure(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(browser_runtime.shutil, "which", lambda name: "/usr/bin/xdotool" if name == "xdotool" else None)
    monkeypatch.setattr(browser_runtime, "_firefox_window_candidates", lambda state: [{
        "id": "20", "pid": 42, "class": "Navigator.Firefox", "title": "Old Page", "width": 900, "height": 600
    }])
    monkeypatch.setattr(browser_runtime, "run_quiet", lambda *args, **kwargs: True)
    monkeypatch.setattr(browser_runtime, "process_identity_matches", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(
        browser_runtime.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=0, stdout="20\n", stderr=""),
    )
    monkeypatch.setattr(browser_runtime, "_xdotool_window_title", lambda *args, **kwargs: "Old Page")
    clock = iter([0.0, 3.1])
    monkeypatch.setattr(browser_runtime.time, "monotonic", lambda: next(clock, 3.1))
    monkeypatch.setattr(browser_runtime.time, "sleep", lambda seconds: None)
    state = {"display": ":91", "firefox_pid": 42, "url": "https://old.example"}
    assert browser_runtime._navigate_with_xdotool("https://new.example", state) is True
    assert state["last_navigation_window"]["verification"] == "input-delivered-title-unconfirmed"
