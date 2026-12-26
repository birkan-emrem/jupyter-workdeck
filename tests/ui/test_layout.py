from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_compact_layout_and_menu_layer(tmp_path):
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style="horizon", appearance="light")
    assert "compact-body" in html
    assert "railfly" in html
    assert "menu-layer" in html
    assert "closeMenuOnly" in html

def test_natural_scroll_and_compact_viewer(tmp_path):
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style="blockline", appearance="light")
    assert "scrollbar-gutter:stable both-edges" in html
    assert "compact-previewbar" in html
    assert "scrollbars always work" in html
