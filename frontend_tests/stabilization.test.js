const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const appsSource = fs.readFileSync('src/jupyter_workdeck/frontend/apps.js', 'utf8');
const browserSource = fs.readFileSync('src/jupyter_workdeck/frontend/browser.js', 'utf8');
const desktopSource = fs.readFileSync('src/jupyter_workdeck/frontend/desktop.js', 'utf8');
const desktopCss = fs.readFileSync('src/jupyter_workdeck/frontend/desktop.css', 'utf8');

test('Apps initialization executes and requests catalog plus sessions', async () => {
  const requests = [];
  const root = {
    innerHTML: '',
    querySelector() { return null; },
    querySelectorAll() { return []; },
    appendChild() {},
    getBoundingClientRect() { return { width: 1100, height: 700 }; },
  };
  const payload = {
    textContent: JSON.stringify({
      mode: 'auto', style: 'horizon', appearance: 'light', density: 'comfortable',
      workdeckBase: '/workdeck', initialSession: '',
    }),
  };
  const document = {
    cookie: '', referrer: 'https://example.test/jupyter/lab', fullscreenElement: null,
    getElementById(id) { if (id === 'payload') return payload; if (id === 'workdeck-apps-root') return root; return null; },
    querySelector() { return null; },
    createElement() { return { className: '', textContent: '', classList: { add() {}, remove() {} } }; },
    addEventListener() {},
  };
  const fetch = async (url) => {
    requests.push(String(url));
    const body = String(url).endsWith('/catalog')
      ? { ok: true, apps: [], categories: [], warnings: [], catalog_sources: [], admin_catalog_dirs: [], supported_sources: [] }
      : { ok: true, sessions: [] };
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  };
  const context = {
    document, fetch, URL, console,
    location: { href: 'https://example.test/jupyter/lab' },
    window: { addEventListener() {}, MutationObserver: undefined, ResizeObserver: undefined },
    setInterval() { return 1; }, clearInterval() {}, setTimeout, clearTimeout,
  };
  context.globalThis = context;

  vm.runInNewContext(appsSource, context, { filename: 'apps.js' });
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));

  assert.match(root.innerHTML, /Workdeck Apps/);
  assert.ok(requests.some(url => url.endsWith('/catalog')));
  assert.ok(requests.some(url => url.endsWith('/sessions')));
});

test('frontend safety and recovery contracts are present', () => {
  assert.doesNotMatch(desktopSource, /onclick='wfOpen\(\$\{JSON\.stringify/);
  assert.match(desktopSource, /data-wf-item="\$\{dataJson\(x\)\}"/);
  assert.match(desktopCss, /\.window\[data-workdeck-shell\] \.menu button\{color:var\(--text\)/);
  assert.match(browserSource, /function showOperationError\(action, message, data\)/);
  assert.match(browserSource, /action !== 'navigate' \|\| !\(data && data.running\)/);
  assert.match(browserSource, /Restart Firefox at this URL/);
  assert.match(browserSource, /Navigation failed/);
});
