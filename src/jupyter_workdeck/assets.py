"""Small notebook outputs backed by the matching authenticated server assets."""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from importlib.resources import files

from .constants import VERSION
from .design import design_manifest
from .html_utils import json_script

PANELS = {
    "desktop": (
        "app",
        [
            "workdeck_shell.css",
            "desktop.css",
            "explorer.css",
            "workdeck_shell.js",
            "path_utils.js",
            "editor_state.js",
            "science_geometry.js",
            "science_renderer.js",
            "science_view.js",
            "file_browser.js",
            "explorer.js",
            "explorer_data.js",
            "explorer_spatial.js",
            "explorer_tools.js",
            "desktop.js",
        ],
    ),
    "terminal": (
        "app",
        [
            "xterm.css",
            "terminal.css",
            "workdeck_shell.css",
            "xterm.js",
            "xterm-addon-fit.js",
            "workdeck_shell.js",
            "terminal.js",
        ],
    ),
    "apps": (
        "workdeck-apps-root",
        ["apps.css", "workdeck_shell.css", "workdeck_shell.js", "viewer_resize.js", "apps.js"],
    ),
    "browser": (
        "workdeck-browser-app",
        [
            "browser.css",
            "workdeck_shell.css",
            "workdeck_shell.js",
            "viewer_resize.js",
            "browser.js",
        ],
    ),
    "jobs": (
        "app",
        ["workdeck_shell.css", "jobs.css", "workdeck_shell.js", "panel_api.js", "jobs.js"],
    ),
    "workspace": (
        "app",
        [
            "workdeck_shell.css",
            "workspace.css",
            "workdeck_shell.js",
            "notebook_bridge.js",
            "panel_api.js",
            "workspace.js",
        ],
    ),
}
PUBLIC_ASSETS = frozenset(name for _, names in PANELS.values() for name in names)


@lru_cache(maxsize=40)
def asset(name: str) -> bytes:
    if name not in PUBLIC_ASSETS:
        raise FileNotFoundError(name)
    return (files("jupyter_workdeck.frontend") / name).read_bytes()


def extract_payload(document: str) -> dict:
    match = re.search(
        r"<script id='payload' type='application/json'>(.*?)</script>", document, re.S
    )
    if not match:
        raise ValueError("Missing panel configuration")
    return json.loads(match.group(1))


@lru_cache(maxsize=12)
def _revision(kind: str) -> str:
    # A corrected pre-publication build can retain the same public version.
    digest = hashlib.sha256()
    for name in PANELS[kind][1]:
        digest.update(asset(name))
    return digest.hexdigest()[:12]


def panel_document(kind: str, payload: dict) -> str:
    root_id, names = PANELS[kind]
    loader = (files("jupyter_workdeck.frontend") / "bootstrap.js").read_text(encoding="utf-8")
    config = json_script({"names": names, "version": VERSION, "revision": _revision(kind)})
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>#wd-loading{{margin:18px;font:14px system-ui;color:#42617b}}</style></head>
<body><div id="wd-loading" role="status">Opening Workdeck…</div><div id="{root_id}"></div>
<script id='workdeck-design-manifest' type='application/json'>{json_script(design_manifest())}</script>
<script id='payload' type='application/json'>{json_script(payload)}</script>
<script id="wd-assets" type="application/json">{config}</script>
<script>{loader}</script></body></html>"""


def compact(kind: str, html: str) -> str:
    if "wd-assets" in html or kind not in PANELS or "id='payload'" not in html:
        return html
    return panel_document(kind, extract_payload(html))
