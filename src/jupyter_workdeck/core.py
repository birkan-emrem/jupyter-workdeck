from __future__ import annotations

import html
import json
from pathlib import Path

from .assets import compact
from .design import validate_design
from .html_utils import json_script


def _resolve_from_cwd(path=".") -> tuple[Path, dict]:
    """Resolve Workdeck root using one simple rule: cwd + path.

    Relative paths are resolved from the current Python/Jupyter working
    directory. Absolute paths are used exactly. Workdeck does not inspect
    Jupyter launch state, notebook location, restored workspace state, or
    project markers such as .git / pyproject.toml.
    """
    input_path = str(path)
    python_cwd = Path.cwd().resolve()
    p = Path(path).expanduser()
    if p.is_absolute():
        resolved = p.resolve()
        reason = "absolute path was used directly"
        base_used = ""
    else:
        resolved = (python_cwd / p).resolve()
        reason = "relative path resolved from current Python/Jupyter working directory"
        base_used = str(python_cwd)
    return resolved, {
        "input": input_path,
        "python_cwd": str(python_cwd),
        "launch_root": "",
        "base_used": base_used,
        "literal_root": str(resolved),
        "project_root": "",
        "root_strategy": "cwd-only",
        "reason": reason,
    }


def _normalize_pin(pin) -> str:
    """Return a supported floating pin placement or an empty string for inline mode."""
    if isinstance(pin, dict):
        pin = pin.get("position", True)
    if pin is True:
        return "top-right"
    if pin in (False, None, "", "inline", "none"):
        return ""
    value = str(pin).strip().lower().replace("_", "-").replace(" ", "-")
    aliases = {
        "1": "top-right",
        "yes": "top-right",
        "true": "top-right",
        "right": "top-right",
        "left": "top-left",
        "bottom": "bottom-center",
        "float": "free",
        "floating": "free",
        "free-float": "free",
        "mid-left": "middle-left",
        "mid-right": "middle-right",
        "middle": "center",
        "bot-left": "bottom-left",
        "bot-center": "bottom-center",
        "bot-right": "bottom-right",
    }
    value = aliases.get(value, value)
    allowed = {
        "top-left",
        "top-center",
        "top-right",
        "middle-left",
        "center",
        "middle-right",
        "bottom-left",
        "bottom-center",
        "bottom-right",
        "free",
    }
    if value not in allowed:
        raise ValueError(
            "pin must be True, False, 'top-left', 'top-center', 'top-right', "
            "'middle-left', 'center', 'middle-right', 'bottom-left', "
            "'bottom-center', 'bottom-right', or 'free'"
        )
    return value


def _frontend_asset(name: str) -> str:
    from importlib.resources import files

    return (files("jupyter_workdeck.frontend") / name).read_text(encoding="utf-8")


def _iframe_display_html(
    html_doc: str,
    *,
    height: int,
    kind: str,
    pin: str | bool = "",
    pin_id: str = "main",
    style: str = "auto",
    appearance: str = "auto",
    density: str = "auto",
) -> str:
    """Build an inline iframe or mount it in the shared Workdeck pin window."""
    style, appearance, density = validate_design(style, appearance, density)
    html_doc = compact(kind, html_doc)
    escaped = html_doc.replace("&", "&amp;").replace('"', "&quot;")
    safe_id = str(pin_id).replace(" ", "-").replace("/", "-")
    iframe_id = f"workdeck-{kind}-{safe_id}-iframe"
    escaped_iframe_id = html.escape(iframe_id, quote=True)
    fullscreen_attrs = (
        ' allow="fullscreen; clipboard-read; clipboard-write" allowfullscreen'
        if kind in {"browser", "apps", "workspace"}
        else ""
    )
    iframe = (
        '<iframe sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-popups allow-downloads" '
        f'id="{escaped_iframe_id}" data-workdeck-kind="{html.escape(kind, quote=True)}"{fullscreen_attrs} '
        f'srcdoc="{escaped}" style="width:100%;height:{int(height)}px;border:0;border-radius:10px;overflow:hidden"></iframe>'
    )
    bridge_js = _frontend_asset("notebook_bridge.js")
    bridge = f"<script>{bridge_js}</script>"
    placement = _normalize_pin(pin)
    if not placement:
        return bridge + iframe
    panel_id = f"workdeck-pin-{kind}-{safe_id}"
    title = {
        "terminal": "Workdeck Terminal",
        "browser": "Workdeck Browser",
        "apps": "Workdeck Apps",
        "jobs": "Workdeck Jobs",
        "workspace": "Workdeck Workspace",
        "desktop": "Workdeck Desktop",
    }.get(kind, "Workdeck")
    cfg = json_script(
        {
            "panelId": panel_id,
            "iframeId": iframe_id,
            "kind": kind,
            "placement": placement,
            "title": title,
            "style": style,
            "appearance": appearance,
            "density": density,
        }
    )
    pin_css = json.dumps(_frontend_asset("workdeck_pin.css"))
    pin_js = _frontend_asset("workdeck_pin.js")
    return f"""
<div class="workdeck-pin-placeholder" data-workdeck-pin="{html.escape(panel_id, quote=True)}">
  <div class="workdeck-pin-placeholder__message" style="font:13px system-ui,sans-serif;padding:8px;border:1px solid #d0d7de;border-radius:8px;background:#f6f8fa;color:#57606a">
    📌 {html.escape(title)} is pinned. Drag its header, resize from the lower-right corner, or choose a snap position.
  </div>
  {iframe}
</div>
{bridge}
<script>
(function(){{
  if(!document.getElementById('workdeck-pin-styles')){{const node=document.createElement('style');node.id='workdeck-pin-styles';node.textContent={pin_css};document.head.appendChild(node);}}
  {pin_js}
  globalThis.WorkdeckPin.mount({cfg});
}})();
</script>
"""
