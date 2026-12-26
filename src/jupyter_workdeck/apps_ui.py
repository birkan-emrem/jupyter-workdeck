from __future__ import annotations

from importlib.resources import files

from .constants import VERSION
from .design import design_manifest, validate_design
from .html_utils import json_script


def _asset(name: str) -> str:
    return (files("jupyter_workdeck.frontend") / name).read_text(encoding="utf-8")



def build_apps(
    *,
    mode: str = "auto",
    height: int = 700,
    style: str = "auto",
    appearance: str = "auto",
    density: str = "auto",
    session_id: str = "",
) -> str:
    style, appearance, density = validate_design(style, appearance, density)
    mode = str(mode or "auto").lower()
    if mode not in {"auto", "local", "jupyter"}:
        raise ValueError("mode must be one of: auto, local, jupyter")
    payload = {
        "version": VERSION,
        "mode": str(mode or "auto").lower(),
        "height": int(height),
        "style": style,
        "appearance": appearance,
        "density": density,
        "sessionId": str(session_id or ""),
        "workdeckBase": "/workdeck",
    }
    return f"""<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Workdeck Apps</title><style>{_asset('apps.css')}\n{_asset('workdeck_shell.css')}</style></head><body>
<div id='workdeck-apps-root'></div>
<script id='workdeck-design-manifest' type='application/json'>{json_script(design_manifest())}</script>
<script id='payload' type='application/json'>{json_script(payload)}</script>
<script>{_asset('workdeck_shell.js')}</script>
<script>{_asset('viewer_resize.js')}</script>
<script>{_asset('apps.js')}</script>
</body></html>"""
