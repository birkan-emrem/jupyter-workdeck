"""Run a tiny command using a host executable and isolated launcher fixtures."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from jupyter_workdeck.apps_catalog import (
    availability,
    refresh_availability_caches,
    validate_manifest,
)
from jupyter_workdeck.apps_runtime import _launch_base_environment, _launch_command

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX launcher adapters")


def script(path, body):
    path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
    path.chmod(0o700)
    return path


@pytest.mark.parametrize("source", ["system", "conda", "module"])
def test_launch_isolated_tool(tmp_path, monkeypatch, source):
    refresh_availability_caches()
    monkeypatch.setenv("JUPYTER_WORKDECK_MODULE_CACHE_TTL", "0")
    monkeypatch.setenv("WORKDECK_FIXTURE_BIN", str(tmp_path))
    monkeypatch.delenv("WORKDECK_SOURCE", raising=False)
    # A source checkout must also be visible to the isolated module helper.
    pkg_root = Path(__file__).resolve().parents[2] / "src"
    if pkg_root.exists():
        monkeypatch.setenv("PYTHONPATH", str(pkg_root) + os.pathsep + os.getenv("PYTHONPATH", ""))
    tool = script(tmp_path / "demo-tool", """printf '%s|%s' "${WORKDECK_SOURCE:-system}" "$1" """)
    manifest = {
        "id": "demo",
        "title": "Demo",
        "source": source,
        "command": ["demo-tool", "two words"],
    }
    if source == "system":
        manifest["command"][0] = str(tool)
    if source == "module":
        backend = script(
            tmp_path / "modulecmd",
            """
[ "$*" = "python load demo/1" ]
echo 'os.environ["PATH"] = os.environ["WORKDECK_FIXTURE_BIN"] + os.pathsep + os.environ["PATH"]'
echo 'os.environ["WORKDECK_SOURCE"] = "module"'
""",
        )
        monkeypatch.setenv("LMOD_CMD", str(backend))
        manifest["modules"] = ["demo/1"]
    if source == "conda":
        adapter = script(
            tmp_path / "conda",
            """
if [ "$*" = "env list --json" ]; then
  echo '{"envs":["envs/demo"]}'
  exit
fi
[ "$1 $2 $3 $4" = "run --no-capture-output -n demo" ]
shift 4
export WORKDECK_SOURCE=conda PATH="$WORKDECK_FIXTURE_BIN:$PATH"
exec "$@"
""",
        )
        monkeypatch.setenv("CONDA_EXE", str(adapter))
        manifest["conda_env"] = "demo"
    try:
        app = validate_manifest(manifest)
        result = availability(app)
        assert result.available, result
        env = _launch_base_environment(app)
        command = _launch_command(app, environment=env, graphics_profile="software")
        child = subprocess.run(
            command, env=env, capture_output=True, timeout=10, check=True, text=True
        )
        assert child.stdout == source + "|two words"
        assert "WORKDECK_SOURCE" not in os.environ
    finally:
        refresh_availability_caches()


def test_explicit_non_executable_is_rejected(tmp_path):
    p = tmp_path / "not-executable"
    p.touch()
    app = validate_manifest(
        {"id": "demo", "title": "Demo", "source": "system", "command": [str(p)]}
    )
    assert not availability(app).available
    with pytest.raises(RuntimeError, match="Command not found"):
        _launch_command(app)


def test_load_timeout_is_configurable(monkeypatch):
    from jupyter_workdeck.gui_runtime.module_backend import _configured_timeout

    monkeypatch.setenv("JUPYTER_WORKDECK_MODULE_LOAD_TIMEOUT", "180")
    assert _configured_timeout() == 180
    monkeypatch.setenv("JUPYTER_WORKDECK_MODULE_LOAD_TIMEOUT", "invalid")
    assert _configured_timeout() == 120
