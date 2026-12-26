import pytest

from jupyter_workdeck.security import (
    SecurityContext,
    WorkdeckSecurityError,
    authorize,
    detect_secrets,
)


def test_safe_inside_allowed(tmp_path):
    f = tmp_path / "a.txt"; f.write_text("x")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    assert authorize(f, "read", ctx) == f.resolve()


def test_safe_outside_blocked(tmp_path):
    root = tmp_path / "root"; root.mkdir()
    outside = tmp_path / "outside.txt"; outside.write_text("x")
    ctx = SecurityContext(mode="safe", safe_root=root, allow_actions=True)
    with pytest.raises(WorkdeckSecurityError):
        authorize(outside, "read", ctx)


def test_secret_detection():
    assert detect_secrets("OPENAI_API_KEY=abc")
