(() => {
  'use strict';

  const P = JSON.parse(document.getElementById('payload').textContent);
  const root = document.getElementById('workdeck-browser-app');
  const Shell = globalThis.WorkdeckShell || null;
  const ViewerGeometry = globalThis.WorkdeckViewerGeometry || null;
  const SHORTCUTS_KEY = 'jupyter-workdeck-browser-deck-shortcuts:v1';
  const RECENTS_KEY = 'jupyter-workdeck-browser-deck-recents:v1';
  const LENS_KEY = 'jupyter-workdeck-browser-lens:v1';
  const MAX_SHORTCUTS = 8;
  const MAX_RECENTS = 6;

  const state = {
    api: null,
    url: String(P.url || ''),
    pendingInitialUrl: P.hasInitialUrl ? String(P.url || '') : '',
    mode: String(P.mode || 'auto'),
    reuse: ['auto','navigate','restart'].includes(String(P.reuse||'auto')) ? String(P.reuse||'auto') : 'auto',
    busy: false,
    phase: 'idle',
    fit: true,
    zoom: 1,
    lensMode: 'sync',
    lensOpen: false,
    focusMode: false,
    fullscreenMode: false,
    fullscreenOwned: false,
    menuOpen: false,
    hudOpen: false,
    rfb: null,
    mountToken: 0,
    resizeTimer: null,
    resizeRetryTimers: [],
    lensTimer: null,
    lensApplyTimer: null,
    canvasObserver: null,
    lastResizeKey: '',
    resizeInFlight: false,
    diagnosticsOpen: false,
    autoStartConsumed: false,
    connectedAt: 0,
    style: Shell.resolveStyle(P.style),
    appearance: Shell.resolveAppearance(P.appearance),
    density: Shell.resolveDensity(P.density),
    shortcuts: loadCollection(SHORTCUTS_KEY, MAX_SHORTCUTS),
    recents: loadCollection(RECENTS_KEY, MAX_RECENTS),
  };
  state.lensMode = String(loadPreference(LENS_KEY, state.lensMode));

  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));

  function safeStorage() {
    try { return window.localStorage; } catch (_) { return null; }
  }

  function loadPreference(key, fallback) {
    const storage = safeStorage();
    if (!storage) return fallback;
    try {
      const value = storage.getItem(key);
      return value === null ? fallback : value;
    } catch (_) { return fallback; }
  }

  function savePreference(key, value) {
    const storage = safeStorage();
    if (!storage) return;
    try { storage.setItem(key, String(value)); } catch (_) {}
  }

  function loadCollection(key, limit) {
    const storage = safeStorage();
    if (!storage) return [];
    try {
      const value = JSON.parse(storage.getItem(key) || '[]');
      if (!Array.isArray(value)) return [];
      return value
        .filter(item => item && typeof item.url === 'string')
        .map(item => ({url: String(item.url), label: String(item.label || labelForUrl(item.url))}))
        .slice(0, limit);
    } catch (_) { return []; }
  }

  function saveCollection(key, value) {
    const storage = safeStorage();
    if (!storage) return;
    try { storage.setItem(key, JSON.stringify(value)); } catch (_) {}
  }

  function xsrf() {
    const match = document.cookie.match(/(?:^|; )_xsrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function workdeckBase() {
    return Shell && Shell.resolveBaseUrl ? Shell.resolveBaseUrl(P.workdeckBase || '/workdeck') : String(P.workdeckBase || '/workdeck').replace(/\/$/, '');
  }

  function resolvePath(path) {
    return Shell && Shell.resolveUrl ? Shell.resolveUrl(path) : new URL(String(path || ''), document.referrer || window.location.href).toString();
  }

  function wsPath(path) {
    if (Shell && Shell.websocketUrl) return Shell.websocketUrl(path);
    const url = new URL(resolvePath(path));
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
    return url.toString();
  }

  function apiUrl(action) {
    return workdeckBase() + '/browser/api/v1/' + encodeURIComponent(action);
  }

  async function api(action, payload = null, method = null) {
    const verb = method || (action === 'status' || action === 'check' ? 'GET' : 'POST');
    const options = {method: verb, credentials: 'same-origin', cache: 'no-store', headers: {Accept: 'application/json'}};
    if (verb !== 'GET') {
      options.headers['Content-Type'] = 'application/json';
      const token = xsrf();
      if (token) options.headers['X-XSRFToken'] = token;
      options.body = JSON.stringify(Object.assign({api_base: workdeckBase()}, payload || {}));
    }
    const response = await fetch(apiUrl(action), options);
    const text = await response.text();
    let data;
    try { data = JSON.parse(text); }
    catch (_) { throw new Error('Workdeck Browser API returned non-JSON data (HTTP ' + response.status + ').'); }
    if (!response.ok) {
      const error = new Error(data.message || (data.error && data.error.message) || ('HTTP ' + response.status));
      error.data = data;
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function normalizedUrl(value) {
    const raw = String(value || '').trim();
    if (!raw) return 'about:blank';
    if (/^(about:|https?:\/\/|file:)/i.test(raw)) return raw;
    if (/\s/.test(raw) || (!raw.includes('.') && !/^localhost(?::\d+)?(?:\/|$)/i.test(raw))) {
      return 'https://www.google.com/search?q=' + encodeURIComponent(raw);
    }
    return 'https://' + raw;
  }

  function labelForUrl(value) {
    const raw = String(value || '').trim();
    if (!raw) return 'Untitled destination';
    try {
      const url = new URL(normalizedUrl(raw));
      if (url.protocol === 'about:') return 'Blank page';
      return url.hostname.replace(/^www\./, '') || raw;
    } catch (_) { return raw.slice(0, 36); }
  }

  function markLogo() {
    return '<span class="pdb-mark" aria-hidden="true"><span class="pdb-mark-core"></span><span class="pdb-mark-orbit pdb-orbit-a"></span><span class="pdb-mark-orbit pdb-orbit-b"></span></span>';
  }

  function collectionMarkup(items, kind) {
    if (!items.length) return '<div class="pdb-deck-empty">Nothing saved here yet.</div>';
    return items.map((item, index) => `
      <button class="pdb-destination" data-url="${esc(item.url)}" data-kind="${kind}" data-index="${index}">
        <span class="pdb-destination-icon">${esc((item.label || '?').slice(0, 1).toUpperCase())}</span>
        <span class="pdb-destination-copy"><strong>${esc(item.label)}</strong><small>${esc(item.url)}</small></span>
        ${kind === 'shortcut' ? '<span class="pdb-destination-remove" data-remove="true" title="Remove from Deck">×</span>' : ''}
      </button>`).join('');
  }

  function layout() {
    root.innerHTML = `
      <main class="pdb-app" data-workdeck-shell="browser" data-focus="false" data-phase="idle" data-workdeck-density="${esc(state.density)}" data-menu="false">
        <header class="pdb-toolbar" aria-label="Workdeck Browser controls">
          <button class="pdb-brand-button" id="pdb-hud-toggle" type="button" aria-expanded="false" title="Connection details">
            ${markLogo()}<span class="pdb-dot"></span><span class="pdb-brand-status" id="pdb-hud-state">Ready</span><span class="pdb-hud-mode" id="pdb-hud-mode">auto</span>
          </button>
          <button class="pdb-icon-btn pdb-home-btn" id="pdb-home" type="button" title="Open home destination">⌂</button>
          <div class="pdb-address-shell"><span class="pdb-address-signal"></span><input class="pdb-address" id="pdb-address" aria-label="Browser address or search" placeholder="Enter a URL, hostname, or search" spellcheck="false" value="${esc(state.url)}"></div>
          <button class="pdb-btn pdb-btn-primary" id="pdb-go" type="button">Launch</button>
          <button class="pdb-icon-btn pdb-secondary-action" id="pdb-save-shortcut" type="button" title="Save destination to Launch Deck">◇+</button>
          <button class="pdb-btn pdb-btn-quiet pdb-secondary-action" id="pdb-show" type="button">Show Running</button>
          <button class="pdb-icon-btn pdb-secondary-action" id="pdb-reconnect" type="button" title="Reconnect viewer">↻</button>
          <button class="pdb-icon-btn" id="pdb-focus" type="button" title="Cinema mode">◫</button>
          <button class="pdb-icon-btn pdb-immersive-btn pdb-secondary-action" id="pdb-fullscreen" type="button" title="Immersive fullscreen">⛶</button>
          <button class="pdb-icon-btn" id="pdb-more" type="button" title="Browser options" aria-expanded="false">•••</button>

          <section class="pdb-more-menu pdb-hidden" id="pdb-more-menu" aria-label="Workdeck Browser options">
            <div class="pdb-menu-heading"><span>JUPYTER WORKDECK BROWSER</span><button class="pdb-icon-btn" id="pdb-menu-close" type="button">×</button></div>
            <div class="pdb-menu-actions">
              <button class="pdb-menu-item" id="pdb-new-tab" type="button"><span>↗</span><b>Open viewer in new tab</b></button>
              <button class="pdb-menu-item" id="pdb-sync-now" type="button"><span>◎</span><b>Sync remote display</b></button>
              <button class="pdb-menu-item" id="pdb-remote-f11" type="button"><span>F11</span><b>Remote Firefox fullscreen</b></button>
              <button class="pdb-menu-item" id="pdb-diagnostics" type="button"><span>i</span><b>Diagnostics</b></button>
              <button class="pdb-menu-item" id="pdb-restart" type="button"><span>↻</span><b>Restart Firefox</b></button>
              <button class="pdb-menu-item pdb-menu-danger" id="pdb-stop" type="button"><span>■</span><b>Stop Firefox</b></button>
            </div>
            <div class="pdb-menu-section">
              <span class="pdb-menu-label">INTERFACE STYLE</span>
              <div class="pdb-style-grid">${Shell.STYLES.map(value=>`<button type="button" data-style-option="${esc(value)}"><i></i><span>${esc(Shell.label('style',value))}</span></button>`).join('')}</div>
            </div>
            <div class="pdb-menu-section pdb-density-row">
              <span class="pdb-menu-label">APPEARANCE</span>
              <div class="pdb-segmented">${Shell.APPEARANCES.map(value=>`<button type="button" data-appearance-option="${esc(value)}">${esc(Shell.label('appearance',value))}</button>`).join('')}</div>
            </div>
            <div class="pdb-menu-section pdb-density-row">
              <span class="pdb-menu-label">DENSITY</span>
              <div class="pdb-segmented">${Shell.DENSITIES.map(value=>`<button type="button" data-density-option="${esc(value)}">${esc(Shell.label('density',value))}</button>`).join('')}</div>
            </div>
            <div class="pdb-menu-hint"><kbd>Ctrl/Cmd K</kbd> focuses the address field</div>
          </section>
        </header>

        <section class="pdb-workspace">
          <div class="pdb-viewport" id="pdb-viewport" data-fit="true">
            <div class="pdb-ambient" aria-hidden="true"><span></span><span></span><span></span></div>
            <section class="pdb-launch-deck" id="pdb-launch-deck">
              <div class="pdb-hero">
                <div class="pdb-hero-mark">${markLogo()}</div>
                <div class="pdb-kicker">JUPYTER WORKDECK BROWSER DECK</div>
                <h1>Launch a Firefox workspace beside your notebook.</h1>
                <p>Start only when you are ready. Workdeck detects local Jupyter or Open OnDemand and keeps the same browser session available across Browser views.</p>
                <div class="pdb-launch-box">
                  <input id="pdb-deck-address" aria-label="Launch destination" placeholder="URL, hostname, or search term" spellcheck="false" value="${esc(state.url)}">
                  <button class="pdb-btn pdb-btn-primary pdb-launch-button" id="pdb-start-card" type="button"><span>Launch Browser</span><i>→</i></button>
                </div>
                <div class="pdb-launch-meta"><button class="pdb-text-btn" id="pdb-check-card" type="button">Run readiness check</button><span>•</span><span id="pdb-detected-mode">Auto-detect mode</span></div>
              </div>
              <div class="pdb-deck-grid">
                <article class="pdb-deck-panel"><div class="pdb-panel-heading"><div><span class="pdb-panel-kicker">QUICK LAUNCH</span><h2>Deck shortcuts</h2></div><button class="pdb-text-btn" id="pdb-deck-add" type="button">Save current</button></div><div class="pdb-destination-list" id="pdb-shortcuts"></div></article>
                <article class="pdb-deck-panel"><div class="pdb-panel-heading"><div><span class="pdb-panel-kicker">CONTINUE</span><h2>Recent destinations</h2></div><button class="pdb-text-btn" id="pdb-clear-recents" type="button">Clear</button></div><div class="pdb-destination-list" id="pdb-recents"></div></article>
              </div>
            </section>
            <div class="pdb-stage pdb-hidden" id="pdb-stage" aria-live="polite">
              <div class="pdb-stage-orbit">${markLogo()}</div><div><span class="pdb-panel-kicker" id="pdb-stage-kicker">STARTING</span><h2 id="pdb-stage-title">Preparing Firefox</h2><p id="pdb-stage-detail">Creating a managed browser session…</p></div>
            </div>
            <div class="pdb-diagnostics pdb-hidden" id="pdb-diagnostics-panel"></div>
          </div>

          <aside class="pdb-hud-panel pdb-hidden" id="pdb-hud-panel">
            <div class="pdb-hud-heading"><span>CONNECTION HUD</span><button class="pdb-icon-btn" id="pdb-hud-close" type="button">×</button></div>
            <div class="pdb-hud-grid" id="pdb-hud-grid"></div>
          </aside>

          <nav class="pdb-lens pdb-hidden" id="pdb-lens" data-open="false" aria-label="Workdeck Lens viewport controls">
            <button class="pdb-lens-puck" id="pdb-lens-toggle" type="button" aria-expanded="false" title="Open Workdeck Lens"><span class="pdb-lens-orbit"></span><b>LENS</b></button>
            <div class="pdb-lens-panel" id="pdb-lens-panel">
              <div class="pdb-lens-modes" role="group" aria-label="Viewport mode">
                <button type="button" data-lens-mode="sync" title="Match Firefox to this window">Sync</button>
                <button type="button" data-lens-mode="fit" title="Show the whole remote display">Fit</button>
                <button type="button" data-lens-mode="fill" title="Fill the window and crop edges">Fill</button>
                <button type="button" data-lens-mode="pixel" title="Show one remote pixel per local pixel">1:1</button>
              </div>
              <div class="pdb-lens-zoom">
                <button type="button" id="pdb-zoom-out" aria-label="Zoom out">−</button>
                <button type="button" id="pdb-zoom-value" class="pdb-lens-readout" title="Reset zoom">100%</button>
                <button type="button" id="pdb-zoom-in" aria-label="Zoom in">+</button>
              </div>
              <button type="button" class="pdb-lens-action" id="pdb-lens-cinema" title="Cinema mode">◫</button>
              <button type="button" class="pdb-lens-action" id="pdb-lens-fullscreen" title="Immersive fullscreen">⛶</button>
            </div>
          </nav>
        </section>

        <footer class="pdb-statusbar" id="pdb-statusbar" title="Open connection details"><span class="pdb-status-pulse"></span><span class="pdb-status-message" id="pdb-message">Browser Deck ready</span><span class="pdb-status-chip" id="pdb-renderer">idle</span><span class="pdb-status-chip" id="pdb-size"></span></footer>

        <div class="pdb-cinema-edge pdb-hidden" id="pdb-cinema-edge"><button id="pdb-focus-exit" type="button">Exit Cinema <kbd>Esc</kbd></button><button id="pdb-cinema-lens" type="button">Lens</button><button id="pdb-cinema-f11" type="button">Remote F11</button><button id="pdb-cinema-fullscreen" type="button">Fullscreen</button></div>
      </main>`;

    bindEvents();
    renderCollections();
    applyDesign();
    applyDesign();
    updateHud();
  }

  function bindEvents() {
    const address = document.getElementById('pdb-address');
    const deckAddress = document.getElementById('pdb-deck-address');
    const syncFrom = input => {
      state.url = input.value;
      if (input !== address) address.value = input.value;
      if (input !== deckAddress) deckAddress.value = input.value;
    };
    [address, deckAddress].forEach(input => {
      input.addEventListener('input', () => syncFrom(input));
      input.addEventListener('keydown', event => {
        if (event.key === 'Enter') {
          event.preventDefault();
          go();
        }
      });
    });

    document.getElementById('pdb-go').addEventListener('click', go);
    document.getElementById('pdb-home').addEventListener('click', () => {
      setAddress(String(P.home || 'about:blank'));
      go();
    });
    document.getElementById('pdb-show').addEventListener('click', attach);
    document.getElementById('pdb-reconnect').addEventListener('click', reconnectViewer);
    document.getElementById('pdb-restart').addEventListener('click', () => {
      setMenu(false);
      restart();
    });
    document.getElementById('pdb-stop').addEventListener('click', () => {
      setMenu(false);
      stop();
    });
    document.getElementById('pdb-start-card').addEventListener('click', go);
    document.getElementById('pdb-check-card').addEventListener('click', requirements);
    document.getElementById('pdb-new-tab').addEventListener('click', () => {
      setMenu(false);
      openNewTab();
    });
    root.querySelectorAll('[data-lens-mode]').forEach(button => button.addEventListener('click', () => {
      setLensMode(button.dataset.lensMode);
      scheduleLensCollapse();
    }));
    document.getElementById('pdb-zoom-out').addEventListener('click', () => {
      zoom(-0.1);
      scheduleLensCollapse();
    });
    document.getElementById('pdb-zoom-in').addEventListener('click', () => {
      zoom(0.1);
      scheduleLensCollapse();
    });
    document.getElementById('pdb-zoom-value').addEventListener('click', () => {
      resetZoom();
      scheduleLensCollapse();
    });
    document.getElementById('pdb-sync-now').addEventListener('click', () => {
      setMenu(false);
      syncRemoteSize(true);
    });
    document.getElementById('pdb-remote-f11').addEventListener('click', () => {
      setMenu(false);
      sendRemoteFullscreen();
    });
    document.getElementById('pdb-lens-cinema').addEventListener('click', toggleCinemaMode);
    document.getElementById('pdb-lens-fullscreen').addEventListener('click', toggleImmersiveMode);
    document.getElementById('pdb-diagnostics').addEventListener('click', () => {
      setMenu(false);
      toggleDiagnostics();
    });
    document.getElementById('pdb-focus').addEventListener('click', toggleCinemaMode);
    document.getElementById('pdb-fullscreen').addEventListener('click', toggleImmersiveMode);
    document.getElementById('pdb-focus-exit').addEventListener('click', toggleCinemaMode);
    document.getElementById('pdb-cinema-lens').addEventListener('click', () => setLensOpen(true));
    document.getElementById('pdb-cinema-f11').addEventListener('click', sendRemoteFullscreen);
    document.getElementById('pdb-cinema-fullscreen').addEventListener('click', toggleImmersiveMode);
    document.getElementById('pdb-hud-toggle').addEventListener('click', toggleHud);
    document.getElementById('pdb-statusbar').addEventListener('click', toggleHud);
    document.getElementById('pdb-hud-close').addEventListener('click', () => setHud(false));
    document.getElementById('pdb-save-shortcut').addEventListener('click', saveShortcut);
    document.getElementById('pdb-deck-add').addEventListener('click', saveShortcut);
    document.getElementById('pdb-clear-recents').addEventListener('click', clearRecents);
    document.getElementById('pdb-more').addEventListener('click', event => {
      event.stopPropagation();
      setMenu(!state.menuOpen);
    });
    document.getElementById('pdb-menu-close').addEventListener('click', () => setMenu(false));
    document.getElementById('pdb-more-menu').addEventListener('click', event => event.stopPropagation());
    document.addEventListener('click', () => setMenu(false));

    root.querySelectorAll('[data-style-option]').forEach(button => { button.addEventListener('click', () => setStyle(button.dataset.styleOption)); });
    root.querySelectorAll('[data-appearance-option]').forEach(button => { button.addEventListener('click', () => setAppearance(button.dataset.appearanceOption)); });
    root.querySelectorAll('[data-density-option]').forEach(button => {
      button.addEventListener('click', () => setDensity(button.dataset.densityOption));
    });

    const lens = document.getElementById('pdb-lens');
    document.getElementById('pdb-lens-toggle').addEventListener('click', () => setLensOpen(!state.lensOpen));
    lens.addEventListener('mouseenter', cancelLensCollapse);
    lens.addEventListener('mouseleave', scheduleLensCollapse);

    window.addEventListener('keydown', event => {
      const tag = String(event.target && event.target.tagName || '').toLowerCase();
      const editing = tag === 'input' || tag === 'textarea' || (event.target && event.target.isContentEditable);
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        focusAddress();
        return;
      }
      if (!editing && (event.ctrlKey || event.metaKey)) {
        if (event.key === '0') {
          event.preventDefault();
          setLensMode('sync');
          setLensOpen(true);
          return;
        }
        if (event.key === '1') {
          event.preventDefault();
          setLensMode('pixel');
          setLensOpen(true);
          return;
        }
        if (event.key === '+' || event.key === '=') {
          event.preventDefault();
          zoom(0.1);
          setLensOpen(true);
          return;
        }
        if (event.key === '-') {
          event.preventDefault();
          zoom(-0.1);
          setLensOpen(true);
          return;
        }
      }
      if (event.key === 'Escape') {
        if (state.menuOpen) setMenu(false);
        else if (state.lensOpen) setLensOpen(false);
        else if (state.focusMode) toggleCinemaMode();
        else if (state.hudOpen) setHud(false);
      }
    });

    if (window.ResizeObserver) {
      const observer = new ResizeObserver(() => scheduleResize());
      observer.observe(document.getElementById('pdb-viewport'));
    }
    window.addEventListener('resize', scheduleResize, {passive: true});
    document.addEventListener('fullscreenchange', handleFullscreenChange);
    window.addEventListener('beforeunload', disconnectViewer);
  }

  function applyDesign() {
    const app = root.querySelector('.pdb-app');
    if (!app) return;
    Shell.apply(app, state.style, state.appearance, state.density);
    app.dataset.workdeckDensity = state.density;
    root.querySelectorAll('[data-style-option]').forEach(button => { button.dataset.active = button.dataset.styleOption === state.style ? 'true' : 'false'; });
    root.querySelectorAll('[data-appearance-option]').forEach(button => { button.dataset.active = button.dataset.appearanceOption === state.appearance ? 'true' : 'false'; });
    root.querySelectorAll('[data-density-option]').forEach(button => { button.dataset.active = button.dataset.densityOption === state.density ? 'true' : 'false'; });
    setTimeout(scheduleResize, 40);
  }

  function setStyle(value) { state.style = Shell.setStyle(value); applyDesign(); setMessage('Interface style: ' + Shell.label('style', state.style)); }
  function setAppearance(value) { state.appearance = Shell.setAppearance(value); applyDesign(); setMessage('Appearance: ' + Shell.label('appearance', state.appearance)); }
  function setDensity(value) { state.density = Shell.setDensity(value); applyDesign(); setMessage('Interface density: ' + Shell.label('density', state.density)); }

  function setMenu(open) {
    state.menuOpen = !!open;
    const menu = document.getElementById('pdb-more-menu');
    const button = document.getElementById('pdb-more');
    root.querySelector('.pdb-app').dataset.menu = state.menuOpen ? 'true' : 'false';
    menu.classList.toggle('pdb-hidden', !state.menuOpen);
    button.setAttribute('aria-expanded', state.menuOpen ? 'true' : 'false');
  }

  function cancelLensCollapse() {
    if (state.lensTimer) {
      clearTimeout(state.lensTimer);
      state.lensTimer = null;
    }
  }

  function scheduleLensCollapse() {
    cancelLensCollapse();
    if (!state.lensOpen) return;
    state.lensTimer = setTimeout(() => setLensOpen(false), state.focusMode ? 1400 : 2600);
  }

  function setLensOpen(open) {
    state.lensOpen = !!open;
    const lens = document.getElementById('pdb-lens');
    const toggle = document.getElementById('pdb-lens-toggle');
    lens.dataset.open = state.lensOpen ? 'true' : 'false';
    toggle.setAttribute('aria-expanded', state.lensOpen ? 'true' : 'false');
    if (state.lensOpen) scheduleLensCollapse();
    else cancelLensCollapse();
  }

  function setAddress(value) {
    state.url = String(value || '');
    const address = document.getElementById('pdb-address');
    const deckAddress = document.getElementById('pdb-deck-address');
    if (address) address.value = state.url;
    if (deckAddress) deckAddress.value = state.url;
  }

  function viewportSize() {
    const viewport = document.getElementById('pdb-viewport');
    if (ViewerGeometry) return ViewerGeometry.viewportSize(viewport);
    const rect = viewport.getBoundingClientRect();
    const rawWidth = Math.max(320, Math.floor(rect.width));
    const rawHeight = Math.max(220, Math.floor(rect.height));
    return {
      width: Math.max(320, rawWidth - (rawWidth % 4)),
      height: Math.max(220, rawHeight - (rawHeight % 2)),
    };
  }

  function phaseCopy(phase) {
    const map = {
      checking: ['CHECKING', 'Inspecting browser requirements', 'Verifying Firefox, display, VNC, and noVNC components…'],
      starting: ['STARTING', 'Preparing Firefox', 'Creating the virtual display and managed browser session…'],
      attaching: ['RESUMING', 'Opening the running session', 'Attaching this Browser view to the managed Firefox process…'],
      navigating: ['NAVIGATING', 'Opening destination', 'Sending the new address to Firefox…'],
      restarting: ['RESTARTING', 'Rebuilding the browser session', 'Stopping and starting managed Firefox…'],
      stopping: ['STOPPING', 'Closing Firefox', 'Releasing the managed browser processes…'],
      connecting: ['CONNECTING', 'Linking the viewer', 'Connecting Workdeck noVNC to the managed Firefox display…'],
      reconnecting: ['RECONNECTING', 'Restoring the viewer', 'Keeping Firefox alive while the noVNC connection is rebuilt…'],
    };
    return map[phase] || ['WORKING', 'Workdeck Browser is working', 'Please wait…'];
  }

  function setBusy(value, phase, message) {
    state.busy = !!value;
    state.phase = value ? String(phase || 'working') : (state.api && state.api.running ? 'running' : 'idle');
    root.querySelector('.pdb-app').dataset.phase = state.phase;
    if (message) setMessage(message);
    ['pdb-go','pdb-show','pdb-reconnect','pdb-restart','pdb-stop','pdb-start-card'].forEach(id => {
      const element = document.getElementById(id);
      if (element) element.disabled = state.busy;
    });
    if (value) showStage(state.phase);
    else hideStage();
    updateButtons();
    updateHud();
  }

  function showStage(phase) {
    const copy = phaseCopy(phase);
    document.getElementById('pdb-stage-kicker').textContent = copy[0];
    document.getElementById('pdb-stage-title').textContent = copy[1];
    document.getElementById('pdb-stage-detail').textContent = copy[2];
    document.getElementById('pdb-stage').classList.remove('pdb-hidden');
  }

  function hideStage() {
    document.getElementById('pdb-stage').classList.add('pdb-hidden');
  }

  function setMessage(message, error = false) {
    const element = document.getElementById('pdb-message');
    element.textContent = String(message || '');
    element.classList.toggle('pdb-error-text', !!error);
  }

  function titleState(value) {
    const name = String(value || 'stopped');
    return name.charAt(0).toUpperCase() + name.slice(1);
  }

  function setApiState(data) {
    state.api = data;
    if (data.url && !state.pendingInitialUrl) setAddress(data.url);
    const running = !!data.running;
    const displayState = state.busy ? state.phase : String(data.state || 'stopped');
    document.getElementById('pdb-hud-toggle').dataset.state = displayState;
    document.getElementById('pdb-hud-state').textContent = state.busy ? titleState(state.phase) : (running ? 'Connected' : titleState(data.state));
    document.getElementById('pdb-hud-mode').textContent = String(data.mode || state.mode || 'auto');
    document.getElementById('pdb-detected-mode').textContent = (data.mode && data.mode !== 'unknown' ? data.mode : state.mode) + ' mode';
    document.getElementById('pdb-size').textContent = data.width && data.height ? `${data.width}×${data.height}` : '';
    document.getElementById('pdb-renderer').textContent = running && data.viewer ? String(data.viewer.renderer || 'viewer') : 'idle';
    setMessage(data.message || (running ? 'Firefox session ready' : 'Browser Deck ready'), data.state === 'error');
    updateButtons();
    renderViewer();
    scheduleLens();
    updateDiagnostics();
    updateHud();
  }

  function updateButtons() {
    const running = !!(state.api && state.api.running);
    document.getElementById('pdb-show').disabled = state.busy || !running;
    document.getElementById('pdb-reconnect').disabled = state.busy || !running;
    document.getElementById('pdb-restart').disabled = state.busy || !running;
    document.getElementById('pdb-stop').disabled = state.busy || !running;
    document.getElementById('pdb-new-tab').disabled = !running;
    document.getElementById('pdb-sync-now').disabled = state.busy || !running;
    document.getElementById('pdb-remote-f11').disabled = state.busy || !state.rfb;
    document.getElementById('pdb-go').textContent = running ? 'Go' : 'Launch';
  }

  async function call(action, payload, phase, progress) {
    setBusy(true, phase, progress);
    try {
      const data = await api(action, payload);
      setBusy(false);
      setApiState(data);
      if (data && data.running && data.url) addRecent(data.url);
      return data;
    } catch (error) {
      setBusy(false);
      if (error && error.data) setApiState(error.data);
      showOperationError(action, error && error.message ? error.message : String(error), error && error.data);
      return null;
    }
  }

  async function refresh() {
    try {
      const data = await api('status');
      setApiState(data);
      if (data.running && state.pendingInitialUrl && !state.autoStartConsumed) {
        const target = normalizedUrl(state.pendingInitialUrl);
        setAddress(target);
        const navigated = inPlaceNavigationUnavailable()
          ? explainUnavailableNavigation()
          : await call('navigate', {url: target, reuse: state.reuse}, 'navigating', 'Opening requested destination…');
        if (navigated && navigated.running) {
          state.autoStartConsumed = true;
          state.pendingInitialUrl = '';
        }
      } else if (!data.running && P.autoStart && !state.autoStartConsumed) {
        const started = await start();
        if (started && started.running) {
          state.autoStartConsumed = true;
          state.pendingInitialUrl = '';
        }
      }
    } catch (error) {
      showError(error && error.message ? error.message : String(error));
    }
  }

  async function start() {
    const size = viewportSize();
    return call('start', {url: normalizedUrl(state.url), mode: state.mode, width: size.width, height: size.height}, 'starting', 'Starting Firefox…');
  }

  function inPlaceNavigationUnavailable() {
    return Boolean(state.api?.running && state.reuse === 'navigate' && !state.api?.capabilities?.in_place_navigate);
  }

  function explainUnavailableNavigation() {
    const message = 'In-place Firefox navigation is unavailable on this host because Workdeck cannot focus and type into the managed X11 window. Use reuse="auto" for automatic controlled restart, or reuse="restart" to replace Firefox immediately.';
    showOperationError('navigate', message, Object.assign({}, state.api || {}, {running: true}));
    return null;
  }

  async function go() {
    const address = document.getElementById('pdb-address');
    setAddress(normalizedUrl(address.value));
    if (inPlaceNavigationUnavailable()) return explainUnavailableNavigation();
    if (state.api && state.api.running) return call('navigate', {url: state.url, reuse: state.reuse}, 'navigating', 'Opening destination…');
    return start();
  }

  async function attach() { return call('attach', {}, 'attaching', 'Showing the running Firefox session…'); }

  async function restart() {
    const size = viewportSize();
    return call('restart', {url: normalizedUrl(state.url), mode: state.mode, width: size.width, height: size.height}, 'restarting', 'Restarting Firefox…');
  }

  async function stop() { return call('stop', {}, 'stopping', 'Stopping Firefox…'); }

  async function requirements() {
    setBusy(true, 'checking', 'Checking browser requirements…');
    try {
      const response = await fetch(apiUrl('check') + '?mode=' + encodeURIComponent(state.mode), {method:'GET', credentials:'same-origin', cache:'no-store', headers:{Accept:'application/json'}});
      const result = await response.json();
      if (!response.ok) throw new Error(result.message || 'Browser requirement check failed');
      setBusy(false);
      state.diagnosticsOpen = true;
      document.getElementById('pdb-diagnostics-panel').classList.remove('pdb-hidden');
      document.getElementById('pdb-diagnostics-panel').textContent = JSON.stringify(result, null, 2);
      setMessage(result.message || 'Requirement check complete', !result.ok);
    } catch (error) {
      setBusy(false);
      showError(error.message || String(error));
    }
  }

  function disconnectViewer() {
    state.mountToken += 1;
    const rfb = state.rfb;
    state.rfb = null;
    if (state.canvasObserver) {
      try { state.canvasObserver.disconnect(); } catch (_) {}
      state.canvasObserver = null;
    }
    clearTimeout(state.lensTimer);
    clearTimeout(state.lensApplyTimer);
    state.resizeRetryTimers.forEach(clearTimeout);
    state.resizeRetryTimers = [];
    state.lensTimer = null;
    state.lensApplyTimer = null;
    try { if (rfb && typeof rfb.disconnect === 'function') rfb.disconnect(); } catch (_) {}
  }

  function clearViewport() {
    disconnectViewer();
    const viewport = document.getElementById('pdb-viewport');
    viewport.querySelectorAll('.pdb-view-wrap,.pdb-error').forEach(node => node.remove());
  }

  function renderViewer() {
    const viewport = document.getElementById('pdb-viewport');
    const deck = document.getElementById('pdb-launch-deck');
    const data = state.api;
    if (!data || !data.running || !data.viewer || data.viewer.renderer === 'none') {
      clearViewport();
      deck.classList.remove('pdb-hidden');
      document.getElementById('pdb-lens').classList.add('pdb-hidden');
      setLensOpen(false);
      hideStage();
      return;
    }
    deck.classList.add('pdb-hidden');
    document.getElementById('pdb-lens').classList.remove('pdb-hidden');
    viewport.querySelectorAll('.pdb-error').forEach(node => node.remove());
    const renderer = data.viewer.renderer;
    const existing = viewport.querySelector('.pdb-view-wrap');
    if (existing && existing.dataset.renderer === renderer && existing.dataset.browserId === String(data.browser_id || '')) return;
    clearViewport();
    const wrap = document.createElement('div');
    wrap.className = 'pdb-view-wrap';
    wrap.dataset.renderer = renderer;
    wrap.dataset.browserId = String(data.browser_id || '');
    viewport.insertBefore(wrap, document.getElementById('pdb-stage'));
    if (renderer === 'iframe') mountLocalIframe(wrap, data.viewer.standalone_url);
    else if (renderer === 'direct-novnc') mountDirectNoVnc(wrap);
    else showError('Unsupported browser renderer: ' + renderer);
  }

  function mountLocalIframe(host, source) {
    showStage('connecting');
    const frame = document.createElement('iframe');
    frame.className = 'pdb-local-frame';
    frame.title = 'Workdeck managed Firefox browser';
    frame.allow = 'fullscreen; clipboard-read; clipboard-write; autoplay; encrypted-media; picture-in-picture';
    frame.allowFullscreen = true;
    frame.addEventListener('load', () => {
      state.connectedAt = Date.now();
      hideStage();
      setMessage('Firefox viewer connected');
      applyLens();
      scheduleResize();
      updateHud();
    }, {once: true});
    frame.addEventListener('error', () => showError('The local noVNC viewer could not be loaded.'), {once: true});
    frame.src = String(source || 'about:blank');
    host.appendChild(frame);
  }

  async function mountDirectNoVnc(host) {
    const token = ++state.mountToken;
    const screen = document.createElement('div');
    screen.className = 'pdb-screen';
    screen.tabIndex = 0;
    host.appendChild(screen);
    const assetUrl = resolvePath(workdeckBase() + '/browser_proxy/core/rfb.js');
    const socketUrl = wsPath(workdeckBase() + '/browser_ws');
    showStage('connecting');
    setMessage('Loading the Workdeck noVNC renderer…');
    try {
      const module = await import(assetUrl);
      if (token !== state.mountToken || !host.isConnected) return;
      const RFB = module.default || module.RFB || module;
      if (typeof RFB !== 'function') throw new Error('noVNC RFB module did not export a constructor');
      setMessage('Connecting to Firefox…');
      const rfb = new RFB(screen, socketUrl);
      rfb.scaleViewport = false;
      rfb.clipViewport = false;
      rfb.resizeSession = false;
      rfb.viewOnly = false;
      if (!ViewerGeometry?.bindInput?.(rfb)) {
        rfb.disconnect();
        throw new Error('Unsupported noVNC input mapping. Check the installed noVNC version.');
      }
      state.rfb = rfb;
      rfb.addEventListener('connect', () => {
        state.connectedAt = Date.now();
        hideStage();
        setMessage('Firefox connected through Workdeck');
        watchViewerSurface(screen);
        applyLens();
        updateButtons();
        updateHud();
        scheduleStartupResizes();
      });
      rfb.addEventListener('disconnect', event => {
        if (token !== state.mountToken) return;
        const clean = !!(event && event.detail && event.detail.clean);
        updateButtons();
        showError('Browser viewer disconnected ' + (clean ? 'cleanly' : 'unexpectedly') + '. Firefox may still be running.');
      });
      rfb.addEventListener('credentialsrequired', () => showError('VNC credentials were requested unexpectedly.'));
    } catch (error) {
      if (token === state.mountToken) showError(error && error.message ? error.message : String(error));
    }
  }

  function reconnectViewer() {
    if (!state.api || !state.api.running) return;
    setBusy(true, 'reconnecting', 'Reconnecting the viewer…');
    clearViewport();
    setBusy(false);
    renderViewer();
  }

  function showOperationError(action, message, data) {
    if (action !== 'navigate' || !(data && data.running)) {
      showError(message);
      return;
    }
    hideStage();
    const viewport = document.getElementById('pdb-viewport');
    viewport.querySelectorAll('.pdb-error').forEach(node => node.remove());
    const box = document.createElement('div');
    box.className = 'pdb-error';
    const canRetryInPlace = Boolean(data?.capabilities?.in_place_navigate);
    box.innerHTML = `<div class="pdb-recovery-card"><span class="pdb-panel-kicker">NAVIGATION RECOVERY</span><h2>${canRetryInPlace ? 'Browser navigation failed' : 'In-place navigation unavailable'}</h2><p>${esc(message)}</p><div class="pdb-card-actions">${canRetryInPlace ? '<button class="pdb-btn pdb-btn-primary" data-act="retry-navigation">Retry navigation</button>' : ''}<button class="pdb-btn pdb-btn-primary" data-act="restart">Restart Firefox at this URL</button><button class="pdb-btn pdb-btn-quiet" data-act="reconnect">Reconnect viewer</button><button class="pdb-btn pdb-btn-quiet" data-act="diagnostics">Diagnostics</button></div><small>The managed Firefox session remains running. The restart action opens the requested URL without requiring X11 focus automation.</small></div>`;
    viewport.appendChild(box);
    box.querySelector('[data-act="retry-navigation"]')?.addEventListener('click', go);
    box.querySelector('[data-act="restart"]').addEventListener('click', restart);
    box.querySelector('[data-act="reconnect"]').addEventListener('click', reconnectViewer);
    box.querySelector('[data-act="diagnostics"]').addEventListener('click', toggleDiagnostics);
    setMessage(message, true);
    document.getElementById('pdb-hud-toggle').dataset.state = 'error';
    document.getElementById('pdb-hud-state').textContent = 'Navigation failed';
    updateHud();
  }

  function showError(message) {
    hideStage();
    const viewport = document.getElementById('pdb-viewport');
    viewport.querySelectorAll('.pdb-error').forEach(node => node.remove());
    const box = document.createElement('div');
    box.className = 'pdb-error';
    box.innerHTML = `<div class="pdb-recovery-card"><span class="pdb-panel-kicker">RECOVERY MODE</span><h2>Browser connection failed</h2><p>${esc(message)}</p><div class="pdb-card-actions"><button class="pdb-btn pdb-btn-primary" data-act="retry">Reconnect viewer</button><button class="pdb-btn pdb-btn-quiet" data-act="new-tab">Open in New Tab</button><button class="pdb-btn pdb-btn-quiet" data-act="restart">Restart Firefox</button><button class="pdb-btn pdb-btn-quiet" data-act="diagnostics">Diagnostics</button></div><small>Workdeck does not hide connection failures behind a blank pane.</small></div>`;
    viewport.appendChild(box);
    box.querySelector('[data-act="retry"]').addEventListener('click', reconnectViewer);
    box.querySelector('[data-act="new-tab"]').addEventListener('click', openNewTab);
    box.querySelector('[data-act="restart"]').addEventListener('click', restart);
    box.querySelector('[data-act="diagnostics"]').addEventListener('click', toggleDiagnostics);
    setMessage(message, true);
    document.getElementById('pdb-hud-toggle').dataset.state = 'error';
    document.getElementById('pdb-hud-state').textContent = 'Attention';
    updateHud();
  }

  function openNewTab() {
    if (!state.api || !state.api.running) return;
    let target = String(state.api.viewer && state.api.viewer.standalone_url || '');
    if (state.api.mode === 'jupyter') target = workdeckBase() + '/browser_client';
    if (target) window.open(resolvePath(target), '_blank', 'noopener,noreferrer');
  }

  function viewerSurface() {
    const wrap = document.querySelector('.pdb-view-wrap');
    if (!wrap) return null;
    return wrap.querySelector('canvas') || wrap.querySelector('.pdb-local-frame');
  }

  function remoteDimensions(surface) {
    if (surface && surface.tagName === 'CANVAS' && surface.width && surface.height) {
      return {width: Number(surface.width), height: Number(surface.height)};
    }
    return {
      width: Math.max(320, Number(state.api && state.api.width || 1280)),
      height: Math.max(220, Number(state.api && state.api.height || 800)),
    };
  }

  function scheduleLens() {
    clearTimeout(state.lensApplyTimer);
    state.lensApplyTimer = setTimeout(applyLens, 30);
  }

  function applyLens() {
    const viewport = document.getElementById('pdb-viewport');
    const wrap = viewport && viewport.querySelector('.pdb-view-wrap');
    const surface = viewerSurface();
    const lens = document.getElementById('pdb-lens');
    if (!viewport || !wrap || !surface) return;

    const hostRect = wrap.getBoundingClientRect();
    const remote = remoteDimensions(surface);
    if (!hostRect.width || !hostRect.height || !remote.width || !remote.height) return;
    const geometry = ViewerGeometry ? ViewerGeometry.applySurface(surface, wrap, {
      mode: state.lensMode,
      zoom: state.zoom,
      fallback: remote,
      syncFill: true,
      resizeInFlight: state.resizeInFlight,
    }) : null;
    const fitScale = geometry ? geometry.fitScale : Math.min(hostRect.width / remote.width, hostRect.height / remote.height);
    const fillScale = geometry ? geometry.fillScale : Math.max(hostRect.width / remote.width, hostRect.height / remote.height);
    const aspectDelta = geometry ? geometry.aspectDelta : Math.abs((hostRect.width / hostRect.height) - (remote.width / remote.height));
    let scale = geometry ? geometry.scale : fitScale;
    if (!geometry) {
      if (state.lensMode === 'fill') scale = fillScale;
      else if (state.lensMode === 'pixel') scale = 1;
      else if (state.lensMode === 'zoom') scale = fitScale * state.zoom;
      else if (state.lensMode === 'sync') scale = aspectDelta > 0.03 && !state.resizeInFlight ? fillScale : fitScale;
      surface.style.setProperty('position', 'absolute', 'important');
      surface.style.setProperty('left', '50%', 'important');
      surface.style.setProperty('top', '50%', 'important');
      surface.style.setProperty('width', remote.width + 'px', 'important');
      surface.style.setProperty('height', remote.height + 'px', 'important');
      surface.style.setProperty('max-width', 'none', 'important');
      surface.style.setProperty('max-height', 'none', 'important');
      surface.style.setProperty('transform-origin', 'center center', 'important');
      surface.style.setProperty('transform', `translate(-50%, -50%) scale(${Math.max(0.05, scale)})`, 'important');
    }

    viewport.dataset.lensMode = state.lensMode;
    state.fit = state.lensMode === 'sync' || state.lensMode === 'fit';
    const shownZoom = state.lensMode === 'pixel' ? 1 : (state.lensMode === 'zoom' ? state.zoom : (scale / Math.max(fitScale, 0.0001)));
    document.getElementById('pdb-zoom-value').textContent = Math.round(shownZoom * 100) + '%';
    root.querySelectorAll('[data-lens-mode]').forEach(button => {
      button.dataset.active = button.dataset.lensMode === state.lensMode ? 'true' : 'false';
    });
    if (lens) lens.dataset.mode = state.lensMode;
    updateDiagnostics();
  }

  function watchViewerSurface(screen) {
    if (state.canvasObserver) {
      try { state.canvasObserver.disconnect(); } catch (_) {}
    }
    state.canvasObserver = new MutationObserver(() => scheduleLens());
    state.canvasObserver.observe(screen, {childList: true, subtree: true, attributes: true, attributeFilter: ['width', 'height']});
    let attempts = 0;
    const wait = () => {
      if (!screen.isConnected || attempts++ > 30) return;
      if (screen.querySelector('canvas')) applyLens();
      else setTimeout(wait, 100);
    };
    wait();
  }

  function setLensMode(mode) {
    const allowed = new Set(['sync', 'fit', 'fill', 'pixel', 'zoom']);
    state.lensMode = allowed.has(mode) ? mode : 'sync';
    savePreference(LENS_KEY, state.lensMode);
    if (state.lensMode !== 'zoom') state.zoom = 1;
    applyLens();
    if (state.lensMode === 'sync') syncRemoteSize(true);
    setMessage(`Workdeck Lens: ${state.lensMode === 'pixel' ? '1:1' : state.lensMode}`);
  }

  function zoom(delta) {
    state.lensMode = 'zoom';
    state.zoom = Math.max(0.5, Math.min(2.5, Math.round((state.zoom + delta) * 10) / 10));
    applyLens();
  }

  function resetZoom() {
    state.zoom = 1;
    setLensMode('sync');
  }

  async function syncRemoteSize(force = false) {
    if (!state.api || !state.api.running || state.resizeInFlight) return;
    if (!force && state.lensMode !== 'sync') return;
    const size = viewportSize();
    const key = `${size.width}x${size.height}`;
    if (!force && key === state.lastResizeKey) {
      scheduleLens();
      return;
    }
    state.lastResizeKey = key;
    state.resizeInFlight = true;
    document.getElementById('pdb-lens').dataset.syncing = 'true';
    try {
      const data = await api('resize', size);
      if (state.api) {
        state.api.width = data.width || size.width;
        state.api.height = data.height || size.height;
        state.api.remote_resized = data.remote_resized;
        state.api.diagnostics = data.diagnostics || state.api.diagnostics;
        state.api.message = data.message || state.api.message;
        document.getElementById('pdb-size').textContent = `${state.api.width}×${state.api.height}`;
        updateHud();
      }
    } catch (error) {
      setMessage('Remote display resize was unavailable; Workdeck Lens is fitting the current display.', true);
    } finally {
      state.resizeInFlight = false;
      document.getElementById('pdb-lens').dataset.syncing = 'false';
      setTimeout(applyLens, 90);
    }
  }

  function scheduleStartupResizes() {
    state.resizeRetryTimers.forEach(clearTimeout);
    state.resizeRetryTimers = [0, 350, 1000, 2500].map(delay => setTimeout(() => syncRemoteSize(true), delay));
  }

  function scheduleResize() {
    if (!state.api || !state.api.running) return;
    scheduleLens();
    clearTimeout(state.resizeTimer);
    state.resizeTimer = setTimeout(() => syncRemoteSize(false), 260);
  }

  function setCinemaMode(value) {
    state.focusMode = !!value;
    root.querySelector('.pdb-app').dataset.focus = state.focusMode ? 'true' : 'false';
    document.getElementById('pdb-focus').dataset.active = state.focusMode ? 'true' : 'false';
    document.getElementById('pdb-cinema-edge').classList.toggle('pdb-hidden', !state.focusMode);
    document.getElementById('pdb-lens-cinema').dataset.active = state.focusMode ? 'true' : 'false';
    setMenu(false);
    setHud(false);
    setLensOpen(false);
    setTimeout(() => { scheduleResize(); applyLens(); }, 80);
  }

  function toggleCinemaMode() {
    setCinemaMode(!state.focusMode);
  }

  async function toggleImmersiveMode() {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
        return;
      }
      state.fullscreenOwned = true;
      setCinemaMode(true);
      const target = document.documentElement;
      if (!target.requestFullscreen) throw new Error('Fullscreen is not available in this notebook frontend.');
      try {
        await target.requestFullscreen({navigationUI: 'hide'});
      } catch (error) {
        if (error && error.name === 'TypeError') await target.requestFullscreen();
        else throw error;
      }
    } catch (error) {
      state.fullscreenOwned = false;
      setMessage(error && error.message ? error.message : 'Fullscreen could not be entered.', true);
    }
  }

  function handleFullscreenChange() {
    state.fullscreenMode = !!document.fullscreenElement;
    root.querySelector('.pdb-app').dataset.fullscreen = state.fullscreenMode ? 'true' : 'false';
    document.getElementById('pdb-fullscreen').dataset.active = state.fullscreenMode ? 'true' : 'false';
    document.getElementById('pdb-lens-fullscreen').dataset.active = state.fullscreenMode ? 'true' : 'false';
    if (!state.fullscreenMode && state.fullscreenOwned) {
      state.fullscreenOwned = false;
      setCinemaMode(false);
    }
    setTimeout(scheduleResize, 80);
  }

  function sendRemoteFullscreen() {
    if (state.rfb && typeof state.rfb.sendKey === 'function') {
      state.rfb.sendKey(0xffc8, 'F11');
      setMessage('Sent F11 to remote Firefox');
      return;
    }
    setMessage('Remote F11 is available in the direct Workdeck viewer. Use Firefox controls in local mode.', true);
  }

  function setHud(open) {
    state.hudOpen = !!open;
    document.getElementById('pdb-hud-panel').classList.toggle('pdb-hidden', !state.hudOpen);
    document.getElementById('pdb-hud-toggle').setAttribute('aria-expanded', state.hudOpen ? 'true' : 'false');
    if (state.hudOpen) updateHud();
  }

  function toggleHud() { setHud(!state.hudOpen); }

  function updateHud() {
    const data = state.api || {};
    const renderer = data.viewer && data.viewer.renderer ? data.viewer.renderer : 'none';
    const elapsed = state.connectedAt ? Math.max(0, Math.round((Date.now() - state.connectedAt) / 1000)) : 0;
    const rows = [
      ['Session', data.running ? 'Running' : 'Stopped'],
      ['Mode', data.mode || state.mode || 'auto'],
      ['Viewer', renderer],
      ['Lens', state.lensMode === 'pixel' ? '1:1' : state.lensMode],
      ['Viewport', data.width && data.height ? `${data.width} × ${data.height}` : 'Not connected'],
      ['Connection', state.connectedAt ? `${elapsed}s active` : (state.busy ? titleState(state.phase) : 'Idle')],
      ['Browser ID', data.browser_id ? String(data.browser_id).slice(0, 12) : '—'],
    ];
    const grid = document.getElementById('pdb-hud-grid');
    if (grid) grid.innerHTML = rows.map(row => `<div><span>${esc(row[0])}</span><strong>${esc(row[1])}</strong></div>`).join('');
  }

  function toggleDiagnostics() {
    state.diagnosticsOpen = !state.diagnosticsOpen;
    document.getElementById('pdb-diagnostics-panel').classList.toggle('pdb-hidden', !state.diagnosticsOpen);
    updateDiagnostics();
  }

  function updateDiagnostics() {
    const panel = document.getElementById('pdb-diagnostics-panel');
    if (!panel || !state.diagnosticsOpen) return;
    const safeState=state.api?JSON.parse(JSON.stringify(state.api)):null;panel.textContent = JSON.stringify({version: P.version, workdeckBase: workdeckBase(), apiUrl: apiUrl('status'), pendingInitialUrl: state.pendingInitialUrl, ui: {phase: state.phase, lensMode: state.lensMode, fit: state.fit, zoom: state.zoom, cinemaMode: state.focusMode, fullscreenMode: state.fullscreenMode}, state: safeState}, null, 2);
  }

  function addRecent(url) {
    const value = String(url || '').trim();
    if (!value || value === 'about:blank') return;
    state.recents = [{url: value, label: labelForUrl(value)}, ...state.recents.filter(item => item.url !== value)].slice(0, MAX_RECENTS);
    saveCollection(RECENTS_KEY, state.recents);
    renderCollections();
  }

  function saveShortcut() {
    const value = normalizedUrl(state.url || document.getElementById('pdb-address').value);
    if (!value || value === 'about:blank') {
      setMessage('Enter a destination before saving it to the Deck.', true);
      return;
    }
    state.shortcuts = [{url: value, label: labelForUrl(value)}, ...state.shortcuts.filter(item => item.url !== value)].slice(0, MAX_SHORTCUTS);
    saveCollection(SHORTCUTS_KEY, state.shortcuts);
    renderCollections();
    setMessage('Saved to the Launch Deck');
  }

  function clearRecents() {
    state.recents = [];
    saveCollection(RECENTS_KEY, state.recents);
    renderCollections();
    setMessage('Recent destinations cleared');
  }

  function removeShortcut(index) {
    state.shortcuts.splice(index, 1);
    saveCollection(SHORTCUTS_KEY, state.shortcuts);
    renderCollections();
  }

  function renderCollections() {
    const shortcuts = document.getElementById('pdb-shortcuts');
    const recents = document.getElementById('pdb-recents');
    if (!shortcuts || !recents) return;
    shortcuts.innerHTML = collectionMarkup(state.shortcuts, 'shortcut');
    recents.innerHTML = collectionMarkup(state.recents, 'recent');
    root.querySelectorAll('.pdb-destination').forEach(button => {
      button.addEventListener('click', event => {
        const remove = event.target.closest('[data-remove="true"]');
        if (remove) { event.preventDefault(); event.stopPropagation(); removeShortcut(Number(button.dataset.index)); return; }
        setAddress(button.dataset.url || '');
        go();
      });
    });
  }

  function focusAddress() {
    setMenu(false);
    const address = document.getElementById(state.api && state.api.running ? 'pdb-address' : 'pdb-deck-address');
    address.focus();
    address.select();
  }

  Shell.subscribe(change => {
    if (change.name === 'style') state.style = Shell.normalizeStyle(change.value);
    if (change.name === 'appearance') state.appearance = Shell.normalizeAppearance(change.value);
    if (change.name === 'density') state.density = Shell.normalizeDensity(change.value);
    if (['style','appearance','density','system-appearance'].includes(change.name)) { applyDesign(); scheduleLens(); }
  });

  layout();
  applyDesign();
  applyLens();
  refresh();
})();
