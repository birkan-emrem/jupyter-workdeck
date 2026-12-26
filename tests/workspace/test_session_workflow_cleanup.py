from pathlib import Path

from jupyter_workdeck._session_report import save_session_report
from jupyter_workdeck.constants import VERSION

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")


def test_root_scoped_badge_replaces_sandbox():
    assert ">ROOT-SCOPED<" in JS
    assert ">SANDBOX<" not in JS


def test_report_tabs_are_read_only():
    assert "readOnly:true" in JS
    assert "t.readOnly" in JS
    assert "t.typeKind==='Session Report'" in JS


def test_snapshot_toolbar_removed_and_actions_renamed():
    assert "renderChangeBar=function(){return ''}" in JS
    assert "Insert change summary" in JS
    assert "Reset baseline" in JS


def test_session_export_saves_report(tmp_path):
    data = {
        "timestamp": 0,
        "version": VERSION,
        "workspace": {
            "root": str(tmp_path), "files": 0, "folders": 0,
            "size_bytes": 0, "truncated": False,
        },
        "disk": {}, "process": {}, "cell_monitor": {},
        "terminal": {}, "activity": {},
        "mode": {"actions": True, "editor": True, "allow_sensitive": False},
        "warnings": [],
        "workspace_changes": {
            "added": [{"path": "new.txt"}],
            "modified": [], "deleted": [], "sizeDelta": 5,
        },
    }
    result = save_session_report(tmp_path, data, format="markdown")
    output = Path(result["path"])
    assert result["saved"] is True
    assert output.exists()
    assert output.parent == tmp_path / "workdeck-reports"
    assert output.name.startswith("session-report-")
    text = output.read_text(encoding="utf-8")
    assert "## Workspace Changes" in text
    assert "`+ new.txt`" in text
