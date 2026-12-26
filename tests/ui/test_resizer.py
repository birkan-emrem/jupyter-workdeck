from jupyter_workdeck.ui import CSS, JS


def test_resizer_overlay_present():
    ui = CSS + JS
    assert 'resize-overlay' in ui
    assert 'touchstart' in ui
    assert 'window.resizing iframe' in ui
    assert 'gridTemplateColumns' in ui
