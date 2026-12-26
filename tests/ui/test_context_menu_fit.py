from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_context_menu_fit_helpers_present(tmp_path):
    (tmp_path / "a.py").write_text("print('a')\n")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id="sid", capability_token="tok")
    assert "function menuStyle" in html
    assert "menuMetrics" in html
    assert "max-height:${maxH}px" in html
    assert "overflow:auto" in html
    assert "cwd root" in html
