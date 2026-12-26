from jupyter_workdeck._monitor import _MonitorStatus
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_sidebar_tabs_are_in_desktop_ui(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path)
    html = build_app(
        tmp_path,
        ctx,
        actions=True,
        editor=True,
        session=True,
        watch=True,
        snapshot=True,
    )
    assert "Sidebar cleanup" in html
    assert "pdSetSidebarTab" in html
    assert "Files" in html
    assert "Search" in html
    assert "Quick" in html
    assert "Templates" in html


def test_monitor_status_renders_pretty_html():
    status = _MonitorStatus({
        "enabled": True,
        "root": "/tmp/project",
        "track_files": True,
        "track_children": False,
        "capture_code": False,
        "total_events": 2,
        "running": False,
    })
    assert status["enabled"] is True
    assert "Workdeck Monitor" in status._repr_html_()
    assert "Choose Monitor" in status._repr_html_()
    assert "Workdeck Monitor enabled" in repr(status)
