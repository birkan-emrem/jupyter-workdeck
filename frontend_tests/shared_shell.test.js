const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/workdeck_shell.js'), 'utf8');
const manifest = JSON.parse(fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/design_manifest.json'), 'utf8'));

function makeStorage() {
  const data = new Map();
  return {
    getItem(key) { return data.has(key) ? data.get(key) : null; },
    setItem(key, value) { data.set(key, String(value)); },
  };
}

test('shared shell validates and persists the canonical design preferences', () => {
  const context = {
    WORKDECK_DESIGN_MANIFEST: manifest,
    localStorage: makeStorage(), window: null, globalThis: null, parent: null,
    CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init.detail; } },
    BroadcastChannel: undefined,
  };
  context.window = context; context.globalThis = context; context.parent = context;
  context.addEventListener = () => {}; context.removeEventListener = () => {}; context.dispatchEvent = () => {};
  context.matchMedia = () => ({matches:false, addEventListener(){}, removeEventListener(){}});
  vm.runInNewContext(source, context);
  const shell = context.WorkdeckShell;
  assert.deepEqual(Array.from(shell.STYLES), ['horizon','platinum','relay','blockline','canvas','phosphor']);
  assert.equal(shell.setStyle('relay'), 'relay');
  assert.equal(context.localStorage.getItem('jupyter-workdeck-ui-style'), 'relay');
  assert.equal(shell.setAppearance('dark'), 'dark');
  assert.equal(context.localStorage.getItem('jupyter-workdeck-ui-appearance'), 'dark');
  assert.equal(shell.setDensity('comfortable'), 'comfortable');
  assert.equal(context.localStorage.getItem('jupyter-workdeck-ui-density'), 'comfortable');
});

test('shared shell resolves Workdeck APIs below Jupyter and OOD base paths', () => {
  const context = {
    WORKDECK_DESIGN_MANIFEST: manifest,
    localStorage: makeStorage(), window: null, globalThis: null, parent: null,
    location: {href:'https://ood.example/node/demo/12345/lab/tree/demo.ipynb', pathname:'/node/demo/12345/lab/tree/demo.ipynb', protocol:'https:', host:'ood.example'},
    CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init.detail; } },
    BroadcastChannel: undefined,
    URL,
  };
  context.window = context; context.globalThis = context; context.parent = context;
  context.addEventListener = () => {}; context.removeEventListener = () => {}; context.dispatchEvent = () => {};
  context.matchMedia = () => ({matches:false, addEventListener(){}, removeEventListener(){}});
  vm.runInNewContext(source, context);
  const shell = context.WorkdeckShell;
  assert.equal(shell.resolveBaseUrl('/workdeck'), '/node/demo/12345/workdeck');
  assert.equal(shell.apiUrl('terminal/start', '/workdeck'), '/node/demo/12345/workdeck/terminal/start');
  assert.equal(shell.websocketUrl('/node/demo/12345/workdeck/browser_ws', {token:'secret'}), 'wss://ood.example/node/demo/12345/workdeck/browser_ws?token=secret');
});
