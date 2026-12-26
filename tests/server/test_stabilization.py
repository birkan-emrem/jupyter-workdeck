from __future__ import annotations

import base64
import json
import subprocess
import time
from html.parser import HTMLParser
from pathlib import Path

import pytest

import jupyter_workdeck.sessions as sessions
from jupyter_workdeck.core import _iframe_display_html
from jupyter_workdeck.gui_runtime.locking import FileOperationLock
from jupyter_workdeck.gui_runtime.process import (
    process_identity,
    process_identity_matches,
    terminate_managed_pid,
)
from jupyter_workdeck.html_utils import json_script
from jupyter_workdeck.security import SecurityContext, WorkdeckSecurityError
from jupyter_workdeck.server import _require_action_scope
from jupyter_workdeck.sessions import create_session, get_session, sign_payload, verify_token

ROOT = Path(__file__).resolve().parents[2]


def _ctx_from_session(session) -> SecurityContext:
    return SecurityContext(
        safe_root=session.root,
        allow_actions=session.allow_actions,
        editor=session.editor,
        allow_sensitive=session.allow_sensitive,
        max_insert_bytes=session.max_insert_bytes,
        max_edit_bytes=session.max_edit_bytes,
        session_id=session.session_id,
        token_version=session.token_version,
        audience=session.audience,
        scopes=session.scopes,
    )


def test_desktop_and_terminal_tokens_have_separate_capabilities(tmp_path: Path):
    desktop_session, _ = create_session(
        tmp_path,
        actions=True,
        editor=True,
        allow_sensitive=False,
        max_insert_bytes=100,
        max_edit_bytes=100,
        audience="desktop",
    )
    terminal_session, _ = create_session(
        tmp_path,
        actions=True,
        editor=False,
        allow_sensitive=False,
        max_insert_bytes=100,
        max_edit_bytes=100,
        audience="terminal",
    )

    assert "terminal.start" not in desktop_session.scopes
    assert "terminal.start" in terminal_session.scopes
    with pytest.raises(WorkdeckSecurityError, match="terminal capability audience"):
        _require_action_scope("terminal_start", _ctx_from_session(desktop_session))
    _require_action_scope("terminal_start", _ctx_from_session(terminal_session))
    with pytest.raises(WorkdeckSecurityError, match="desktop capability audience"):
        _require_action_scope("list", _ctx_from_session(terminal_session))


def test_legacy_tokens_are_desktop_only_and_explain_terminal_rerun(tmp_path: Path):
    now = time.time()
    session_id = "legacy-session"
    token = sign_payload(
        {
            "sid": session_id,
            "root": str(tmp_path),
            "actions": True,
            "editor": False,
            "allow_sensitive": False,
            "max_insert_bytes": 100,
            "max_edit_bytes": 100,
            "iat": now,
            "exp": now + 120,
        }
    )
    rebuilt = get_session(session_id, token)

    assert rebuilt.token_version == 1
    assert rebuilt.audience == "legacy-desktop"
    assert "files.actions" in rebuilt.scopes
    assert "terminal.start" not in rebuilt.scopes
    with pytest.raises(WorkdeckSecurityError, match=r"Rerun the workspace cell"):
        _require_action_scope("terminal_start", _ctx_from_session(rebuilt))


def test_v2_tokens_require_known_issuer_version_and_audience(tmp_path: Path):
    now = time.time()
    base = {
        "ver": 2,
        "iss": "wrong-issuer",
        "aud": "desktop",
        "scopes": ["files.read"],
        "sid": "metadata-test",
        "root": str(tmp_path),
        "iat": now,
        "exp": now + 120,
    }
    with pytest.raises(PermissionError, match="issuer"):
        verify_token(sign_payload(base))
    with pytest.raises(PermissionError, match="version"):
        verify_token(sign_payload({**base, "ver": 99, "iss": "jupyter-workdeck"}))
    with pytest.raises(PermissionError, match="metadata"):
        verify_token(sign_payload({**base, "iss": "jupyter-workdeck", "aud": "unknown"}))
    with pytest.raises(ValueError, match="audience"):
        create_session(
            tmp_path, actions=False, editor=False, allow_sensitive=False,
            max_insert_bytes=100, max_edit_bytes=100, audience="unknown",
        )

def test_revocation_is_persisted_without_rewriting_on_every_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    revocations = tmp_path / "revoked_sessions.json"
    monkeypatch.setattr(sessions, "_REVOCATIONS_PATH", revocations)
    monkeypatch.setattr(
        sessions,
        "_REVOCATIONS_LOCK",
        FileOperationLock(tmp_path / "revoked_sessions.lock"),
    )
    session, token = create_session(
        tmp_path,
        actions=False,
        editor=False,
        allow_sensitive=False,
        max_insert_bytes=100,
        max_edit_bytes=100,
    )
    sessions.revoke_session(session.session_id, session.expires_at)
    before = revocations.stat().st_mtime_ns
    with pytest.raises(PermissionError, match="Revoked"):
        get_session(session.session_id, token)
    assert revocations.stat().st_mtime_ns == before


def test_noncanonical_payload_base64_is_rejected(tmp_path: Path):
    now = time.time()
    payload = {
        "ver": 2,
        "iss": "jupyter-workdeck",
        "aud": "desktop",
        "scopes": ["files.read"],
        "sid": "canonical-test",
        "root": str(tmp_path),
        "iat": now,
        "exp": now + 120,
    }
    # Ensure the unpadded segment has unused trailing bits, which permits an
    # alternate textual base64url form that decodes to the same signed bytes.
    for padding in range(8):
        payload["padding"] = "x" * padding
        token = sign_payload(payload)
        payload_text, signature = token.split(".", 1)
        raw = base64.urlsafe_b64decode(payload_text + "=" * (-len(payload_text) % 4))
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        alternate = None
        for char in alphabet:
            if char == payload_text[-1]:
                continue
            candidate = payload_text[:-1] + char
            try:
                decoded = base64.urlsafe_b64decode(candidate + "=" * (-len(candidate) % 4))
            except Exception:
                continue
            if decoded == raw:
                alternate = candidate
                break
        if alternate is not None:
            with pytest.raises(PermissionError, match="encoding"):
                verify_token(alternate + "." + signature)
            return
    raise AssertionError("Could not construct a noncanonical base64url payload")


def test_json_script_round_trips_special_characters_without_html_entities():
    value = {
        "url": "https://example.test/?a=1&b=<tag>",
        "path": "folder/</script>/line\u2028separator",
    }
    encoded = json_script(value)

    assert "</script>" not in encoded.lower()
    assert "&amp;" not in encoded
    assert json.loads(encoded) == value


class _IframeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.attrs: dict[str, str | None] = {}

    def handle_starttag(self, tag: str, attrs):
        if tag == "iframe":
            self.attrs = dict(attrs)


def test_pin_id_remains_data_and_cannot_create_iframe_event_attributes():
    markup = _iframe_display_html(
        "<p>safe</p>",
        height=200,
        kind="desktop",
        pin=False,
        pin_id='main" autofocus onfocus="alert(1)',
    )
    parser = _IframeParser()
    parser.feed(markup)

    assert "id" in parser.attrs
    assert "autofocus" not in parser.attrs
    assert "onfocus" not in parser.attrs


def test_desktop_does_not_serialize_filesystem_objects_into_event_attributes():
    source = (ROOT / "src/jupyter_workdeck/frontend/desktop.js").read_text(encoding="utf-8")

    assert "onclick='wfOpen(${JSON.stringify" not in source
    assert "onclick='wsOpenResult(${JSON.stringify" not in source
    assert "data-wf-item=\"${dataJson(x)}\"" in source
    assert "data-ws-result=\"${dataJson(x)}\"" in source


def test_dark_context_menu_uses_theme_text_color():
    css = (ROOT / "src/jupyter_workdeck/frontend/desktop.css").read_text(encoding="utf-8")

    assert ".window[data-workdeck-shell] .menu button" in css
    assert "color:var(--text)" in css.replace(" ", "")


def test_apps_result_binding_is_not_recursive_and_binds_actions():
    source = (ROOT / "src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")
    block = source.split("function bindLibraryResults(scope = root) {", 1)[1].split(
        "function updateSearchResults", 1
    )[0]

    assert "bindLibraryResults();" not in block
    for selector in (
        "[data-app-id]",
        "[data-details]",
        "[data-launch]",
        "[data-open-session]",
        "[data-stop-session]",
    ):
        assert selector in block


def test_blocking_same_profile_firefox_remote_helper_is_removed():
    source = (ROOT / "src/jupyter_workdeck/browser_runtime.py").read_text(encoding="utf-8")
    assert "def _navigate_with_firefox_remote" not in source
    assert '"--new-tab", url' not in source


def test_process_identity_prevents_signaling_a_reused_pid():
    process = subprocess.Popen(["sleep", "30"], start_new_session=True)
    try:
        identity = process_identity(process.pid, expected_executable="sleep")
        if identity is None:
            pytest.skip("Process identity inspection is unavailable on this platform")
        assert process_identity_matches(process.pid, identity)
        tampered = dict(identity)
        tampered["start_time"] = str(identity["start_time"]) + "-different"
        assert not terminate_managed_pid(process.pid, tampered, timeout=0.1)
        assert process.poll() is None
        assert terminate_managed_pid(process.pid, identity, timeout=0.5)
        process.wait(timeout=2)
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=2)
