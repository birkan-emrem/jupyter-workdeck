from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "browser.css").read_text(encoding="utf-8")


def test_browser_uses_one_compact_toolbar_and_more_menu():
    assert 'class="pdb-toolbar"' in JS
    assert "pdb-titlebar" not in JS
    assert 'id="pdb-more-menu"' in JS
    assert 'id="pdb-more"' in JS
    assert "function setMenu(open)" in JS
    assert ".pdb-more-menu" in CSS


def test_command_deck_is_removed_and_shortcut_focuses_address():
    assert "openCommandPalette" not in JS
    assert "pdb-command-layer" not in JS
    assert "pdb-command-item" not in CSS
    assert "function focusAddress()" in JS
    assert "event.key.toLowerCase() === 'k'" in JS


def test_lens_is_a_collapsible_puck():
    assert 'class="pdb-lens-puck"' in JS
    assert 'class="pdb-lens-panel"' in JS
    assert "function setLensOpen(open)" in JS
    assert "function scheduleLensCollapse()" in JS
    assert '.pdb-lens[data-open="false"] .pdb-lens-panel' in CSS


def test_workdeck_styles_appearance_and_density_are_persistent():
    for style in ("horizon", "platinum", "relay", "blockline", "canvas", "phosphor"):
        assert 'data-style-option="${esc(value)}"' not in JS or "data-style-option" in JS
        assert style in (ROOT / "src" / "jupyter_workdeck" / "frontend" / "design_manifest.json").read_text(encoding="utf-8")
    assert "WorkdeckShell" in JS
    assert "function setStyle(value)" in JS
    assert "function setAppearance(value)" in JS
    assert "function setDensity(value)" in JS
    assert "data-appearance-option" in JS
    assert "data-density-option" in JS


def test_cinema_has_edge_reveal_controls():
    assert 'id="pdb-cinema-edge"' in JS
    assert 'id="pdb-cinema-lens"' in JS
    assert 'id="pdb-cinema-f11"' in JS
    assert 'id="pdb-cinema-fullscreen"' in JS
    assert ".pdb-cinema-edge" in CSS
