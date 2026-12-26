import pytest

from jupyter_workdeck import workspace
from jupyter_workdeck.design import APPEARANCE_IDS, DENSITY_IDS, STYLE_IDS
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_design_in_payload_and_css(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    ctx = SecurityContext(mode="safe", safe_root=tmp_path, allow_actions=False)
    html = build_app(tmp_path, ctx, style="relay", appearance="dark", density="compact")
    assert '"style": "relay"' in html
    assert '"appearance": "dark"' in html
    assert '"density": "compact"' in html
    assert 'data-workdeck-style' in html


def test_invalid_design_values_raise(tmp_path):
    with pytest.raises(ValueError):
        workspace(path=tmp_path, style="not-a-style")
    with pytest.raises(ValueError):
        workspace(path=tmp_path, appearance="blue")
    with pytest.raises(ValueError):
        workspace(path=tmp_path, density="tiny")


def test_canonical_design_registry():
    assert STYLE_IDS == ("horizon", "platinum", "relay", "blockline", "canvas", "phosphor")
    assert APPEARANCE_IDS == ("system", "light", "dark")
    assert DENSITY_IDS == ("compact", "comfortable")
