from importlib.resources import files
from pathlib import Path

from jupyter_workdeck.browser_ui import build_browser
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.terminal_ui import build_terminal_app
from jupyter_workdeck.ui import build_app

ROOT = Path(__file__).resolve().parents[2]
SHELL_JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "workdeck_shell.js").read_text(encoding="utf-8")
SHELL_CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "workdeck_shell.css").read_text(encoding="utf-8")
DESKTOP_JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
BROWSER_JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").read_text(encoding="utf-8")


def test_shared_shell_assets_are_packaged():
    frontend = files("jupyter_workdeck.frontend")
    assert (frontend / "workdeck_shell.js").is_file()
    assert (frontend / "workdeck_shell.css").is_file()
    for style in ("horizon", "platinum", "relay", "blockline", "canvas", "phosphor"):
        assert style in SHELL_JS or style in (frontend / "design_manifest.json").read_text(encoding="utf-8")
        assert f'data-workdeck-style="{style}"' in SHELL_CSS
    manifest = (frontend / "design_manifest.json").read_text(encoding="utf-8")
    assert "jupyter-workdeck-ui-style" in manifest
    assert "jupyter-workdeck-ui-appearance" in manifest
    assert "jupyter-workdeck-ui-density" in manifest
    assert "BroadcastChannel" in SHELL_JS


def test_desktop_uses_shared_shell_without_changing_workspace_contract(tmp_path):
    (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=False, editor=False)
    html = build_app(tmp_path, ctx, session_id="sid", capability_token="tok")
    assert "WorkdeckShell" in html
    assert "workdeck-design-manifest" in html
    assert '"style": "auto"' in html
    assert "applyWorkdeckDesign" in DESKTOP_JS
    assert "browser_start" not in DESKTOP_JS


def test_browser_uses_global_design_preferences():
    html = build_browser()
    assert "WorkdeckShell" in html
    assert 'data-workdeck-shell="browser"' in BROWSER_JS
    assert "Shell.setStyle" in BROWSER_JS
    assert "Shell.setAppearance" in BROWSER_JS
    assert "Shell.setDensity" in BROWSER_JS
    assert "Shell.subscribe" in BROWSER_JS


def test_terminal_uses_shared_shell_and_keeps_pty_actions(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_terminal_app(tmp_path, ctx, session_id="sid", capability_token="tok")
    assert "WorkdeckShell" in html
    assert "data-workdeck-shell='terminal'" in html
    assert "workdeck-terminal-select" in html
    assert "terminal_start" in html
    assert "terminal_input" in html
    assert "terminal_read" in html


def test_pinned_panels_follow_global_design_without_changing_pin_actions():
    core = (ROOT / "src" / "jupyter_workdeck" / "core.py").read_text(encoding="utf-8")
    pin = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "workdeck_pin.js").read_text(encoding="utf-8")
    assert "jupyter-workdeck-ui-style" in pin
    assert "workdeck-pin--dragging" in pin
    assert "workdeck-pin--resizing" in pin
    assert "inline.addEventListener" in pin
    assert "WorkdeckPin.mount" in core
