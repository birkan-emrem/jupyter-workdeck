from __future__ import annotations

import json
from pathlib import Path

from jupyter_workdeck.browser_manager import BrowserManager
from jupyter_workdeck.browser_runtime import _clamp_browser_size
from jupyter_workdeck.browser_ui import build_browser
from jupyter_workdeck.gui_runtime import (
    FileOperationLock,
    clamp_framebuffer_size,
    load_json_state,
    save_json_state,
)


def test_browser_panel_builder_and_internal_runtime_are_separate():
    assert callable(build_browser)
    assert build_browser.__module__ == "jupyter_workdeck.browser_ui"
    assert BrowserManager.__module__ == "jupyter_workdeck.browser_manager"


def test_shared_framebuffer_sizing_preserves_browser_alignment():
    assert clamp_framebuffer_size(935, 479) == (932, 478)
    assert _clamp_browser_size(935, 479) == (932, 478)


def test_shared_state_writer_is_atomic_and_private(tmp_path: Path):
    path = tmp_path / "runtime" / "session.json"
    save_json_state(path, {"state": "running", "pid": 10})
    assert json.loads(path.read_text(encoding="utf-8"))["state"] == "running"
    assert load_json_state(path) == {"state": "running", "pid": 10}
    assert not path.with_suffix(".json.tmp").exists()


def test_shared_file_lock_supports_nested_process_operations(tmp_path: Path):
    lock = FileOperationLock(tmp_path / "session.lock")
    with lock.held(), lock.held():
        assert lock.path.exists()
