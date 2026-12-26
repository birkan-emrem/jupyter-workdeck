from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from jupyter_workdeck import apps_runtime, browser_runtime
from jupyter_workdeck.apps_catalog import (
    _conda_command_path,
    _conda_environment_names,
    availability,
    refresh_availability_caches,
)
from jupyter_workdeck.apps_models import AppManifest
from jupyter_workdeck.gui_runtime.viewer_auth import origin_allowed
from jupyter_workdeck.server import WorkdeckAuthenticatedWebSocketHandler

ROOT = Path(__file__).resolve().parents[2]


def test_desktop_review_save_uses_companion_tab_and_cleans_editor():
    source = (ROOT / "src/jupyter_workdeck/frontend/desktop.js").read_text(encoding="utf-8")
    assert "tab.kind==='saveReview'" in source
    assert "t.kind==='saveReview' && t.sourceTabId===tab.sourceTabId" in source
    assert "t.kind!=='saveReview' && t.path===tab.path" in source
    assert "WorkdeckEditor.commit(src,t.snapshot" in source
    assert "state.tabs=state.tabs.filter(x=>x.id!==reviewId)" in source
    assert "state.active=sourceId" in source


def test_shared_pin_assets_have_one_matching_namespace():
    js = (ROOT / "src/jupyter_workdeck/frontend/workdeck_pin.js").read_text(encoding="utf-8")
    css = (ROOT / "src/jupyter_workdeck/frontend/workdeck_pin.css").read_text(encoding="utf-8")
    core = (ROOT / "src/jupyter_workdeck/core.py").read_text(encoding="utf-8")
    assert "WorkdeckPin.mount" in core
    assert "workdeck_pin.js" in core and "workdeck_pin.css" in core
    assert "jupyter-workdeck-pinned" not in js + css + core
    generated = set(re.findall(r"(?:className\s*=\s*|classList\.(?:add|remove|toggle)\()'([^']*workdeck-pin[^']*)'", js))
    expected = {
        "workdeck-pin", "workdeck-pin__header", "workdeck-pin__title",
        "workdeck-pin__select", "workdeck-pin__button", "workdeck-pin__body",
        "workdeck-pin__resize", "workdeck-pin--collapsed", "workdeck-pin--active",
        "workdeck-pin--dragging", "workdeck-pin--resizing",
        "workdeck-pin-snap--visible", "workdeck-pin-snap__zone--hot",
    }
    assert expected <= generated
    for class_name in expected:
        assert f".{class_name}" in css


def _hex_rgb(value: str) -> tuple[float, float, float]:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return tuple(int(value[i:i+2], 16) / 255 for i in (0, 2, 4))


def _luminance(value: str) -> float:
    channels = []
    for channel in _hex_rgb(value):
        channels.append(channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(fg: str, bg: str) -> float:
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def test_terminal_auto_palettes_are_readable_in_light_and_dark_appearances():
    css = (ROOT / "src/jupyter_workdeck/frontend/workdeck_shell.css").read_text(encoding="utf-8")
    assert "--fg:var(--workdeck-text)" not in css
    assert "--terminal-fg:var(--workdeck-terminal-fg)" in css
    terminal = (ROOT / "src/jupyter_workdeck/frontend/terminal.js").read_text(encoding="utf-8")
    terminal += (ROOT / "src/jupyter_workdeck/frontend/terminal.css").read_text(encoding="utf-8")
    assert "background-color:transparent" not in terminal
    assert "getPropertyValue('--terminal-fg')" in terminal
    selectors = [
        "[data-workdeck-shell]",
        '[data-workdeck-style="horizon"][data-workdeck-appearance="dark"]',
        '[data-workdeck-style="platinum"]',
        '[data-workdeck-style="platinum"][data-workdeck-appearance="dark"]',
        '[data-workdeck-style="relay"]',
        '[data-workdeck-style="relay"][data-workdeck-appearance="dark"]',
        '[data-workdeck-style="blockline"]',
        '[data-workdeck-style="blockline"][data-workdeck-appearance="dark"]',
        '[data-workdeck-style="canvas"]',
        '[data-workdeck-style="canvas"][data-workdeck-appearance="dark"]',
        '[data-workdeck-style="phosphor"]',
        '[data-workdeck-style="phosphor"][data-workdeck-appearance="dark"]',
    ]
    for selector in selectors:
        match = re.search(re.escape(selector) + r"\{([^}]*)\}", css)
        assert match, selector
        block = match.group(1)
        fg = re.search(r"--workdeck-terminal-fg:(#[0-9a-fA-F]{3,6})", block)
        bg = re.search(r"--workdeck-terminal-bg:(#[0-9a-fA-F]{3,6})", block)
        assert fg and bg, selector
        assert _contrast(fg.group(1), bg.group(1)) >= 4.5, selector


def test_terminal_keeps_shared_ood_route_resolver_for_api_and_cleanup():
    source = (ROOT / "src/jupyter_workdeck/frontend/terminal.js").read_text(encoding="utf-8")
    assert "WorkdeckUIShell.resolveBaseUrl" in source
    assert "apiEndpoint('terminal_stop')" in source
    assert "Workdeck Terminal API returned HTML from" in source


def test_browser_preserves_pending_initial_url_and_navigates_existing_session():
    source = (ROOT / "src/jupyter_workdeck/frontend/browser.js").read_text(encoding="utf-8")
    assert "pendingInitialUrl" in source
    assert "data.running && state.pendingInitialUrl" in source
    assert "await call('navigate'" in source
    assert "if (data.url && !state.pendingInitialUrl)" in source


def test_standalone_browser_client_uses_installed_package_without_custom_protocol():
    server = (ROOT / "src/jupyter_workdeck/server.py").read_text(encoding="utf-8")
    client = (ROOT / "src/jupyter_workdeck/browser_client.js").read_text(encoding="utf-8")
    assert "resources.files('jupyter_workdeck')" in server
    assert "resources.files('workdeck')" not in server
    assert "new RFB(screen, socketUrl)" in client
    assert "workdeck-token." not in client
    assert "viewer_token" not in client


def test_proxy_aware_origin_policy_accepts_ood_forwarded_host():
    assert origin_allowed(
        "https://ood.example.edu",
        {"Host": "127.0.0.1:8888", "X-Forwarded-Host": "ood.example.edu", "X-Forwarded-Proto": "https"},
        {},
    )
    assert origin_allowed(
        "https://ood.example.edu",
        {"Host": "127.0.0.1:8888", "Forwarded": 'for=1.2.3.4;proto=https;host="ood.example.edu"'},
        {},
    )
    assert not origin_allowed("https://evil.example", {"Host": "ood.example.edu"}, {})
    assert origin_allowed("https://proxy.example", {"Host": "internal"}, {"allow_origin": "https://proxy.example"})
    assert origin_allowed("https://proxy42.example", {"Host": "internal"}, {"allow_origin_pat": r"https://proxy\d+\.example"})


def _origin_handler(headers: dict[str, str], settings: dict | None = None):
    handler = object.__new__(WorkdeckAuthenticatedWebSocketHandler)
    handler.request = SimpleNamespace(headers=headers, method="GET", path="/node/n/1/workdeck/browser_ws")
    handler.application = SimpleNamespace(settings=settings or {})
    return handler


def test_websocket_handler_uses_proxy_aware_policy_and_no_capability_subprotocol():
    handler = _origin_handler({"Host": "internal:8888", "X-Forwarded-Host": "ood.example"})
    assert handler.check_origin("https://ood.example") is True
    assert handler.check_origin("https://evil.example") is False
    server = (ROOT / "src/jupyter_workdeck/server.py").read_text(encoding="utf-8")
    browser = (ROOT / "src/jupyter_workdeck/frontend/browser.js").read_text(encoding="utf-8")
    apps = (ROOT / "src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")
    assert "class WorkdeckAuthenticatedWebSocketHandler" in server
    assert "await super().prepare(_redirect_to_login=False)" in server
    assert "owner_user=self.authenticated_user_key" in server
    assert "viewer_token_from_protocol_header" not in server
    assert "workdeck-token." not in browser + apps + server
    assert "new RFB(screen, socketUrl)" in browser
    assert "new RFB(screen, socket)" in apps


def test_ownerless_sessions_bind_to_first_authenticated_user(monkeypatch):
    monkeypatch.setattr(apps_runtime, "_save_state", lambda state: None)
    app_state = {"session_id": "abc", "owner_user": ""}
    apps_runtime._authorize_owner(app_state, "alice")
    assert app_state["owner_user"] == "alice"
    with pytest.raises(PermissionError):
        apps_runtime._authorize_owner(app_state, "bob")

    monkeypatch.setattr(browser_runtime, "_save_state", lambda state: None)
    browser_state = {"owner_user": ""}
    browser_runtime._authorize_owner_user(browser_state, "alice")
    assert browser_state["owner_user"] == "alice"
    with pytest.raises(PermissionError):
        browser_runtime._authorize_owner_user(browser_state, "bob")


def test_conda_detection_does_not_start_a_login_shell(monkeypatch):
    seen: dict[str, object] = {}

    def fake_run(args, **kwargs):
        seen["args"] = args
        return SimpleNamespace(returncode=0, stdout="/opt/conda/envs/demo-tools/bin/pymol\n")

    monkeypatch.setattr("jupyter_workdeck.apps_catalog.subprocess.run", fake_run)
    _conda_command_path.cache_clear()
    result = _conda_command_path("/opt/conda/bin/conda", "demo-tools", "pymol")
    assert result.endswith("/pymol")
    args = seen["args"]
    assert "-c" in args
    assert "-lc" not in args


def test_conda_availability_verifies_executable_inside_environment(monkeypatch):
    manifest = AppManifest(
        app_id="pymol-demo-tools", title="PyMOL", description="", category="Visualization",
        source="conda", conda_env="demo-tools", command=("pymol",),
    )
    monkeypatch.setattr("jupyter_workdeck.apps_catalog.conda_executable", lambda: "/opt/conda/bin/conda")
    monkeypatch.setattr("jupyter_workdeck.apps_catalog._conda_environment_names", lambda executable: frozenset({"base", "demo-tools"}))
    monkeypatch.setattr("jupyter_workdeck.apps_catalog._conda_command_path", lambda executable, environment, command: "")
    missing = availability(manifest)
    assert missing.available is False and missing.status == "missing-command"
    monkeypatch.setattr("jupyter_workdeck.apps_catalog._conda_command_path", lambda executable, environment, command: "/opt/conda/envs/demo-tools/bin/pymol")
    ready = availability(manifest)
    assert ready.available is True and ready.executable.endswith("/pymol")


def test_refresh_clears_conda_and_module_availability_caches(monkeypatch):
    _conda_environment_names.cache_clear()
    _conda_command_path.cache_clear()
    monkeypatch.setattr("jupyter_workdeck.apps_catalog.subprocess.run", lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=""))
    _conda_environment_names("/missing/conda")
    _conda_command_path("/missing/conda", "demo-tools", "pymol")
    assert _conda_environment_names.cache_info().currsize == 1
    assert _conda_command_path.cache_info().currsize == 1
    refresh_availability_caches()
    assert _conda_environment_names.cache_info().currsize == 0
    assert _conda_command_path.cache_info().currsize == 0


def test_apps_filters_and_shared_viewer_geometry_are_retained():
    source = (ROOT / "src/jupyter_workdeck/frontend/apps.js").read_text(encoding="utf-8")
    assert "availabilityFilter: 'all'" in source
    assert "sourceFilter: 'all'" in source
    assert "WorkdeckViewerGeometry" in source
    assert "scheduleStartupResizes" not in source
    assert "if (state.lensMode === 'sync') { state.lensMode = 'fit'; syncSize(true); return; }" in source
    assert "fullscreenchange" in source
    assert "Remote desktop resize failed" in source
    assert "viewer_resize.js" in (ROOT / "src/jupyter_workdeck/apps_ui.py").read_text(encoding="utf-8")
