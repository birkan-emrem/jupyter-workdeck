'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');

function tick() {
  return new Promise(resolve => setImmediate(resolve));
}

test('Manage Apps serializes populated fields before busy disabling', async () => {
  const requests = [];
  const controls = [
    {name: 'source', value: 'conda', disabled: false},
    {name: 'id', value: 'vmd-demo-tools', disabled: false},
    {name: 'title', value: 'VMD', disabled: false},
    {name: 'category', value: 'Molecular Visualization', disabled: false},
    {name: 'description', value: 'Visual Molecular Dynamics', disabled: false},
    {name: 'command', value: 'vmd', disabled: false},
    {name: 'conda_env', value: 'demo-tools', disabled: false},
    {name: 'arguments', value: '', disabled: false},
    {name: 'window_class', value: 'VMD', disabled: false},
    {name: 'window_policy', value: 'preserve-and-center', disabled: false},
    {name: 'graphics_profile', value: 'auto', disabled: false},
    {name: 'viewer_default', value: 'fit', disabled: false},
    {name: 'desktop_background', value: 'auto', disabled: false},
    {name: 'framebuffer_width', value: '1440', disabled: false},
    {name: 'framebuffer_height', value: '900', disabled: false},
    {name: 'window_margin', value: '32', disabled: false},
    {name: 'startup_grace_seconds', value: '2', disabled: false},
  ];
  const save = {disabled: true, setAttribute() { this.disabled = true; }};
  const form = {reportValidity: () => true};
  const validation = {
    innerHTML: '',
    classList: {toggle() {}},
  };
  const shell = {
    classList: {toggle() {}},
    setAttribute() {},
  };
  const root = {
    innerHTML: '',
    querySelector(selector) {
      if (selector === '.pda-shell') return shell;
      if (selector === '.pda-validation') return validation;
      return null;
    },
    querySelectorAll(selector) {
      return selector === 'button,select,input,textarea' ? [...controls, save] : [];
    },
    appendChild() {},
    getBoundingClientRect() { return {width: 1100, height: 700}; },
  };
  const payload = {textContent: JSON.stringify({mode: 'auto', workdeckBase: '/workdeck'})};
  const document = {
    cookie: '', referrer: 'https://example.test/jupyter/lab', hidden: false, fullscreenElement: null,
    getElementById(id) {
      if (id === 'payload') return payload;
      if (id === 'workdeck-apps-root') return root;
      if (id === 'pda-app-form') return form;
      if (id === 'pda-save-app') return save;
      return null;
    },
    querySelector() { return null; },
    createElement() { return {className: '', classList: {add() {}, remove() {}}}; },
    addEventListener() {},
  };
  class FormData {
    constructor() {
      this.values = controls.filter(control => !control.disabled).map(control => [control.name, control.value]);
    }
    entries() { return this.values[Symbol.iterator](); }
  }
  const fetch = async (url, options = {}) => {
    requests.push({url: String(url), options});
    let body = {ok: true, sessions: []};
    if (String(url).endsWith('/catalog')) body = {ok: true, apps: [], categories: [], warnings: [], catalog_sources: []};
    if (String(url).endsWith('/catalog/validate')) body = {ok: true, message: 'Ready', availability: {executable: '/envs/demo-tools/bin/vmd'}};
    return {ok: true, status: 200, text: async () => JSON.stringify(body)};
  };
  const hooks = {};
  const context = {
    document, fetch, FormData, URL, console,
    __WORKDECK_APPS_TEST_HOOKS__: hooks,
    location: {href: 'https://example.test/jupyter/lab'},
    window: {addEventListener() {}, MutationObserver: undefined, ResizeObserver: undefined},
    setInterval() { return 1; }, clearInterval() {}, setTimeout, clearTimeout,
  };
  context.globalThis = context;

  vm.runInNewContext(source, context, {filename: 'apps.js'});
  await tick();
  await tick();
  hooks.state.editorOpen = true;
  await hooks.validateAppForm();

  const request = requests.find(item => item.url.endsWith('/catalog/validate'));
  assert.ok(request);
  const manifest = JSON.parse(request.options.body).manifest;
  assert.equal(manifest.id, 'vmd-demo-tools');
  assert.equal(manifest.title, 'VMD');
  assert.equal(manifest.conda_env, 'demo-tools');
  assert.deepEqual(Array.from(manifest.command), ['vmd']);
  assert.equal(hooks.state.editorValidated, true);
  assert.equal(save.disabled, false);

  await hooks.saveAppFromForm({preventDefault() {}, currentTarget: form});
  const saveRequest = requests.find(item => item.url.endsWith('/catalog/apps'));
  assert.ok(saveRequest);
  const savedManifest = JSON.parse(saveRequest.options.body).manifest;
  assert.equal(savedManifest.id, 'vmd-demo-tools');
  assert.equal(savedManifest.conda_env, 'demo-tools');
  assert.deepEqual(Array.from(savedManifest.command), ['vmd']);
});

test('Apps source captures manifests before setBusy', () => {
  const validate = source.split('async function validateAppForm()')[1].split('async function saveAppFromForm')[0];
  const save = source.split('async function saveAppFromForm(event)')[1].split('async function removeEditedApp')[0];
  assert.ok(validate.indexOf('const manifest = manifestFromForm(form)') < validate.indexOf('setBusy(true)'));
  assert.ok(save.indexOf('const manifest = manifestFromForm(form)') < save.indexOf('setBusy(true)'));
  assert.doesNotMatch(validate, /renderLibrary\(\)/);
});
