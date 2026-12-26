from __future__ import annotations


def test_release_boundary():
    from jupyter_workdeck.apps_runtime import STATE_SCHEMA_VERSION

    assert STATE_SCHEMA_VERSION == 10


def test_new_strong_hint_window_can_recover_when_pid_metadata_is_missing(monkeypatch):
    from jupyter_workdeck.gui_runtime import display

    monkeypatch.setattr(display, "visible_windows", lambda *_args, **_kwargs: [
        {"id": "10", "pid": 0, "class": "Openbox", "title": "Desktop", "x": 0, "y": 0, "width": 1280, "height": 800},
        {"id": "22", "pid": 0, "class": "PyMOL", "title": "PyMOL", "x": 0, "y": 0, "width": 620, "height": 470},
    ])

    selected = display.select_application_window(
        ":91",
        class_candidates=("PyMOL",),
        title_pattern="PyMOL",
        process_ids=(123,),
        baseline_window_ids=("10",),
        allow_new_hint_match=True,
    )

    assert selected is not None
    assert selected["id"] == "22"
    assert selected["match_confidence"] == "medium"
    assert selected["match_reason"] == "new-window-class-title"


def test_preexisting_unowned_hint_window_is_not_selected(monkeypatch):
    from jupyter_workdeck.gui_runtime import display

    monkeypatch.setattr(display, "visible_windows", lambda *_args, **_kwargs: [
        {"id": "22", "pid": 0, "class": "PyMOL", "title": "PyMOL", "x": 0, "y": 0, "width": 620, "height": 470},
    ])

    selected = display.select_application_window(
        ":91",
        class_candidates=("PyMOL",),
        title_pattern="PyMOL",
        process_ids=(123,),
        baseline_window_ids=("22",),
        allow_new_hint_match=True,
    )

    assert selected is None


def test_stable_window_refreshes_process_inventory_each_attempt(monkeypatch):
    import jupyter_workdeck.apps_runtime as runtime

    inventories = iter([(100,), (100, 200), (100, 200), (100, 200)])
    seen: list[tuple[int, ...]] = []

    def provider() -> tuple[int, ...]:
        value = next(inventories)
        seen.append(value)
        return value

    def select(_display, **kwargs):
        process_ids = kwargs["process_ids"]
        if 200 not in process_ids:
            return None
        return {"id": "9", "pid": 200, "x": 1, "y": 1, "width": 600, "height": 450}

    monkeypatch.setattr(runtime.shutil, "which", lambda name: "/usr/bin/xdotool" if name == "xdotool" else None)
    monkeypatch.setattr(runtime, "select_application_window", select)
    monkeypatch.setattr(runtime.time, "sleep", lambda _value: None)

    selected, attempts, final_ids = runtime._stable_application_window(
        ":91",
        window_classes=("PyMOL",),
        title_pattern="PyMOL",
        process_ids_provider=provider,
        baseline_window_ids=(),
        env={"DISPLAY": ":91"},
        timeout=2,
    )

    assert selected is not None
    assert attempts == 4
    assert seen[0] == (100,)
    assert final_ids == (100, 200)


def test_application_region_crops_around_small_native_window_without_resizing(monkeypatch):
    import jupyter_workdeck.apps_runtime as runtime
    from jupyter_workdeck.apps_catalog import validate_manifest

    manifest = validate_manifest({
        "id": "pymol-test", "title": "PyMOL", "source": "system", "command": ["pymol"],
        "metadata": {"window_policy": "preserve-and-center", "window_margin": 32},
    })
    target = {"id": "7", "pid": 123, "x": 120, "y": 80, "width": 620, "height": 470,
              "match_confidence": "high", "match_reason": "managed-process"}
    monkeypatch.setattr(runtime, "_stable_application_window", lambda *_args, **_kwargs: (dict(target), 3, (123,)))
    monkeypatch.setattr(runtime, "_process_tree_pids", lambda _pid: {123})
    monkeypatch.setattr(runtime, "_process_group_pids", lambda _pid: (123,))
    monkeypatch.setattr(runtime, "visible_windows", lambda *_args, **_kwargs: [dict(target)])
    monkeypatch.setattr(runtime, "resize_display", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not resize")))

    result = runtime._prepare_application_window(
        manifest, ":91", width=1280, height=800, env={"DISPLAY": ":91"}, app_pid=123, session_id="session",
    )

    assert result["width"] == 1280 and result["height"] == 800
    assert result["framebuffer_resized"] is False
    assert result["application_region"]["x"] == 88
    assert result["application_region"]["y"] == 48
    assert result["application_region"]["width"] == 684
    assert result["application_region"]["height"] == 534

def test_xprop_pid_fallback_supports_client_leader(monkeypatch):
    from types import SimpleNamespace

    from jupyter_workdeck.gui_runtime import display

    monkeypatch.setattr(display.shutil, "which", lambda name: "/usr/bin/xprop" if name == "xprop" else None)

    def run(command, **_kwargs):
        property_name = command[-1]
        window_id = command[2]
        if property_name == "_NET_WM_PID" and window_id == "22":
            output = "_NET_WM_PID:  no such atom on any window.\n"
        elif property_name == "WM_CLIENT_LEADER":
            output = "WM_CLIENT_LEADER(WINDOW): window id # 0x2a\n"
        else:
            output = "_NET_WM_PID(CARDINAL) = 456\n"
        return SimpleNamespace(stdout=output)

    monkeypatch.setattr(display.subprocess, "run", run)

    pid, source = display._xprop_window_pid(":91", "22", env={"DISPLAY": ":91"})

    assert pid == 456
    assert source == "xprop-client-leader"
