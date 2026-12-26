from __future__ import annotations

from importlib.resources import files

from .constants import VERSION
from .design import design_manifest, validate_design
from .html_utils import json_script


def _asset(name: str) -> str:
    return (files("jupyter_workdeck.frontend") / name).read_text(encoding="utf-8")



def build_browser(
    url: str | None = None,
    *,
    mode: str = "auto",
    height: int = 660,
    style: str = "auto",
    appearance: str = "auto",
    density: str = "auto",
    auto_start: bool | None = None,
    reuse: str = "auto",
) -> str:
    style, appearance, density = validate_design(style, appearance, density)
    mode = str(mode or "auto").lower()
    if mode not in {"auto", "local", "jupyter"}:
        raise ValueError("mode must be one of: auto, local, jupyter")
    reuse = str(reuse or "auto").lower()
    if reuse not in {"auto", "navigate", "restart"}:
        raise ValueError("reuse must be one of: auto, navigate, restart")
    initial_url = str(url or "").strip()
    should_auto_start = bool(initial_url) if auto_start is None else bool(auto_start)
    payload = {
        "version": VERSION,
        "url": initial_url,
        "home": initial_url or "about:blank",
        "mode": str(mode or "auto").lower(),
        "height": int(height),
        "style": style,
        "appearance": appearance,
        "density": density,
        "autoStart": should_auto_start,
        "reuse": str(reuse or "auto").lower(),
        "hasInitialUrl": bool(initial_url),
        "workdeckBase": "/workdeck",
    }
    return f"""<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Workdeck Browser</title><style>{_asset('browser.css')}\n{_asset('workdeck_shell.css')}</style></head><body>
<div id='workdeck-browser-app'></div>
<script id='workdeck-design-manifest' type='application/json'>{json_script(design_manifest())}</script>
<script id='payload' type='application/json'>{json_script(payload)}</script>
<script>{_asset('workdeck_shell.js')}</script>
<script>{_asset('viewer_resize.js')}</script>
<script>{_asset('browser.js')}</script>
</body></html>"""
