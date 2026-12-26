from jupyter_workdeck.core import _resolve_from_cwd
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_resolve_dot_follows_changed_cwd_each_call(tmp_path, monkeypatch):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()

    monkeypatch.chdir(a)
    first, first_info = _resolve_from_cwd(".")

    monkeypatch.chdir(b)
    second, second_info = _resolve_from_cwd(".")

    assert first == a.resolve()
    assert second == b.resolve()
    assert first_info["python_cwd"] == str(a.resolve())
    assert second_info["python_cwd"] == str(b.resolve())


def test_workspace_has_no_cross_cell_companion(workspace_payload):
    assert workspace_payload()["tools"]["desktop"]["companion"] is False


def test_build_app_payload_can_disable_companion(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, companion=False)
    assert '"companion": false' in html


def test_workspace_follows_new_folder(monkeypatch, tmp_path, workspace_payload):
    folder = tmp_path / "another"
    folder.mkdir()
    first = workspace_payload()
    monkeypatch.chdir(folder)
    second = workspace_payload(path=".")
    assert first["safeRoot"] != second["safeRoot"]
    assert second["safeRoot"] == str(folder)
