from __future__ import annotations

from typing import Any


def _decode(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value or "")


def x11_registry_available() -> bool:
    try:
        import Xlib  # noqa: F401
    except Exception:
        return False
    return True


def _property(window: Any, display: Any, name: str, property_type: int = 0) -> Any:
    try:
        atom = display.intern_atom(name, only_if_exists=True)
        if not atom:
            return None
        result = window.get_full_property(atom, property_type)
        return result.value if result is not None else None
    except Exception:
        return None


def _first_int(value: Any) -> int:
    try:
        if value is None:
            return 0
        if hasattr(value, "tolist"):
            value = value.tolist()
        if isinstance(value, (list, tuple)):
            return int(value[0]) if value else 0
        return int(value)
    except Exception:
        return 0


def _atom_names(display: Any, value: Any) -> list[str]:
    if value is None:
        return []
    if hasattr(value, "tolist"):
        value = value.tolist()
    values = value if isinstance(value, (list, tuple)) else [value]
    output: list[str] = []
    for atom in values:
        try:
            output.append(str(display.get_atom_name(int(atom))))
        except Exception:
            continue
    return output


def _window_title(window: Any, display: Any) -> str:
    value = _property(window, display, "_NET_WM_NAME")
    if value is not None:
        if hasattr(value, "tobytes"):
            value = value.tobytes()
        if isinstance(value, (list, tuple)):
            value = bytes(value)
        title = _decode(value).rstrip("\x00")
        if title:
            return title
    try:
        return _decode(window.get_wm_name())
    except Exception:
        return ""


def _window_class(window: Any) -> str:
    try:
        values = window.get_wm_class() or ()
        return ".".join(_decode(value) for value in values if value)
    except Exception:
        return ""


def _window_pid(window: Any, display: Any) -> tuple[int, str, int]:
    pid = _first_int(_property(window, display, "_NET_WM_PID"))
    if pid:
        return pid, "python-xlib-net-wm-pid", 0
    leader_id = _first_int(_property(window, display, "WM_CLIENT_LEADER"))
    if leader_id:
        try:
            leader = display.create_resource_object("window", leader_id)
            inherited = _first_int(_property(leader, display, "_NET_WM_PID"))
            if inherited:
                return inherited, "python-xlib-client-leader", leader_id
        except Exception:
            pass
    return 0, "unavailable", leader_id


def visible_windows_x11(display_name: str) -> list[dict[str, object]]:
    """Enumerate mapped top-level X11 clients without xdotool/xprop.

    The implementation reads EWMH/ICCCM properties directly through python-xlib.
    It is intentionally read-only and never moves or resizes native windows.
    """
    if not display_name:
        return []
    try:
        from Xlib import X, Xatom
        from Xlib import display as xdisplay
    except Exception:
        return []
    connection = None
    try:
        connection = xdisplay.Display(display_name)
        root = connection.screen().root
        client_ids = _property(root, connection, "_NET_CLIENT_LIST_STACKING", Xatom.WINDOW)
        if client_ids is None:
            client_ids = _property(root, connection, "_NET_CLIENT_LIST", Xatom.WINDOW)
        if hasattr(client_ids, "tolist"):
            client_ids = client_ids.tolist()
        if not isinstance(client_ids, (list, tuple)):
            try:
                client_ids = [child.id for child in root.query_tree().children]
            except Exception:
                client_ids = []
        windows: list[dict[str, object]] = []
        seen: set[int] = set()
        for raw_id in client_ids:
            try:
                window_id = int(raw_id)
            except Exception:
                continue
            if window_id in seen:
                continue
            seen.add(window_id)
            try:
                window = connection.create_resource_object("window", window_id)
                attributes = window.get_attributes()
                if int(attributes.map_state) != int(X.IsViewable):
                    continue
                geometry = window.get_geometry()
                translated = root.translate_coords(window, 0, 0)
                width = int(geometry.width)
                height = int(geometry.height)
                if width <= 1 or height <= 1:
                    continue
                pid, pid_source, leader_id = _window_pid(window, connection)
                transient_id = 0
                try:
                    transient = window.get_wm_transient_for()
                    transient_id = int(getattr(transient, "id", 0) or 0)
                except Exception:
                    pass
                window_types = _atom_names(connection, _property(window, connection, "_NET_WM_WINDOW_TYPE", Xatom.ATOM))
                windows.append(
                    {
                        "id": str(window_id),
                        "title": _window_title(window, connection),
                        "class": _window_class(window),
                        "pid": pid,
                        "pid_source": pid_source,
                        "client_leader": str(leader_id) if leader_id else "",
                        "transient_for": str(transient_id) if transient_id else "",
                        "window_types": window_types,
                        "x": int(getattr(translated, "x", 0)),
                        "y": int(getattr(translated, "y", 0)),
                        "width": width,
                        "height": height,
                        "mapped": True,
                        "registry": "python-xlib",
                    }
                )
            except Exception:
                continue
        return sorted(
            windows,
            key=lambda item: int(str(item.get("width") or 0)) * int(str(item.get("height") or 0)),
            reverse=True,
        )
    except Exception:
        return []
    finally:
        try:
            if connection is not None:
                connection.close()
        except Exception:
            pass


def _contained_position(
    x: int,
    y: int,
    width: int,
    height: int,
    framebuffer_width: int,
    framebuffer_height: int,
    margin: int,
) -> tuple[int, int, bool]:
    """Return the safest in-frame origin without resizing the window."""
    width = max(1, int(width))
    height = max(1, int(height))
    framebuffer_width = max(1, int(framebuffer_width))
    framebuffer_height = max(1, int(framebuffer_height))
    requested_margin = max(0, int(margin))
    margin_x = min(requested_margin, max(0, (framebuffer_width - width) // 2))
    margin_y = min(requested_margin, max(0, (framebuffer_height - height) // 2))
    maximum_x = max(0, framebuffer_width - width - margin_x)
    maximum_y = max(0, framebuffer_height - height - margin_y)
    new_x = min(max(int(x), margin_x), maximum_x)
    new_y = min(max(int(y), margin_y), maximum_y)
    fully_visible = bool(width <= framebuffer_width and height <= framebuffer_height)
    return new_x, new_y, fully_visible


def move_window_inside_x11(
    display_name: str,
    window_id: str | int,
    framebuffer_width: int,
    framebuffer_height: int,
    *,
    margin: int = 0,
) -> dict[str, object]:
    """Move one verified top-level window fully inside the framebuffer.

    The function never resizes the native application.  It uses python-xlib
    directly so placement does not depend on xdotool, wmctrl, or a window
    manager.  When the window is larger than the framebuffer, the best visible
    origin is chosen and ``fully_visible`` remains false.
    """
    if not display_name:
        return {"moved": False, "fully_visible": False, "reason": "missing-display"}
    try:
        from Xlib import display as xdisplay
    except Exception:
        return {"moved": False, "fully_visible": False, "reason": "python-xlib-unavailable"}
    connection = None
    try:
        connection = xdisplay.Display(display_name)
        root = connection.screen().root
        window = connection.create_resource_object("window", int(window_id))
        geometry = window.get_geometry()
        translated = root.translate_coords(window, 0, 0)
        width = max(1, int(geometry.width))
        height = max(1, int(geometry.height))
        current_x = int(getattr(translated, "x", 0))
        current_y = int(getattr(translated, "y", 0))
        framebuffer_width = max(1, int(framebuffer_width))
        framebuffer_height = max(1, int(framebuffer_height))
        new_x, new_y, _can_fit = _contained_position(
            current_x,
            current_y,
            width,
            height,
            framebuffer_width,
            framebuffer_height,
            margin,
        )
        moved = bool(new_x != current_x or new_y != current_y)
        if moved:
            window.configure(x=new_x, y=new_y)
            connection.sync()
        # Re-read translated coordinates because reparenting window managers can
        # adjust the requested position.
        translated = root.translate_coords(window, 0, 0)
        final_x = int(getattr(translated, "x", new_x))
        final_y = int(getattr(translated, "y", new_y))
        fully_visible = bool(
            final_x >= 0
            and final_y >= 0
            and final_x + width <= framebuffer_width
            and final_y + height <= framebuffer_height
        )
        visible_width = max(0, min(framebuffer_width, final_x + width) - max(0, final_x))
        visible_height = max(0, min(framebuffer_height, final_y + height) - max(0, final_y))
        visible_fraction = (visible_width * visible_height) / float(width * height)
        return {
            "moved": moved,
            "fully_visible": fully_visible,
            "reason": "contained" if fully_visible else "window-larger-than-framebuffer",
            "x": final_x,
            "y": final_y,
            "width": width,
            "height": height,
            "visible_fraction": max(0.0, min(1.0, visible_fraction)),
        }
    except Exception as error:
        return {
            "moved": False,
            "fully_visible": False,
            "reason": "x11-move-failed",
            "error": str(error),
        }
    finally:
        try:
            if connection is not None:
                connection.close()
        except Exception:
            pass


def x11_display_size(display_name: str) -> tuple[int, int] | None:
    """Return the actual root-window pixel dimensions through python-xlib."""
    if not display_name:
        return None
    try:
        from Xlib import display as xdisplay
    except Exception:
        return None
    connection = None
    try:
        connection = xdisplay.Display(display_name)
        screen = connection.screen()
        return int(screen.width_in_pixels), int(screen.height_in_pixels)
    except Exception:
        return None
    finally:
        try:
            if connection is not None:
                connection.close()
        except Exception:
            pass


def set_root_background_x11(display_name: str, color: str) -> bool:
    """Set a solid root background without requiring xsetroot."""
    import re

    value = str(color or '').strip()
    if not display_name or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        return False
    try:
        from Xlib import display as xdisplay
    except Exception:
        return False
    connection = None
    try:
        connection = xdisplay.Display(display_name)
        screen = connection.screen()
        allocated = screen.default_colormap.alloc_named_color(value)
        pixel = int(getattr(allocated, 'pixel', 0))
        screen.root.change_attributes(background_pixel=pixel)
        screen.root.clear_area(0, 0, 0, 0, exposures=False)
        connection.sync()
        return True
    except Exception:
        return False
    finally:
        try:
            if connection is not None:
                connection.close()
        except Exception:
            pass


def move_window_group_inside_x11(
    display_name: str,
    windows: list[dict[str, object]],
    framebuffer_width: int,
    framebuffer_height: int,
    *,
    margin: int = 0,
    primary_window_id: str | int = '',
) -> dict[str, object]:
    """Translate a verified application window group as one unit.

    Relative positions are preserved.  The group is never resized.  The primary
    window is raised last so control panels are not hidden behind large OpenGL
    viewports in multi-window applications such as VMD.
    """
    if not display_name or not windows:
        return {'moved': False, 'fully_visible': False, 'reason': 'missing-window-group'}
    try:
        from Xlib import X
        from Xlib import display as xdisplay
    except Exception:
        return {'moved': False, 'fully_visible': False, 'reason': 'python-xlib-unavailable'}
    normalized=[]
    for item in windows:
        try:
            normalized.append({
                'id': int(str(item.get('id') or '0')),
                'x': int(str(item.get('x') or '0')),
                'y': int(str(item.get('y') or '0')),
                'width': max(1, int(str(item.get('width') or '1'))),
                'height': max(1, int(str(item.get('height') or '1'))),
                'role': str(item.get('role') or 'auxiliary'),
                'transient_for': str(item.get('transient_for') or ''),
            })
        except Exception:
            continue
    if not normalized:
        return {'moved': False, 'fully_visible': False, 'reason': 'invalid-window-group'}

    layout='preserved'
    primary=next((item for item in normalized if item['role']=='primary'),None)
    viewport=next((item for item in normalized if item['role']=='viewport'),None)
    if primary and viewport:
        primary_original=(primary['x'],primary['y'])
        overlap_width=max(0,min(primary['x']+primary['width'],viewport['x']+viewport['width'])-max(primary['x'],viewport['x']))
        overlap_height=max(0,min(primary['y']+primary['height'],viewport['y']+viewport['height'])-max(primary['y'],viewport['y']))
        overlap_area=overlap_width*overlap_height
        smaller_area=max(1,min(primary['width']*primary['height'],viewport['width']*viewport['height']))
        overlap_fraction=overlap_area/float(smaller_area)
        gap=max(8,min(32,int(margin)))
        available_width=max(1,int(framebuffer_width)-2*max(0,int(margin)))
        available_height=max(1,int(framebuffer_height)-2*max(0,int(margin)))
        if overlap_fraction>=0.35 and primary['width']+gap+viewport['width']<=available_width:
            primary['x']=max(0,int(margin)); primary['y']=max(0,int(margin))
            viewport['x']=primary['x']+primary['width']+gap; viewport['y']=primary['y']
            layout='tiled-horizontal'
        elif overlap_fraction>=0.35 and primary['height']+gap+viewport['height']<=available_height:
            primary['x']=max(0,int(margin)); primary['y']=max(0,int(margin))
            viewport['x']=primary['x']; viewport['y']=primary['y']+primary['height']+gap
            layout='tiled-vertical'
        if layout!='preserved':
            primary_dx=primary['x']-primary_original[0]
            primary_dy=primary['y']-primary_original[1]
            for item in normalized:
                if item is primary or item is viewport:
                    continue
                if item.get('transient_for')==str(primary['id']) or item.get('role') in {'dialog','file-chooser'}:
                    item['x']+=primary_dx
                    item['y']+=primary_dy

    left=min(item['x'] for item in normalized)
    top=min(item['y'] for item in normalized)
    right=max(item['x']+item['width'] for item in normalized)
    bottom=max(item['y']+item['height'] for item in normalized)
    group_width=max(1,right-left)
    group_height=max(1,bottom-top)
    desired_x, desired_y, can_fit = _contained_position(
        left, top, group_width, group_height, framebuffer_width, framebuffer_height, margin
    )
    dx=desired_x-left
    dy=desired_y-top
    connection=None
    try:
        connection=xdisplay.Display(display_name)
        moved=bool(dx or dy or layout!='preserved')
        for item in normalized:
            window=connection.create_resource_object('window', item['id'])
            if moved:
                window.configure(x=item['x']+dx, y=item['y']+dy)
        role_order={'viewport':0,'auxiliary':1,'console':2,'primary':3,'file-chooser':4,'dialog':5}
        raise_order=sorted(normalized,key=lambda item:role_order.get(str(item.get('role') or 'auxiliary'),1))
        primary=str(primary_window_id or '')
        if primary.isdigit() and not any(item['id']==int(primary) for item in raise_order):
            raise_order.append({'id':int(primary),'role':'primary'})
        for item in raise_order:
            connection.create_resource_object('window', int(item['id'])).configure(stack_mode=X.Above)
        connection.sync()
        final=[]
        root=connection.screen().root
        for item in normalized:
            window=connection.create_resource_object('window', item['id'])
            geometry=window.get_geometry()
            translated=root.translate_coords(window,0,0)
            final.append({
                'id': str(item['id']),
                'x': int(getattr(translated,'x',item['x']+dx)),
                'y': int(getattr(translated,'y',item['y']+dy)),
                'width': int(geometry.width),
                'height': int(geometry.height),
            })
        final_left=min(item['x'] for item in final)
        final_top=min(item['y'] for item in final)
        final_right=max(item['x']+item['width'] for item in final)
        final_bottom=max(item['y']+item['height'] for item in final)
        fully_visible=bool(
            final_left>=0 and final_top>=0 and
            final_right<=int(framebuffer_width) and final_bottom<=int(framebuffer_height)
        )
        visible_width=max(0,min(int(framebuffer_width),final_right)-max(0,final_left))
        visible_height=max(0,min(int(framebuffer_height),final_bottom)-max(0,final_top))
        total=max(1,(final_right-final_left)*(final_bottom-final_top))
        return {
            'moved': moved,
            'fully_visible': fully_visible,
            'reason': 'contained' if fully_visible else ('group-larger-than-framebuffer' if not can_fit else 'placement-adjusted'),
            'x': final_left, 'y': final_top,
            'width': max(1,final_right-final_left), 'height': max(1,final_bottom-final_top),
            'visible_fraction': max(0.0,min(1.0,(visible_width*visible_height)/float(total))),
            'window_ids': [item['id'] for item in final],
            'layout': layout,
            'raise_order': [{'id':str(item['id']),'role':str(item.get('role') or 'auxiliary')} for item in raise_order],
        }
    except Exception as error:
        return {'moved': False, 'fully_visible': False, 'reason': 'x11-group-move-failed', 'error': str(error)}
    finally:
        try:
            if connection is not None:
                connection.close()
        except Exception:
            pass


__all__ = ["move_window_group_inside_x11", "move_window_inside_x11", "set_root_background_x11", "visible_windows_x11", "x11_display_size", "x11_registry_available"]
