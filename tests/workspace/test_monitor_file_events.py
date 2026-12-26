from pathlib import Path

from jupyter_workdeck._monitor import _NotebookMonitor, record_file_event
from jupyter_workdeck.activity import activity_timeline


def test_monitor_reads_workdeck_file_events(tmp_path: Path):
    mon = _NotebookMonitor(root=tmp_path, track_files=True)
    target = tmp_path / "notes.txt"
    record_file_event(tmp_path, "write", target)
    data = mon.summary()
    assert data["total_events"] == 1
    assert data["file_events"] == 1
    event = data["events"][0]
    assert event["type"] == "file_action"
    assert event["action"] == "write"
    assert event["files"]["modified"][0]["path"] == "notes.txt"


def test_activity_timeline_includes_file_events(tmp_path: Path):
    from jupyter_workdeck._monitor import monitor

    monitor(tmp_path, quiet=True)
    record_file_event(tmp_path, "touch", tmp_path / "new.txt")
    data = activity_timeline(tmp_path)
    assert data["file_events"] >= 1
    assert any(row["type"] == "file" for row in data["events"])
