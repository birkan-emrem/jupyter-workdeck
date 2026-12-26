from inspect import signature
from pathlib import Path

import pytest

from jupyter_workdeck import workspace
from jupyter_workdeck.browser_runtime import check
from jupyter_workdeck.browser_ui import build_browser
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_desktop_payload_and_signature_have_no_browser_configuration(tmp_path: Path):
    ctx = SecurityContext(safe_root=tmp_path)
    html = build_app(tmp_path, ctx)
    desktop_params = signature(workspace).parameters

    for name in ("browser", "browser_home", "browser_mode"):
        assert name not in signature(build_app).parameters
        assert name not in desktop_params
    assert '"browserEnabled"' not in html
    assert '"browserHome"' not in html
    assert "pdOpenBrowserApp" not in html
    assert "pd-browser-button" not in html


def test_desktop_rejects_removed_browser_arguments(tmp_path: Path):
    with pytest.raises(TypeError, match="unexpected keyword argument 'browser'"):
        workspace(path=tmp_path, browser=True)


def test_browser_panel_waits_for_explicit_launch():
    params = signature(build_browser).parameters
    assert params["url"].default is None
    assert params["auto_start"].default is None


def test_browser_check_returns_structured_status():
    status = check("auto")
    data = status.to_dict()
    assert "mode" in data
    assert "firefox" in data
    assert "missing" in data


def test_standalone_browser_contains_dedicated_api_and_renderers():
    html = build_browser("https://docs.python.org", mode="auto")
    assert "Workdeck Browser" in html
    assert "/browser/api/v1/" in html
    assert "mountDirectNoVnc" in html
    assert "mountLocalIframe" in html
    assert "pdb-viewport" in html


def test_desktop_frontend_has_no_browser_code():
    js = Path("src/jupyter_workdeck/frontend/desktop.js").read_text(encoding="utf-8")
    css = Path("src/jupyter_workdeck/frontend/desktop.css").read_text(encoding="utf-8")

    for token in (
        "pdOpenBrowserApp",
        "pdBrowserEnabled",
        "pdBrowserFitSoon",
        "pd-browser-button",
        "browserEnabled",
        "browserHome",
        "browserMode",
    ):
        assert token not in js
    for token in (".pd-url", ".pd-zoom-btn", ".pd-fit-btn"):
        assert token not in css
