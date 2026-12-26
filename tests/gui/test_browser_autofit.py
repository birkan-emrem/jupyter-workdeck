from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.css").read_text(encoding="utf-8")


def test_browser_autofit_and_remote_resize_hooks_exist():
    assert "function viewportSize()" in JS
    assert "ResizeObserver" in JS
    assert "api('resize'" in JS
    assert "JUPYTER_WORKDECK LENS" not in JS  # visible label is assembled as LENS
    assert "data-lens-mode=\"sync\"" in JS
    assert "function syncRemoteSize(force = false)" in JS
    assert "rfb.scaleViewport = false" in JS


def test_browser_css_prevents_viewport_scroll():
    assert ".pdb-viewport" in CSS
    assert "overflow:hidden" in CSS
    assert "min-height:0" in CSS
    assert ".pdb-local-frame" in CSS
    assert ".pdb-screen" in CSS


def test_browser_resize_backend_is_available_in_dedicated_api():
    server = (ROOT / "src" / "jupyter_workdeck" / "server.py").read_text(encoding="utf-8")
    manager = (ROOT / "src" / "jupyter_workdeck" / "browser_manager.py").read_text(encoding="utf-8")
    assert 'action == "resize"' in server
    assert "browser_manager.resize" in server
    assert "def resize(" in manager
