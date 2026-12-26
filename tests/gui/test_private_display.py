from __future__ import annotations

import os
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from jupyter_workdeck import browser_runtime
from jupyter_workdeck.gui_runtime import private_display as private
from jupyter_workdeck.gui_runtime.environment import resolve_gui_mode
from jupyter_workdeck.gui_runtime.viewer_auth import origin_allowed


def test_personal_computer_defaults_to_authenticated_viewer(monkeypatch):
    for key in ("JUPYTER_WORKDECK_GUI_MODE", "JUPYTER_WORKDECK_BROWSER_MODE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    assert resolve_gui_mode()[0] == "jupyter"
    assert resolve_gui_mode("local")[0] == "jupyter"
    assert browser_runtime._resolve_mode()[0] == "jupyter"


@pytest.mark.parametrize("key", ["OOD_PORT", "JUPYTERHUB_SERVICE_PREFIX", "ONDEMAND_VERSION"])
def test_proxy_always_uses_jupyter(monkeypatch, key):
    monkeypatch.setenv(key, "present")
    monkeypatch.setenv("JUPYTER_WORKDECK_GUI_MODE", "local")
    monkeypatch.setenv("JUPYTER_WORKDECK_BROWSER_MODE", "local")
    assert resolve_gui_mode("local")[0] == "jupyter"
    assert browser_runtime._resolve_mode()[0] == "jupyter"


def test_browser_does_not_disable_sandbox_or_export_jupyter_credentials(monkeypatch):
    monkeypatch.delenv("MOZ_DISABLE_CONTENT_SANDBOX", raising=False)
    monkeypatch.setenv("JUPYTER_TOKEN", "test")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "test")
    env = browser_runtime._managed_env(":97")
    assert "MOZ_DISABLE_CONTENT_SANDBOX" not in env
    assert "JUPYTER_TOKEN" not in env and "JUPYTERHUB_API_TOKEN" not in env
    assert env["DISPLAY"] == ":97"


@pytest.mark.skipif(os.name != "posix", reason="Linux viewer")
def test_private_fb_has_no_tcp_listener(tmp_path):
    tmp_path.chmod(0o700)
    path = private.viewer_path(tmp_path)
    command = private.viewer_command("x11vnc", ":97", path)
    assert command[command.index("-rfbport")+1] == "0"
    assert command[command.index("-unixsock")+1] == path
    assert "-no6" in command and "-noipv6" in command
    assert "-noremote" in command and "-norc" in command
    assert str(tmp_path / "display.auth") in command
    Path(path).touch()
    with pytest.raises(ValueError):
        private.checked_viewer_path(path)
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError):
        private.viewer_path(tmp_path)


@pytest.mark.skipif(os.name != "posix", reason="Linux viewer")
def test_failed_display_handshake_cleans_process(monkeypatch, tmp_path):
    tmp_path.chmod(0o700)
    proc = Mock(pid=96)
    launch = Mock(return_value=proc)
    stop = Mock()
    monkeypatch.setattr(private, "spawn_logged", launch)
    monkeypatch.setattr(private, "wait_for_x", lambda _: False)
    monkeypatch.setattr(private, "terminate_pid", stop)

    def fake_xauth(argv, **kwargs):
        assert argv[0] == "xauth"
        assert kwargs["input"].startswith("add :96 . ")
        Path(argv[2]).write_text("initialized")
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(private.subprocess, "run", fake_xauth)
    with pytest.raises(RuntimeError, match="did not start"):
        private.start_private_display("Xvfb", ":96", 800, 600, tmp_path, tmp_path / "display.log")
    stop.assert_called_once_with(96)
    cmd = launch.call_args.args[0]
    assert "-ac" not in cmd and "-auth" in cmd and "-nolisten" in cmd
    assert (tmp_path / "display.auth").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("value", ["null", "https://[", "https://example.test:bad", "file://example.test", "https://example.test/path"])
def test_non_http_origins_and_malformed_urls_are_rejected(value):
    assert not origin_allowed(value, {"Host": "example.test"}, {"allow_origin": "*"})


def test_configured_pattern_matches_whole_origin():
    settings = {"allow_origin_pat": r"https://public\.example"}
    assert origin_allowed("https://public.example", {}, settings)
    assert not origin_allowed("https://public.example.invalid", {}, settings)
