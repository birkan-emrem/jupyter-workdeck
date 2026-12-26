from importlib.resources import files

from jupyter_workdeck.ui import CSS, JS, PATH_UTILS_JS, WORKDECK_SHELL_CSS, WORKDECK_SHELL_JS


def test_desktop_frontend_assets_are_packaged_and_loaded():
    frontend = files("jupyter_workdeck.frontend")
    assert (frontend / "workdeck_shell.css").read_text(encoding="utf-8") == WORKDECK_SHELL_CSS
    assert (frontend / "workdeck_shell.js").read_text(encoding="utf-8") == WORKDECK_SHELL_JS
    assert (frontend / "desktop.css").read_text(encoding="utf-8") == CSS
    assert (frontend / "desktop.js").read_text(encoding="utf-8") == JS
    assert (frontend / "path_utils.js").read_text(encoding="utf-8") == PATH_UTILS_JS
    assert "WorkdeckShell" in WORKDECK_SHELL_JS
    assert "[data-workdeck-shell]" in WORKDECK_SHELL_CSS
    assert "Workdeck" in JS
    assert ".window" in CSS
