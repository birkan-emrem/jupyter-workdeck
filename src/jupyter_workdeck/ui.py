from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from .constants import VERSION
from .design import design_manifest, validate_design
from .html_utils import json_script
from .security import SecurityContext
from .tree import list_dir


def _read_frontend_asset(name: str) -> str:
    return (files("jupyter_workdeck.frontend") / name).read_text(encoding="utf-8")


def build_app(
    root: Path,
    ctx: SecurityContext,
    actions: bool = False,
    editor: bool = True,
    height: int = 660,
    style: str = "auto",
    appearance: str = "auto",
    density: str = "auto",
    session_id: str = "",
    capability_token: str = "",
    companion: bool = True,
    root_input: str = ".",
    python_cwd: str = "",
    launch_root: str = "",
    base_used: str = "",
    root_strategy: str = "launch",
    literal_root: str = "",
    project_root: str = "",
    root_reason: str = "",
    session: bool = True,
    watch: bool = False,
    snapshot: bool = False,
    refresh: int = 3,
    pin: str = "",
    defer_listing: bool = False,
) -> str:
    style, appearance, density = validate_design(style, appearance, density)
    listing = {"items": [], "deferred": True} if defer_listing else list_dir(root, ctx)
    payload = {
        "version": VERSION,
        "safeRoot": str(ctx.safe_root),
        "rootInput": root_input,
        "pythonCwd": python_cwd or str(Path.cwd().resolve()),
        "launchRoot": launch_root,
        "baseUsed": base_used,
        "rootStrategy": root_strategy,
        "literalRoot": literal_root,
        "projectRoot": project_root or "",
        "rootReason": root_reason,
        "sessionId": session_id,
        "capability": capability_token,
        "currentPath": str(root),
        "actions": actions,
        "editor": editor,
        "style": style,
        "appearance": appearance,
        "density": density,
        "height": int(height),
        "listing": listing,
        "apiBase": "/workdeck",
        "companion": bool(companion),
        "sessionLens": bool(session),
        "watch": bool(watch),
        "snapshot": bool(snapshot),
        "refresh": max(1, int(refresh)),
        "pin": pin or "",
        "hereCode": "from jupyter_workdeck import workspace\nworkspace()",
        "limits": {"maxInsertBytes": ctx.max_insert_bytes, "maxEditBytes": ctx.max_edit_bytes},
    }
    return f"""<!doctype html><html><head><meta charset='utf-8'><style>{WORKDECK_SHELL_CSS}\n{CSS}\n{_read_frontend_asset('explorer.css')}</style></head><body>
<div id='app'></div>
<script id='workdeck-design-manifest' type='application/json'>{json_script(design_manifest())}</script>
<script id='payload' type='application/json'>{json_script(payload)}</script>
<script>{WORKDECK_SHELL_JS}</script>
<script>{PATH_UTILS_JS}</script>
<script>{_read_frontend_asset('editor_state.js')}</script>
<script>{_read_frontend_asset('science_geometry.js')}</script>
<script>{_read_frontend_asset('science_renderer.js')}</script>
<script>{_read_frontend_asset('science_view.js')}</script>
<script>{_read_frontend_asset('file_browser.js')}</script>
<script>{_read_frontend_asset('explorer.js')}</script>
<script>{_read_frontend_asset('explorer_data.js')}</script>
<script>{_read_frontend_asset('explorer_spatial.js')}</script>
<script>{_read_frontend_asset('explorer_tools.js')}</script>
<script>{JS}</script>
</body></html>"""


WORKDECK_SHELL_CSS = _read_frontend_asset("workdeck_shell.css")
WORKDECK_SHELL_JS = _read_frontend_asset("workdeck_shell.js")
# Compatibility constant names for internal tests are intentionally omitted.
CSS = _read_frontend_asset("desktop.css")
PATH_UTILS_JS = _read_frontend_asset("path_utils.js")
JS = _read_frontend_asset("desktop.js")
