from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.ui import build_app


def test_direct_mount_lives_inside_selected_cell_not_as_sibling(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style='blockline', appearance='light')
    assert 'selectedCellOutputTarget(cell)' in html
    assert 'target.appendChild(mount)' in html
    assert 'cell.parentNode.insertBefore(mount, cell.nextSibling)' not in html


def test_direct_mount_has_unmount_button(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style='blockline', appearance='light')
    assert "close.textContent='Close'" in html
    assert 'close.onclick=()=>mount.remove()' in html


def test_direct_mount_cleans_old_orphan_sibling_mounts(tmp_path):
    ctx = SecurityContext(safe_root=tmp_path, allow_actions=True, editor=True)
    html = build_app(tmp_path, ctx, actions=True, editor=True, style='blockline', appearance='light')
    assert 'old v2.3 sibling mounts' in html
    assert "next.classList.contains('workdeck-direct-mount')" in html
