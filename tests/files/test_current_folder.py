from pathlib import Path

from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_companion_label_shortened(tmp_path: Path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id='s', capability_token='t', companion=True)
    assert '📁 Workdeck' in html
    assert 'Workdeck here</span>' not in html


def test_companion_uses_last_current_path(tmp_path: Path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, session_id='s', capability_token='t', companion=True)
    assert '__workdeck_last_current_path' in html
    assert 'publishCurrentPath()' in html
    assert 'if(!target) target=state.path' in html
