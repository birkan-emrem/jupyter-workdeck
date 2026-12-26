const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const source = fs.readFileSync('src/jupyter_workdeck/frontend/browser.js', 'utf8');
const css = fs.readFileSync('src/jupyter_workdeck/frontend/browser.css', 'utf8');

test('Workdeck Lens provides sync, fit, fill, pixel, and zoom presentation', () => {
  assert.match(source, /data-lens-mode="sync"/);
  assert.match(source, /data-lens-mode="fit"/);
  assert.match(source, /data-lens-mode="fill"/);
  assert.match(source, /data-lens-mode="pixel"/);
  assert.match(source, /function applyLens\(\)/);
  assert.match(source, /function syncRemoteSize\(force = false\)/);
  assert.match(css, /\.pdb-lens-puck/);
  assert.match(css, /\.pdb-lens\[data-open="false"\] \.pdb-lens-panel/);
});

test('Browser viewport supports Cinema, immersive fullscreen, and remote F11', () => {
  assert.match(source, /function toggleCinemaMode\(\)/);
  assert.match(source, /function toggleImmersiveMode\(\)/);
  assert.match(source, /requestFullscreen/);
  assert.match(source, /sendKey\(0xffc8, 'F11'\)/);
  assert.match(source, /pdb-cinema-edge/);
  assert.match(css, /data-fullscreen="true"/);
});

test('direct noVNC renderer uses Workdeck Lens rather than built-in scaleViewport', () => {
  assert.match(source, /rfb\.scaleViewport = false/);
  assert.match(source, /watchViewerSurface\(screen\)/);
  assert.match(source, /surface\.style\.setProperty\('transform'/);
});
