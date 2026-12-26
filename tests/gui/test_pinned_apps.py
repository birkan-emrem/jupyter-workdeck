from pathlib import Path

from jupyter_workdeck.apps_ui import build_apps
from jupyter_workdeck.core import _iframe_display_html, _normalize_pin


def test_pin_normalization():
    assert _normalize_pin(True) == "top-right"
    assert _normalize_pin(False) == ""
    assert _normalize_pin(None) == ""
    assert _normalize_pin("bottom") == "bottom-center"
    assert _normalize_pin("right") == "top-right"
    assert _normalize_pin("top-center") == "top-center"
    assert _normalize_pin("float") == "free"


def test_pinned_iframe_wrapper_contains_controls():
    html = _iframe_display_html("<html></html>", height=300, kind="desktop", pin="bottom", pin_id="test")
    assert "workdeck-pin-desktop-test" in html
    assert "bottom-center" in html
    assert "workdeck-pin__resize" in html
    assert "workdeck-pin-snap" in html
    assert "Collapse" in html
    assert "Unpin" in html
    assert "Close" in html


def test_inline_iframe_has_no_pinned_wrapper():
    html = _iframe_display_html("<html></html>", height=300, kind="terminal", pin=False, pin_id="test")
    assert "<iframe" in html
    assert "workdeck-pin__header" not in html


def test_apps_is_a_standalone_pinned_application():
    html = build_apps(mode="jupyter")
    assert "workdeck-apps-root" in html
    assert "Workdeck Apps" in html
    desktop_source = (Path(__file__).resolve().parents[2] / "src/jupyter_workdeck/frontend/desktop.js").read_text(encoding="utf-8")
    assert "pdOpenAppsTab" not in desktop_source
    assert "appsEnabled" not in desktop_source
