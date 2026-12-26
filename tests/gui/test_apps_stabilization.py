from __future__ import annotations

from pathlib import Path


def test_release_boundary():
    from jupyter_workdeck.apps_runtime import STATE_SCHEMA_VERSION

    assert STATE_SCHEMA_VERSION == 10


def test_apps_polling_is_lightweight_and_does_not_refresh_catalog():
    source = Path("src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")

    assert "setInterval(pollSessions, POLL_INTERVAL_MS)" in source
    assert "setInterval(() =>" not in source
    assert "const result = await api('sessions')" in source
    assert "MISSING_CONFIRMATIONS = 3" in source
    assert "A transient status error must not tear down the viewer or catalog" in source
    poll_body = source.split("async function pollSessions()", 1)[1].split("function updateRunningStatus", 1)[0]
    assert "refreshAll" not in poll_body
    assert "api('catalog')" not in poll_body
    assert "setBusy" not in poll_body


def test_apps_viewer_starts_in_fit_and_names_crop_explicitly():
    source = Path("src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")

    assert "LENS_KEY" not in source
    assert "lensMode: 'fit'" in source
    assert "Crop to fill" in source
    assert 'id="pda-reset-view"' in source
    assert "function resetView" in source
    assert "fullscreenchange" in source
    assert "syncSize(true)" not in source.split("async function toggleFullscreen()", 1)[1].split("function handleFullscreenChange", 1)[0]


def test_manage_apps_requires_validation_before_save():
    source = Path("src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")
    server = Path("src/jupyter_workdeck/server.py").read_text(encoding="utf-8")

    assert "Advanced settings" in source
    assert "Jupyter host executable" in source
    assert "Conda / Mamba / Micromamba" in source
    assert "Environment modules" in source
    assert "if (!state.editorValidated) await validateAppForm();" in source
    assert "catalog/validate" in source
    assert "apps_manager.validate_user_app" in server


def test_cli_supports_requested_conda_module_and_host_launchers():
    from jupyter_workdeck.apps_cli import _manifest_from_add, build_parser

    parser = build_parser()
    vmd = _manifest_from_add(parser.parse_args([
        "add", "conda", "--id", "vmd-demo-tools", "--title", "VMD",
        "--environment", "demo-tools", "--command", "vmd",
        "--window-policy", "preserve-and-center", "--framebuffer-width", "1440",
        "--framebuffer-height", "900",
    ]))
    vesta = _manifest_from_add(parser.parse_args([
        "add", "module", "--id", "vesta-module", "--title", "VESTA",
        "--module", "vesta", "--command", "VESTA",
    ]))
    host = _manifest_from_add(parser.parse_args([
        "add", "host", "--id", "host-app", "--title", "Host App",
        "--command", "/opt/app/bin/app",
    ]))

    assert vmd["source"] == "conda" and vmd["conda_env"] == "demo-tools"
    assert vmd["command"] == ["vmd"]
    assert vmd["metadata"]["framebuffer_width"] == 1440
    assert vesta["source"] == "module" and vesta["modules"] == ["vesta"]
    assert vesta["command"] == ["VESTA"]
    assert host["source"] == "system" and host["command"] == ["/opt/app/bin/app"]


def test_graphics_profiles_do_not_force_software_rendering_by_default():
    from jupyter_workdeck import apps_runtime

    auto = apps_runtime._runtime_env(":91", "session", graphics_profile="auto", base={})
    software = apps_runtime._runtime_env(":91", "session", graphics_profile="software", base={})
    host = apps_runtime._runtime_env(":91", "session", graphics_profile="host", base={})

    assert "LIBGL_ALWAYS_SOFTWARE" not in auto
    assert software["LIBGL_ALWAYS_SOFTWARE"] == "1"
    assert host["LIBGL_ALWAYS_SOFTWARE"] == "0"


def test_application_window_selection_never_uses_unrelated_process(monkeypatch):
    from jupyter_workdeck.gui_runtime import display

    monkeypatch.setattr(display, "visible_windows", lambda *_args, **_kwargs: [
        {"id": "1", "pid": 800, "class": "PyMOL", "title": "PyMOL", "width": 1600, "height": 1000},
        {"id": "2", "pid": 123, "class": "Other", "title": "Managed app", "width": 900, "height": 700},
    ])

    selected = display.select_application_window(
        ":91", class_candidates=("PyMOL",), title_pattern="PyMOL", process_ids=(123,)
    )

    assert selected is not None
    assert selected["id"] == "2"


def test_prepare_application_window_exposes_region_without_resizing_native_app(monkeypatch):
    import jupyter_workdeck.apps_runtime as runtime
    from jupyter_workdeck.apps_catalog import validate_manifest

    manifest = validate_manifest({
        "id": "ovito-test", "title": "OVITO", "source": "system", "command": ["ovito"],
        "metadata": {"window_policy": "preserve-and-center", "window_margin": 32},
    })
    target = {"id": "7", "pid": 123, "x": 100, "y": 50, "width": 900, "height": 700,
              "match_confidence": "high", "match_reason": "managed-process"}
    monkeypatch.setattr(runtime, "_process_group_pids", lambda _pid: (123,))
    monkeypatch.setattr(runtime, "_process_tree_pids", lambda _pid: {123})
    monkeypatch.setattr(runtime, "_stable_application_window", lambda *_args, **_kwargs: (dict(target), 3, (123,)))
    monkeypatch.setattr(runtime, "visible_windows", lambda *_args, **_kwargs: [dict(target)])
    monkeypatch.setattr(runtime, "resize_display", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not resize")))
    monkeypatch.setattr(runtime, "fit_application_window", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not move app")))

    result = runtime._prepare_application_window(
        manifest, ":91", width=1280, height=800, env={"DISPLAY": ":91"}, app_pid=123
    )

    assert result["method"] == "application-region"
    assert result["changed"] is False
    assert result["framebuffer_resized"] is False
    expected = {
        "available": True, "x": 68, "y": 18, "width": 964, "height": 764,
        "window_ids": ["7"], "main_window_id": "7", "confidence": "high",
        "reason": "managed-process", "fully_visible": True, "clipped": False,
        "visible_fraction": 1.0, "updated_at": result["application_region"]["updated_at"],
    }
    assert {key: result["application_region"][key] for key in expected} == expected
    assert result["application_region"]["roles"]["primary"] == ["7"]
    assert result["application_region"]["windows"][0]["role"] == "primary"

def test_apps_cli_exposes_session_diagnostics_and_window_inventory():
    from jupyter_workdeck.apps_cli import build_parser

    parser = build_parser()
    assert parser.parse_args(["diagnostics", "session-1"]).session_id == "session-1"
    assert parser.parse_args(["windows", "session-1"]).session_id == "session-1"


def test_requested_scientific_app_templates_are_valid():
    import json

    from jupyter_workdeck.apps_catalog import validate_manifest

    path = Path("examples/apps/scientific-apps-templates.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    manifests = [validate_manifest(item, origin="example", manifest_path=str(path)) for item in payload["apps"]]
    assert [item.app_id for item in manifests] == [
        "vmd-demo-tools", "ovito-demo-tools", "vesta-module", "xmgrace-module"
    ]
