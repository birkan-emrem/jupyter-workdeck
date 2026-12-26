(() => {
  'use strict';
  if (globalThis.WorkdeckPin) return;

  const STYLE_VALUES = ['horizon', 'platinum', 'relay', 'blockline', 'canvas', 'phosphor'];
  const APPEARANCE_VALUES = ['system', 'light', 'dark'];
  const DENSITY_VALUES = ['compact', 'comfortable'];
  const ZONES = [
    'top-left', 'top-center', 'top-right',
    'middle-left', 'center', 'middle-right',
    'bottom-left', 'bottom-center', 'bottom-right',
  ];

  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const normalize = (value, values, fallback) => {
    const normalized = String(value || '').trim().toLowerCase();
    return values.includes(normalized) ? normalized : fallback;
  };
  const safeJson = value => {
    try { return JSON.parse(value); } catch (_) { return null; }
  };
  const effectiveAppearance = value => {
    if (value !== 'system') return value;
    try {
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    } catch (_) {
      return 'light';
    }
  };

  function design(panel, cfg) {
    let style = cfg.style;
    let appearance = cfg.appearance;
    let density = cfg.density;
    try {
      if (style === 'auto') style = localStorage.getItem('jupyter-workdeck-ui-style') || 'horizon';
      if (appearance === 'auto') appearance = localStorage.getItem('jupyter-workdeck-ui-appearance') || 'system';
      if (density === 'auto') density = localStorage.getItem('jupyter-workdeck-ui-density') || 'comfortable';
    } catch (_) {}
    style = normalize(style, STYLE_VALUES, 'horizon');
    appearance = normalize(appearance, APPEARANCE_VALUES, 'system');
    density = normalize(density, DENSITY_VALUES, 'comfortable');
    panel.dataset.workdeckStyle = style;
    panel.dataset.workdeckAppearancePreference = appearance;
    panel.dataset.workdeckAppearance = effectiveAppearance(appearance);
    panel.dataset.workdeckDensity = density;
  }

  function defaultSize(kind) {
    if (kind === 'terminal') return {width: 760, height: 330};
    if (kind === 'browser') return {width: 920, height: 650};
    if (kind === 'apps') return {width: 980, height: 690};
    return {width: 620, height: 470};
  }

  function snapLayer() {
    let layer = document.getElementById('workdeck-pin-snap-layer');
    if (layer) return layer;
    layer = document.createElement('div');
    layer.id = 'workdeck-pin-snap-layer';
    layer.className = 'workdeck-pin-snap';
    for (const zone of ZONES) {
      const node = document.createElement('div');
      node.className = 'workdeck-pin-snap__zone';
      node.dataset.zone = zone;
      node.textContent = zone.replace('-', ' ');
      layer.appendChild(node);
    }
    document.body.appendChild(layer);
    return layer;
  }

  function layoutSnapLayer() {
    const layer = snapLayer();
    const margin = 14;
    const width = 150;
    const height = 92;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const coords = {
      'top-left': [margin, margin],
      'top-center': [(vw - width) / 2, margin],
      'top-right': [vw - width - margin, margin],
      'middle-left': [margin, (vh - height) / 2],
      center: [(vw - width) / 2, (vh - height) / 2],
      'middle-right': [vw - width - margin, (vh - height) / 2],
      'bottom-left': [margin, vh - height - margin],
      'bottom-center': [(vw - width) / 2, vh - height - margin],
      'bottom-right': [vw - width - margin, vh - height - margin],
    };
    layer.querySelectorAll('.workdeck-pin-snap__zone').forEach(node => {
      const [left, top] = coords[node.dataset.zone];
      Object.assign(node.style, {
        left: left + 'px',
        top: top + 'px',
        width: width + 'px',
        height: height + 'px',
      });
    });
    return layer;
  }

  function zonePosition(zone, width, height) {
    const margin = 18;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const leftMap = {
      'top-left': margin,
      'middle-left': margin,
      'bottom-left': margin,
      'top-center': (vw - width) / 2,
      center: (vw - width) / 2,
      'bottom-center': (vw - width) / 2,
      'top-right': vw - width - margin,
      'middle-right': vw - width - margin,
      'bottom-right': vw - width - margin,
    };
    const topMap = {
      'top-left': margin,
      'top-center': margin,
      'top-right': margin,
      'middle-left': (vh - height) / 2,
      center: (vh - height) / 2,
      'middle-right': (vh - height) / 2,
      'bottom-left': vh - height - margin,
      'bottom-center': vh - height - margin,
      'bottom-right': vh - height - margin,
    };
    return {
      left: clamp(leftMap[zone] ?? margin, margin, Math.max(margin, vw - width - margin)),
      top: clamp(topMap[zone] ?? margin, margin, Math.max(margin, vh - height - margin)),
    };
  }

  function notifyPinState(iframe, pinned) {
    try {
      iframe?.contentWindow?.postMessage({
        type: 'jupyter-workdeck-pin-state',
        pinned: Boolean(pinned),
      }, '*');
    } catch (_) {}
  }

  function mount(cfg) {
    const designState = {style: cfg.style, appearance: cfg.appearance, density: cfg.density};
    const iframe = Array.from(document.querySelectorAll('iframe[data-workdeck-kind]')).reverse().find(item => item.id === cfg.iframeId);
    if (!iframe) return null;
    const placeholder = iframe.closest('[data-workdeck-pin]');
    placeholder?.querySelector('.workdeck-inline-pinbar')?.remove();
    const placeholderMessage = placeholder?.querySelector('.workdeck-pin-placeholder__message');
    if (placeholderMessage) {
      placeholderMessage.hidden = false;
      placeholderMessage.textContent = '📌 ' + cfg.title + ' is pinned. Drag its header, resize from the lower-right corner, or choose a snap position.';
    }

    const key = 'jupyter-workdeck-pin-layout:' + cfg.panelId;
    const load = () => {
      try { return safeJson(localStorage.getItem(key)); } catch (_) { return null; }
    };
    const save = panel => {
      if (!panel || panel.__restoring || !panel.isConnected) return;
      const rect = panel.getBoundingClientRect();
      const collapsed = panel.classList.contains('workdeck-pin--collapsed');
      const data = {
        left: rect.left,
        top: rect.top,
        width: rect.width,
        height: collapsed ? (Number(panel.dataset.expandedHeight) || rect.height) : rect.height,
        zone: panel.dataset.zone || 'free',
        collapsed,
      };
      try { localStorage.setItem(key, JSON.stringify(data)); } catch (_) {}
    };

    let panel = document.getElementById(cfg.panelId);
    if (panel?.querySelector('iframe')?.contentWindow?.workdeckDirty?.()) {
      if (placeholderMessage) placeholderMessage.textContent = 'An older pinned view has unsaved edits. This view stays inline.';
      return null;
    }
    if (panel?.__workdeckPinCleanup) panel.__workdeckPinCleanup();
    if (!panel) {
      panel = document.createElement('section');
      panel.id = cfg.panelId;
      document.body.appendChild(panel);
    }
    panel.className = 'workdeck-pin';
    panel.innerHTML = '';
    panel.dataset.zone = cfg.placement || 'free';
    design(panel, designState);

    const header = document.createElement('header');
    header.className = 'workdeck-pin__header';
    const title = document.createElement('span');
    title.className = 'workdeck-pin__title';
    title.textContent = '📌 ' + cfg.title;
    const select = document.createElement('select');
    select.className = 'workdeck-pin__select';
    select.title = 'Pin position';
    select.setAttribute('aria-label', 'Pin position');
    [['free', 'Free'], ...ZONES.map(zone => [zone, zone.replace('-', ' ')])].forEach(([value, label]) => {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = label;
      select.appendChild(option);
    });
    const collapse = document.createElement('button');
    collapse.className = 'workdeck-pin__button';
    collapse.type = 'button';
    collapse.textContent = 'Collapse';
    const inline = document.createElement('button');
    inline.className = 'workdeck-pin__button';
    inline.type = 'button';
    inline.textContent = 'Unpin';
    const close = document.createElement('button');
    close.className = 'workdeck-pin__button';
    close.type = 'button';
    close.textContent = 'Close';
    header.append(title, select, collapse, inline, close);

    const body = document.createElement('div');
    body.className = 'workdeck-pin__body';
    const resize = document.createElement('div');
    resize.className = 'workdeck-pin__resize';
    resize.title = 'Resize';
    resize.setAttribute('role', 'separator');
    panel.append(header, body, resize);
    if (typeof body.moveBefore === 'function') {
      body.moveBefore(iframe, null);
    } else {
      // Preserve the live browsing context in older engines by moving the
      // placeholder into the top layer in place, without touching its iframe.
      if (!placeholder?.showPopover) {
        panel.remove();
        if (placeholderMessage) placeholderMessage.textContent = 'Inline view · pinning requires a newer browser.';
        return null;
      }
      panel.remove();
      panel = placeholder;
      panel.id = cfg.panelId;
      panel.classList.add('workdeck-pin');
      panel.setAttribute('popover','manual');
      panel.style.margin = '0';
      panel.style.padding = '0';
      panel.style.inset = 'auto';
      panel.prepend(header);
      panel.append(resize);
      if (placeholderMessage) placeholderMessage.hidden = true;
      panel.showPopover();
      design(panel, designState);
    }
    notifyPinState(iframe, true);

    const size = defaultSize(cfg.kind);
    function applyZone(zone, keepSize = true) {
      const rect = panel.getBoundingClientRect();
      const width = keepSize && rect.width ? rect.width : size.width;
      const height = keepSize && rect.height ? rect.height : size.height;
      const pos = zonePosition(zone, width, height);
      Object.assign(panel.style, {
        left: pos.left + 'px',
        top: pos.top + 'px',
        right: 'auto',
        bottom: 'auto',
        width: width + 'px',
        height: height + 'px',
      });
      panel.dataset.zone = zone;
    }

    panel.__restoring = true;
    const saved = load();
    if (saved && Number.isFinite(saved.left) && Number.isFinite(saved.top)) {
      const width = clamp(Number(saved.width) || size.width, 320, Math.max(320, window.innerWidth - 16));
      const height = clamp(Number(saved.height) || size.height, 220, Math.max(220, window.innerHeight - 16));
      Object.assign(panel.style, {
        width: width + 'px',
        height: height + 'px',
        left: clamp(saved.left, 8, Math.max(8, window.innerWidth - width - 8)) + 'px',
        top: clamp(saved.top, 8, Math.max(8, window.innerHeight - height - 8)) + 'px',
        right: 'auto',
        bottom: 'auto',
      });
      panel.dataset.zone = saved.zone || 'free';
      panel.dataset.expandedHeight = String(height);
      panel.classList.toggle('workdeck-pin--collapsed', Boolean(saved.collapsed));
    } else if (cfg.placement && cfg.placement !== 'free') {
      Object.assign(panel.style, {width: size.width + 'px', height: size.height + 'px'});
      applyZone(cfg.placement, true);
    } else {
      Object.assign(panel.style, {
        width: size.width + 'px',
        height: size.height + 'px',
        left: Math.max(8, window.innerWidth - size.width - 72) + 'px',
        top: '72px',
      });
    }
    panel.__restoring = false;
    select.value = panel.dataset.zone || 'free';
    collapse.textContent = panel.classList.contains('workdeck-pin--collapsed') ? 'Expand' : 'Collapse';

    const bringFront = () => {
      const next = Number(document.body.dataset.workdeckPinZ || 2147483000) + 1;
      document.body.dataset.workdeckPinZ = String(next);
      panel.style.zIndex = String(next);
      panel.classList.add('workdeck-pin--active');
    };
    const enter = () => panel.classList.add('workdeck-pin--active');
    const leave = () => panel.classList.remove('workdeck-pin--active');
    const selectChange = () => {
      if (select.value === 'free') panel.dataset.zone = 'free';
      else applyZone(select.value, true);
      save(panel);
    };
    const collapseClick = () => {
      const becomingCollapsed = !panel.classList.contains('workdeck-pin--collapsed');
      if (becomingCollapsed) panel.dataset.expandedHeight = String(panel.getBoundingClientRect().height);
      panel.classList.toggle('workdeck-pin--collapsed', becomingCollapsed);
      collapse.textContent = becomingCollapsed ? 'Expand' : 'Collapse';
      save(panel);
    };

    let drag = null;
    let sizing = null;
    let hot = '';
    const headerPointerDown = event => {
      if (['BUTTON', 'SELECT', 'OPTION'].includes(event.target?.tagName)) return;
      const rect = panel.getBoundingClientRect();
      drag = {
        pointer: event.pointerId,
        x: event.clientX,
        y: event.clientY,
        left: rect.left,
        top: rect.top,
      };
      panel.dataset.zone = 'free';
      select.value = 'free';
      panel.classList.add('workdeck-pin--dragging');
      layoutSnapLayer().classList.add('workdeck-pin-snap--visible');
      header.setPointerCapture?.(event.pointerId);
      event.preventDefault();
    };
    const resizePointerDown = event => {
      const rect = panel.getBoundingClientRect();
      sizing = {
        pointer: event.pointerId,
        x: event.clientX,
        y: event.clientY,
        width: rect.width,
        height: rect.height,
        left: rect.left,
        top: rect.top,
      };
      panel.classList.add('workdeck-pin--resizing');
      resize.setPointerCapture?.(event.pointerId);
      event.preventDefault();
      event.stopPropagation();
    };
    const move = event => {
      if (drag && event.pointerId === drag.pointer) {
        panel.style.left = clamp(drag.left + event.clientX - drag.x, 4, Math.max(4, window.innerWidth - 80)) + 'px';
        panel.style.top = clamp(drag.top + event.clientY - drag.y, 4, Math.max(4, window.innerHeight - 40)) + 'px';
        hot = '';
        layoutSnapLayer().querySelectorAll('.workdeck-pin-snap__zone').forEach(node => {
          const rect = node.getBoundingClientRect();
          const inside = event.clientX >= rect.left && event.clientX <= rect.right && event.clientY >= rect.top && event.clientY <= rect.bottom;
          node.classList.toggle('workdeck-pin-snap__zone--hot', inside);
          if (inside) hot = node.dataset.zone;
        });
      }
      if (sizing && event.pointerId === sizing.pointer) {
        panel.style.width = clamp(sizing.width + event.clientX - sizing.x, 320, Math.max(320, window.innerWidth - sizing.left - 8)) + 'px';
        panel.style.height = clamp(sizing.height + event.clientY - sizing.y, 220, Math.max(220, window.innerHeight - sizing.top - 8)) + 'px';
      }
    };
    const end = event => {
      if (drag && event.pointerId === drag.pointer) {
        if (hot) {
          applyZone(hot, true);
          select.value = hot;
        }
        snapLayer().classList.remove('workdeck-pin-snap--visible');
        snapLayer().querySelectorAll('.workdeck-pin-snap__zone--hot').forEach(node => node.classList.remove('workdeck-pin-snap__zone--hot'));
        panel.classList.remove('workdeck-pin--dragging');
        drag = null;
        hot = '';
        save(panel);
      }
      if (sizing && event.pointerId === sizing.pointer) {
        panel.classList.remove('workdeck-pin--resizing');
        sizing = null;
        save(panel);
      }
    };
    const storage = event => {
      const map = {
        'jupyter-workdeck-ui-style': 'style',
        'jupyter-workdeck-ui-appearance': 'appearance',
        'jupyter-workdeck-ui-density': 'density',
      };
      const name = map[event.key];
      if (!name) return;
      designState[name] = event.newValue || 'auto';
      design(panel, designState);
    };
    const message = event => {
      if (event?.data?.type !== 'jupyter-workdeck-ui-preference') return;
      const detail = event.data.detail || {};
      if (['style', 'appearance', 'density'].includes(detail.name)) designState[detail.name] = detail.value;
      design(panel, designState);
    };
    const media = (() => {
      try { return window.matchMedia('(prefers-color-scheme: dark)'); } catch (_) { return null; }
    })();
    const mediaChange = () => design(panel, designState);
    const viewportResize = () => {
      if (!panel.isConnected) return;
      const rect = panel.getBoundingClientRect();
      const width = Math.min(rect.width, window.innerWidth - 8);
      const height = Math.min(rect.height, window.innerHeight - 8);
      panel.style.width = width + 'px';
      panel.style.height = height + 'px';
      panel.style.left = clamp(rect.left, 4, Math.max(4, window.innerWidth - width - 4)) + 'px';
      panel.style.top = clamp(rect.top, 4, Math.max(4, window.innerHeight - height - 4)) + 'px';
      save(panel);
    };
    const observer = window.ResizeObserver ? new ResizeObserver(() => {
      if (!drag && !sizing) save(panel);
    }) : null;

    let destroyed = false;
    const cleanup = () => {
      if (destroyed) return;
      destroyed = true;
      panel.removeEventListener('pointerdown', bringFront);
      panel.removeEventListener('mouseenter', enter);
      panel.removeEventListener('mouseleave', leave);
      select.removeEventListener('change', selectChange);
      collapse.removeEventListener('click', collapseClick);
      header.removeEventListener('pointerdown', headerPointerDown);
      resize.removeEventListener('pointerdown', resizePointerDown);
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', end);
      window.removeEventListener('pointercancel', end);
      window.removeEventListener('storage', storage);
      window.removeEventListener('message', message);
      window.removeEventListener('resize', viewportResize);
      media?.removeEventListener?.('change', mediaChange);
      observer?.disconnect();
      if (panel.__workdeckPinCleanup === cleanup) delete panel.__workdeckPinCleanup;
    };
    const unpin = () => {
      const target = placeholder?.isConnected ? placeholder : null;
      if (!target) { window.alert('Original output is no longer available. Save your changes before closing.'); return; }
      if (target) {
        if (target === panel) {
          panel.hidePopover();
          panel.removeAttribute('popover');
          panel.removeAttribute('style');
          panel.removeAttribute('id');
          panel.className = 'workdeck-pin-placeholder';
          header.remove();
          resize.remove();
        } else {
          target.moveBefore(iframe, null);
        }
        notifyPinState(iframe, false);
        const message = target.querySelector('.workdeck-pin-placeholder__message');
        if (message) message.hidden = true;
        target.querySelector('.workdeck-inline-pinbar')?.remove();
        const bar = document.createElement('div');
        bar.className = 'workdeck-inline-pinbar';
        bar.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 6px;padding:6px 8px;border:1px solid #d0d7de;border-radius:8px;background:#f6f8fa;color:#57606a;font:12px system-ui,sans-serif';
        const label = document.createElement('span');
        label.textContent = cfg.title + ' is inline in this notebook output.';
        const repin = document.createElement('button');
        repin.type = 'button';
        repin.textContent = '📌 Pin';
        repin.style.cssText = 'border:1px solid #8c959f;border-radius:6px;background:#fff;color:#24292f;padding:4px 9px;cursor:pointer;font:inherit';
        repin.addEventListener('click', () => mount(cfg), {once: true});
        bar.append(label, repin);
        target.insertBefore(bar, iframe);
      }
      cleanup();
      if (target !== panel) panel.remove();
    };
    const closePanel = () => {
      if (iframe.contentWindow?.workdeckDirty?.() && !window.confirm('Close this panel and discard unsaved changes?')) return;
      cleanup();
      panel.remove();
    };

    panel.addEventListener('pointerdown', bringFront);
    panel.addEventListener('mouseenter', enter);
    panel.addEventListener('mouseleave', leave);
    select.addEventListener('change', selectChange);
    collapse.addEventListener('click', collapseClick);
    inline.addEventListener('click', unpin, {once: true});
    close.addEventListener('click', closePanel);
    header.addEventListener('pointerdown', headerPointerDown);
    resize.addEventListener('pointerdown', resizePointerDown);
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
    window.addEventListener('storage', storage);
    window.addEventListener('message', message);
    window.addEventListener('resize', viewportResize);
    media?.addEventListener?.('change', mediaChange);
    observer?.observe(panel);
    panel.__workdeckPinCleanup = cleanup;
    bringFront();
    return panel;
  }

  globalThis.WorkdeckPin = Object.freeze({mount});
})();
