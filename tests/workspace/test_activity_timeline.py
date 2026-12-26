from jupyter_workdeck.activity import activity_timeline
from jupyter_workdeck.constants import VERSION


def test_activity_timeline_shape(tmp_path):
    data = activity_timeline(tmp_path)
    assert data["enabled"] in {True, False}
    assert isinstance(data["events"], list)
    assert "cell_events" in data
    assert "terminal_sessions" in data


def test_activity_timeline_in_session_lens(tmp_path):
    from jupyter_workdeck.resources import get_session_lens
    from jupyter_workdeck.security import SecurityContext

    ctx = SecurityContext(tmp_path, allow_actions=False, editor=False)
    data = get_session_lens(tmp_path, ctx)
    assert data["version"] == VERSION
    assert "activity" in data
    assert isinstance(data["activity"]["events"], list)
