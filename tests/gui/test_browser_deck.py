import html
import inspect
import json
import re
from pathlib import Path

from jupyter_workdeck.browser_ui import build_browser

ROOT = Path(__file__).resolve().parents[2]


def _payload(page: str) -> dict:
    match = re.search(r"<script id='payload' type='application/json'>(.*?)</script>", page, re.S)
    assert match is not None
    return json.loads(html.unescape(match.group(1)))


def test_browser_url_is_optional_and_does_not_autostart():
    signature = inspect.signature(build_browser)
    assert signature.parameters["url"].default is None
    assert signature.parameters["auto_start"].default is None

    page = build_browser()
    payload = _payload(page)
    assert payload["url"] == ""
    assert payload["home"] == "about:blank"
    assert payload["autoStart"] is False
    assert payload["hasInitialUrl"] is False


def test_initial_url_still_autostarts_unless_explicitly_disabled():
    direct = _payload(build_browser("https://example.com"))
    waiting = _payload(build_browser("https://example.com", auto_start=False))
    assert direct["autoStart"] is True
    assert direct["hasInitialUrl"] is True
    assert waiting["autoStart"] is False
    assert waiting["url"] == "https://example.com"


def test_browser_deck_assets_include_unique_interface_features():
    js = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").read_text(encoding="utf-8")
    css = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.css").read_text(encoding="utf-8")

    assert "JUPYTER WORKDECK BROWSER DECK" in js
    assert "event.key.toLowerCase() === 'k'" in js
    assert "function toggleCinemaMode()" in js
    assert "function focusAddress()" in js
    assert "function updateHud()" in js
    assert "workdeck-browser-deck-shortcuts:v1" in js
    assert "Workdeck does not hide connection failures behind a blank pane." in js
    assert '.pdb-app[data-focus="true"]' in css
    assert ".pdb-more-menu" in css
    assert ".pdb-hud-panel" in css
    assert ".pdb-launch-deck" in css


def test_server_page_defaults_to_idle_browser_deck():
    server = (ROOT / "src" / "jupyter_workdeck" / "server.py").read_text(encoding="utf-8")
    assert 'self.get_query_argument("url", "").strip()' in server
    assert 'auto_start = None if not auto_start_arg' in server
    assert "build_browser(url or None" in server
