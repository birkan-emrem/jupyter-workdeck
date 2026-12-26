from jupyter_workdeck.ui import CSS, JS


def desktop_assets():
    return CSS + JS


def test_direct_mount_uses_cell_container_not_output_wrapper():
    ui = desktop_assets()
    assert 'return cell;' in ui
    assert 'output wrappers reserve prompt/gutter' in ui
    assert 'cell.querySelector(\'.jp-Cell-outputWrapper' not in ui


def test_direct_mount_full_width_grid_column():
    ui = desktop_assets()
    assert 'grid-column:1 / -1' in ui
    assert 'width:calc(100% - 16px)' in ui


def test_direct_mount_disables_nested_companion():
    ui = desktop_assets()
    assert '"companion": false' in ui
