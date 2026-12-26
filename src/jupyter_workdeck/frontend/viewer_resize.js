(() => {
  'use strict';

  function clampDimension(value, minimum, maximum) {
    const parsed = Number(value || 0);
    return Math.max(minimum, Math.min(maximum, Math.floor(parsed || minimum)));
  }

  function viewportSize(element, options = {}) {
    const rect = element?.getBoundingClientRect?.() || {width: 0, height: 0};
    const width = clampDimension(rect.width || options.fallbackWidth || 1100, options.minWidth || 320, options.maxWidth || 3840);
    const height = clampDimension(rect.height || options.fallbackHeight || 650, options.minHeight || 220, options.maxHeight || 2160);
    return {width: width - (width % 4), height: height - (height % 2)};
  }

  function remoteDimensions(surface, fallback = {}) {
    if (surface?.tagName === 'CANVAS' && Number(surface.width) > 0 && Number(surface.height) > 0) {
      return {width: Number(surface.width), height: Number(surface.height)};
    }
    return {
      width: clampDimension(fallback.width || 1280, 1, 16384),
      height: clampDimension(fallback.height || 800, 1, 16384),
    };
  }

  function calculate(hostRect, remote, mode = 'fit', zoom = 1, options = {}) {
    if (!hostRect?.width || !hostRect?.height || !remote?.width || !remote?.height) return null;
    const fitScale = Math.min(hostRect.width / remote.width, hostRect.height / remote.height);
    const fillScale = Math.max(hostRect.width / remote.width, hostRect.height / remote.height);
    const aspectDelta = Math.abs((hostRect.width / hostRect.height) - (remote.width / remote.height));
    let scale = fitScale;
    if (mode === 'fill') scale = fillScale;
    else if (mode === 'pixel') scale = 1;
    else if (mode === 'zoom') scale = fitScale * Math.max(0.1, Number(zoom || 1));
    else if (mode === 'sync' && options.syncFill && aspectDelta > 0.03 && !options.resizeInFlight) scale = fillScale;
    return {scale: Math.max(0.05, scale), fitScale, fillScale, aspectDelta};
  }

  function normalizeRegion(remote, region = {}) {
    const x = Math.max(0, Math.floor(Number(region.x || 0)));
    const y = Math.max(0, Math.floor(Number(region.y || 0)));
    const width = Math.max(1, Math.min(remote.width - x, Math.floor(Number(region.width || remote.width))));
    const height = Math.max(1, Math.min(remote.height - y, Math.floor(Number(region.height || remote.height))));
    return {x, y, width, height};
  }

  function calculateRegion(hostRect, remote, region = {}, mode = 'fit', zoom = 1, options = {}) {
    if (!hostRect?.width || !hostRect?.height || !remote?.width || !remote?.height) return null;
    const visible = normalizeRegion(remote, region);
    const sizing = calculate(hostRect, {width: visible.width, height: visible.height}, mode, zoom, options);
    if (!sizing) return null;
    const left = (hostRect.width - visible.width * sizing.scale) / 2 - visible.x * sizing.scale;
    const top = (hostRect.height - visible.height * sizing.scale) / 2 - visible.y * sizing.scale;
    return {...sizing, left, top, remote, region: visible};
  }

  function mapClientPoint(clientX, clientY, hostRect, mapping, options = {}) {
    if (!hostRect || !mapping?.scale) return null;
    let x = (Number(clientX) - Number(hostRect.left || 0) - mapping.left) / mapping.scale;
    let y = (Number(clientY) - Number(hostRect.top || 0) - mapping.top) / mapping.scale;
    if (options.clamp !== false) {
      x = Math.max(0, Math.min(mapping.remote.width - 1, x));
      y = Math.max(0, Math.min(mapping.remote.height - 1, y));
    }
    return {x, y};
  }

  // noVNC 1.x uses display.absX/absY for mouse, touch and wheel. Its
  // native display scale stays at one when Workdeck fits a subregion.
  // clientToElement has already subtracted the translated canvas origin.
  function bindInput(rfb) {
    const display = rfb?._display;
    const canvas = rfb?._canvas;
    if (!display || !canvas || typeof display.absX !== 'function' || typeof display.absY !== 'function') {
      return false;
    }
    if (display.__workdeckInput) return true;
    for (const [fn, axis] of [['absX', 'width'], ['absY', 'height']]) {
      const original = display[fn].bind(display);
      display[fn] = function (point) {
        const extent = canvas.getBoundingClientRect()[axis];
        const natural = canvas[axis];
        if (!extent || !natural) return original(point);
        const pixel = Math.max(0, Math.min(natural - 1, Math.round(point * natural / extent)));
        return original(pixel * (display.scale || 1));
      };
    }
    display.__workdeckInput = true;
    return true;
  }

  function applyRegion(surface, host, options = {}) {
    if (!surface || !host) return null;
    const remote = remoteDimensions(surface, options.fallback || {});
    const result = calculateRegion(
      host.getBoundingClientRect(), remote, options.region || {}, options.mode, options.zoom, options,
    );
    if (!result) return null;
    surface.style.setProperty('position', 'absolute', 'important');
    surface.style.setProperty('left', '0', 'important');
    surface.style.setProperty('top', '0', 'important');
    surface.style.setProperty('width', remote.width + 'px', 'important');
    surface.style.setProperty('height', remote.height + 'px', 'important');
    surface.style.setProperty('max-width', 'none', 'important');
    surface.style.setProperty('max-height', 'none', 'important');
    surface.style.setProperty('transform-origin', '0 0', 'important');
    surface.style.setProperty('object-fit', 'initial', 'important');
    surface.style.setProperty('transform', `translate(${result.left}px, ${result.top}px) scale(${result.scale})`, 'important');
    return result;
  }

  function applySurface(surface, host, options = {}) {
    if (!surface || !host) return null;
    const remote = remoteDimensions(surface, options.fallback || {});
    return applyRegion(surface, host, {
      ...options,
      fallback: remote,
      region: {x: 0, y: 0, width: remote.width, height: remote.height},
    });
  }

  globalThis.WorkdeckViewerGeometry = Object.freeze({
    viewportSize,
    remoteDimensions,
    calculate,
    calculateRegion,
    mapClientPoint,
    bindInput,
    applyRegion,
    applySurface,
  });
})();
