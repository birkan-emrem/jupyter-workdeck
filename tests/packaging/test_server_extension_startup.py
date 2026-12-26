from pathlib import Path

from jupyter_workdeck import config_cli, server


class _Log:
    def __init__(self):
        self.messages = []

    def info(self, *args):
        self.messages.append(args)

    def warning(self, *args):
        self.messages.append(args)


class _WebApp:
    def __init__(self, base_url="/"):
        self.settings = {"base_url": base_url}
        self.handlers = []

    def add_handlers(self, host_pattern, handlers):
        self.handlers.append((host_pattern, handlers))


class _ServerApp:
    def __init__(self, root_dir: Path, base_url="/"):
        self.root_dir = str(root_dir)
        self.web_app = _WebApp(base_url)
        self.log = _Log()


def test_server_roots_are_independent(tmp_path):
    import pytest

    from jupyter_workdeck.security import WorkdeckSecurityError

    apps = []
    for name in ("first", "second"):
        root = tmp_path / name
        root.mkdir()
        app = _ServerApp(root)
        server._load_jupyter_server_extension(app)
        apps.append(app)
    for app in apps:
        base = app.web_app.settings["workdeck_root"]
        chosen, _, _ = server._resolve_for_app(".", base)
        assert chosen == Path(app.root_dir).resolve()
        with pytest.raises(WorkdeckSecurityError):
            server._resolve_for_app("..", base)


def test_server_extension_load_registers_workdeck_routes(tmp_path):
    app = _ServerApp(tmp_path, base_url="/user/demo/")
    server._load_jupyter_server_extension(app)
    assert app.web_app.settings["workdeck_root"] == tmp_path.resolve()
    assert app.web_app.handlers
    registered = [pattern for _, handlers in app.web_app.handlers for pattern, *_ in handlers]
    assert any("workdeck" in pattern for pattern in registered)
    assert any("([^/]+)" in pattern for pattern in registered)


def test_config_path_prefers_active_python_prefix_over_conda_prefix(monkeypatch, tmp_path):
    venv_prefix = tmp_path / "project" / ".venv"
    conda_prefix = tmp_path / "conda"
    monkeypatch.setattr(config_cli.sys, "prefix", str(venv_prefix))
    monkeypatch.setenv("CONDA_PREFIX", str(conda_prefix))

    conf = config_cli._conf_path()

    assert str(conf).startswith(str(venv_prefix))
    assert str(conda_prefix) not in str(conf)


def test_host_version_review_is_explicit(monkeypatch):
    from importlib import metadata

    versions = {"jupyter_server": "2.17.0", "jupyterlab": "4.5.2"}
    monkeypatch.setattr(metadata, "version", versions.__getitem__)
    assert all("Review security" in v for v in config_cli._host_package_status().values())
    versions.update(jupyter_server="2.21.3", jupyterlab="4.7.0")
    assert config_cli._host_package_status() == versions
    versions.update(jupyterlab="4.7.0rc1")
    assert "Review security" in config_cli._host_package_status()["jupyterlab"]


def test_server_only_environment_can_run_diagnostics(monkeypatch):
    from importlib import metadata

    def lookup(name):
        if name == "jupyterlab":
            raise metadata.PackageNotFoundError(name)
        return "2.21.3"

    monkeypatch.setattr(metadata, "version", lookup)
    assert "not installed" in config_cli._host_package_status()["jupyterlab"]
