'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');
const css = fs.readFileSync('src/jupyter_workdeck/frontend/apps.css', 'utf8');

test('renders a themed Apps shell before catalog requests finish', () => {
  const root = {
    innerHTML: '',
    querySelector() { return null; },
    querySelectorAll() { return []; },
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
    createElement() { return {}; },
    addEventListener() {},
  };
  const never = new Promise(() => {});
  const context = {
    document,
    fetch() { return never; },
    URL,
    console,
    location: {href: 'https://example.test/jupyter/lab'},
    window: {addEventListener() {}, MutationObserver: undefined, ResizeObserver: undefined},
    setInterval() { return 1; }, clearInterval() {}, setTimeout, clearTimeout,
  };
  context.globalThis = context;
  vm.runInNewContext(source, context, {filename: 'apps.js'});

  assert.match(root.innerHTML, /Workdeck Apps/);
  assert.match(root.innerHTML, /Loading Workdeck Apps/);
});

test('distinguishes Application from the diagnostic full desktop', () => {
  assert.match(source, />Show full remote desktop<\/button>/);
  assert.match(source, /Diagnostic view — complete X11 desktop/);
  assert.match(source, /renderBootShell\(\)/);
  assert.match(source, /Promise\.all/);
  assert.match(css, /html,body,#workdeck-apps-root\{background:/);
});
