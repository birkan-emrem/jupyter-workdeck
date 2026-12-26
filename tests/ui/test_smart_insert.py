import pytest

from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError
from jupyter_workdeck.snippets import direct_content_policy, file_content_for_cell, load_snippet
from jupyter_workdeck.ui import build_app


def test_direct_content_blocks_csv_pdf_images(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    for name in ["data.csv", "paper.pdf", "plot.png", "model.pt", "notebook.ipynb"]:
        p = tmp_path / name
        p.write_text("dummy", encoding="utf-8")
        with pytest.raises(WorkdeckSecurityError):
            file_content_for_cell(p, ctx)


def test_direct_content_allows_text_code(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    py = tmp_path / "script.py"
    py.write_text("x = 1\n", encoding="utf-8")
    assert file_content_for_cell(py, ctx) == "x = 1\n"
    md = tmp_path / "README.md"
    md.write_text("# title\n", encoding="utf-8")
    code = file_content_for_cell(md, ctx)
    assert "markdown_text" in code
    assert "# title" in code


def test_loader_snippets_for_binary_and_data_files(tmp_path):
    assert "pd.read_csv" in load_snippet(tmp_path / "data.csv")
    assert "display(Image" in load_snippet(tmp_path / "plot.png")
    assert "IFrame" in load_snippet(tmp_path / "paper.pdf")
    assert "json.loads" in load_snippet(tmp_path / "notebook.ipynb")
    assert direct_content_policy(tmp_path / "data.csv") == "blocked"


def test_ui_has_context_aware_insert_labels(tmp_path):
    (tmp_path / "script.py").write_text("x=1")
    (tmp_path / "data.csv").write_text("a,b\n1,2\n")
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id="sid", capability_token="tok")
    assert "Insert Python code into next cell" in html
    assert "Insert pandas read_csv cell" in html
    assert "Direct content insertion is disabled" in html
    assert "v1.9.2 smart insert rules" in html
