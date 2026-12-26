from jupyter_workdeck.operations import properties
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_properties_endpoint_data(tmp_path):
    f = tmp_path / "job.log"
    f.write_text("WARNING test\nERROR test\n", encoding="utf-8")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    info = properties(f, ctx)
    assert info["name"] == "job.log"
    assert info["line_count"] == 2
    assert "permissions" in info
    assert info["resolved"].endswith("job.log")


def test_v17_html_features_present(tmp_path):
    (tmp_path / "README.md").write_text("# Hello\n", encoding="utf-8")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style="horizon", appearance="light")
    assert "breadcrumbHtml" in html
    assert "showProperties" in html
    assert "findBar" in html
    assert "logHighlight" in html
    assert "propgrid" in html
