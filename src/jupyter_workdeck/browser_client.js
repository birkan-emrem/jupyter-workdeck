(() => {
  'use strict';

  const path = String(location.pathname || '');
  const marker = '/workdeck/browser_client';
  const markerIndex = path.indexOf(marker);
  const prefix = markerIndex >= 0 ? path.slice(0, markerIndex) : '';
  const workdeckBase = `${prefix}/workdeck`.replace(/\/$/, '');
  const statusUrl = `${workdeckBase}/browser/api/v1/status`;
  const assetUrl = `${workdeckBase}/browser_proxy/core/rfb.js`;

  document.documentElement.style.height = '100%';
  document.body.style.margin = '0';
  document.body.style.height = '100%';
  document.body.style.overflow = 'hidden';
  document.body.style.background = '#111';
  document.body.style.fontFamily = 'system-ui, sans-serif';

  const bar = document.createElement('div');
  bar.style.cssText = 'height:24px;line-height:24px;font:12px monospace;background:#f6f6f6;color:#222;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:0 6px;border-bottom:1px solid #ccc';
  const screen = document.createElement('div');
  screen.style.cssText = 'width:100%;height:calc(100% - 25px);background:#111';
  document.body.appendChild(bar);
  document.body.appendChild(screen);

  function say(value) { bar.textContent = value; try { console.log(value); } catch (_) {} }
  function fail(value) { say(`Workdeck noVNC error: ${value}`); }
  function websocketUrl() {
    const url = new URL(`${workdeckBase}/browser_ws`, location.href);
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
    return url.toString();
  }

  async function boot() {
    say('Workdeck noVNC: checking the managed Browser session');
    const response = await fetch(statusUrl, {credentials:'same-origin', cache:'no-store', headers:{Accept:'application/json'}});
    const data = await response.json();
    if (!response.ok || !data.running) throw new Error(data.message || 'The managed Browser session is not running');
    if (!token) throw new Error('The Browser viewer capability is unavailable; restart the managed Browser session');
    say(`Workdeck noVNC: loading ${assetUrl}`);
    const mod = await import(assetUrl);
    const RFB = mod.default || mod.RFB || mod;
    const socketUrl = websocketUrl();
    say('Workdeck noVNC: connecting securely');
    const rfb = new RFB(screen, socketUrl);
    rfb.scaleViewport = true;
    rfb.resizeSession = false;
    rfb.viewOnly = false;
    rfb.addEventListener('connect', () => say('Workdeck noVNC: connected'));
    rfb.addEventListener('disconnect', event => fail(`disconnected ${event.detail?.clean ? 'cleanly' : 'unexpectedly'}`));
    rfb.addEventListener('credentialsrequired', () => fail('VNC credentials requested unexpectedly'));
    window.workdeckRfb = rfb;
  }

  boot().catch(error => fail(error?.stack || String(error)));
})();
