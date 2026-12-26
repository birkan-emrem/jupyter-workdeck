import os
from pathlib import Path

import pytest

from jupyter_workdeck import apps_catalog as cat
from jupyter_workdeck import apps_discovery as discovery
from jupyter_workdeck import apps_runtime as runtime


def program(folder, name="kate"):
    folder.mkdir(exist_ok=True, parents=True)
    file = folder / name
    file.write_text("#!/bin/sh\nexit 1\n")
    file.chmod(0o700)
    return file


def test_desktop_entries_and_cache(tmp_path, monkeypatch):
    folder = tmp_path / "applications"
    folder.mkdir()
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    for name, args in [("viewer", "%F"), ("skip", "--shell")]:
        program(tmp_path, name)
        (folder / f"{name}.desktop").write_text(
            f"[Desktop Entry]\nType=Application\nName=Demo\nExec={name} {args}\n"
        )
    result = discovery.discover("system", refresh=True)
    assert result["apps"] == [{"command": "viewer", "title": "Demo"}]
    program(tmp_path)
    assert len(discovery.discover("system", refresh=True)["apps"]) == 2


def test_environment_and_module_choices(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "_environments", lambda: {"demo": tmp_path})
    program(tmp_path / "bin")
    assert discovery.discover("conda", refresh=True)["options"] == ["demo"]
    assert discovery.discover("conda", "demo")["apps"][0]["command"] == "kate"
    mod = tmp_path / "modules" / "viewer"
    mod.mkdir(parents=True)
    (mod / "1.lua").touch()
    monkeypatch.setenv("MODULEPATH", str(mod.parent))
    monkeypatch.setattr(
        discovery,
        "module_environment",
        lambda names: {"PATH": str(tmp_path / "bin") + os.pathsep + os.environ["PATH"]},
    )
    assert discovery.discover("module")["options"] == ["viewer/1"]
    assert discovery.discover("module", "viewer/1")["apps"][0]["title"] == "Kate"
    with pytest.raises(ValueError):
        discovery.discover("module", "bad;name")


def test_create_does_not_replace_personal_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("JUPYTER_WORKDECK_APPS_CATALOG", str(tmp_path / "catalog.json"))
    item = dict(id="demo", title="Test", command=["kate"])
    cat.upsert_user_manifest(item, create=True)
    with pytest.raises(ValueError):
        cat.upsert_user_manifest({**item, "title": "Changed"}, create=True)
    assert cat.get_manifest("demo").title == "Test"


def test_file_launch_is_opt_in(monkeypatch, tmp_path):
    item = dict(id="demo", title="Test", command=["kate"])
    monkeypatch.setattr(runtime, "get_manifest", lambda name: cat.validate_manifest(item))
    with pytest.raises(ValueError, match="Open with"):
        runtime.launch_app_session("demo", open_file=str(tmp_path))
    item["metadata"] = {"accepts_files": True}
    with pytest.raises(ValueError, match="available"):
        runtime.launch_app_session("demo", open_file=str(Path("relative")))
