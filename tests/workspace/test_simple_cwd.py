from jupyter_workdeck.config_cli import collect_diagnostics
from jupyter_workdeck.constants import VERSION
from jupyter_workdeck.core import _resolve_from_cwd


def test_desktop_dot_uses_current_python_cwd(tmp_path, monkeypatch):
    project = tmp_path / "project"
    examples = project / "examples"
    examples.mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    monkeypatch.chdir(examples)

    chosen, info = _resolve_from_cwd(".")

    assert chosen == examples.resolve()
    assert info["python_cwd"] == str(examples.resolve())
    assert info["root_strategy"] == "cwd-only"
    assert info["launch_root"] == ""


def test_relative_path_resolves_from_cwd_not_project_root(tmp_path, monkeypatch):
    project = tmp_path / "project"
    examples = project / "examples"
    data = examples / "data"
    data.mkdir(parents=True)
    (project / ".git").mkdir()
    monkeypatch.chdir(examples)

    chosen, info = _resolve_from_cwd("data")

    assert chosen == data.resolve()
    assert info["base_used"] == str(examples.resolve())


def test_absolute_path_is_used_directly(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    target = tmp_path / "target"
    cwd.mkdir()
    target.mkdir()
    monkeypatch.chdir(cwd)

    chosen, info = _resolve_from_cwd(str(target))

    assert chosen == target.resolve()
    assert info["base_used"] == ""
    assert info["reason"] == "absolute path was used directly"


def test_workspace_reports_cwd(tmp_path, monkeypatch, workspace_payload):
    monkeypatch.chdir(tmp_path)
    result = workspace_payload()["tools"]["desktop"]
    assert result["pythonCwd"] == str(tmp_path.resolve())
    assert result["safeRoot"] == result["pythonCwd"]
    assert not result["launchRoot"]


def test_diagnostics_are_simple_cwd_focused(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = collect_diagnostics()
    assert data["workdeck_version"] == VERSION
    assert data["process_cwd"] == str(tmp_path.resolve())
    assert "launch_root_json" not in data
    assert "JUPYTER_WORKDECK_LAUNCH_ROOT" not in data
