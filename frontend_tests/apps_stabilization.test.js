'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const apps = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');
const css = fs.readFileSync('src/jupyter_workdeck/frontend/apps.css', 'utf8');

test('polls sessions silently without reloading the catalog', () => {
  assert.match(apps, /setInterval\(pollSessions, POLL_INTERVAL_MS\)/);
  assert.match(apps, /MISSING_CONFIRMATIONS = 3/);
  const poll = apps.split('async function pollSessions()')[1].split('function updateRunningStatus')[0];
  assert.doesNotMatch(poll, /refreshAll/);
  assert.doesNotMatch(poll, /api\('catalog'/);
  assert.doesNotMatch(poll, /setBusy/);
});

test('starts every viewer in Fit and makes cropping explicit', () => {
  assert.doesNotMatch(apps, /LENS_KEY/);
  assert.match(apps, /lensMode: 'fit'/);
  assert.match(apps, /Crop to fill/);
  assert.match(apps, /pda-reset-view/);
  assert.match(apps, /fullscreenchange/);
  assert.match(apps, /data-lens="crop"/);
});

test('Manage Apps validates source-specific launchers before save', () => {
  assert.match(apps, /Advanced settings/);
  assert.match(apps, /Jupyter host executable/);
  assert.match(apps, /Conda \/ Mamba \/ Micromamba/);
  assert.match(apps, /Environment modules/);
  assert.match(apps, /catalog\/validate/);
  assert.match(apps, /await validateAppForm\(\)/);
});
