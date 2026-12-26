from jupyter_workdeck.ui import JS


def test_recent_and_pin_ui_hooks_present():
    assert "v3.7.2 Recent files and pinned folders" in JS
    assert "Quick access" in JS
    assert "wfAddRecent" in JS
    assert "wfTogglePin" in JS
    assert "workdeck:'+kind+':'" in JS
    assert "Pin to quick access" in JS
