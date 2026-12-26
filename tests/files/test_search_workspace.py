from jupyter_workdeck.search import search_workspace
from jupyter_workdeck.security import SecurityContext


def test_search_workspace_finds_file_and_folder(tmp_path):
    (tmp_path / "outputs").mkdir()
    (tmp_path / "outputs" / "demo_results.csv").write_text("a,b\n1,2\n")
    ctx = SecurityContext(safe_root=tmp_path)
    out = search_workspace(tmp_path, "results", ctx)
    assert out["ok"] is True
    assert any(x["rel"] == "outputs/demo_results.csv" for x in out["results"])


def test_search_workspace_skips_workdeck_internal(tmp_path):
    (tmp_path / ".jupyter-workdeck").mkdir()
    (tmp_path / ".jupyter-workdeck" / "secret_results.txt").write_text("hidden")
    ctx = SecurityContext(safe_root=tmp_path)
    out = search_workspace(tmp_path, "secret", ctx)
    assert out["results"] == []
