(() => {
  'use strict';
  if (globalThis.WorkdeckNotebookBridge) return;

  const REQUEST = 'jupyter-workdeck-notebook-request';
  const RESPONSE = 'jupyter-workdeck-notebook-response';
  const FULLSCREEN_REQUEST = 'jupyter-workdeck-fullscreen-request';
  const FULLSCREEN_STATE = 'jupyter-workdeck-fullscreen-state';

  function iframeForSource(source) {
    return Array.from(document.querySelectorAll('iframe[data-workdeck-kind]'))
      .find(frame => frame.contentWindow === source) || null;
  }

  function post(frame, payload) {
    try { frame?.contentWindow?.postMessage(payload, '*'); } catch (_) {}
  }

  function classicNotebookInsert(frame, code) {
    const notebook = globalThis.Jupyter?.notebook;
    if (!notebook || typeof notebook.insert_cell_below !== 'function') return false;
    const host = frame.closest('.cell');
    const cells = Array.from(document.querySelectorAll('.cell'));
    const index = host ? cells.indexOf(host) : Number(notebook.get_selected_index?.() ?? -1);
    const cell = notebook.insert_cell_below('code', index >= 0 ? index : undefined);
    if (!cell || typeof cell.set_text !== 'function') return false;
    cell.set_text(code);
    try { cell.focus_cell?.(); cell.code_mirror?.focus?.(); } catch (_) {}
    return true;
  }

  function labNotebookInsert(frame, code) {
    const app = globalThis.jupyterapp || globalThis.jupyterlab || null;
    const notebook = app?.shell?.currentWidget?.content || null;
    const shared = notebook?.model?.sharedModel || null;
    if (!notebook || !shared || typeof shared.insertCell !== 'function') return false;
    const notebookNode = notebook.node || null;
    if (!notebookNode?.contains(frame)) return false;
    const host = frame.closest('.jp-Notebook-cell');
    const nodes = Array.from(notebookNode.querySelectorAll('.jp-Notebook-cell'));
    const index = host ? nodes.indexOf(host) : Number(notebook.activeCellIndex ?? -1);
    if (index < 0) return false;
    shared.insertCell(index + 1, {cell_type: 'code', source: code, metadata: {}});
    try { notebook.activeCellIndex = index + 1; notebook.activeCell?.node?.scrollIntoView?.({block: 'nearest'}); } catch (_) {}
    return true;
  }

  async function copyText(code) {
    if (!navigator.clipboard?.writeText) return false;
    try { await navigator.clipboard.writeText(code); return true; } catch (_) { return false; }
  }

  async function insertCell(frame, code) {
    if (classicNotebookInsert(frame, code)) return {status: 'inserted', adapter: 'classic-notebook'};
    try {
      if (labNotebookInsert(frame, code)) return {status: 'inserted', adapter: 'jupyterlab-shared-model'};
    } catch (_) {}
    try {
      const host = window.frameElement;
      if (host?.dataset.workdeckKind === 'workspace' && window.parent.WorkdeckNotebookBridge) {
        return await window.parent.WorkdeckNotebookBridge.insertCell(host, code);
      }
    } catch (_) {}
    const copied = await copyText(code);
    return copied
      ? {status: 'copied', adapter: 'clipboard', message: 'Direct insertion is unavailable in this notebook frontend. The snippet was copied to the clipboard.'}
      : {status: 'unavailable', adapter: 'none', message: 'Direct insertion and clipboard access are unavailable. Open the generated snippet preview and copy it manually.'};
  }

  async function handleNotebookRequest(event, frame, data) {
    const requestId = String(data.requestId || '');
    if (!requestId || data.action !== 'insert-cell') return;
    const code = String(data.code || '');
    if (!code || code.length > 500000) {
      post(frame, {type: RESPONSE, requestId, status: 'unavailable', message: 'The generated snippet is empty or too large for notebook insertion.'});
      return;
    }
    const result = await insertCell(frame, code);
    post(frame, Object.assign({type: RESPONSE, requestId}, result));
  }

  function notifyFullscreen() {
    const active = document.fullscreenElement;
    document.querySelectorAll('iframe[data-workdeck-kind]').forEach(frame => {
      post(frame, {type: FULLSCREEN_STATE, active: active === frame, anyActive: Boolean(active)});
    });
  }

  async function handleFullscreenRequest(frame) {
    try {
      if (document.fullscreenElement === frame) await document.exitFullscreen();
      else {
        if (document.fullscreenElement) await document.exitFullscreen();
        await frame.requestFullscreen({navigationUI: 'hide'});
      }
      notifyFullscreen();
    } catch (error) {
      post(frame, {type: FULLSCREEN_STATE, active: false, error: error?.message || String(error)});
    }
  }

  window.addEventListener('message', event => {
    const frame = iframeForSource(event.source);
    if (!frame) return;
    const data = event.data || {};
    if (data.type === REQUEST && frame.dataset.workdeckKind === 'desktop') {
      void handleNotebookRequest(event, frame, data);
    } else if (data.type === FULLSCREEN_REQUEST && ['apps', 'browser'].includes(frame.dataset.workdeckKind || '')) {
      void handleFullscreenRequest(frame);
    }
  });
  document.addEventListener('fullscreenchange', notifyFullscreen);

  globalThis.WorkdeckNotebookBridge = Object.freeze({
    insertCell: (frame, code) => insertCell(frame, String(code || '')),
    notifyFullscreen,
  });
})();
