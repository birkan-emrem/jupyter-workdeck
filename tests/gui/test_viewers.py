from jupyter_workdeck.preview import preview_file
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_pdf_preview_kind(tmp_path):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n% tiny test pdf\n")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    p = preview_file(pdf, ctx)
    assert p["kind"] == "pdf"
    assert p["mime"] == "application/pdf"
    assert p["data"]


def test_v16_ui_contains_splitter_and_zoom(tmp_path):
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style="relay", appearance="dark")
    assert "splitter" in html
    assert "viewercontrols" in html
    assert "zoomBy" in html
    assert "pdfembed" in html


def test_design_typography_tokens_present(tmp_path):
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style="phosphor", appearance="dark")
    assert "--workdeck-font" in html
    assert 'data-workdeck-style="phosphor"' in html


def test_pan_controls_present(tmp_path):
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style="horizon", appearance="light")
    assert "panviewer" in html
    assert "startPan" in html
    assert "Fit width" in html
    assert "togglePan" in html
