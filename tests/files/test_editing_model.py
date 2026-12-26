from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_v19_one_file_one_tab_and_untitled_ui_present(tmp_path):
    (tmp_path / "a.py").write_text("print('a')\n")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id="sid", capability_token="tok")
    assert "One file = one tab" in html
    assert "function newUntitled" in html
    assert "+ Untitled" in html
    assert "Already open with unsaved changes" in html


def test_v19_save_as_dialog_present(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id="sid", capability_token="tok")
    assert "Save untitled file" in html
    assert "saveAsFromDialog" in html
    assert "Untitled buffer created" in html
