'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const apps = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');
const appsCss = fs.readFileSync('src/jupyter_workdeck/frontend/apps.css', 'utf8');
const browser = fs.readFileSync('src/jupyter_workdeck/frontend/browser.js', 'utf8');
const desktop = fs.readFileSync('src/jupyter_workdeck/frontend/desktop.js', 'utf8');
const pin = fs.readFileSync('src/jupyter_workdeck/frontend/workdeck_pin.js', 'utf8');
const bridge = fs.readFileSync('src/jupyter_workdeck/frontend/notebook_bridge.js', 'utf8');

test('Apps keeps exit and stop controls reachable in immersive/fullscreen modes', () => {
  assert.match(apps, /Immersive view/);
  assert.match(apps, /Exit immersive/);
  assert.match(apps, /Exit fullscreen/);
  assert.match(apps, /pda-stop-overlay/);
  assert.match(apps, /event\.key !== 'Escape'/);
  assert.match(appsCss, /pda-immersive-controls/);
  assert.match(appsCss, /data-immersive="true"/);
  assert.doesNotMatch(apps, />Cinema</);
});

test('Apps delegates fullscreen to the notebook iframe bridge', () => {
  assert.match(apps, /window\.frameElement/);
  assert.match(apps, /frame\.requestFullscreen/);
  assert.match(apps, /jupyter-workdeck-fullscreen-request/);
  assert.match(apps, /jupyter-workdeck-fullscreen-state/);
  assert.match(bridge, /frame\.requestFullscreen/);
  assert.match(bridge, /document\.fullscreenElement === frame/);
});

test('Full desktop is a viewer-tool diagnostic source, not a primary fitting control', () => {
  const toolbar = apps.split('function sessionMarkup()', 2)[1].split('function renderBootShell()', 1)[0];
  assert.match(toolbar, /Diagnostic view — complete X11 desktop/);
  assert.match(toolbar, /pda-lens-panel/);
  assert.match(toolbar, /id="pda-desktop-view"/);
});

test('Desktop insertion uses a parent notebook bridge with clipboard fallback', () => {
  assert.match(desktop, /jupyter-workdeck-notebook-request/);
  assert.match(desktop, /jupyter-workdeck-notebook-response/);
  assert.match(desktop, /Snippet copied for the next cell/);
  assert.doesNotMatch(desktop, /cm\.textContent=code/);
  assert.match(bridge, /insert_cell_below/);
  assert.match(bridge, /shared\.insertCell/);
  assert.match(bridge, /clipboard/);
});

test('pinned outputs provide a re-pin control and pinned Desktop suppresses Focus pane', () => {
  assert.match(pin, /workdeck-inline-pinbar/);
  assert.match(pin, /📌 Pin/);
  assert.match(pin, /mount\(cfg\)/);
  assert.match(pin, /jupyter-workdeck-pin-state/);
  assert.match(desktop, /if\(state\.pdPinned\).*Focus pane is unavailable while Desktop is pinned/);
  assert.match(desktop, /!state\.pdPinned&&typeof pdToggleFocusRight/);
});

test('Browser explains unavailable navigate-only reuse before issuing a doomed action', () => {
  assert.match(browser, /function inPlaceNavigationUnavailable\(\)/);
  assert.match(browser, /reuse="auto"/);
  assert.match(browser, /In-place navigation unavailable/);
  assert.match(browser, /capabilities\?\.in_place_navigate/);
});
