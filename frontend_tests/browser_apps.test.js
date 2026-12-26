'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const browser = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/browser.js'), 'utf8');
const apps = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/apps.js'), 'utf8');
const appsCss = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/apps.css'), 'utf8');

test('Browser sends the selected reuse strategy and exposes restart recovery', () => {
  assert.match(browser, /reuse: \['auto','navigate','restart'\]/);
  assert.match(browser, /call\('navigate', \{url: target, reuse: state\.reuse\}/);
  assert.match(browser, /Restart Firefox at this URL/);
  assert.match(browser, /The managed Firefox session remains running/);
});

test('Apps exposes validated management and stable presentation', () => {
  assert.match(apps, /id="pda-manage-apps"/);
  assert.match(apps, /catalog\/apps/);
  assert.match(apps, /preserve-and-center/);
  assert.match(apps, /App visible|App centered/);
  assert.match(apps, /--pda-session-background/);
  assert.match(appsCss, /var\(--pda-session-background/);
});
