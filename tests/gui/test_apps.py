from __future__ import annotations

import json
from pathlib import Path

import pytest

from jupyter_workdeck.apps_api import API_VERSION, app_session_response, catalog_api_response
from jupyter_workdeck.apps_catalog import AppManifestError, load_catalog, validate_manifest
from jupyter_workdeck.apps_models import AppManifest
from jupyter_workdeck.apps_runtime import _launch_command
from jupyter_workdeck.apps_ui import build_apps
from jupyter_workdeck.core import _iframe_display_html

ROOT = Path(__file__).resolve().parents[2]


def test_apps_panel_builder():
    assert callable(build_apps)
    assert build_apps.__module__ == "jupyter_workdeck.apps_ui"


def test_apps_ui_uses_shared_shell_and_dedicated_assets():
    page = build_apps(mode="jupyter", session_id="abc")
    assert "Workdeck Apps" in page
    assert "workdeck-apps-root" in page
    assert "WorkdeckShell" in page
    assert "launch-tile" in (ROOT / "src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")


def test_apps_reuses_pin_wrapper_with_fullscreen_permission():
    wrapped = _iframe_display_html(build_apps(), height=700, kind="apps", pin=True, pin_id="science")
    assert "workdeck-pin-apps-science" in wrapped
    assert "Workdeck Apps" in wrapped
    assert '"kind": "apps"' in wrapped
    assert "width: 980, height: 690" in wrapped
    assert "allowfullscreen" in wrapped


def test_manifest_validation_accepts_system_and_conda_argument_lists():
    system = validate_manifest({"id": "editor", "title": "Editor", "source": "system", "command": ["gedit", "--standalone"]})
    conda = validate_manifest({"id": "spyder-science", "title": "Spyder", "source": "conda", "conda_env": "science", "command": ["spyder"]})
    assert system.command == ("gedit", "--standalone")
    assert conda.conda_env == "science"
    with pytest.raises(AppManifestError):
        validate_manifest({"id": "bad id", "title": "Bad", "source": "system", "command": "xterm"})


def test_user_catalog_is_server_side_and_versioned(tmp_path: Path, monkeypatch):
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"schema_version": 1, "apps": [{"id": "science-spyder", "title": "Science Spyder", "source": "conda", "conda_env": "science", "command": ["spyder"]}]}), encoding="utf-8")
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(catalog))
    manifests, warnings = load_catalog()
    assert "science-spyder" in manifests
    assert not warnings


def test_conda_launch_is_argument_based_without_shell(monkeypatch):
    manifest = AppManifest(app_id="spyder", title="Spyder", description="", category="Development", source="conda", conda_env="science", command=("spyder", "--new-instance"))
    monkeypatch.setattr("jupyter_workdeck.apps_runtime.conda_executable", lambda: "/opt/conda/bin/conda")
    assert _launch_command(manifest) == ["/opt/conda/bin/conda", "run", "--no-capture-output", "-n", "science", "spyder", "--new-instance"]


def test_apps_api_envelopes_catalog_and_direct_novnc_session():
    catalog = catalog_api_response({"schema_version": 1, "apps": [], "categories": [], "warnings": [], "catalog_path": "/tmp/catalog.json"})
    assert catalog["api_version"] == API_VERSION == 1
    session = app_session_response({"ok": True, "running": True, "state": "running", "session_id": "abc", "app_id": "xterm", "app": {"id": "xterm", "title": "XTerm", "source": "system"}, "mode": "jupyter", "width": 900, "height": 600})
    assert session["viewer"]["renderer"] == "direct-novnc"
    assert session["viewer"]["websocket_path"] == "ws/abc"
    assert session["capabilities"]["stop"] is True


def test_server_registers_apps_page_api_assets_and_session_websocket():
    source = (ROOT / "src/jupyter_workdeck/server.py").read_text(encoding="utf-8")
    assert "WorkdeckAppsHandler" in source
    assert "WorkdeckAppsAPIHandler" in source
    assert "WorkdeckAppsAssetsHandler" in source
    assert "WorkdeckAppsWebSocketHandler" in source
    assert "apps_api_route" in source
    assert source.index("(apps_api_route, WorkdeckAppsAPIHandler)") < source.index("(action_route, WorkdeckHandler)")
    assert 'bounded_text(body, "app_id"' in source
    assert 'body.get("command")' not in source
