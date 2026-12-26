const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const source = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');
const css = fs.readFileSync('src/jupyter_workdeck/frontend/apps.css', 'utf8');

test('Apps uses a dedicated catalog and session API', () => {
  assert.match(source, /appsBase\(\) \+ '\/api\/v1\/'/);
  assert.match(source, /api\('catalog'\)/);
  assert.match(source, /api\('sessions'\)/);
  assert.match(source, /api\('launch'/);
  assert.doesNotMatch(source, /body:\{command:/);
});

test('Apps supports local iframe and OOD direct noVNC viewers', () => {
  assert.match(source, /function mountLocal\(host, source\)/);
  assert.match(source, /async function mountDirect\(host, viewer\)/);
  assert.match(source, /await import\(moduleUrl\)/);
  assert.match(source, /new RFB\(screen, socket\)/);
  assert.match(source, /viewer\.renderer === 'iframe'/);
  assert.match(source, /viewer\.renderer === 'direct-novnc'/);
});

test('Apps Launch Station shares Workdeck design settings and viewer controls', () => {
  assert.match(source, /launch-tile/);
  assert.match(source, /Workdeck Apps/);
  assert.match(source, /data-lens="sync"/);
  assert.match(source, /function toggleImmersive\(\)/);
  assert.match(source, /WorkdeckShell/);
  assert.match(css, /\.pda-grid/);
  assert.match(source, /data-workdeck-shell="apps"/);
  assert.match(source, /pda-appearance/);
  assert.match(css, /data-immersive="true"/);
  assert.match(source, /Exit immersive/);
  assert.match(source, /Stop application/);
});

test('Apps exposes module catalogs, application profiles, and optional working directories', () => {
  assert.match(source, /Module ·/);
  assert.match(source, /APPLICATION PROFILE/);
  assert.match(source, /catalog_sources/);
  assert.match(source, /working_directory: workingDirectory/);
  assert.match(css, /\.pda-detail/);
  assert.match(css, /\.pda-detail-cwd/);
});
