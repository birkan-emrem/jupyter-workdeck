from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.css").read_text(encoding="utf-8")


def test_editor_save_reads_from_active_tab_pane_not_global_duplicate_id():
    assert "function pdActivePane()" in JS
    assert "function pdActiveEditorBox()" in JS
    assert "let box=pdActiveEditorBox();let content=box?box.value:t.content;" in JS
    assert "let box=pdActiveEditorBox();\n  let content=box?box.value:t.content;" in JS
    assert "let box=$('#editorbox')" not in JS


def test_stable_preview_rebuilds_editor_panes_but_preserves_heavy_viewers():
    assert "function pdShouldPreserveMountedPane(t)" in JS
    assert "return t.kind==='browser' || (t.kind==='preview' && (p.kind==='pdf' || p.kind==='image'));" in JS
    assert "if(sp.panes[t.id] && !pdShouldPreserveMountedPane(t))" in JS
    assert "oldPane.replaceWith(newPane)" in JS


def test_focus_button_is_toolbar_button_not_absolute_overlay():
    assert "let bar=activePane.querySelector('.previewbar')||pv.querySelector('.previewbar');" in JS
    assert "bar.appendChild(btn);return" in JS
    assert "position:static!important" in CSS
    assert "margin-left:auto" in CSS
