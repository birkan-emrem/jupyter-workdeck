const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');

function geometry() {
  const source = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/viewer_resize.js'), 'utf8');
  const context = {globalThis: null};
  context.globalThis = context;
  vm.runInNewContext(source, context);
  return context.WorkdeckViewerGeometry;
}

test('application-region transform and inverse pointer mapping use one model', () => {
  const helper = geometry();
  const host = {left: 100, top: 50, width: 1000, height: 600};
  const remote = {width: 1600, height: 1000};
  const region = {x: 300, y: 200, width: 800, height: 400};
  const mapping = helper.calculateRegion(host, remote, region, 'fit', 1);
  assert.equal(mapping.scale, 1.25);
  const remotePoint = helper.mapClientPoint(100 + 500, 50 + 300, host, mapping);
  assert.equal(remotePoint.x, 700);
  assert.equal(remotePoint.y, 400);
});

test('fullscreen uses the same application mapping and delayed final geometry pass', () => {
  const apps = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/apps.js'), 'utf8');
  assert.match(apps, /ViewerGeometry\?\.applyRegion/);
  assert.match(apps, /setTimeout\(scheduleLens, 240\)/);
  assert.match(apps, /Diagnostic view — complete X11 desktop/);
  assert.match(apps, /Show full remote desktop/);
});

test('terminal exposes sanitized WebSocket proxy diagnostics', () => {
  const terminal = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/terminal.js'), 'utf8');
  assert.match(terminal, /safeTransportEndpoint/);
  assert.match(terminal, /Proxy stage:/);
  assert.match(terminal, /WebSocket endpoint:/);
  assert.match(terminal, /socket-open-authenticating/);
});
