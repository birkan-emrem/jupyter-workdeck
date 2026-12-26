from pathlib import Path


def test_terminal_ui_uses_xterm_and_ordered_input(tmp_path):
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.terminal_ui import build_terminal_app

    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_terminal_app(tmp_path, ctx, session_id="sid", capability_token="tok")

    assert "Copyright (c) 2014 The xterm.js authors" in html
    assert "Terminal({" in html
    assert "term.onData" in html
    assert "sendQueued" in html
    assert "new WebSocket" in html
    assert "type:'input'" in html
    assert "PTY · WebSocket" in html
    assert "terminal_resize" in html
    assert "terminal_status" in html
    assert "cdn.jsdelivr.net" not in html


def test_terminal_ui_does_not_render_by_stripping_ansi(tmp_path):
    from jupyter_workdeck.security import SecurityContext
    from jupyter_workdeck.terminal_ui import build_terminal_app

    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True)
    html = build_terminal_app(tmp_path, ctx, session_id="sid", capability_token="tok")

    assert "term.write(s)" in html
    assert "function ansiToText" not in html
    assert "el.innerHTML=esc(ansi" not in html


def test_workspace_opens_full_terminals(workspace_payload):
    for name in ("terminal", "terminal2", "terminal3"):
        data = workspace_payload()["tools"][name]
        assert data["xtermVersion"]
        assert data["managed"] and not data["stopOnUnload"]
        assert data["slot"] == name


def test_terminal_sessions_serializes_writes_and_sets_truecolor():
    src = Path("src/jupyter_workdeck/terminal_sessions.py").read_text()
    assert "write_lock" in src
    assert "with self.write_lock" in src
    assert 'COLORTERM", "truecolor"' in src
    assert 'JUPYTER_WORKDECK_TERMINAL"' in src
