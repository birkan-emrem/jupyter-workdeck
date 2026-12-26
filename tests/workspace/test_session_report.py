import json
from pathlib import Path

from jupyter_workdeck._session_report import (
    build_session_report,
    render_session_markdown,
    save_session_report,
)
from jupyter_workdeck.constants import VERSION


def _sample_lens(root: str) -> dict:
    return {
        "ok": True,
        "version": VERSION,
        "timestamp": 1_700_000_000,
        "mode": {"actions": False, "editor": False, "allow_sensitive": False},
        "workspace": {"root": root, "files": 2, "folders": 1, "size_bytes": 1536, "truncated": False},
        "disk": {"free_bytes": 2 * 1024 * 1024},
        "process": {"pid": 123, "python": "3.12.0", "kernel_rss_bytes": 1024, "memory": {"percent_used": 42}},
        "warnings": ["example warning"],
        "cell_monitor": {"enabled": True, "total_events": 1, "running": False},
        "terminal": {"total_sessions": 1},
        "activity": {
            "total_events": 1,
            "cell_events": 1,
            "terminal_sessions": 0,
            "file_events": 1,
            "error_events": 0,
            "events": [
                {
                    "type": "cell",
                    "label": "Cell 1",
                    "status": "ok",
                    "timestamp": 1_700_000_000,
                    "summary": "ok · files +1",
                    "files": {"created": [{"path": "result.txt"}], "modified": [], "deleted": []},
                    "code_preview": "secret_code_should_not_be_in_markdown",
                }
            ],
        },
    }


def test_session_report_markdown_is_concise_and_safe(tmp_path: Path):
    text = render_session_markdown(_sample_lens(str(tmp_path)))
    assert "# Workdeck Session Report" in text
    assert f"Workdeck version: {VERSION}" in text
    assert "Workspace root:" in text
    assert "result.txt" in text
    assert "secret_code_should_not_be_in_markdown" not in text


def test_build_session_report_supports_markdown_and_json(tmp_path: Path):
    data = _sample_lens(str(tmp_path))
    md = build_session_report(data, format="markdown")
    js = build_session_report(data, format="json")
    assert md["filename"] == "workdeck_session_report.md"
    assert md["mime"] == "text/markdown"
    assert js["filename"] == "workdeck_session_report.json"
    parsed = json.loads(js["text"])
    assert parsed["version"] == VERSION


def test_workspace_session_report_can_write_markdown(tmp_path: Path):
    (tmp_path / "data.txt").write_text("hello", encoding="utf-8")
    out = Path(save_session_report(tmp_path, _sample_lens(str(tmp_path)))["path"])
    assert out.parent == tmp_path / "workdeck-reports"
    assert isinstance(out, Path)
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "# Workdeck Session Report" in text
    assert f"Workdeck version: {VERSION}" in text
