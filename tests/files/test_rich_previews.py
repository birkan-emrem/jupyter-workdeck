from pathlib import Path

from jupyter_workdeck.constants import EDITABLE_EXTENSIONS
from jupyter_workdeck.preview import preview_file
from jupyter_workdeck.security import SecurityContext

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")


def test_large_text_requires_explicit_override(tmp_path):
    path = tmp_path / "large.txt"
    path.write_text("x" * 600_000, encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path)

    normal = preview_file(path, ctx)
    assert normal["kind"] == "metadata"
    assert normal["large_text"] is True

    opened = preview_file(path, ctx, max_bytes=1_000_000, allow_large=True)
    assert opened["kind"] == "text"
    assert opened["text"]
    assert "Large-file" in opened.get("warning", "")


def test_large_preview_has_hard_ceiling(tmp_path):
    path = tmp_path / "very-large.txt"
    path.write_text("y" * 10_100_000, encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path)
    opened = preview_file(path, ctx, max_bytes=50_000_000, allow_large=True)
    assert len(opened["text"].encode()) <= 10_000_000
    assert opened["truncated"] is True


def test_svg_source_is_editable():
    assert ".svg" in EDITABLE_EXTENSIONS


def test_frontend_has_rich_preview_features():
    assert "function pd140Markdown" in JS
    assert "Open bounded preview" in JS
    assert "View/Edit source" in JS
    assert "application/x-workdeck-path" in JS
    assert "Drop to open" in JS
