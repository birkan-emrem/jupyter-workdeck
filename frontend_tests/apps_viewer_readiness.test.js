'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');

function tick() { return new Promise(resolve => setImmediate(resolve)); }

test('viewer transition detects delayed readiness', async () => {
  const hooks = {};
  const root = {
    innerHTML: '',
    querySelector() { return null; },
    querySelectorAll() { return []; },
    appendChild() {},
  };
  const payload = {textContent: JSON.stringify({mode: 'auto', workdeckBase: '/workdeck'})};
  const document = {
    cookie: '', referrer: 'https://example.test/jupyter/lab', hidden: false,
    fullscreenElement: null,
    getElementById(id) {
      if (id === 'payload') return payload;
      if (id === 'workdeck-apps-root') return root;
      return null;
    },
    querySelector() { return null; },
    createElement() { return {className: '', classList: {add() {}, remove() {}}}; },
    addEventListener() {},
  };
  const fetch = async url => {
    let body = {ok: true, sessions: []};
    if (String(url).endsWith('/catalog')) body = {ok: true, apps: [], categories: [], warnings: [], catalog_sources: []};
    return {ok: true, status: 200, text: async () => JSON.stringify(body)};
  };
  const context = {
    document, fetch, URL, console,
    __WORKDECK_APPS_TEST_HOOKS__: hooks,
    location: {href: 'https://example.test/jupyter/lab'},
    window: {addEventListener() {}, MutationObserver: undefined, ResizeObserver: undefined},
    setInterval() { return 1; }, clearInterval() {}, setTimeout, clearTimeout,
  };
  context.globalThis = context;
  vm.runInNewContext(source, context, {filename: 'apps.js'});
  await tick(); await tick();

  const transition = hooks.viewerTransition(
    {viewer_available: false, viewer: {renderer: 'direct-novnc'}},
    {viewer_available: true, viewer: {renderer: 'direct-novnc'}},
  );

  assert.equal(transition.becameAvailable, true);
  assert.equal(transition.rendererChanged, false);
  assert.equal(transition.shouldMount, true);
});

test('Apps does not hard-code a connected footer before noVNC connects', () => {
  assert.doesNotMatch(source, /<span><i><\/i>Connected<\/span>/);
  assert.match(source, /waitForViewerReady/);
  assert.match(source, /state\.viewerTransport = 'connected'/);
  assert.match(source, /transition\.becameAvailable/);
});
