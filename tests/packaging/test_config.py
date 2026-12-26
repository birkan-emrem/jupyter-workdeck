from __future__ import annotations

import json

import pytest

from jupyter_workdeck import config_cli, diagnostics


def test_user_config_only(tmp_path, monkeypatch):
    folder = tmp_path / "user"
    monkeypatch.setenv("JUPYTER_CONFIG_DIR", str(folder))
    monkeypatch.setattr(config_cli.sys, "prefix", str(tmp_path / "prefix"))
    path = folder / "jupyter_server_config.d/jupyter_workdeck.json"
    assert config_cli.main(["enable", "--user"]) == 0
    assert not (tmp_path / "prefix").exists()
    assert json.loads(path.read_text())["ServerApp"]["jpserver_extensions"][
        "jupyter_workdeck.server"
    ]
    config_cli.main(["disable", "--user"])
    assert not path.exists()


def test_preserve_other_config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(config_cli, "_user_path", lambda: path)
    initial = {"ServerApp": {"jpserver_extensions": {"example": True}, "port": 8888}}
    path.write_text(json.dumps(initial))
    config_cli.enable(user=True)
    config_cli.disable(user=True)
    assert json.loads(path.read_text()) == initial
    path.write_text("{broken")
    assert config_cli.main(["enable", "--user"]) == 1
    assert path.read_text() == "{broken"


def test_unsupported_argument_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(config_cli.sys, "prefix", str(tmp_path / "prefix"))
    with pytest.raises(SystemExit):
        config_cli.main(["enable", "--use"])
    assert not list(tmp_path.iterdir())


def test_detection_of_broken_import(tmp_path, monkeypatch):
    # A namespace package exists but does not implement the symbols required by ASE.
    (tmp_path / "scipy").mkdir()
    (tmp_path / "scipy/__init__.py").write_text("")
    (tmp_path / "scipy/integrate.py").write_text("")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    result = diagnostics.inspect_server(tmp_path, probe=True)
    assert result["imports"]["scipy"]["ok"] is False
    assert "trapezoid" in result["imports"]["scipy"]["error"]
    assert "environ" not in result


def test_version_mismatch(monkeypatch, capsys):
    from types import SimpleNamespace

    monkeypatch.setattr(
        diagnostics.importlib.metadata,
        "distributions",
        lambda **kw: [SimpleNamespace(version=v) for v in ("8.1.0", "8.2.0")],
    )
    data = config_cli.print_diagnostics()
    assert data["distribution_versions"] == ["8.1.0", "8.2.0"]
    assert "disagree" in capsys.readouterr().out
