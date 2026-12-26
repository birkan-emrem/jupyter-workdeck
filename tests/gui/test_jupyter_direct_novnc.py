from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.css").read_text(encoding="utf-8")
DESKTOP_JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
SERVER = (ROOT / "src" / "jupyter_workdeck" / "server.py").read_text(encoding="utf-8")


def test_jupyter_mode_mounts_novnc_in_standalone_app():
    assert "async function mountDirectNoVnc(host)" in JS
    assert "const module = await import(assetUrl);" in JS
    assert "const rfb = new RFB(screen, socketUrl);" in JS
    assert "rfb.scaleViewport = false;" in JS
    assert "watchViewerSurface(screen);" in JS
    assert "applyLens();" in JS
    assert "Firefox connected" in JS


def test_local_mode_keeps_existing_iframe_transport():
    assert "function mountLocalIframe(host, source)" in JS
    assert "frame.className = 'pdb-local-frame'" in JS
    assert "frame.src = String(source || 'about:blank')" in JS


def test_direct_renderer_uses_existing_jupyter_transport_routes():
    assert "'/browser_proxy/core/rfb.js'" in JS
    assert "'/browser_ws'" in JS
    assert "class WorkdeckBrowserWebSocketProxyHandler" in SERVER
    assert "class WorkdeckBrowserProxyHandler" in SERVER


def test_standalone_app_has_visible_status_and_new_tab_fallback():
    assert ".pdb-screen" in CSS
    assert ".pdb-statusbar" in CSS
    assert "Open in New Tab" in JS
    assert "Browser connection failed" in JS


def test_desktop_browser_renderer_and_launcher_are_removed():
    assert "pdBrowserMountDirect" not in DESKTOP_JS
    assert "pd-browser-frame" not in DESKTOP_JS
    assert "pdOpenBrowserApp" not in DESKTOP_JS
    assert "pd-browser-button" not in DESKTOP_JS
