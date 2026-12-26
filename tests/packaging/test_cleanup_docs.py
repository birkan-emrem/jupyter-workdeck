from pathlib import Path

from jupyter_workdeck.constants import VERSION

ROOT = Path(__file__).resolve().parents[2]


def test_source_archive_excludes_generated_files(tmp_path):
    from scripts.release_files import public_files

    for name in ("src/pkg/main.py", "src/pkg/__pycache__/x.pyc", "dist/output.whl",
                 "build/temp", "node_modules/dependency", "src/example.egg-info/PKG-INFO",
                 ".venv/bin/python", ".env"):
        item = tmp_path / name
        item.parent.mkdir(parents=True, exist_ok=True)
        item.touch()
    assert [rel for rel, _ in public_files(tmp_path)] == ["src/pkg/main.py"]
    assert (tmp_path / "node_modules/dependency").exists()


def test_plain_docs_mention_core_gui_flows():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"Workdeck v{VERSION}" in readme
    assert "workspace()" in readme
    assert "read-only by default" in readme
    assert "actions=True, editor=True" in readme
    assert "watch=True" in readme
    assert "monitor_cells=True" in readme
    assert "jobs_control=True" in readme
    assert "Review changes" in readme
    assert "review_before_save=True" not in readme


def test_unused_constants_removed():
    constants = (ROOT / "src" / "jupyter_workdeck" / "constants.py").read_text(encoding="utf-8")
    assert "DEFAULT_MAX_ITEMS" not in constants
    assert "MAX_WATCH_REFRESH_SECONDS" not in constants
    assert "MAX_SESSION_REFRESH_SECONDS" not in constants
