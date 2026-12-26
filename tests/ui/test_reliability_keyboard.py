from pathlib import Path

from jupyter_workdeck.constants import VERSION
from jupyter_workdeck.operations import _duplicate_name

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_duplicate_names_are_shell_friendly_and_keep_compound_suffixes():
    assert _duplicate_name(Path("report.txt")) == "report_copy.txt"
    assert _duplicate_name(Path("report.txt"), 2) == "report_copy_2.txt"
    assert _duplicate_name(Path("archive.tar.gz")) == "archive_copy.tar.gz"
    assert _duplicate_name(Path("folder")) == "folder_copy"


def test_backup_actions_have_visible_states():
    assert "Loading backup history" in JS
    assert "No backups exist yet" in JS
    assert "Backup history failed" in JS
    assert "Loading backup diff" in JS
    assert "No backup exists for this file yet" in JS


def test_keyboard_shortcuts_are_focus_aware():
    assert "function pd136EditingTarget" in JS
    for key in ("ArrowDown", "ArrowUp", "Delete", "F2"):
        assert key in JS
    assert "key.toLowerCase()==='w'" in JS
    assert "key.toLowerCase()==='f'" in JS


def test_session_refresh_uses_transient_feedback():
    assert "pd136TransientNotice('Session updated')" in JS
    assert "pd136SessionButtonState" in JS
    assert "pdsession-notice'>Updated" in JS


def test_readme_mentions_release():
    assert f"Workdeck v{VERSION}" in README
