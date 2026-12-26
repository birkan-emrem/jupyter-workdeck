import asyncio
import time
from types import SimpleNamespace

import pytest

from jupyter_workdeck import server, sessions
from jupyter_workdeck.gui_runtime import state
from jupyter_workdeck.security import SecurityContext


def test_terminal_checks_revocation_without_polling_for_each_key(tmp_path, monkeypatch):
    context = SecurityContext(tmp_path, session_id="example", expires_at=time.time() + 300)
    connection = SimpleNamespace(_terminal_check_at=0.0)
    calls = []

    def revoked(now):
        calls.append(now)
        return {} if len(calls) == 1 else {"example": now + 300}

    monkeypatch.setattr(sessions, "_prune_revocations", revoked)
    check = server.WorkdeckTerminalWebSocketHandler._check_authorization
    asyncio.run(check(connection, context))
    asyncio.run(check(connection, context))
    assert len(calls) == 1
    connection._terminal_check_at = 0.0
    with pytest.raises(PermissionError):
        asyncio.run(check(connection, context))
    assert len(calls) == 2


def test_terminal_expiry_is_immediate(tmp_path):
    connection = SimpleNamespace(_terminal_check_at=float("inf"))
    expired = SecurityContext(tmp_path, session_id="example", expires_at=time.time() - 10)
    with pytest.raises(PermissionError):
        asyncio.run(server.WorkdeckTerminalWebSocketHandler._check_authorization(connection, expired))


def test_gui_state_is_scoped_to_host_and_allocation(monkeypatch):
    monkeypatch.setattr(state.socket, "gethostname", lambda: "host-one")
    monkeypatch.setenv("SLURM_JOB_ID", "37")
    first = state.runtime_namespace()
    assert first == state.runtime_namespace()
    monkeypatch.setenv("SLURM_JOB_ID", "38")
    assert state.runtime_namespace() != first
    monkeypatch.setenv("SLURM_JOB_ID", "37")
    monkeypatch.setattr(state.socket, "gethostname", lambda: "host-two")
    assert state.runtime_namespace() != first


def test_missing_identity_is_not_recreated_from_pid(monkeypatch):
    from jupyter_workdeck import apps_runtime, browser_runtime

    for runtime in [apps_runtime, browser_runtime]:
        monkeypatch.setattr(runtime, "_capture_processes", lambda _: pytest.fail("unexpected adoption"))
        assert runtime._normalize_state({"vnc_pid": 123})["processes"] == {}


@pytest.mark.parametrize("record", [b"{", b"[]", b'{"revoked":null}', b'{"revoked":{"a":"NaN"}}'])
def test_invalid_revocations_are_preserved_and_refused(tmp_path, monkeypatch, record):
    path = tmp_path / "revoked_sessions.json"
    monkeypatch.setattr(sessions, "_REVOCATIONS_PATH", path)
    path.write_bytes(record)
    with pytest.raises(PermissionError):
        sessions._load_revocations_locked(time.time())
    assert path.read_bytes() == record


def test_private_state_rejects_linked_records(tmp_path):
    original = tmp_path / "record"
    original.write_bytes(b"{}")
    linked = tmp_path / "linked"
    linked.hardlink_to(original)
    with pytest.raises(PermissionError):
        sessions._read_private_file(linked, 1024)


@pytest.mark.parametrize("user,headers", [(None, {"Origin": "https://example.org"}), ("user", {})])
def test_websocket_requires_browser_and_authentication(user, headers, monkeypatch):
    from tornado.web import HTTPError

    async def prepare(self, **kwargs):
        self.current_user = user

    monkeypatch.setattr(server.JupyterHandler, "prepare", prepare)
    connection = object.__new__(server.WorkdeckAuthenticatedWebSocketHandler)
    connection.request = SimpleNamespace(headers=headers)
    with pytest.raises(HTTPError) as error:
        asyncio.run(connection.prepare())
    assert error.value.status_code == 403


def test_invalid_terminal_settings_revert_to_defaults(monkeypatch):
    from jupyter_workdeck.terminal_sessions import _terminal_limit

    monkeypatch.setenv("TERMINAL_LIMIT", "unknown")
    assert _terminal_limit("TERMINAL_LIMIT", 4, 1) == 4
    monkeypatch.setenv("TERMINAL_LIMIT", "-3")
    assert _terminal_limit("TERMINAL_LIMIT", 4, 1) == 1
