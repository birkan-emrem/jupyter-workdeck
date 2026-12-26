from jupyter_workdeck.preview import preview_file
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_medium_pdf_embeds_beyond_text_preview_limit(tmp_path):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n" + b"0" * 800_000)
    ctx = SecurityContext(tmp_path, allow_actions=False, editor=False, max_preview_bytes=500_000)
    data = preview_file(pdf, ctx)
    assert data["kind"] == "pdf"
    assert data["mime"] == "application/pdf"


def test_shared_design_picker_uses_canonical_controls(tmp_path):
    ctx = SecurityContext(tmp_path, allow_actions=False, editor=False)
    html = build_app(tmp_path, ctx, style="blockline", appearance="light")
    assert "renderDesignPicker" in html
    assert "class='designmenu'" in html
    assert "data-workdeck-style" in html
