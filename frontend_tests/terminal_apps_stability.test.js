'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const apps = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');
const appsCss = fs.readFileSync('src/jupyter_workdeck/frontend/apps.css', 'utf8');
const terminal = fs.readFileSync('src/jupyter_workdeck/frontend/terminal.js', 'utf8');

 test('Terminal is offline-first and uses a persistent WebSocket', () => {
  assert.match(terminal, /xterm\.js/);
  assert.match(terminal, /new WebSocket/);
  assert.match(terminal, /type:'authenticate'/);
  assert.match(terminal, /type:'input'/);
  assert.match(terminal, /HTTP fallback/);
  assert.doesNotMatch(terminal, /cdn\.jsdelivr\.net/);
});

test('Apps separates viewer scaling from remote resizing', () => {
  assert.match(apps, /width: 0, height: 0/);
  assert.match(apps, /Resize remote desktop/);
  assert.match(apps, /fullscreenchange/);
  assert.doesNotMatch(apps, /scheduleStartupResizes/);
  assert.doesNotMatch(apps, /setTimeout\(\(\)=>syncSize\(true\),100\)/);
});

test('Apps blocks overlapping lifecycle operations', () => {
  assert.match(apps, /state\.lifecycle = 'stopping'/);
  assert.match(apps, /disconnectViewer\(true\)/);
  assert.match(apps, /aria-busy/);
  assert.match(appsCss, /\.pda-shell\.pda-busy::before/);
});
