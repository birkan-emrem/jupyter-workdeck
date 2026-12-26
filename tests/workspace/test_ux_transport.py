from __future__ import annotations

from pathlib import Path

from jupyter_workdeck.core import _iframe_display_html
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.terminal_ui import build_terminal_app
from jupyter_workdeck.ui import build_app

ROOT = Path(__file__).resolve().parents[2]


def test_terminal_websocket_uses_shared_base_url_resolver(tmp_path: Path):
    ctx = SecurityContext(safe_root=tmp_path)
    html = build_terminal_app(tmp_path, ctx, session_id="s", capability_token="t")
    assert "WorkdeckUIShell.websocketUrl(endpoint)" in html
    assert "new URL(apiEndpoint(P.terminalWsPath||'terminal_ws'),window.location.href)" not in html


def test_desktop_payload_marks_pinned_mode_and_embeds_notebook_bridge(tmp_path: Path):
    ctx = SecurityContext(safe_root=tmp_path)
    html = build_app(tmp_path, ctx, pin="top-right")
    assert '"pin": "top-right"' in html
    wrapped = _iframe_display_html(
        html,
        height=600,
        kind="desktop",
        pin="top-right",
        pin_id="test",
    )
    assert "notebook_bridge" not in wrapped  # embedded source has no external dependency
    assert "jupyter-workdeck-notebook-request" in wrapped
    assert "workdeck-pin-placeholder__message" in wrapped


def test_release_has_no_xpra_dependency_or_documented_backend():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()
    current_docs = "\n".join(
        (ROOT / name).read_text(encoding="utf-8").lower()
        for name in ["README.md", "RELEASE.md", "docs/APPS.md", "docs/GUI_RUNTIME.md"]
    )
    assert "xpra" not in pyproject
    assert "xpra" not in current_docs


def test_notebook_bridge_is_packaged_as_frontend_asset():
    bridge = ROOT / "src/jupyter_workdeck/frontend/notebook_bridge.js"
    assert bridge.exists()
    source = bridge.read_text(encoding="utf-8")
    assert "classicNotebookInsert" in source
    assert "labNotebookInsert" in source
    assert "handleFullscreenRequest" in source
