from __future__ import annotations

import json
from pathlib import Path

import pytest

from jupyter_workdeck.apps_api import catalog_api_response
from jupyter_workdeck.apps_catalog import (
    AppManifestError,
    _module_availability,
    availability,
    load_catalog,
    validate_manifest,
)
from jupyter_workdeck.apps_models import AppManifest
from jupyter_workdeck.apps_runtime import STATE_SCHEMA_VERSION, _launch_command
from jupyter_workdeck.gui_runtime.environment import module_environment, validate_module_names

ROOT = Path(__file__).resolve().parents[2]


def test_apps_module_release_boundary():
    assert STATE_SCHEMA_VERSION == 10


def test_module_manifest_validation_is_argument_based_and_rejects_shell_tokens():
    manifest = validate_manifest(
        {
            "id": "paraview-site",
            "title": "ParaView",
            "source": "module",
            "modules": ["paraview/5.12", "mesa/23.1"],
            "command": ["paraview", "--stereo"],
            "environment": {"LIBGL_ALWAYS_SOFTWARE": "1"},
        }
    )
    assert manifest.source == "module"
    assert manifest.modules == ("paraview/5.12", "mesa/23.1")
    assert manifest.command == ("paraview", "--stereo")
    with pytest.raises(AppManifestError):
        validate_manifest(
            {
                "id": "unsafe-module",
                "title": "Unsafe",
                "source": "module",
                "modules": ["good;touch/tmp/no"],
                "command": ["unsafe"],
            }
        )
    with pytest.raises(ValueError):
        validate_module_names(["bad module"])


def test_module_environment_uses_direct_backend_without_login_shell(monkeypatch):
    captured: dict[str, object] = {}

    def fake_load(modules, *, base=None, timeout=None):
        captured["modules"] = tuple(modules)
        captured["base"] = base
        captured["timeout"] = timeout
        return {"PATH": "/opt/paraview/bin:/usr/bin", "LOADEDMODULES": "paraview/5.12"}, {"backend": {"kind": "lmod"}}

    monkeypatch.setattr("jupyter_workdeck.gui_runtime.environment.load_module_environment", fake_load)
    env = module_environment(["paraview/5.12"])
    assert env["PATH"].startswith("/opt/paraview/bin")
    assert captured["modules"] == ("paraview/5.12",)
    assert captured["timeout"] is None
    module_environment(["paraview/5.12"], timeout=45)
    assert captured["timeout"] == 45

def test_admin_and_user_catalogs_merge_with_user_precedence(tmp_path: Path, monkeypatch):
    admin_dir = tmp_path / "admin"
    admin_dir.mkdir()
    (admin_dir / "science.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "apps": [
                    {
                        "id": "paraview",
                        "title": "Admin ParaView",
                        "source": "module",
                        "modules": ["paraview/5.12"],
                        "command": ["paraview"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    user_catalog = tmp_path / "catalog.json"
    user_catalog.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "apps": [
                    {
                        "id": "paraview",
                        "title": "User ParaView",
                        "source": "module",
                        "modules": ["paraview/5.13"],
                        "command": ["paraview"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_ADMIN_CATALOG_DIRS", str(admin_dir))
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(user_catalog))
    manifests, warnings = load_catalog()
    assert manifests["paraview"].title == "User ParaView"
    assert manifests["paraview"].origin == "user"
    assert manifests["paraview"].modules == ("paraview/5.13",)
    assert any("overrides" in warning for warning in warnings)


def test_module_availability_and_launch_resolve_executable_from_loaded_environment(monkeypatch):
    manifest = AppManifest(
        app_id="paraview",
        title="ParaView",
        description="",
        category="Visualization",
        source="module",
        modules=("paraview/5.12",),
        command=("paraview", "--mesa"),
    )
    monkeypatch.setattr("jupyter_workdeck.apps_catalog.module_environment", lambda modules, timeout=12.0: {"PATH": "/opt/paraview/bin"})
    monkeypatch.setattr("jupyter_workdeck.apps_catalog.shutil.which", lambda command, path=None: "/opt/paraview/bin/paraview" if command == "paraview" else None)
    _module_availability.cache_clear()
    checked = availability(manifest)
    assert checked.available is True
    assert checked.modules == ("paraview/5.12",)
    assert _launch_command(manifest, environment={"PATH": "/opt/paraview/bin"}) == [
        "/opt/paraview/bin/paraview",
        "--mesa",
    ]


def test_catalog_api_exposes_catalog_layers_without_accepting_commands():
    payload = catalog_api_response(
        {
            "schema_version": 1,
            "apps": [],
            "categories": [],
            "warnings": [],
            "catalog_path": "~/.jupyter-workdeck/apps/catalog.json",
            "catalog_sources": ["built-in", "/etc/jupyter-workdeck/apps.d/site.json"],
            "admin_catalog_dirs": ["/etc/jupyter-workdeck/apps.d"],
            "supported_sources": ["system", "conda", "module"],
        }
    )
    assert payload["supported_sources"] == ["system", "conda", "module"]
    assert payload["catalog_sources"][1].endswith("site.json")
    server = (ROOT / "src/jupyter_workdeck/server.py").read_text(encoding="utf-8")
    assert 'bounded_text(body, "working_directory"' in server
    assert 'body.get("modules")' not in server
    assert 'body.get("command")' not in server


def test_apps_frontend_has_module_badges_catalog_profile_and_working_directory():
    source = (ROOT / "src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")
    assert "Module ·" in source
    assert "APPLICATION PROFILE" in source
    assert "pda-detail-working-directory" in source
    assert "catalog_sources" in source
    assert "Custom executable" in source


def test_concurrent_catalog_updates_preserve_every_entry(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from jupyter_workdeck.apps_catalog import (
        remove_user_manifest,
        set_user_manifest_enabled,
        upsert_user_manifest,
        user_catalog_entries,
    )

    path = tmp_path / "catalog.json"
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(path))
    ids = [f"example-{index}" for index in range(12)]

    def save(name):
        upsert_user_manifest({"id": name, "title": name, "command": ["xterm"], "source": "system"})

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(save, ids))
        assert {item["id"] for item in user_catalog_entries()} == set(ids)
        assert all(pool.map(lambda key: set_user_manifest_enabled(key, False), ids))
        assert not any(item["enabled"] for item in user_catalog_entries())
        assert all(pool.map(remove_user_manifest, ids))
    assert user_catalog_entries() == []
    assert not list(tmp_path.glob("*.tmp*"))
