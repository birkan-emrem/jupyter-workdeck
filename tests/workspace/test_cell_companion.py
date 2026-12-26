import jupyter_workdeck as wd
from jupyter_workdeck.constants import VERSION
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_build_app_has_companion_script(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id='s', capability_token='t', companion=True)
    assert 'installCellCompanion' in html
    assert '📁 Workdeck' in html
    assert 'workdeck-direct-mount' in html
    assert 'mountDirect' in html
    assert 'hereCode' in html


def test_workspace_is_the_only_notebook_export():
    assert wd.__all__ == ["workspace"]
    assert callable(wd.workspace)
    assert wd.__version__ == VERSION
    assert wd._jupyter_server_extension_points() == [{"module": "jupyter_workdeck.server"}]
