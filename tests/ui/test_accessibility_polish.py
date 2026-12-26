from jupyter_workdeck.ui import JS


def test_frontend_has_accessibility_post_render_layer():
    assert "function pdApplyA11y()" in JS
    assert "role','listbox'" in JS
    assert "role','menu'" in JS
    assert "role','dialog'" in JS
    assert "aria-live','polite'" in JS
    assert "Workdeck file editor" in JS


def test_frontend_file_rows_have_keyboard_navigation_handlers():
    assert "function pdBindA11yRowKeyboard()" in JS
    assert "ArrowDown" in JS
    assert "ArrowUp" in JS
    assert "ContextMenu" in JS
    assert "shiftKey&&ev.key==='F10'" in JS
