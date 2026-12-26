import pytest

from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError
from jupyter_workdeck.snippets import file_content_for_cell, load_snippet


def test_py_content_insert_actual_code(tmp_path):
    p = tmp_path / "script.py"
    p.write_text("x = 1\nprint(x)\n")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    code = file_content_for_cell(p, ctx)
    assert code.startswith("x = 1")
    assert "%run" not in code


def test_large_content_blocked(tmp_path):
    p = tmp_path / "big.txt"
    p.write_text("x" * 200)
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True, max_insert_bytes=20)
    with pytest.raises(WorkdeckSecurityError):
        file_content_for_cell(p, ctx)


def test_load_snippet_csv_no_magic(tmp_path):
    p = tmp_path / "data.csv"
    s = load_snippet(p)
    assert "pd.read_csv" in s
    assert "%" not in s
