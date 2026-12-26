const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const source = fs.readFileSync('src/jupyter_workdeck/frontend/browser.js', 'utf8');
const css = fs.readFileSync('src/jupyter_workdeck/frontend/browser.css', 'utf8');

test('browser deck exposes launch-first interface and optional initial URL behavior', () => {
  assert.match(source, /JUPYTER WORKDECK BROWSER DECK/);
  assert.match(source, /if \(!data\.running && P\.autoStart/);
  assert.match(source, /pdb-deck-address/);
});

test('browser deck uses compact chrome, HUD, and recovery controls', () => {
  assert.match(source, /class="pdb-toolbar"/);
  assert.match(source, /id="pdb-more-menu"/);
  assert.match(source, /function toggleCinemaMode\(\)/);
  assert.match(source, /function updateHud\(\)/);
  assert.match(source, /function reconnectViewer\(\)/);
  assert.match(source, /Workdeck does not hide connection failures behind a blank pane/);
  assert.doesNotMatch(source, /openCommandPalette/);
});

test('browser deck stores only UI shortcuts, recents, and visual preferences locally', () => {
  assert.match(source, /jupyter-workdeck-browser-deck-shortcuts:v1/);
  assert.match(source, /jupyter-workdeck-browser-deck-recents:v1/);
  assert.match(source, /data-style-option/);
  assert.match(source, /data-appearance-option/);
  assert.match(source, /data-density-option/);
  assert.match(source, /function saveShortcut\(\)/);
  assert.match(source, /function addRecent\(url\)/);
});

test('browser deck uses the shared responsive Workdeck design shell', () => {
  assert.match(source, /WorkdeckShell/);
  assert.match(source, /pdb-style-grid/);
  assert.match(css, /\.pdb-more-menu/);
  assert.match(css, /\.pdb-app\[data-focus="true"\]/);
  assert.match(css, /@media\(prefers-reduced-motion:reduce\)/);
});
