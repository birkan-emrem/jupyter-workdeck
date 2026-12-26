const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const desktop = fs.readFileSync('src/jupyter_workdeck/frontend/desktop.js', 'utf8');
const pin = fs.readFileSync('src/jupyter_workdeck/frontend/workdeck_pin.js', 'utf8');
const pinCss = fs.readFileSync('src/jupyter_workdeck/frontend/workdeck_pin.css', 'utf8');
const terminal = fs.readFileSync('src/jupyter_workdeck/frontend/terminal.js', 'utf8') + fs.readFileSync('src/jupyter_workdeck/frontend/terminal.css', 'utf8');
const browser = fs.readFileSync('src/jupyter_workdeck/frontend/browser.js', 'utf8');
const apps = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');

test('optional review opens a companion and direct save remains available', () => {
  assert.match(desktop, /tab\.kind==='saveReview'/);
  assert.match(desktop, /t\.kind==='saveReview' && t\.sourceTabId===tab\.sourceTabId/);
  assert.match(desktop, /WorkdeckEditor\.commit\(src,t\.snapshot/);
  assert.match(desktop, /onclick='reviewActive\(\)'/);
  assert.doesNotMatch(desktop, /reviewBeforeSave|draftMode/);
  assert.match(desktop, /state\.tabs=state\.tabs\.filter\(x=>x\.id!==reviewId\)/);
});

test('shared pin JavaScript and CSS use the same namespace', () => {
  for (const className of [
    'workdeck-pin', 'workdeck-pin__header', 'workdeck-pin__body',
    'workdeck-pin__resize', 'workdeck-pin--collapsed',
    'workdeck-pin--dragging', 'workdeck-pin--resizing',
    'workdeck-pin-snap__zone',
  ]) {
    assert.match(pin, new RegExp(className.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
    assert.match(pinCss, new RegExp('\\.' + className.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  }
  assert.doesNotMatch(pin + pinCss, /jupyter-workdeck-pinned/);
});

test('pin state preserves expanded height and follows UI preference messages', () => {
  assert.match(pin, /expandedHeight/);
  assert.match(pin, /jupyter-workdeck-ui-preference/);
  assert.match(pin, /designState\[detail\.name\]\s*=\s*detail\.value/);
});

test('terminal uses dedicated colors and live design updates preserve the mount', () => {
  assert.match(terminal, /--terminal-fg/);
  assert.match(terminal, /background-color:var\(--screen\)!important/);
  assert.doesNotMatch(terminal, /background-color:transparent!important/);
  assert.match(terminal, /getPropertyValue\('--terminal-fg'\)/);
  assert.match(terminal, /syncUiControls/);
  const subscription = terminal.split('WorkdeckUIShell.subscribe(change=>')[1].split('})}render();startTerm();')[0];
  assert.doesNotMatch(subscription, /render\(\)/);
  assert.match(subscription, /applyUi\(\)/);
});

test('Browser and Apps use proxy-compatible noVNC WebSockets without custom protocols', () => {
  assert.match(browser, /new RFB\(screen, socketUrl\)/);
  assert.match(apps, /new RFB\(screen, socket\)/);
  assert.doesNotMatch(browser + apps, /workdeck-token\.|viewerProtocols/);
});


test('Browser navigation reuses or safely restarts the managed Firefox session', () => {
  const runtime = fs.readFileSync('src/jupyter_workdeck/browser_runtime.py', 'utf8');
  assert.match(runtime, /def _navigate_with_xdotool/);
  assert.match(runtime, /window-title-changed/);
  assert.doesNotMatch(runtime, /def _navigate_with_firefox_remote/);
  assert.doesNotMatch(runtime, /"--new-tab", url/);
  assert.doesNotMatch(runtime, /\[c\.firefox, "--new-instance"/);
  assert.doesNotMatch(runtime.split('def _open_in_firefox', 2)[1].split('def open_firefox', 1)[0], /--new-instance|--no-remote/);
  assert.match(browser, /if \(navigated && navigated\.running\)/);
});
