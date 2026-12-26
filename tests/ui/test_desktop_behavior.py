import pytest

from jupyter_workdeck.operations import atomic_write, mkdir, read_for_editor
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError
from jupyter_workdeck.ui import build_app


def test_editor_capability_is_separate_from_destructive_actions(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("old", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=False, editor=True)

    assert read_for_editor(p, ctx)["content"] == "old"
    atomic_write(p, "new", ctx)
    assert p.read_text(encoding="utf-8") == "new"

    with pytest.raises(WorkdeckSecurityError):
        mkdir(tmp_path / "new_folder", ctx)


def test_desktop_ui_opens_editor_on_double_click_and_closes_menus(tmp_path):
    (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=False, editor=True)
    html = build_app(tmp_path, ctx, actions=False, editor=True, session_id="sid", capability_token="tok")

    assert "function pdCanEditFile" in html
    assert "if(pdCanEditFile(it))return editFile(it)" in html
    assert "pdEditButtonForTab" in html
    assert "closeMenuOnly();" in html
    assert "Open editor tab" in html
