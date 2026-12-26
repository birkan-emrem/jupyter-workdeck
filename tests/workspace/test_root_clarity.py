from pathlib import Path

from jupyter_workdeck.core import _resolve_from_cwd
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_workspace_root_is_reported(tmp_path, monkeypatch, workspace_payload):
    monkeypatch.chdir(tmp_path)
    root, info = _resolve_from_cwd()
    assert root == tmp_path.resolve()
    assert info["python_cwd"] == str(root)
    assert workspace_payload()["safeRoot"] == str(root)


def test_ui_contains_root_clarity_payload(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, root_input='.', python_cwd=str(Path.cwd()))
    assert 'rootInput' in html
    assert 'pythonCwd' in html
    assert 'Sandbox root' in html
    assert 'cwd root' in html
