from inspect import signature
from pathlib import Path

from jupyter_workdeck import workspace
from jupyter_workdeck.ui import build_app

ROOT = Path(__file__).resolve().parents[2]
DESKTOP_JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
DESKTOP_CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.css").read_text(encoding="utf-8")
SERVER = (ROOT / "src" / "jupyter_workdeck" / "server.py").read_text(encoding="utf-8")


def test_desktop_contract_has_no_browser_fields_or_compatibility_arguments():
    for callable_ in (build_app, workspace):
        params = signature(callable_).parameters
        assert "browser" not in params
        assert "browser_home" not in params
        assert "browser_mode" not in params
    core = (ROOT / "src" / "jupyter_workdeck" / "core.py").read_text(encoding="utf-8")
    assert "_launch_legacy_browser" not in core
    assert "desktop(..., browser=True)" not in core


def test_desktop_assets_have_no_browser_launcher_or_legacy_styles():
    for token in (
        "pdOpenBrowserApp",
        "pdBrowserEnabled",
        "pdBrowserFitSoon",
        "pd-browser-button",
        "browserEnabled",
        "browserHome",
        "browserMode",
    ):
        assert token not in DESKTOP_JS
    for token in (".pd-url", ".pd-zoom-btn", ".pd-fit-btn"):
        assert token not in DESKTOP_CSS


def test_browser_lifecycle_is_only_in_dedicated_handlers():
    generic = SERVER[SERVER.index("class WorkdeckHandler"):SERVER.index("class WorkdeckBrowserHandler")]
    assert "browser_manager." not in generic
    assert "open_firefox" not in generic
    assert "class WorkdeckBrowserAPIHandler" in SERVER
    assert "browser_manager.start" in SERVER
    assert "browser_manager.resize" in SERVER
    assert "browser_manager.stop" in SERVER


def test_new_browser_module_boundary_is_packaged_and_old_names_are_absent():
    assert not (ROOT / "src" / "jupyter_workdeck" / "browser.py").exists()
    assert not (ROOT / "src" / "jupyter_workdeck" / "browser_app.py").exists()
    assert (ROOT / "src" / "jupyter_workdeck" / "browser_ui.py").is_file()
    assert (ROOT / "src" / "jupyter_workdeck" / "browser_runtime.py").is_file()
    assert (ROOT / "src" / "jupyter_workdeck" / "browser_models.py").is_file()
    assert (ROOT / "src" / "jupyter_workdeck" / "browser_api.py").is_file()
    assert (ROOT / "src" / "jupyter_workdeck" / "browser_manager.py").is_file()
    assert (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").is_file()
    assert (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.css").is_file()
