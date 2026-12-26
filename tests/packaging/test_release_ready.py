from pathlib import Path

from jupyter_workdeck.sessions import get_session


def test_desktop_defaults_permissions(workspace_payload):
    data = workspace_payload()["tools"]["desktop"]
    assert data["actions"] is False
    assert data["editor"] is False
    session = get_session(data["sessionId"], data["capability"])
    assert session.allow_actions is False
    assert session.editor is False


def test_desktop_explicit_permissions(workspace_payload):
    data = workspace_payload(actions=True, editor=True)["tools"]["desktop"]
    assert data["actions"] is True
    assert data["editor"] is True
    session = get_session(data["sessionId"], data["capability"])
    assert session.allow_actions is True
    assert session.editor is True


def test_workspace_never_inherits_write_access(workspace_payload):
    workspace_payload(actions=True, editor=True)
    data = workspace_payload()
    assert not data["actions"] and not data["editor"] and not data["jobsControl"]
    assert not data["tools"]["jobs"]["controls"]


def test_release_readiness_files_exist():
    root = Path(__file__).resolve().parents[2]
    expected = [
        root / ".github" / "workflows" / "ci.yml",
        root / "RELEASE.md",
        root / "CONTRIBUTING.md",
        root / "docs" / "TESTING.md",
        root / "scripts" / "release_check.py",
    ]
    missing = [str(p.relative_to(root)) for p in expected if not p.exists()]
    assert not missing
