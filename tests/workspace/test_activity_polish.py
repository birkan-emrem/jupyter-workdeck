from jupyter_workdeck.activity import activity_timeline
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_activity_timeline_has_filter_metadata(tmp_path):
    data = activity_timeline(tmp_path, filter_by="files")
    assert data["filter"] == "files"
    assert "filters" in data
    assert "files" in data["filters"]
    assert "filtered_events" in data
    assert "file_events" in data
    assert "error_events" in data


def test_activity_timeline_ui_has_filters_and_file_actions(tmp_path):
    html = build_app(tmp_path, SecurityContext(tmp_path), session=True)
    assert "activityfilters" in html
    assert "setActivityFilter" in html
    assert "openActivityPath" in html
    assert "Created" in html
    assert "Modified" in html
    assert "Deleted" in html
