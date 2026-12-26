from __future__ import annotations


def test_xvfb_canvas_uses_requested_size_without_dynamic_resize():
    from jupyter_workdeck.apps_runtime import _xvfb_canvas_size

    assert _xvfb_canvas_size(1280, 800, dynamic_resize_available=False) == (1280, 800)
    assert _xvfb_canvas_size(1440, 900, dynamic_resize_available=False) == (1440, 900)
    assert _xvfb_canvas_size(1280, 800, dynamic_resize_available=True) == (1920, 1200)


def test_current_display_size_falls_back_to_python_xlib(monkeypatch):
    import jupyter_workdeck.gui_runtime.display as display

    monkeypatch.setattr(display.shutil, "which", lambda _name: None)
    monkeypatch.setattr(display, "x11_display_size", lambda _display: (1440, 900))

    assert display.current_display_size(":91") == (1440, 900)


def test_vmd_uses_control_window_as_primary_title():
    from jupyter_workdeck.apps_catalog import validate_manifest
    from jupyter_workdeck.apps_runtime import _window_title_pattern

    manifest = validate_manifest({
        "id": "vmd-test",
        "title": "VMD",
        "source": "system",
        "command": ["vmd"],
    })
    assert _window_title_pattern(manifest) == "VMD Main"


def test_application_group_includes_all_managed_normal_windows():
    from jupyter_workdeck.apps_runtime import _application_windows_for_target

    target = {
        "id": "10", "pid": 101, "title": "VMD Main", "class": "VMD",
        "x": 700, "y": 20, "width": 350, "height": 700,
        "window_types": [],
    }
    viewport = {
        "id": "11", "pid": 102, "title": "VMD OpenGL Display", "class": "VMD",
        "x": 20, "y": 20, "width": 660, "height": 700,
        "window_types": [],
    }
    unrelated = {
        "id": "12", "pid": 999, "title": "Other", "class": "Other",
        "x": 0, "y": 0, "width": 800, "height": 600,
        "window_types": [],
    }

    group = _application_windows_for_target(
        [target, viewport, unrelated], target, process_ids=(101, 102)
    )

    assert {item["id"] for item in group} == {"10", "11"}


def test_root_background_uses_xlib_before_xsetroot(monkeypatch):
    import jupyter_workdeck.gui_runtime.display as display

    monkeypatch.setattr(display, "set_root_background_x11", lambda _display, _color: True)
    monkeypatch.setattr(display.shutil, "which", lambda _name: None)

    assert display.set_root_background(":91", "#18312E") is True
