from pathlib import Path

from jupyter_workdeck.browser_api import browser_api_response
from jupyter_workdeck.browser_runtime import _clamp_browser_size
from jupyter_workdeck.core import _iframe_display_html

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.css").read_text(encoding="utf-8")
BROWSER = (ROOT / "src" / "jupyter_workdeck" / "browser_runtime.py").read_text(encoding="utf-8")
DISPLAY = (ROOT / "src" / "jupyter_workdeck" / "gui_runtime" / "display.py").read_text(encoding="utf-8")


def test_workdeck_lens_has_sync_fit_fill_pixel_and_zoom_modes():
    for mode in ("sync", "fit", "fill", "pixel"):
        assert f'data-lens-mode="{mode}"' in JS
    assert "function applyLens()" in JS
    assert "function syncRemoteSize(force = false)" in JS
    assert "function zoom(delta)" in JS
    assert ".pdb-lens" in CSS
    assert '.pdb-lens-modes button[data-active="true"]' in CSS


def test_cinema_and_immersive_fullscreen_are_separate_controls():
    assert "function toggleCinemaMode()" in JS
    assert "function toggleImmersiveMode()" in JS
    assert "document.documentElement" in JS
    assert "requestFullscreen" in JS
    assert "function sendRemoteFullscreen()" in JS
    assert "state.rfb.sendKey(0xffc8, 'F11')" in JS
    assert '.pdb-app[data-fullscreen="true"]' in CSS


def test_browser_iframe_explicitly_allows_fullscreen():
    markup = _iframe_display_html("<p>browser</p>", height=500, kind="browser")
    assert 'allow="fullscreen; clipboard-read; clipboard-write"' in markup
    assert "allowfullscreen" in markup


def test_browser_sizes_are_vnc_aligned():
    assert _clamp_browser_size(935, 479) == (932, 478)
    assert _clamp_browser_size(320, 220) == (320, 220)


def test_resize_response_exposes_real_resize_status():
    response = browser_api_response(
        {
            "ok": True,
            "running": True,
            "mode": "jupyter",
            "width": 1200,
            "height": 700,
            "remote_resized": True,
            "display_resized": True,
            "firefox_window_resized": True,
        }
    )
    assert response["remote_resized"] is True
    assert response["diagnostics"]["display_resized"] is True
    assert response["diagnostics"]["firefox_window_resized"] is True


def test_firefox_is_sized_at_launch_and_during_remote_resize():
    assert '"--width", str(width), "--height", str(height)' in BROWSER
    assert "def _resize_display(" in BROWSER
    assert "def _resize_firefox_windows(" in BROWSER
    assert '[xrandr, "--fb", f"{width}x{height}"]' in DISPLAY
