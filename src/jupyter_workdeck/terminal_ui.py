from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from .constants import VERSION
from .design import design_manifest, validate_design
from .html_utils import json_script
from .security import SecurityContext

XTERM_VERSION = "5.5.0"
XTERM_FIT_VERSION = "0.10.0"


def _asset(name: str) -> str:
    return (files("jupyter_workdeck.frontend") / name).read_text(encoding="utf-8")


def _script_asset(name: str) -> str:
    """Embed a packaged script safely inside srcdoc HTML."""
    return _asset(name).replace("</script", "<" + "\\/script")



def build_terminal_app(
    root: Path,
    ctx: SecurityContext,
    *,
    height: int = 420,
    style: str = "auto",
    appearance: str = "auto",
    density: str = "auto",
    palette: str = "auto",
    session_id: str = "",
    capability_token: str = "",
    shell: str | None = None,
    stop_on_unload: bool = True,
    root_input: str = ".",
    python_cwd: str = "",
) -> str:
    style, appearance, density = validate_design(style, appearance, density)
    palette = validate_palette(palette)
    payload = {
        "version": VERSION,
        "safeRoot": str(ctx.safe_root),
        "rootInput": root_input,
        "pythonCwd": python_cwd or str(Path.cwd().resolve()),
        "sessionId": session_id,
        "capability": capability_token,
        "apiBase": "/workdeck",
        "height": int(height),
        "style": style,
        "appearance": appearance,
        "density": density,
        "palette": palette,
        "shell": shell or "",
        "stopOnUnload": bool(stop_on_unload),
        "xtermVersion": XTERM_VERSION,
        "terminalWsPath": "terminal_ws",
        "transport": "websocket",
    }
    return f"""<!doctype html><html><head><meta charset='utf-8'>
<style>{_asset('xterm.css')}\n{CSS}\n{_asset('workdeck_shell.css')}</style></head><body>
<div id='app'></div>
<script id='workdeck-design-manifest' type='application/json'>{json_script(design_manifest())}</script>
<script id='payload' type='application/json'>{json_script(payload)}</script>
<script>{_script_asset('xterm.js')}</script>
<script>{_script_asset('xterm-addon-fit.js')}</script>
<script>{_script_asset('workdeck_shell.js')}</script>
<script>{JS}</script>
</body></html>"""

CSS = _asset("terminal.css")

PALETTES = ("auto", "workdeck", "solarized-dark", "solarized-light", "gruvbox-dark", "nord")

def validate_palette(value: str = "auto") -> str:
    value = str(value or "auto").strip().lower()
    if value not in PALETTES:
        raise ValueError("palette must be one of: " + ", ".join(PALETTES))
    return value

JS = _script_asset("terminal.js")
