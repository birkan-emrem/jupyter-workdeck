const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const apps = fs.readFileSync(path.join(__dirname, '..', 'src', 'jupyter_workdeck', 'frontend', 'apps.js'), 'utf8');

 test('Apps exposes application-region and full-desktop views', () => {
  assert.match(apps, /id="pda-application-view"/);
  assert.match(apps, /id="pda-desktop-view"/);
  assert.match(apps, /application_region/);
  assert.match(apps, /state\.viewMode === 'application'/);
  assert.match(apps, /ViewerGeometry\?\.applyRegion/);
});

 test('viewer disconnect distinguishes application exit from transport failure', () => {
  assert.match(apps, /'Application exited'/);
  assert.match(apps, /Viewer transport disconnected/);
  assert.match(apps, /viewer_available/);
});
