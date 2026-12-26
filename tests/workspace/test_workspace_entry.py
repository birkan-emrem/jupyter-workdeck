from __future__ import annotations

import importlib.util
import inspect

import pytest

import jupyter_workdeck as wd
from jupyter_workdeck import _monitor
from jupyter_workdeck.sessions import get_session


def test_single_callable_even_after_server_import():
    from jupyter_workdeck import server

    assert callable(server._load_jupyter_server_extension)
    assert wd.__all__ == ["workspace"]
    assert {k for k, v in vars(wd).items() if not k.startswith("_") and callable(v)} == {
        "workspace"
    }
    assert all(
        arg.default is not inspect.Parameter.empty
        for arg in inspect.signature(wd.workspace).parameters.values()
    )


@pytest.mark.parametrize(
    "name",
    [
        "desktop",
        "jobs",
        "terminal",
        "browser",
        "apps",
        "here",
        "launcher",
        "where",
        "diagnose",
        "monitor",
        "monitor_status",
        "stop_monitor",
        "session_report",
    ],
)
def test_no_standalone_imports(name):
    assert not hasattr(wd, name)
    assert importlib.util.find_spec("jupyter_workdeck." + name) is None


def test_one_project_identity_and_distinct_tool_permissions(workspace_payload, tmp_path):
    simple = workspace_payload()
    explicit = workspace_payload("My Project", ".")
    assert simple["pin_id"] == explicit["pin_id"]
    assert simple["name"] == "My Project"
    assert simple["safeRoot"] == str(tmp_path.resolve())
    assert simple["pin_id"] != workspace_payload(actions=True)["pin_id"]
    tools = simple["tools"]
    assert set(tools) == {
        "desktop",
        "terminal",
        "terminal2",
        "terminal3",
        "apps",
        "browser",
        "jobs",
    }
    assert not tools["browser"]["autoStart"]
    assert tools["desktop"]["watch"] and not tools["desktop"]["companion"]
    jobs = get_session(tools["jobs"]["sessionId"], tools["jobs"]["capability"])
    assert "jobs.read" in jobs.scopes and "jobs.control" not in jobs.scopes
    assert (
        len(
            {
                tools[n]["capability"]
                for n in ("desktop", "jobs", "terminal", "terminal2", "terminal3")
            }
        )
        == 5
    )


def test_monitor_lifetime_is_explicit(workspace_payload, tmp_path):
    _monitor.stop_monitor()
    try:
        workspace_payload(monitor_cells=True)
        recording = _monitor._MONITOR
        assert recording is not None and not recording.capture_code
        workspace_payload(monitor_cells=True)
        assert _monitor._MONITOR is recording
        other = tmp_path / "other"
        other.mkdir()
        workspace_payload(path=other)
        assert _monitor._MONITOR is recording
        workspace_payload(monitor_cells=False)
        assert not _monitor.monitor_status()["enabled"]
    finally:
        _monitor.stop_monitor()


@pytest.mark.parametrize("flag", ["actions", "editor", "jobs_control", "monitor_cells", "watch"])
def test_text_cannot_silently_enable_an_option(workspace_payload, flag):
    with pytest.raises(TypeError, match=flag):
        workspace_payload(**{flag: "False"})


def test_reject_file_instead_of_granting_its_parent(workspace_payload, tmp_path):
    path = tmp_path / "readme.txt"
    path.touch()
    with pytest.raises(NotADirectoryError):
        workspace_payload(path=path, actions=True)


def test_invalid_options_do_not_start_monitor_or_create_sessions(workspace_payload, monkeypatch):
    from jupyter_workdeck import panels

    def unexpected(*args, **kwargs):
        pytest.fail("No sessions should have been created")

    monkeypatch.setattr(panels, "create_session", unexpected)
    monkeypatch.setattr(_monitor, "configure_cell_monitor", unexpected)
    for kwargs in (
        {"height": 0},
        {"pin": "nowhere"},
        {"refresh": "soon"},
        {"appearance": "invalid"},
    ):
        with pytest.raises(ValueError):
            workspace_payload(monitor_cells=True, **kwargs)
