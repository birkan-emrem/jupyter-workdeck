from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = (ROOT / "src/jupyter_workdeck/frontend/desktop.js").read_text(encoding="utf-8")
APPS = (ROOT / "src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")
BROWSER_RUNTIME = (ROOT / "src/jupyter_workdeck/browser_runtime.py").read_text(encoding="utf-8")
DISPLAY = (ROOT / "src/jupyter_workdeck/gui_runtime/display.py").read_text(encoding="utf-8")


def test_desktop_normalizes_to_one_pane_container():
    assert "wd014NormalizePreviewPanes" in DESKTOP
    assert "querySelectorAll(':scope > .tabbody')" in DESKTOP
    assert "seen.has(id)" in DESKTOP


def test_apps_search_does_not_render_entire_shell_per_character():
    assert "state.query = event.target.value; updateSearchResults()" in APPS
    assert "function updateSearchResults" in APPS


def test_managed_firefox_startup_does_not_request_new_instance():
    startup = BROWSER_RUNTIME.split("def start_browser_session", 1)[1]
    assert '[c.firefox, "--profile", profile' in startup
    assert '[c.firefox, "--new-instance"' not in startup
    assert "_navigate_with_xdotool" in BROWSER_RUNTIME


def test_apps_has_single_window_fitting_and_maximize_support():
    assert "def fit_application_window" in DISPLAY
    assert "maximized_vert,maximized_horz" in DISPLAY
    assert "visible_windows" in DISPLAY


def test_browser_xdotool_navigation_targets_existing_window(monkeypatch):
    from types import SimpleNamespace

    from jupyter_workdeck import browser_runtime

    calls = []
    monkeypatch.setattr(browser_runtime.shutil, "which", lambda name: "/usr/bin/xdotool" if name == "xdotool" else None)
    monkeypatch.setattr(
        browser_runtime.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="42\n", stderr=""),
    )
    monkeypatch.setattr(browser_runtime, "run_quiet", lambda command, env=None: calls.append(command) or True)
    titles = iter(["Old page", "New page"])
    monkeypatch.setattr(browser_runtime, "_xdotool_window_title", lambda *args, **kwargs: next(titles, "New page"))
    assert browser_runtime._navigate_with_xdotool(
        "https://example.com", {"display": ":90", "url": "https://old.example"}
    ) is True
    assert any(command[-1] == "ctrl+l" for command in calls)
    assert any("https://example.com" in command for command in calls)
    assert not any("firefox" in " ".join(command).lower() for command in calls)


def test_fit_application_window_chooses_largest_matching_window(monkeypatch):
    from jupyter_workdeck.gui_runtime import display

    monkeypatch.setattr(display.shutil, "which", lambda name: f"/usr/bin/{name}" if name in {"xdotool", "wmctrl"} else None)
    monkeypatch.setattr(display, "visible_windows", lambda *args, **kwargs: [
        {"id": "10", "title": "Helper", "class": "PyMOL", "width": 300, "height": 200},
        {"id": "11", "title": "PyMOL", "class": "pymol", "width": 900, "height": 600},
    ])
    calls = []
    monkeypatch.setattr(display, "run_quiet", lambda command, env=None: calls.append(command) or True)
    monkeypatch.setattr(display, "_window_geometry", lambda *args, **kwargs: (1400, 800))
    monkeypatch.setattr(display.time, "sleep", lambda _seconds: None)
    changed, geometry, target, method = display.fit_application_window(
        ":90", 1400, 800, class_candidates=("PyMOL",), title_pattern="PyMOL", maximize=True
    )
    assert changed is True
    assert geometry == (1400, 800)
    assert target and target["id"] == "11"
    assert method == "wmctrl-maximize-once"
    assert any("maximized_vert,maximized_horz" in " ".join(command) for command in calls)
