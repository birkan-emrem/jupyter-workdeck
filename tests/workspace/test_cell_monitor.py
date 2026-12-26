from pathlib import Path
from types import SimpleNamespace

from jupyter_workdeck._monitor import (
    _NotebookMonitor,
    diff_file_snapshots,
    monitor_status,
    stop_monitor,
)
from jupyter_workdeck.resources import get_session_lens
from jupyter_workdeck.security import SecurityContext


def test_diff_file_snapshots_reports_created_modified_deleted():
    before = {"a.txt": (1, 1.0), "b.txt": (2, 1.0)}
    after = {"a.txt": (3, 2.0), "c.txt": (4, 1.0)}
    diff = diff_file_snapshots(before, after)
    assert [x["path"] for x in diff["created"]] == ["c.txt"]
    assert [x["path"] for x in diff["modified"]] == ["a.txt"]
    assert [x["path"] for x in diff["deleted"]] == ["b.txt"]


def test_cell_monitor_records_duration_status_and_file_changes(tmp_path: Path):
    mon = _NotebookMonitor(root=tmp_path, track_files=True, capture_code=True)
    (tmp_path / "before.txt").write_text("old", encoding="utf-8")
    mon.before_cell(SimpleNamespace(raw_cell="Path('created.txt').write_text('x')"))
    (tmp_path / "created.txt").write_text("x", encoding="utf-8")
    (tmp_path / "before.txt").write_text("newer", encoding="utf-8")
    mon.after_cell(SimpleNamespace(error_in_exec=None, error_before_exec=None))
    data = mon.summary()
    assert data["enabled"] is True
    assert data["total_events"] == 1
    event = data["events"][0]
    assert event["status"] == "ok"
    assert event["duration_seconds"] >= 0
    assert event["code_preview"].startswith("Path(")
    assert any(x["path"] == "created.txt" for x in event["files"]["created"])
    assert any(x["path"] == "before.txt" for x in event["files"]["modified"])


def test_session_lens_includes_monitor_state(tmp_path: Path):
    stop_monitor()
    ctx = SecurityContext(safe_root=tmp_path)
    data = get_session_lens(tmp_path, ctx)
    assert "cell_monitor" in data
    assert data["cell_monitor"]["enabled"] is False
    assert monitor_status()["enabled"] is False
