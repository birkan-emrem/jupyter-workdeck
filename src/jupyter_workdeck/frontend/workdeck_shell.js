(() => {
  'use strict';

  function readManifest() {
    if (globalThis.WORKDECK_DESIGN_MANIFEST) return globalThis.WORKDECK_DESIGN_MANIFEST;
    const node = typeof document !== 'undefined' ? document.getElementById('workdeck-design-manifest') : null;
    if (!node) throw new Error('Jupyter Workdeck design manifest is missing');
    return JSON.parse(node.textContent);
  }

  const MANIFEST = Object.freeze(readManifest());
  const STYLES = Object.freeze(MANIFEST.styles.map(item => item.id));
  const STYLE_LABELS = Object.freeze(Object.fromEntries(MANIFEST.styles.map(item => [item.id, item.label])));
  const APPEARANCES = Object.freeze(MANIFEST.appearances.map(item => item.id));
  const APPEARANCE_LABELS = Object.freeze(Object.fromEntries(MANIFEST.appearances.map(item => [item.id, item.label])));
  const DENSITIES = Object.freeze(MANIFEST.densities.map(item => item.id));
  const DENSITY_LABELS = Object.freeze(Object.fromEntries(MANIFEST.densities.map(item => [item.id, item.label])));
  const KEYS = Object.freeze({...MANIFEST.preference_keys});
  const CHANNEL_NAME = MANIFEST.channel;

  let channel = null;
  try { if (typeof BroadcastChannel !== 'undefined') channel = new BroadcastChannel(CHANNEL_NAME); } catch (_) {}

  function storage() { try { return window.localStorage; } catch (_) { return null; } }
  function normalize(value, values, fallback) {
    const raw = String(value || '').trim().toLowerCase();
    return values.includes(raw) ? raw : fallback;
  }
  function normalizeStyle(value, fallback = MANIFEST.default_style) { return normalize(value, STYLES, fallback); }
  function normalizeAppearance(value, fallback = MANIFEST.default_appearance) { return normalize(value, APPEARANCES, fallback); }
  function normalizeDensity(value, fallback = MANIFEST.default_density) { return normalize(value, DENSITIES, fallback); }
  function read(key, fallback) {
    const store = storage();
    if (!store) return fallback;
    try { return store.getItem(key) ?? fallback; } catch (_) { return fallback; }
  }
  function resolveStyle(requested = 'auto') {
    const raw = String(requested || 'auto').trim().toLowerCase();
    return raw === 'auto' ? normalizeStyle(read(KEYS.style, MANIFEST.default_style)) : normalizeStyle(raw);
  }
  function resolveAppearance(requested = 'auto') {
    const raw = String(requested || 'auto').trim().toLowerCase();
    return raw === 'auto' ? normalizeAppearance(read(KEYS.appearance, MANIFEST.default_appearance)) : normalizeAppearance(raw);
  }
  function resolveDensity(requested = 'auto') {
    const raw = String(requested || 'auto').trim().toLowerCase();
    return raw === 'auto' ? normalizeDensity(read(KEYS.density, MANIFEST.default_density)) : normalizeDensity(raw);
  }
  function effectiveAppearance(value) {
    const selected = normalizeAppearance(value);
    if (selected !== 'system') return selected;
    try { return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; } catch (_) { return 'light'; }
  }
  function emit(name, value) {
    const detail = {name, value};
    try { window.dispatchEvent(new CustomEvent('jupyter-workdeck:ui-preference', {detail})); } catch (_) {}
    try { if (channel) channel.postMessage(detail); } catch (_) {}
    try { if (window.parent && window.parent !== window) window.parent.postMessage({type:'jupyter-workdeck-ui-preference', detail}, '*'); } catch (_) {}
  }
  function write(name, value) {
    const store = storage();
    try { if (store) store.setItem(KEYS[name], String(value)); } catch (_) {}
    emit(name, value);
    return value;
  }
  function setStyle(value) { return write('style', normalizeStyle(value)); }
  function setAppearance(value) { return write('appearance', normalizeAppearance(value)); }
  function setDensity(value) { return write('density', normalizeDensity(value)); }
  function setMotion(value) { return write('motion', String(value).toLowerCase() === 'reduced' ? 'reduced' : 'full'); }
  function apply(element, style, appearance, density) {
    if (!element) return null;
    const resolvedStyle = normalizeStyle(style || resolveStyle());
    const selectedAppearance = normalizeAppearance(appearance || resolveAppearance());
    const resolvedDensity = normalizeDensity(density || resolveDensity());
    const actualAppearance = effectiveAppearance(selectedAppearance);
    element.dataset.workdeckShell = element.dataset.workdeckShell || 'app';
    element.dataset.workdeckStyle = resolvedStyle;
    element.dataset.workdeckAppearance = actualAppearance;
    element.dataset.workdeckAppearancePreference = selectedAppearance;
    element.dataset.workdeckDensity = resolvedDensity;
    return {style: resolvedStyle, appearance: selectedAppearance, effectiveAppearance: actualAppearance, density: resolvedDensity};
  }
  function subscribe(callback) {
    if (typeof callback !== 'function') return () => {};
    const onStorage = event => {
      for (const name of ['style','appearance','density','motion']) {
        if (event.key === KEYS[name]) callback({name, value:event.newValue});
      }
    };
    const onCustom = event => callback(event.detail || {});
    const onMessage = event => { if (event?.data?.type === 'jupyter-workdeck-ui-preference') callback(event.data.detail || {}); };
    const onChannel = event => callback(event?.data || {});
    const media = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-color-scheme: dark)') : null;
    const onMedia = () => callback({name:'system-appearance', value:effectiveAppearance('system')});
    window.addEventListener('storage', onStorage);
    window.addEventListener('jupyter-workdeck:ui-preference', onCustom);
    window.addEventListener('message', onMessage);
    try { if (channel) channel.addEventListener('message', onChannel); } catch (_) {}
    try { if (media) media.addEventListener('change', onMedia); } catch (_) {}
    return () => {
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('jupyter-workdeck:ui-preference', onCustom);
      window.removeEventListener('message', onMessage);
      try { if (channel) channel.removeEventListener('message', onChannel); } catch (_) {}
      try { if (media) media.removeEventListener('change', onMedia); } catch (_) {}
    };
  }
  function label(kind, value) {
    const maps = {style:STYLE_LABELS, appearance:APPEARANCE_LABELS, density:DENSITY_LABELS};
    return maps[kind]?.[value] || String(value || '');
  }

  function parentLocation() {
    try {
      if (window.parent && window.parent.location) return window.parent.location;
    } catch (_) {}
    return window.location;
  }

  function resolveBaseUrl(configured = '/workdeck') {
    const raw = String(configured || '/workdeck').trim() || '/workdeck';
    if (/^https?:\/\//i.test(raw)) return raw.replace(/\/$/, '');
    const suffix = '/' + raw.replace(/^\/+|\/+$/g, '');
    const loc = parentLocation();
    const path = String(loc.pathname || '/');
    // Resolve the outer Jupyter page even for nested workspace frames.
    try {
      const explicit = globalThis.__workdeckBase;
      if (typeof explicit === 'string') return explicit + suffix;
      const config = window.parent.document.getElementById('jupyter-config-data');
      const base = config && JSON.parse(config.textContent).baseUrl;
      if (base && base.startsWith('/') && !base.startsWith('//')) return base.replace(/\/$/, '') + suffix;
    } catch (_) {}
    const match = path.match(/^(.*?)(?:\/(?:workdeck|lab|tree|notebooks|doc|voila|workspaces|nbclassic)(?:\/|$)|$)/);
    const prefix = match && match[1] ? match[1].replace(/\/$/, '') : '';
    return (prefix + suffix).replace(/\/$/, '');
  }

  function resolveUrl(value) {
    const raw = String(value || '');
    if (!raw) return '';
    if (/^(?:https?|wss?):\/\//i.test(raw)) return raw;
    let href = '';
    try { href = String(parentLocation().href || ''); } catch (_) {}
    if (!/^https?:/i.test(href) && globalThis.__workdeckPage) href = globalThis.__workdeckPage;
    return new URL(raw, href || document.referrer || window.location.href).toString();
  }

  function websocketUrl(value, query = null) {
    const url = new URL(resolveUrl(value));
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
    if (query && typeof query === 'object') {
      for (const [key, item] of Object.entries(query)) {
        if (item !== undefined && item !== null && String(item)) url.searchParams.set(key, String(item));
      }
    }
    return url.toString();
  }

  function apiUrl(path, configured = '/workdeck') {
    return resolveBaseUrl(configured) + '/' + String(path || '').replace(/^\/+/, '');
  }

  globalThis.WorkdeckShell = Object.freeze({
    MANIFEST, STYLES, STYLE_LABELS, APPEARANCES, APPEARANCE_LABELS, DENSITIES, DENSITY_LABELS, KEYS,
    normalizeStyle, normalizeAppearance, normalizeDensity, resolveStyle, resolveAppearance, resolveDensity,
    effectiveAppearance, setStyle, setAppearance, setDensity, setMotion, apply, subscribe, label,
    resolveBaseUrl, resolveUrl, websocketUrl, apiUrl,
  });
})();
