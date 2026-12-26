const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const browserSource = fs.readFileSync('src/jupyter_workdeck/frontend/browser.js', 'utf8');
const desktopSource = fs.readFileSync('src/jupyter_workdeck/frontend/desktop.js', 'utf8');

test('jupyter renderer imports noVNC directly in the standalone browser app', () => {
  assert.match(browserSource, /async function mountDirectNoVnc\(host\)/);
  assert.match(browserSource, /await import\(assetUrl\)/);
  assert.match(browserSource, /new RFB\(screen, socketUrl\)/);
});

test('local renderer retains the noVNC iframe transport', () => {
  assert.match(browserSource, /function mountLocalIframe\(host, source\)/);
  assert.match(browserSource, /pdb-local-frame/);
});

test('desktop contains no browser renderer or launcher code', () => {
  assert.doesNotMatch(desktopSource, /pdOpenBrowserApp/);
  assert.doesNotMatch(desktopSource, /pdBrowserMountDirect/);
  assert.doesNotMatch(desktopSource, /pdOpenBrowserTab/);
  assert.doesNotMatch(desktopSource, /pd-browser-button/);
});
