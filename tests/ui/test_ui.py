from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_html_builds(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=False)
    html = build_app(tmp_path, ctx)
    assert "Workdeck" in html
    assert "ROOT-SCOPED" in html
    assert "a.txt" in html
