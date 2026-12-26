from pathlib import Path

from jupyter_workdeck.constants import VERSION

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.css").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
RELEASE = (ROOT / "RELEASE.md").read_text(encoding="utf-8")
CONTRACT = (ROOT / "docs" / "FRONTEND_CONTRACT.md").read_text(encoding="utf-8")
SESSION_REPORT = (ROOT / "docs" / "SESSION_REPORT.md").read_text(encoding="utf-8")


def test_top_search_updates_file_list_without_full_render():
    assert "onclick='reviewActive()'>Review changes" in JS
    assert "oninput='pd134FilterInput(this)'" in JS
    body = JS.rsplit("function pd134FilterInput(input){", 1)[1].split("state.sessionBusy", 1)[0]
    assert "updateFileListOnly();" in body
    assert "render()" not in body
    assert "ev.stopImmediatePropagation();" in JS
    assert "pd134FilterInput(t);" in JS


def test_session_refresh_has_visible_progress_and_completion():
    assert "function pd134RefreshSession(){return loadSessionLens(true)}" in JS
    assert "Refreshing Session Lens…" in JS
    assert "Updated '+pd134SessionTime" in JS
    assert "pdsession-notice" in JS
    assert ".pdsession-notice" in CSS


def test_session_export_opens_report_in_right_pane():
    assert "path:'session-report://'" in JS
    assert "typeKind:'Session Report'" in JS
    assert "Session Report opened in a right-pane tab" in JS
    assert "a.download=name" in JS  # retained historical implementation exists, but final override uses a tab
    final_export = JS.rsplit("exportSessionReport=async function(format='markdown'){", 1)[1].split("const renderSessionDrawer_before_v134", 1)[0]
    assert "document.createElement('a')" not in final_export
    assert "openTab({" in final_export


def test_responsive_classes_prioritize_content_and_actions():
    assert "function pd134ApplyResponsiveClasses()" in JS
    assert "browser.classList.toggle('pd134-narrow'" in JS
    assert "preview.classList.toggle('pd134-compact'" in JS
    assert "toolbar.classList.toggle('pd134-compact'" in JS
    assert ".browser.pd134-narrow .filehead" in CSS
    assert ".browser.pd134-compact .filehead" in CSS
    assert ".preview.pd134-narrow .pd-primary-actions" in CSS
    assert ".toolbar.pd134-compact .search" in CSS


def test_docs_describe_v134_behavior():
    assert f"Workdeck v{VERSION}" in README
    assert "Review changes" in README
    assert "Files" in RELEASE
    assert "Commands" in RELEASE
    assert "Session Export opens" in CONTRACT
    assert "opens it in a right-pane preview tab" in SESSION_REPORT
