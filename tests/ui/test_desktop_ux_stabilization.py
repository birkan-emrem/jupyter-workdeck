from pathlib import Path

from jupyter_workdeck.constants import VERSION

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.css").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
RELEASE = (ROOT / "RELEASE.md").read_text(encoding="utf-8")


def test_find_typing_does_not_full_render_active_pane():
    assert "v1.3.3 Desktop UX stabilization" in JS
    assert "function setFind(q){" in JS
    assert "pd133UpdateFindHighlights();" in JS
    assert "pd133UpdateFindStatus(t);" in JS
    set_find_body = JS.rsplit("function setFind(q){", 1)[1].split("function findNext", 1)[0]
    assert "render()" not in set_find_body
    assert "pdSyncStablePreview()" not in set_find_body


def test_properties_panel_is_scrollable():
    assert "propscroll" in JS
    assert "<div class='previewcontent propscroll'>" in JS
    assert ".propscroll{overflow:auto!important" in CSS
    assert ".propgrid" in CSS


def test_editor_toolbar_uses_primary_actions_and_more_menu():
    assert "function pd133EditorBar(t)" in JS
    assert "pd-primary-actions" in JS
    assert "pd-more-menu" in JS
    assert "Diff backup" in JS
    assert "History" in JS
    assert "viewerControls(t,'editor')" in JS
    assert ".previewbar,.compact-previewbar,.editorbar{flex-wrap:wrap!important" in CSS


def test_confusing_untitled_button_removed_from_main_toolbar():
    assert "+ Untitled</button>" not in JS
    assert "+ File</button><button class='btn' onclick='createFolder()'>+ Folder</button>" in JS


def test_docs_describe_desktop_ux_stabilization():
    assert f"Workdeck v{VERSION}" in README
    assert "Review changes" in README
    assert "Find" in README
    assert "Properties" in README
