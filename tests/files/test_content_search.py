from pathlib import Path

from jupyter_workdeck.search import search_workspace
from jupyter_workdeck.security import SecurityContext


def ctx(root: Path) -> SecurityContext:
    return SecurityContext(safe_root=root)


def test_content_search_finds_small_text_file(tmp_path):
    p = tmp_path / "notes.md"
    p.write_text("alpha\nneedle is here\nomega\n", encoding="utf-8")
    out = search_workspace(tmp_path, "needle", ctx(tmp_path), include_content=True)
    assert out["ok"] is True
    assert out["results"]
    assert out["results"][0]["match"] == "content"
    assert out["results"][0]["content_matches"][0]["line"] == 2


def test_content_search_skips_sensitive_by_default(tmp_path):
    p = tmp_path / ".env"
    p.write_text("SECRET_TOKEN=needle\n", encoding="utf-8")
    out = search_workspace(tmp_path, "needle", ctx(tmp_path), include_content=True)
    assert out["ok"] is True
    assert out["results"] == []
    assert out["skipped_sensitive"] >= 1


def test_name_search_still_works_without_reading_content(tmp_path):
    p = tmp_path / "needle.txt"
    p.write_text("no content match needed\n", encoding="utf-8")
    out = search_workspace(tmp_path, "needle", ctx(tmp_path), include_content=False)
    assert out["ok"] is True
    assert out["results"]
    assert out["results"][0]["match"] == "name"
