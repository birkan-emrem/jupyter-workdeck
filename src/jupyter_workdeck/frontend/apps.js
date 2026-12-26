(() => {
  'use strict';

  const P = JSON.parse(document.getElementById('payload').textContent);
  const root = document.getElementById('workdeck-apps-root');
  const Shell = globalThis.WorkdeckShell || null;
  const ViewerGeometry = globalThis.WorkdeckViewerGeometry || null;
  const FAVORITES_KEY = 'jupyter-workdeck-apps-favorites:v1';
  const RECENTS_KEY = 'jupyter-workdeck-apps-recents:v1';
  const POLL_INTERVAL_MS = 10000;
  const MISSING_CONFIRMATIONS = 3;

  const state = {
    catalog: [], categories: [], warnings: [], catalogSources: [], adminCatalogDirs: [], supportedSources: [], catalogPath: '',
    sessions: [], current: null, query: '', category: 'All', availabilityFilter: 'all', sourceFilter: 'all',
    mode: String(P.mode || 'auto'), busy: false, polling: false, missingPolls: 0,
    style: Shell ? Shell.resolveStyle(P.style) : 'horizon',
    appearance: Shell ? Shell.resolveAppearance(P.appearance) : 'system',
    density: Shell ? Shell.resolveDensity(P.density) : 'comfortable',
    hidden: loadList('workdeck-hidden:'+workdeckBase()), favorites: loadList(FAVORITES_KEY), recents: loadList(RECENTS_KEY),
    menuOpen: false, diagnosticsOpen: false, detailAppId: '', editorOpen: false, editingAppId: '',
    editorValidated: false, editorValidation: null,
    immersive: false, fullscreen: false, lifecycle: 'idle', intentionalDisconnect: false,
    lensMode: 'fit', zoom: 1, lensOpen: false, viewMode: 'application', viewModeManual: false,
    rfb: null, mountToken: 0, observer: null, canvasObserver: null, resizeTimer: null, pollTimer: null,
    resizeInFlight: false, lastResizeKey: '', viewerTransport: 'disconnected', viewerStartupTimer: null, viewerStartupAttempts: 0,
    pointerMapping: null, lensFrame: 0,
  };

  const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[character]));

  function storage() { try { return localStorage; } catch (_) { return null; } }
  function loadList(key) {
    try {
      const value = JSON.parse(storage()?.getItem(key) || '[]');
      return Array.isArray(value) ? value.map(String).slice(0, 256) : [];
    } catch (_) { return []; }
  }
  function saveList(key, value) { try { storage()?.setItem(key, JSON.stringify(value)); } catch (_) {} }
  function xsrf() {
    const match = document.cookie.match(/(?:^|; )_xsrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function workdeckBase() {
    return Shell && Shell.resolveBaseUrl
      ? Shell.resolveBaseUrl(P.workdeckBase || '/workdeck')
      : String(P.workdeckBase || '/workdeck').replace(/\/$/, '');
  }
  function appsBase() { return workdeckBase() + '/apps'; }
  function resolveUrl(value) {
    return Shell && Shell.resolveUrl
      ? Shell.resolveUrl(value)
      : new URL(String(value || ''), document.referrer || location.href).toString();
  }
  function websocketUrl(path) {
    if (Shell && Shell.websocketUrl) return Shell.websocketUrl(path);
    const url = new URL(resolveUrl(path));
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
    return url.toString();
  }
  function apiPath(path) { return appsBase() + '/api/v1/' + String(path || '').replace(/^\/+|\/+$/g, ''); }
  async function api(path, {method = 'GET', body = null} = {}) {
    const options = {method, credentials: 'same-origin', cache: 'no-store', headers: {Accept: 'application/json'}};
    if (method !== 'GET') {
      options.headers['Content-Type'] = 'application/json';
      const token = xsrf();
      if (token) options.headers['X-XSRFToken'] = token;
      options.body = JSON.stringify(body || {});
    }
    const response = await fetch(apiPath(path), options);
    const text = await response.text();
    let data;
    try { data = JSON.parse(text); } catch (_) {
      throw new Error('Workdeck Apps API returned non-JSON data (HTTP ' + response.status + ').');
    }
    if (!response.ok || data.ok === false) {
      throw new Error(data.message || data.error?.message || ('HTTP ' + response.status));
    }
    return data;
  }

  function icon(app) { return esc(Array.from(app.icon||app.title?.slice(0,1).toUpperCase()||'◇').slice(0,2).join('')); }
  function sourceLabel(app) {
    if (app.source === 'conda') return `Conda · ${app.conda_env}`;
    if (app.source === 'module') return `Module · ${(app.modules || []).join(' + ')}`;
    return 'Jupyter host';
  }
  function activeSessions(appId) { return state.sessions.filter(session => session.app_id === appId); }
  function favorite(appId) { return state.favorites.includes(appId); }
  function toggleFavorite(appId) {
    state.favorites = favorite(appId)
      ? state.favorites.filter(value => value !== appId)
      : [appId, ...state.favorites].slice(0, 30);
    saveList(FAVORITES_KEY, state.favorites);
    renderLibrary();
  }
  function addRecent(appId) {
    state.recents = [appId, ...state.recents.filter(value => value !== appId)].slice(0, 12);
    saveList(RECENTS_KEY, state.recents);
  }

  function shellStart() {
    return `<main class="pda-shell" data-workdeck-shell="apps" data-workdeck-style="${esc(state.style)}" data-workdeck-appearance="${esc(state.appearance)}" data-workdeck-density="${esc(state.density)}" data-view="${state.current ? 'session' : 'library'}" data-immersive="${state.immersive}" data-fullscreen="${state.fullscreen}">`;
  }

  function topbar() {
    return `<header class="pda-topbar">
      <button class="pda-brand" id="pda-library" title="Application library"><span class="pda-logo"><i></i><i></i><i></i></span><strong>Workdeck Apps</strong></button>
      <span class="pda-status" id="pda-running-status"><i></i>${state.sessions.filter(session => session.running).length} running</span>
      <div class="pda-spacer"></div>
      ${state.current ? '<button class="pda-btn" id="pda-back">← Library</button>' : '<button class="pda-btn pda-primary" id="pda-manage-apps">＋ Add app</button>'}
      <button class="pda-icon" id="pda-fullscreen" title="Fullscreen">⛶</button>
      <button class="pda-icon" id="pda-menu" title="Options">•••</button>
      <section class="pda-menu ${state.menuOpen ? '' : 'pda-hidden'}" id="pda-menu-panel">
        <label>Style<select id="pda-style">${(Shell?.STYLES || ['horizon', 'platinum', 'relay', 'blockline', 'canvas', 'phosphor']).map(value => `<option value="${value}" ${value === state.style ? 'selected' : ''}>${Shell ? Shell.label('style', value) : value}</option>`).join('')}</select></label>
        <label>Appearance<select id="pda-appearance">${(Shell?.APPEARANCES || ['system', 'light', 'dark']).map(value => `<option value="${value}" ${value === state.appearance ? 'selected' : ''}>${Shell ? Shell.label('appearance', value) : value}</option>`).join('')}</select></label>
        <label>Density<select id="pda-density">${(Shell?.DENSITIES || ['compact', 'comfortable']).map(value => `<option value="${value}" ${value === state.density ? 'selected' : ''}>${Shell ? Shell.label('density', value) : value}</option>`).join('')}</select></label>
        <button id="pda-refresh">Refresh catalog</button>
        <button id="pda-catalog-info">Catalog sources (${state.catalogSources.length})</button>
        ${state.current ? '<button id="pda-diagnostics">Session diagnostics</button>' : ''}
      </section>
    </header>`;
  }

  function launcherIcon(app) {
    if(app.icon)return icon(app);
    const name=app.command?.[0]?.split('/').pop()?.toLowerCase();
    const paths=[
      ['kate geany gedit mousepad libreoffice soffice','M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h6'],
      ['code codium spyder rstudio','M7 6l-6 6 6 6 M17 6l6 6-6 6 M14 3l-4 18'],
      ['xterm konsole gnome-terminal','M3 5h18v14H3z M6 9l3 3-3 3 M12 15h5'],
      ['gimp krita eog inkscape','M3 3h18v18H3z M3 17l5-6 4 4 3-3 6 6 M15 7a1 1 0 1 0 0 2a1 1 0 1 0 0-2'],
      ['paraview vesta ovito blender','M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10'],
      ['pymol vmd','M5 15a3 3 0 1 0 0 6a3 3 0 1 0 0-6 M12 2a3 3 0 1 0 0 6a3 3 0 1 0 0-6 M19 15a3 3 0 1 0 0 6a3 3 0 1 0 0-6 M6 15l5-7 M13 8l5 7']
    ];
    const shape=paths.find(([names])=>names.split(' ').includes(name))?.[1];
    return shape?`<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${shape}"/></svg>`:icon(app);
  }
  function appCard(app) {
    const ready = app.availability?.available;
    const running = activeSessions(app.id).find(x=>x.running);
    const id = esc(app.id);
    const colors = ['#176a79','#5662a9','#85532d','#196c51','#835994','#3a6699'];
    const color = colors[Array.from(app.id).reduce((n,c)=>n+c.charCodeAt(0),0)%colors.length];
    const action = running ? 'data-open-session="'+esc(running.session_id)+'"' :
      (ready ? 'data-launch="'+id+'"' : 'data-details="'+id+'"');
    return `<article class="launch-tile" data-app-id="${id}">
      <button class="launch-main" ${action} title="${esc(app.title)} · ${esc(sourceLabel(app))}">
        <span class="launch-letter" style="background:${color}">${launcherIcon(app)}
        ${running ? '<i title="Running"></i>' : ''}</span>
        <strong>${esc(app.title)}</strong><small>${running?'Running':ready?esc(sourceLabel(app)):'Unavailable'}</small>
      </button>
      ${favorite(app.id)?'<span class="launch-star" aria-label="Favorite">★</span>':''}
      <button class="launch-more" aria-label="Options for ${esc(app.title)}" aria-haspopup="dialog">•••</button>
    </article>`;
  }
  function appOptions(app) {
    const dlg=document.createElement('dialog');
    dlg.className='launch-options';
    dlg.setAttribute('aria-label',app.title);
    const title=document.createElement('strong');
    title.textContent=app.title;dlg.append(title);
    function option(label,fn) {
      const b=document.createElement('button');b.textContent=label;
      b.onclick=()=>{dlg.close();fn();};dlg.append(b);
    }
    const user=app.origin==='user';
    if(app.availability?.available)option('Launch',()=>launchApp(app.id,app.metadata?.allow_working_directory?state.folder||'':''));
    option(favorite(app.id)?'Remove favorite':'Add to favorites',()=>toggleFavorite(app.id));
    option('Details',()=>{state.detailAppId=app.id;renderLibrary();});
    if(user){
      for(const [label,key] of [['Rename','title'],['Change icon','icon'],['Edit settings','command']]){
        option(label,()=>{openAppEditor(app.id);const el=root.querySelector('[name="'+key+'"]');el.closest('details')?.setAttribute('open','');el.focus();el.select();});
      }
      option('Duplicate',()=>openAppEditor('',app));
      option('Remove from Workdeck',()=>removeEditedApp(app.id));
    }else{
      const hidden=state.hidden.includes(app.id);
      option(hidden?'Show in Apps':'Hide from Apps',()=>{
        state.hidden=hidden?state.hidden.filter(x=>x!==app.id):[app.id,...state.hidden];if(hidden)state.category='All';
        saveList('workdeck-hidden:'+workdeckBase(),state.hidden);renderLibrary();
      });
    }
    option('Close',()=>{});
    dlg.onclose=()=>dlg.remove();dlg.onclick=e=>{if(e.target===dlg)dlg.close();};
    root.querySelector('.pda-shell').append(dlg);dlg.showModal();
  }
  function freshId(name) {
    let base=name.toLowerCase().replace(/[^a-z0-9._-]/g,'-').replace(/^[^a-z0-9]+/,'').slice(0,58)||'app';
    let id=base,n=2;
    while(state.catalog.some(a=>a.id===id)) id=base+'-'+n++;
    return id;
  }
  function filteredApps() {
    const query = state.query.trim().toLowerCase();
    let applications = state.catalog.filter(a=>state.category==='Hidden' ?
      a.origin!=='user'&&state.hidden.includes(a.id) : a.origin==='user'||!state.hidden.includes(a.id));
    applications.sort((a,b)=>Number(favorite(b.id))-Number(favorite(a.id)));
    if (state.availabilityFilter === 'available') applications = applications.filter(app => Boolean(app.availability?.available));
    else if (state.availabilityFilter === 'unavailable') applications = applications.filter(app => !app.availability?.available);
    if (['system', 'conda', 'module'].includes(state.sourceFilter)) applications = applications.filter(app => app.source === state.sourceFilter);
    else if (['administrator', 'user'].includes(state.sourceFilter)) applications = applications.filter(app => app.origin === state.sourceFilter);
    if (state.category === 'Favorites') applications = applications.filter(app => favorite(app.id));
    else if (state.category === 'Recent') applications = state.recents.map(id => applications.find(app => app.id === id)).filter(Boolean);
    else if (!['All','Hidden'].includes(state.category)) applications = applications.filter(app => app.category === state.category);
    if (query) {
      applications = applications.filter(app => [app.title, app.description, app.category, app.source, app.conda_env, (app.modules || []).join(' '), app.origin].join(' ').toLowerCase().includes(query));
    }
    return applications;
  }

  function detailMarkup() {
    const app = state.catalog.find(item => item.id === state.detailAppId);
    if (!app) return '';
    const availability = app.availability || {};
    const ready = Boolean(availability.available);
    const allowCwd = Boolean(app.metadata?.allow_working_directory);
    return `<aside class="pda-detail" aria-label="Application details"><div class="pda-detail-head"><div class="pda-app-icon">${icon(app)}</div><div><span class="pda-kicker">APPLICATION PROFILE</span><h2>${esc(app.title)}</h2><p>${esc(sourceLabel(app))}</p></div><button class="pda-icon" id="pda-detail-close" title="Close">×</button></div>
      <p class="pda-detail-description">${esc(app.description || 'Managed GUI application')}</p>
      <dl><dt>Status</dt><dd class="${ready ? 'ready' : 'missing'}">${esc(availability.message || availability.status || 'Unknown')}</dd><dt>Source</dt><dd>${esc(sourceLabel(app))}</dd>${app.conda_env ? `<dt>Conda environment</dt><dd>${esc(app.conda_env)}</dd>` : ''}${(app.modules || []).length ? `<dt>Modules</dt><dd>${esc(app.modules.join(', '))}</dd>` : ''}<dt>Catalog</dt><dd>${esc(app.origin || 'catalog')}</dd><dt>Window policy</dt><dd>${esc(app.metadata?.window_policy || 'preserve-and-center')}</dd><dt>Graphics</dt><dd>${esc(app.metadata?.graphics_profile || 'auto')}</dd></dl>
      ${allowCwd ? `<label class="pda-detail-cwd">Working directory<input id="pda-detail-working-directory" value="${esc(state.folder || app.working_directory || '')}" placeholder="Optional existing directory"></label>` : ''}
      <div class="pda-detail-actions"><button class="pda-btn" id="pda-detail-check">Check again</button><button class="pda-btn pda-primary" id="pda-detail-launch" data-launch-detail="${esc(app.id)}" ${ready ? '' : 'disabled'}>Launch ${esc(app.title)}</button></div>
    </aside>`;
  }

  function catalogManagerMarkup() {
    if (!state.editorOpen) return '';
    const app = state.copy || state.catalog.find(item => item.id === state.editingAppId && item.origin === 'user') || {};
    const source = app.source || 'system';
    const command = Array.isArray(app.command) ? app.command : [];
    const args = command.slice(1).join('\n');
    const policy = String(app.metadata?.window_policy || 'preserve-and-center');
    const validation = state.editorValidation;
    const validationMarkup = validation
      ? `<div class="pda-validation ${validation.ok ? 'ready' : 'missing'}"><strong>${validation.ok ? 'Validated' : 'Not ready'}</strong><span>${esc(validation.message || '')}</span>${validation.availability?.executable ? `<code>${esc(validation.availability.executable)}</code>` : ''}</div>`
      : '<div class="pda-validation" role="status"></div>';
    return `<dialog class="pda-catalog-editor" aria-label="Application manager"><div class="pda-editor-head"><div><h2>${state.editingAppId?'Edit app':'Add app'}</h2></div><button class="pda-icon" id="pda-editor-close" title="Close">×</button></div>
      <form id="pda-app-form"><div class="pda-form-grid">
        <label class="wide">Source<select name="source" id="pda-editor-source"><option value="system" ${source === 'system' ? 'selected' : ''}>Jupyter host executable</option><option value="conda" ${source === 'conda' ? 'selected' : ''}>Conda / Mamba / Micromamba</option><option value="module" ${source === 'module' ? 'selected' : ''}>Environment modules</option><option value="custom">Custom executable</option></select></label>
        <label class="wide" data-source-field="conda">Conda environment<input list="launch-envs" name="conda_env" value="${esc(app.conda_env || '')}" placeholder="Choose or type an environment"></label>
        <label class="wide" data-source-field="module">Modules in load order<input list="launch-envs" name="modules" value="${esc((app.modules || []).join(', '))}" placeholder="Choose or type module names, separated by commas"></label>
        <datalist id="launch-envs"></datalist>
        <label class="wide">Executable<input name="command" list="launch-cmds" required value="${esc(command[0] || '')}" placeholder="Choose a suggestion or type a command name"></label>
        <datalist id="launch-cmds"></datalist>
        <div class="wide" id="launch-suggestions"></div>
        <div class="wide" id="launch-browser"></div>
        <label class="wide">Name<input name="title" required maxlength="100" value="${esc(app.title || '')}"></label>
        <label class="wide launch-check"><input type="checkbox" name="accepts_files" ${app.metadata?.accepts_files===true?'checked':''}> Show in Files → Open with</label>
        <details class="wide" id="launch-advanced"><summary>Advanced settings</summary><div class="pda-form-grid">
        <label>Icon text<input name="icon" maxlength="24" placeholder="Auto" value="${esc(app.icon||'')}"></label>
        <label>Application ID<input name="id" required pattern="[a-z0-9][a-z0-9._\\-]{0,63}" value="${esc(app.id || '')}" ${state.editingAppId ? 'readonly' : ''}><small>Lowercase letters, numbers, dots, underscores, and hyphens.</small></label>
        <label>Category<input name="category" value="${esc(app.category || 'Other')}"></label>
        <label class="wide">Description<input name="description" value="${esc(app.description || '')}"></label>
        <label class="wide">Arguments (one per line)<textarea name="arguments">${esc(args)}</textarea></label>
        <label>Start in selected folder<select name="allow_working_directory"><option value="no">Use default</option><option value="yes" ${app.metadata?.allow_working_directory?'selected':''}>Allow folder from Files</option></select></label>
        <details class="wide"><summary>Window and graphics settings</summary><div class="pda-form-grid">
        <label>Window class hint<input name="window_class" value="${esc(app.window_class || '')}" placeholder="Optional; test launch can determine this"></label>
        <label>Placement<select name="window_policy">${[['preserve-and-center', 'Size desktop around app and center'], ['maximize-once', 'Maximize once'], ['preserve', 'Preserve native placement']].map(([value, label]) => `<option value="${value}" ${policy === value || ({'fit-or-center': 'preserve-and-center', center: 'preserve-and-center', maximize: 'maximize-once'})[policy] === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
        <label>Graphics<select name="graphics_profile">${['auto', 'software', 'host', 'virtualgl'].map(value => `<option value="${value}" ${String(app.metadata?.graphics_profile || 'auto') === value ? 'selected' : ''}>${value}</option>`).join('')}</select></label>
        <label>Viewer default<select name="viewer_default"><option value="fit">Fit entire desktop</option><option value="pixel" ${app.metadata?.viewer_default === 'pixel' ? 'selected' : ''}>1:1 pixels</option></select></label>
        <label>Desktop background<input name="desktop_background" value="${esc(app.metadata?.desktop_background || 'auto')}" placeholder="auto or #RRGGBB"></label>
        <label>Remote width<input name="framebuffer_width" type="number" min="320" max="3840" step="4" value="${esc(app.metadata?.framebuffer_width || 1280)}"></label>
        <label>Remote height<input name="framebuffer_height" type="number" min="220" max="2160" step="2" value="${esc(app.metadata?.framebuffer_height || 800)}"></label>
        <label>Window margin<input name="window_margin" type="number" min="0" max="256" value="${esc(app.metadata?.window_margin ?? 32)}"></label>
        <label>Startup grace seconds<input name="startup_grace_seconds" type="number" min="0" max="20" step="0.1" value="${esc(app.metadata?.startup_grace_seconds ?? 2)}"></label>
        </div></details>
        <button type="button" class="pda-btn" id="pda-validate-app">Check setup</button>
        </div></details>
      </div>${validationMarkup}<div class="pda-editor-actions"><div class="pda-spacer"></div><button type="button" class="pda-btn" id="pda-editor-cancel">Cancel</button><button type="submit" class="pda-btn pda-primary" id="pda-save-app">${state.editingAppId?'Save changes':'Add app'}</button></div></form></dialog>`;
  }

  function gridMarkup() {
    const applications = filteredApps();
    if (!applications.length) return `<div class="launch-empty"><strong>${state.catalog.length?'No matching apps':'Add your first app'}</strong>
      <p>${state.catalog.length?'Try another search or filter.':'Choose an installed program on the Jupyter host, in Conda or in a module.'}</p>
      <button class="pda-btn" data-add>＋ Add app</button></div>`;
    return applications.map(appCard).join('');
  }

  function sessionCard(session) {
    const app = session.app || {};
    return `<article class="pda-session-card"><div class="pda-session-icon">${icon(app)}</div><div><strong>${esc(app.title || session.app_id)}</strong><span><i></i>${esc(session.mode)} · ${formatAge(session.session_age)}</span></div><button class="pda-btn" data-open-session="${esc(session.session_id)}">Open</button><button class="pda-icon danger" data-stop-session="${esc(session.session_id)}" title="Stop">×</button></article>`;
  }
  function formatAge(seconds) {
    const value = Number(seconds || 0);
    if (value < 60) return value + 's';
    if (value < 3600) return Math.floor(value / 60) + 'm';
    return Math.floor(value / 3600) + 'h ' + Math.floor((value % 3600) / 60) + 'm';
  }

  function libraryMarkup() {
    const categories = ['All','Favorites','Recent',...(state.hidden.length?['Hidden']:[]), ...state.categories];
    const options=(pairs,key)=>pairs.map(([v,t])=>`<option value="${esc(v)}" ${v===key?'selected':''}>${esc(t)}</option>`).join('');
    return `<section class="pda-library">
      ${state.folder?`<div class="launch-folder">Folder · ${esc(state.folder)} <button class="pda-btn" id="pda-clear-folder">Clear</button></div>`:''}
      <div class="launch-controls"><input id="pda-search" type="search" aria-label="Search apps" value="${esc(state.query)}" placeholder="Search apps">
      <select aria-label="Collection" id="launch-collection">${options(categories.map(c=>[c,c==='All'?'All apps':c]),state.category)}</select>
      <details class="launch-filters"><summary>Filters</summary><div>
      <select aria-label="Source filter" id="pda-source-filter">${options([['all','All sources'],['system','Jupyter host'],['conda','Conda'],['module','Module'],['administrator','Site catalog'],['user','User catalog']],state.sourceFilter)}</select>
      <select aria-label="Availability" id="launch-status">${options([['all','Any status'],['available','Available'],['unavailable','Unavailable']],state.availabilityFilter)}</select></div></details></div>
      ${state.warnings.length ? `<div class="pda-warning">${state.warnings.map(esc).join('<br>')}</div>` : ''}
      <div class="pda-grid">${gridMarkup()}</div>
      ${state.sessions.length?`<section class="pda-running"><div class="pda-section-title">Running sessions</div><div class="pda-session-strip">${state.sessions.map(sessionCard).join('')}</div></section>`:''}
      ${detailMarkup()}${catalogManagerMarkup()}
    </section>`;
  }

  function sessionMarkup() {
    const session = state.current;
    const app = session?.app || {};
    return `<section class="pda-session-view">
      <div class="pda-session-toolbar"><div class="pda-session-identity"><span class="pda-app-icon mini">${icon(app)}</span><div><strong>${esc(app.title || session.app_id)}</strong><span><i></i>${esc(session.mode)} · ${esc(sourceLabel(app))}</span></div></div><span class="pda-view-label">${state.viewMode === 'desktop' ? 'Diagnostic view — complete X11 desktop' : 'Application view'}</span><div class="pda-spacer"></div><button class="pda-btn" id="pda-immersive">Immersive view</button><button class="pda-btn" id="pda-reconnect">Reconnect</button><button class="pda-btn" id="pda-restart-session">Restart</button><button class="pda-btn danger" id="pda-stop-session">Stop application</button></div>
      <div class="pda-viewer" id="pda-viewer"><div class="pda-stage" id="pda-stage"><div class="pda-loader"></div><strong>Connecting application viewer…</strong><span id="pda-stage-message">Preparing noVNC</span></div></div>
      <div class="pda-immersive-controls" aria-label="Immersive viewer controls"><button class="pda-btn" id="pda-exit-immersive">Exit immersive</button><button class="pda-btn" id="pda-exit-fullscreen">Exit fullscreen</button><button class="pda-btn danger" id="pda-stop-overlay">Stop application</button></div>
      <div class="pda-lens" id="pda-lens" data-open="${state.lensOpen}"><button class="pda-lens-puck" id="pda-lens-puck" title="Viewer tools">◉</button><div class="pda-lens-panel"><div class="pda-view-mode" role="group" aria-label="Viewer source"><button class="${state.viewMode === 'application' ? 'active' : ''}" id="pda-application-view" ${session.application_region?.available ? '' : 'disabled'}>Application</button><button class="${state.viewMode === 'desktop' ? 'active' : ''}" id="pda-desktop-view" title="Diagnostic view — complete X11 desktop">Show full remote desktop</button></div><div><button data-lens="fit">Fit</button><button data-lens="crop" title="Crop edges to fill the viewer">Crop to fill</button><button data-lens="pixel">1:1</button><button id="pda-reset-view">Reset</button></div><div><button id="pda-zoom-out">−</button><span id="pda-zoom-label">${Math.round(state.zoom * 100)}%</span><button id="pda-zoom-in">+</button></div><div><button data-lens="sync" title="Advanced: explicitly resize the remote desktop. Normal viewer controls do not resize the application.">Resize remote desktop</button></div></div></div>
      <footer class="pda-session-status"><span><i></i>${esc(session.state || 'running')}</span><span>Viewer ${esc(state.viewerTransport)}</span><span>${esc(session.viewer?.renderer || 'viewer')}</span></footer>
      <pre class="pda-diagnostics ${state.diagnosticsOpen ? '' : 'pda-hidden'}" id="pda-diagnostics-panel"></pre>
    </section>`;
  }

  function renderBootShell() {
    root.innerHTML = shellStart() + topbar() + `<section class="pda-boot" aria-live="polite"><div class="pda-loader"></div><strong>Loading Workdeck Apps…</strong><span>Reading catalog and active sessions</span></section></main>`;
    const shell = root.querySelector('.pda-shell');
    if (Shell && shell) Shell.apply(shell, state.style, state.appearance, state.density);
    bindCommon();
  }

  function render() {
    disconnectViewer(true);
    root.innerHTML = shellStart() + topbar() + (state.current ? sessionMarkup() : libraryMarkup()) + '</main>';
    const shell = root.querySelector('.pda-shell');
    if (Shell && shell) Shell.apply(shell, state.style, state.appearance, state.density);
    bindCommon();
    if (state.current) { bindSession(); mountViewer(); } else bindLibrary();
    setBusy(state.busy);
  }
  function renderLibrary() { if (!state.current) render(); }

  function bindCommon() {
    document.getElementById('pda-library')?.addEventListener('click', openLibrary);
    document.getElementById('pda-back')?.addEventListener('click', openLibrary);
    document.getElementById('pda-manage-apps')?.addEventListener('click', () => openAppEditor(''));
    document.getElementById('pda-menu')?.addEventListener('click', () => {
      state.menuOpen = !state.menuOpen;
      document.getElementById('pda-menu-panel')?.classList.toggle('pda-hidden', !state.menuOpen);
    });
    document.getElementById('pda-style')?.addEventListener('change', event => { state.style = Shell ? Shell.setStyle(event.target.value) : event.target.value; render(); });
    document.getElementById('pda-appearance')?.addEventListener('change', event => { state.appearance = Shell ? Shell.setAppearance(event.target.value) : event.target.value; render(); });
    document.getElementById('pda-density')?.addEventListener('change', event => { state.density = Shell ? Shell.setDensity(event.target.value) : event.target.value; render(); });
    document.getElementById('pda-refresh')?.addEventListener('click', () => refreshAll(true));
    document.getElementById('pda-fullscreen')?.addEventListener('click', toggleFullscreen);
    document.getElementById('pda-diagnostics')?.addEventListener('click', showDiagnostics);
    document.getElementById('pda-catalog-info')?.addEventListener('click', () => showError(state.catalogSources.length ? ('Catalog sources: ' + state.catalogSources.join(' · ')) : 'No administrator or user catalog manifests are loaded'));
  }

  function bindLibraryResults(scope = root) {
    scope.querySelectorAll('[data-add]').forEach(b=>b.onclick=()=>openAppEditor());
    scope.querySelectorAll('[data-app-id]').forEach(tile=>{
      const show=e=>{e.preventDefault();appOptions(state.catalog.find(a=>a.id===tile.dataset.appId));};
      tile.oncontextmenu=show;tile.querySelector('.launch-more').onclick=show;
    });
    scope.querySelectorAll('[data-details]').forEach(button => button.addEventListener('click', () => { state.detailAppId = button.dataset.details; renderLibrary(); }));
    scope.querySelectorAll('[data-launch]').forEach(button => button.addEventListener('click', () => {
      const app=state.catalog.find(a=>a.id===button.dataset.launch);
      return launchApp(button.dataset.launch,app?.metadata?.allow_working_directory?state.folder||'':'');
    }));
    scope.querySelectorAll('[data-open-session]').forEach(button => button.addEventListener('click', () => openSession(button.dataset.openSession)));
    scope.querySelectorAll('[data-stop-session]').forEach(button => button.addEventListener('click', () => stopSession(button.dataset.stopSession, false)));
    if (scope !== root) return;
    document.getElementById('pda-detail-close')?.addEventListener('click', () => { state.detailAppId = ''; renderLibrary(); });
    document.getElementById('pda-detail-check')?.addEventListener('click', () => refreshAll(true));
    document.getElementById('pda-editor-close')?.addEventListener('click', closeAppEditor);
    document.getElementById('pda-editor-cancel')?.addEventListener('click', closeAppEditor);
    document.getElementById('pda-app-form')?.addEventListener('submit', saveAppFromForm);
    document.getElementById('pda-app-form')?.addEventListener('input', invalidateEditorValidation);
    document.getElementById('pda-editor-source')?.addEventListener('change', updateEditorSourceFields);
    document.getElementById('pda-validate-app')?.addEventListener('click', validateAppForm);

    document.getElementById('pda-detail-launch')?.addEventListener('click', button => {
      const workingDirectory = document.getElementById('pda-detail-working-directory')?.value || '';
      launchApp(button.currentTarget.dataset.launchDetail, workingDirectory);
    });
    const form=document.getElementById('pda-app-form');
    if(!form?.elements)return;
    const dialog=form.closest('dialog');
    dialog.oncancel=e=>{e.preventDefault();if(!state.busy)closeAppEditor();};
    dialog.showModal();

    form.addEventListener('invalid',e=>e.target.closest('details')?.setAttribute('open',''),true);
    if(!state.editingAppId){
      const id=form.elements.namedItem('id'),title=form.elements.namedItem('title');
      id.oninput=()=>{id.dataset.manual='yes';};title.oninput=()=>{title.dataset.manual='yes';};
      form.elements.namedItem('command').oninput=e=>{
        const name=e.target.value.trim().split('/').pop();
        if(!id.dataset.manual)id.value=freshId(name);
        if(!title.dataset.manual)title.value=state.choices?.find(a=>a.command===e.target.value)?.title||name;
        if(!form.elements.accepts_files.dataset.manual)form.elements.accepts_files.checked=/^(code|codium|kate|gedit|mousepad|geany|libreoffice|soffice|okular|evince|vlc|eog|gimp|inkscape|pymol|ovito|vmd|vesta|paraview|spyder|rstudio|krita)$/i.test(name);
      };
    }
    form.elements.accepts_files.onchange=e=>e.target.dataset.manual='yes';
    form.elements.conda_env.onchange=()=>suggest(form,true);
    form.elements.modules.onchange=()=>suggest(form,true);
    form.elements.command.focus();
    updateEditorSourceFields();
  }

  function updateSearchResults() {
    if (state.current) return;
    const grid = root.querySelector('.pda-grid');
    if (grid) { grid.innerHTML = gridMarkup(); bindLibraryResults(grid); }
  }
  function bindLibrary() {
    document.getElementById('pda-clear-folder')?.addEventListener('click',()=>{state.folder='';renderLibrary();});
    document.getElementById('pda-search')?.addEventListener('input', event => { state.query = event.target.value; updateSearchResults(); });
    document.getElementById('launch-collection')?.addEventListener('change',e=>{state.category=e.target.value;renderLibrary();});
    document.getElementById('launch-status')?.addEventListener('change',e=>{state.availabilityFilter=e.target.value;renderLibrary();});
    document.getElementById('pda-source-filter')?.addEventListener('change', event => { state.sourceFilter = event.target.value; renderLibrary(); });
    bindLibraryResults();
  }
  function bindSession() {
    document.getElementById('pda-application-view')?.addEventListener('click', () => setViewMode('application'));
    document.getElementById('pda-desktop-view')?.addEventListener('click', () => setViewMode('desktop'));
    document.getElementById('pda-immersive')?.addEventListener('click', toggleImmersive);
    document.getElementById('pda-exit-immersive')?.addEventListener('click', () => setImmersive(false));
    document.getElementById('pda-exit-fullscreen')?.addEventListener('click', toggleFullscreen);
    document.getElementById('pda-stop-overlay')?.addEventListener('click', () => stopSession(state.current.session_id, true));
    document.getElementById('pda-reconnect')?.addEventListener('click', mountViewer);
    document.getElementById('pda-restart-session')?.addEventListener('click', restartSession);
    document.getElementById('pda-stop-session')?.addEventListener('click', () => stopSession(state.current.session_id, true));
    document.getElementById('pda-lens-puck')?.addEventListener('click', () => { state.lensOpen = !state.lensOpen; document.getElementById('pda-lens').dataset.open = String(state.lensOpen); });
    root.querySelectorAll('[data-lens]').forEach(button => button.addEventListener('click', () => setLens(button.dataset.lens)));
    document.getElementById('pda-reset-view')?.addEventListener('click', resetView);
    document.getElementById('pda-zoom-in')?.addEventListener('click', () => setZoom(state.zoom + 0.1));
    document.getElementById('pda-zoom-out')?.addEventListener('click', () => setZoom(state.zoom - 0.1));
  }

  function openAppEditor(appId = '',copy=null) {
    state.copy=copy?{...copy,id:freshId(copy.id),title:copy.title.slice(0,93)+' copy'}:null;
    state.menuOpen=false;
    state.editingAppId = String(appId || '');
    state.editorOpen = true;
    state.editorValidated = false;
    state.editorValidation = null;
    state.detailAppId = '';
    renderLibrary();
  }
  function closeAppEditor() {
    state.editorOpen = false;
    state.editingAppId = '';
    state.editorValidated = false;
    state.editorValidation = null;
    renderLibrary();
  }
  function updateEditorSourceFields() {
    const source = document.getElementById('pda-editor-source')?.value || 'system';
    root.querySelectorAll('[data-source-field]').forEach(field => field.classList.toggle('pda-hidden', field.dataset.sourceField !== source));
    const form=document.getElementById('pda-app-form');
    if(form?.elements)suggest(form,false);

  }
  async function suggest(form, selected, refresh=false) {
    const source=form.elements.source.value;
    const selection=selected?(source==='conda'?form.elements.conda_env.value:form.elements.modules.value).trim():'';
    const stage=form.querySelector('#launch-suggestions'), picker=form.querySelector('#launch-browser');
    const ticket=state.discovery=Symbol();
    if(form.dataset.source&&form.dataset.source!==source){
      form.elements.command.value='';
      form.elements.command.dispatchEvent(new Event('input',{bubbles:true}));
    }
    form.dataset.source=source;
    state.choices=[];
    const cmds=form.querySelector('#launch-cmds'), envs=form.querySelector('#launch-envs');
    cmds.replaceChildren();if(!selected)envs.replaceChildren();
    stage.replaceChildren();picker.replaceChildren();
    function control(parent,title,fn) {
      const b=document.createElement('button');b.type='button';b.textContent=title;b.onclick=fn;
      parent.append(b);return b;
    }
    function choose(cmd){
      form.elements.command.value=cmd;
      form.elements.command.dispatchEvent(new Event('input',{bubbles:true}));
      form.elements.command.focus();
    }
    if(source==='custom'){
      stage.textContent='Enter an absolute path on the Jupyter host.';
      const browser=P.managed&&window.parent.WorkdeckHost?.browseApps;
      if(browser) {
        const stack=[];
        async function browse(path){
          try{
            const listing=await browser(path);
            if(ticket!==state.discovery)return;
            picker.replaceChildren();
            if(stack.length)control(picker,'← Back',()=>browse(stack.pop()));
            control(picker,'Close browser',()=>picker.replaceChildren());
            const list=document.createElement('div');picker.append(list);
            for(const item of listing.items){
              const folder=item.type==='directory';
              if(!folder&&item.type!=='file')continue;
              control(list,(folder?'▸ ':'')+item.name,()=>{
                if(folder){stack.push(listing.path);browse(item.path);}
                else{choose(item.path);picker.replaceChildren();}
              });
            }
          }catch(e){picker.textContent=e.message;}
        }
        control(stage,'Browse project',()=>browse());
      }
      return;
    }
    stage.textContent='Looking for suggestions…';
    try{
      const data=await api('discover',{method:'POST',body:{source,selection,refresh}});
      if(ticket!==state.discovery||!form.isConnected)return;
      state.choices=data.apps;
      const option=(parent,value,label)=>{
        const el=document.createElement('option');el.value=value;el.label=label;parent.append(el);
      };
      if(!selected)for(const e of data.options)option(envs,e,e);
      for(const a of data.apps)option(cmds,a.command,a.title);
      stage.replaceChildren();
      if(data.apps.length){
        for(const a of data.apps.slice(0,6))control(stage,a.title,()=>choose(a.command)).title=a.command;
      }else stage.textContent=source!=='system'&&!selection?'Select an environment or module above, or type its name.':'No suggestions. Enter the executable name above.';
      control(stage,'Rescan',()=>suggest(form,selected,true));
    }catch(e){if(ticket===state.discovery)stage.textContent=e.message+' You can still type the executable.';}
  }

  function invalidateEditorValidation() {
    if (!state.editorOpen) return;
    state.editorValidated = false;
    state.editorValidation = null;
    const save = document.getElementById('pda-save-app');
    if (save) save.disabled = false;
    const validation = root.querySelector('.pda-validation');
    if (validation) validation.innerHTML = '';
  }
  function manifestFromForm(form) {
    const values = Object.fromEntries(new globalThis.FormData(form).entries());
    const source = values.source==='custom'?'system':String(values.source || 'system');
    const args = String(values.arguments || '').split(/\r?\n/).map(value => value.trim()).filter(Boolean);
    const manifest = {
      id: String(values.id || '').trim(), title: String(values.title || '').trim(), description: String(values.description || ''),
      category: String(values.category || 'Other'), source, command: [String(values.command || '').trim(), ...args], icon: String(values.icon||''),
      window_class: String(values.window_class || ''), metadata: {
        accepts_files: values.accepts_files==='on',
        allow_working_directory: values.allow_working_directory==='yes',
        window_policy: String(values.window_policy || 'preserve-and-center'),
        desktop_background: String(values.desktop_background || 'auto'),
        startup_grace_seconds: Number(values.startup_grace_seconds || 2),
        framebuffer_width: Number(values.framebuffer_width || 1280), framebuffer_height: Number(values.framebuffer_height || 800),
        window_margin: Number(values.window_margin || 32), graphics_profile: String(values.graphics_profile || 'auto'),
        viewer_default: String(values.viewer_default || 'fit'),
      },
    };
    if (source === 'conda') manifest.conda_env = String(values.conda_env || '').trim();
    if (source === 'module') manifest.modules = String(values.modules || '').split(',').map(value => value.trim()).filter(Boolean);
    return manifest;
  }
  function updateEditorValidationResult() {
    const validation = root.querySelector('.pda-validation');
    const save = document.getElementById('pda-save-app');
    if (save) save.disabled = state.busy;
    if (!validation) return;
    const result = state.editorValidation;
    validation.classList.toggle('ready', Boolean(result?.ok));
    validation.classList.toggle('missing', Boolean(result && !result.ok));
    if (!result) {
      validation.innerHTML = '<strong>Validation required</strong><span>Workdeck will resolve the environment and executable before saving.</span>';
      return;
    }
    validation.innerHTML = `<strong>${result.ok ? 'Validated' : 'Not ready'}</strong><span>${esc(result.message || '')}</span>${result.availability?.executable ? `<code>${esc(result.availability.executable)}</code>` : ''}`;
  }
  async function validateAppForm() {
    const form = document.getElementById('pda-app-form');
    if (!form || !form.reportValidity()) return;
    if(form.elements?.source?.value==='custom'&&!form.elements.command.value.startsWith('/')){
      state.editorValidated=false;
      state.editorValidation={ok:false,message:'Enter an absolute path or browse the project.'};
      updateEditorValidationResult();return;
    }
    // Capture the complete form before setBusy disables controls. Disabled fields
    // are intentionally omitted by FormData, which previously made a populated
    // Application ID arrive at the server as an empty value.
    const manifest = manifestFromForm(form);
    setBusy(true);
    try {
      const result = await api('catalog/validate', {method: 'POST', body: {manifest}});
      state.editorValidated = Boolean(result.ok);
      state.editorValidation = result;
    } catch (error) {
      state.editorValidated = false;
      state.editorValidation = {ok: false, message: error.message};
    } finally {
      setBusy(false);
      updateEditorValidationResult();
    }
  }
  async function saveAppFromForm(event) {
    event.preventDefault();
    const form=event.currentTarget;
    if(!state.editingAppId && state.catalog.some(app=>app.id===manifestFromForm(form).id)){
      const id=form.elements.namedItem('id');id.closest('details').open=true;id.focus();
      state.editorValidation={ok:false,message:'This ID is in use. Choose another.'};updateEditorValidationResult();return;
    }
    if(state.busy)return;
    if (!state.editorValidated) await validateAppForm();
    if (!state.editorValidated || form.isConnected===false) return;
    // Serialize before disabling the form for the same reason as validation.
    const manifest = manifestFromForm(form);
    setBusy(true);
    try {
      await api('catalog/apps', {method: 'POST', body: {manifest,create:!state.editingAppId}});
      state.category='All';state.query='';state.sourceFilter='all';state.availabilityFilter='all';
      state.editorOpen = false; state.editingAppId = ''; state.editorValidated = false; state.editorValidation = null;
      await refreshAll(false);
    } catch (error) { state.editorValidation={ok:false,message:error.message};updateEditorValidationResult();showError(error.message); } finally { setBusy(false); }
  }
  async function removeEditedApp(id=state.editingAppId) {
    if (!id || !confirm('Remove '+id+' from Workdeck? The installed software stays on the host.')) return;
    setBusy(true);
    try {
      await api('catalog/apps/' + encodeURIComponent(id) + '/remove', {method: 'POST', body: {}});
      state.editorOpen = false; state.editingAppId = '';
      state.favorites=state.favorites.filter(x=>x!==id);saveList(FAVORITES_KEY,state.favorites);
      state.recents=state.recents.filter(x=>x!==id);saveList(RECENTS_KEY,state.recents);
      await refreshAll(false);
    } catch (error) { showError(error.message); } finally { setBusy(false); }
  }

  function applyCatalog(catalog) {
    state.catalog = catalog.apps || [];
    state.categories = catalog.categories || [];
    state.warnings = catalog.warnings || [];
    state.catalogSources = catalog.catalog_sources || [];
    state.adminCatalogDirs = catalog.admin_catalog_dirs || [];
    state.supportedSources = catalog.supported_sources || [];
    state.catalogPath = catalog.catalog_path || '';
  }
  async function refreshAll(forceRefresh = false, showBusy = true) {
    if (showBusy) setBusy(true);
    try {
      const catalogRequest = forceRefresh ? api('refresh', {method: 'POST', body: {}}) : api('catalog');
      const [catalog, sessions] = await Promise.all([catalogRequest, api('sessions')]);
      applyCatalog(catalog);
      state.sessions = sessions.sessions || [];
      reconcileCurrentSession(state.sessions, true);
      render();
    } catch (error) {
      showError(error.message);
      throw error;
    } finally { if (showBusy) setBusy(false); }
  }

  function sessionSignature(sessions) {
    return sessions.map(session => `${session.session_id}:${session.state}:${session.running}`).sort().join('|');
  }
  function viewerTransition(previous, updated) {
    return {
      becameAvailable: !Boolean(previous?.viewer_available) && Boolean(updated?.viewer_available),
      rendererChanged: previous?.viewer?.renderer !== updated?.viewer?.renderer,
      shouldMount: Boolean(updated?.viewer_available) && (!state.rfb || state.viewerTransport !== 'connected'),
    };
  }
  function reconcileCurrentSession(sessions, immediate = false) {
    if (!state.current) return;
    const previous = state.current;
    const updated = sessions.find(session => session.session_id === previous.session_id);
    if (updated) {
      const transition = viewerTransition(previous, updated);
      state.current = updated;
      if (!state.viewModeManual && updated.application_region?.available) state.viewMode = 'application';
      if (state.viewMode === 'application' && !updated.application_region?.available) state.viewMode = 'desktop';
      state.missingPolls = 0;
      updateSessionStatus();
      applyLens();
      if ((transition.becameAvailable || transition.rendererChanged || transition.shouldMount) && document.getElementById('pda-viewer')) mountViewer();
      return;
    }
    state.missingPolls += 1;
    if (immediate || state.missingPolls >= MISSING_CONFIRMATIONS) {
      disconnectViewer(true);
      state.current = null;
      state.missingPolls = 0;
      render();
      showError('The application session is no longer running.');
    }
  }
  async function pollSessions() {
    if (state.polling || state.busy || document.hidden) return;
    state.polling = true;
    try {
      const previous = sessionSignature(state.sessions);
      const result = await api('sessions');
      state.sessions = result.sessions || [];
      reconcileCurrentSession(state.sessions, false);
      updateRunningStatus();
      if (!state.current && !state.editorOpen && previous !== sessionSignature(state.sessions)) renderLibrary();
    } catch (_) {
      // A transient status error must not tear down the viewer or catalog.
    } finally { state.polling = false; }
  }
  function updateRunningStatus() {
    const status = document.getElementById('pda-running-status');
    if (status) status.innerHTML = `<i></i>${state.sessions.filter(session => session.running).length} running`;
  }
  function updateSessionStatus() {
    const updated = state.current;
    const status = root.querySelector('.pda-session-status');
    if (!updated || !status) return;
    const placement = updated.diagnostics?.resize?.application_window;
    let appLabel = '';
    if (placement) {
      if (placement.contained || placement.fitted) appLabel = `App visible ${placement.width || 0}×${placement.height || 0}`;
      else if (placement.centered) appLabel = `App centered ${placement.width || 0}×${placement.height || 0}`;
      else if (placement.matched) appLabel = `App identified ${placement.width || 0}×${placement.height || 0}`;
      else appLabel = 'App window not detected';
    }
    const region = updated.application_region || {};
    const regionLabel = region.available
      ? `Application ${region.width}×${region.height}${region.clipped ? ` · ${Math.round(Number(region.visible_fraction || 0) * 100)}% visible` : ''}`
      : 'Scanning application windows';
    const applicationButton = document.getElementById('pda-application-view');
    const desktopButton = document.getElementById('pda-desktop-view');
    if (applicationButton) {
      applicationButton.disabled = !region.available;
      applicationButton.classList.toggle('active', state.viewMode === 'application');
    }
    desktopButton?.classList.toggle('active', state.viewMode === 'desktop');
    status.innerHTML = `<span><i></i>${esc(updated.state || 'running')}</span><span>Viewer ${esc(state.viewerTransport || updated.viewer_state || 'disconnected')}</span><span>${esc(state.viewMode === 'application' ? regionLabel : `Desktop ${updated.width || 0}×${updated.height || 0}`)}</span>${placement ? `<span title="${esc(placement.method || '')}">${esc(appLabel)}</span>` : ''}<span>${esc(updated.viewer?.renderer || 'viewer')}</span>`;
  }

  function setBusy(value) {
    state.busy = Boolean(value);
    const shell = root.querySelector('.pda-shell');
    shell?.classList.toggle('pda-busy', state.busy);
    shell?.setAttribute('aria-busy', String(state.busy));
    root.querySelectorAll('button,select,input,textarea').forEach(control => {
      if(state.busy && !control.disabled){control.disabled=true;control.workdeckBusy=true;}
      else if(!state.busy&&control.workdeckBusy){control.disabled=false;control.workdeckBusy=false;}
    });

  }
  function viewportSize() {
    const viewer = document.getElementById('pda-viewer');
    if (viewer && ViewerGeometry) return ViewerGeometry.viewportSize(viewer);
    const rect = viewer?.getBoundingClientRect() || {width: 1100, height: 650};
    const width = Math.max(320, Math.floor(rect.width));
    const height = Math.max(220, Math.floor(rect.height));
    return {width: width - width % 4, height: height - height % 2};
  }

  async function launchApp(appId, workingDirectory = '') {
    setBusy(true);
    try {
      const session = await api('launch', {method: 'POST', body: {app_id: appId, mode: state.mode, width: 0, height: 0, working_directory: workingDirectory, appearance: state.appearance}});
      addRecent(appId);
      state.sessions = [session, ...state.sessions.filter(item => item.session_id !== session.session_id)];
      state.current = session;
      state.lensMode = session.app?.metadata?.viewer_default === 'pixel' ? 'pixel' : 'fit';
      state.viewMode = session.application_region?.available ? 'application' : 'desktop'; state.viewModeManual = false;
      state.zoom = 1;
      state.missingPolls = 0;
      render();
    } catch (error) { showError(error.message); } finally { setBusy(false); }
  }
  async function openSession(sessionId) {
    setBusy(true);
    try {
      state.current = await api('sessions/' + encodeURIComponent(sessionId));
      state.lensMode = 'fit'; state.viewMode = state.current.application_region?.available ? 'application' : 'desktop'; state.viewModeManual = false; state.zoom = 1; state.missingPolls = 0;
      render();
    } catch (error) { showError(error.message); } finally { setBusy(false); }
  }
  function openLibrary() {
    state.current = null; state.immersive = false; state.diagnosticsOpen = false; state.lensMode = 'fit'; state.viewMode = 'application'; state.viewModeManual = false; state.zoom = 1;
    render();
    pollSessions();
  }
  async function stopSession(sessionId, returnLibrary) {
    if (state.busy) return;
    state.lifecycle = 'stopping';
    setBusy(true);
    const wasCurrent = state.current?.session_id === sessionId;
    if (wasCurrent) disconnectViewer(true);
    try {
      const result = await api('sessions/' + encodeURIComponent(sessionId) + '/stop', {method: 'POST', body: {}});
      if (result.running || result.state === 'cleanup-failed') throw new Error(result.message || 'Application cleanup is incomplete. Open diagnostics and retry Stop.');
      state.sessions = state.sessions.filter(session => session.session_id !== sessionId);
      if (returnLibrary || wasCurrent) state.current = null;
      state.lifecycle = 'idle';
      render();
    } catch (error) {
      state.lifecycle = 'error';
      showError(error.message);
      if (wasCurrent && state.current) mountViewer();
    } finally { setBusy(false); }
  }
  async function restartSession() {
    if (!state.current || state.busy) return;
    state.lifecycle = 'restarting';
    setBusy(true);
    disconnectViewer(true);
    try {
      const oldId = state.current.session_id;
      const next = await api('sessions/' + encodeURIComponent(oldId) + '/restart', {method: 'POST', body: {width: 0, height: 0}});
      state.sessions = [next, ...state.sessions.filter(session => session.session_id !== oldId)];
      state.current = next; state.lifecycle = 'idle'; state.lensMode = 'fit'; state.viewMode = next.application_region?.available ? 'application' : 'desktop'; state.viewModeManual = false; state.zoom = 1;
      render();
    } catch (error) {
      state.lifecycle = 'error'; showError(error.message); if (state.current) mountViewer();
    } finally { setBusy(false); }
  }
  async function showDiagnostics() {
    if (!state.current) return;
    try {
      const data = await api('sessions/' + encodeURIComponent(state.current.session_id) + '/diagnostics');
      state.diagnosticsOpen = true;
      const panel = document.getElementById('pda-diagnostics-panel');
      if (panel) { panel.classList.remove('pda-hidden'); panel.textContent = JSON.stringify(data, null, 2); }
    } catch (error) { showError(error.message); }
  }

  function showError(message) {
    let box = root.querySelector('.pda-toast');
    if (!box) { box = document.createElement('div'); box.className = 'pda-toast'; root.appendChild(box); }
    box.textContent = String(message || 'Unknown Workdeck Apps error');
    box.classList.add('show');
    setTimeout(() => box.classList.remove('show'), 6000);
  }
  function disconnectViewer(intentional = false) {
    state.intentionalDisconnect = Boolean(intentional);
    state.mountToken += 1;
    clearTimeout(state.viewerStartupTimer);
    state.viewerStartupTimer = null;
    state.viewerStartupAttempts = 0;
    if (state.observer) { try { state.observer.disconnect(); } catch (_) {} state.observer = null; }
    if (state.canvasObserver) { try { state.canvasObserver.disconnect(); } catch (_) {} state.canvasObserver = null; }
    try { state.rfb?.disconnect(); } catch (_) {}
    state.rfb = null;
    state.viewerTransport = intentional ? 'disconnected' : state.viewerTransport;
    clearTimeout(state.resizeTimer);
    state.resizeInFlight = false;
    state.lastResizeKey = '';
  }
  function mountViewer() {
    const host = document.getElementById('pda-viewer');
    if (!host || !state.current) return;
    host.style.setProperty('--pda-session-background', String(state.current.desktop_background || ''));
    disconnectViewer(true);
    state.intentionalDisconnect = false;
    host.querySelectorAll('.pda-view-host,.pda-view-error').forEach(node => node.remove());
    const stage = document.getElementById('pda-stage');
    stage?.classList.remove('pda-hidden');
    const wrap = document.createElement('div'); wrap.className = 'pda-view-host'; host.insertBefore(wrap, stage);
    const viewer = state.current.viewer || {};
    if (!state.current.viewer_available) {
      showViewerStarting(state.current.message || 'The application is running while the viewer starts.');
      waitForViewerReady(state.current.session_id);
      return;
    }
    if (viewer.renderer === 'none') { failViewer('Viewer infrastructure is unavailable.'); return; }
    state.viewerTransport = 'connecting';
    updateSessionStatus();
    if (viewer.renderer === 'iframe') mountLocal(wrap, viewer.standalone_url);
    else if (viewer.renderer === 'direct-novnc') mountDirect(wrap, viewer);
    else failViewer('No viewer is available for this session.');
  }
  function mountLocal(host, source) {
    const frame = document.createElement('iframe');
    frame.className = 'pda-local-frame'; frame.allow = 'fullscreen; clipboard-read; clipboard-write'; frame.allowFullscreen = true; frame.src = source;
    frame.addEventListener('load', () => { state.viewerTransport = 'connected'; hideStage(); updateSessionStatus(); watchResize(); applyLens(); });
    frame.addEventListener('error', () => failViewer('Local noVNC viewer failed to load.'));
    host.appendChild(frame);
  }
  async function mountDirect(host, viewer) {
    const token = ++state.mountToken;
    try {
      const moduleUrl = resolveUrl(appsBase() + '/' + viewer.rfb_module_path);
      const socket = websocketUrl(appsBase() + '/' + viewer.websocket_path);
      const mod = await import(moduleUrl);
      if (token !== state.mountToken) return;
      const RFB = mod.default || mod.RFB || mod;
      const screen = document.createElement('div'); screen.className = 'pda-rfb-screen'; host.appendChild(screen);
      const rfb = new RFB(screen, socket);
      if (!ViewerGeometry?.bindInput?.(rfb)) {
        rfb.disconnect();
        throw new Error('Unsupported noVNC input mapping. Check the installed noVNC version.');
      }
      state.rfb = rfb;
      rfb.scaleViewport = false; rfb.resizeSession = false; rfb.viewOnly = false;
      rfb.addEventListener('connect', () => { state.intentionalDisconnect = false; state.viewerTransport = 'connected'; hideStage(); updateSessionStatus(); watchViewerSurface(screen); resetView(false); watchResize(); });
      rfb.addEventListener('disconnect', event => {
        if (token === state.mountToken && !state.intentionalDisconnect && state.lifecycle !== 'stopping' && state.lifecycle !== 'restarting') {
          handleViewerDisconnect(Boolean(event.detail?.clean));
        }
      });
      rfb.addEventListener('credentialsrequired', () => failViewer('VNC credentials were requested unexpectedly.'));
    } catch (error) { failViewer(error.stack || error.message || String(error)); }
  }
  function showViewerStarting(message) {
    state.viewerTransport = 'starting';
    const stage = document.getElementById('pda-stage');
    stage?.classList.remove('pda-hidden');
    const title = stage?.querySelector('strong');
    const detail = document.getElementById('pda-stage-message');
    if (title) title.textContent = 'Starting application viewer…';
    if (detail) detail.textContent = String(message || 'Waiting for noVNC infrastructure');
    updateSessionStatus();
  }
  function waitForViewerReady(sessionId) {
    clearTimeout(state.viewerStartupTimer);
    if (!sessionId || state.viewerStartupAttempts >= 30 || state.lifecycle === 'stopping') {
      if (state.viewerStartupAttempts >= 30) failViewer('The application is running, but the viewer did not become ready in time.');
      return;
    }
    state.viewerStartupAttempts += 1;
    state.viewerStartupTimer = setTimeout(async () => {
      if (!state.current || state.current.session_id !== sessionId) return;
      try {
        const latest = await api('sessions/' + encodeURIComponent(sessionId));
        const previous = state.current;
        state.current = latest;
        updateSessionStatus();
        if (latest.viewer_available) {
          state.viewerStartupAttempts = 0;
          mountViewer();
          return;
        }
        if (!latest.running || latest.state === 'application-exited') {
          failViewer(latest.message || 'The application exited.', 'Application exited', false);
          return;
        }
        if (previous.viewer?.renderer !== latest.viewer?.renderer) render();
        else waitForViewerReady(sessionId);
      } catch (_) { waitForViewerReady(sessionId); }
    }, 500);
  }
  function hideStage() { document.getElementById('pda-stage')?.classList.add('pda-hidden'); }
  function failViewer(message, title = 'Viewer connection failed', reconnect = true) {
    state.viewerTransport = title === 'Application exited' ? 'stopped' : 'failed';
    const host = document.getElementById('pda-viewer');
    document.getElementById('pda-stage')?.classList.add('pda-hidden');
    let box = host?.querySelector('.pda-view-error');
    if (!box && host) { box = document.createElement('div'); box.className = 'pda-view-error'; host.appendChild(box); }
    if (box) box.innerHTML = `<strong>${esc(title)}</strong><span>${esc(message)}</span>${reconnect ? '<button id="pda-error-reconnect">Reconnect</button>' : ''}`;
    document.getElementById('pda-error-reconnect')?.addEventListener('click', mountViewer);
    updateSessionStatus();
  }
  function setViewMode(mode) {
    if (mode === 'application' && !state.current?.application_region?.available) { showError('The application window has not been identified yet.'); return; }
    state.viewMode = mode === 'desktop' ? 'desktop' : 'application';
    state.viewModeManual = true;
    root.querySelectorAll('.pda-view-mode button').forEach(button => button.classList.toggle('active', (button.id === 'pda-application-view') === (state.viewMode === 'application')));
    const label = root.querySelector('.pda-view-label');
    if (label) label.textContent = state.viewMode === 'desktop' ? 'Diagnostic view — complete X11 desktop' : 'Application view';
    applyLens(); updateSessionStatus();
  }
  async function handleViewerDisconnect(clean) {
    state.viewerTransport = 'disconnected';
    updateSessionStatus();
    try {
      const latest = state.current ? await api('sessions/' + encodeURIComponent(state.current.session_id)) : null;
      if (latest) state.current = latest;
      if (latest?.state === 'application-exited') { failViewer(latest.message || 'The application exited.', 'Application exited', false); return; }
      if (latest?.viewer_available) { failViewer('Viewer transport disconnected. Reconnect to the existing application session.'); return; }
    } catch (_) {}
    failViewer('Viewer disconnected ' + (clean ? 'cleanly.' : 'unexpectedly.'));
  }
  function viewerSurface() { return document.querySelector('.pda-rfb-screen canvas') || document.querySelector('.pda-local-frame'); }
  function remoteDimensions(surface) {
    if (ViewerGeometry) return ViewerGeometry.remoteDimensions(surface, {width: state.current?.width || 1280, height: state.current?.height || 800});
    if (surface?.tagName === 'CANVAS' && surface.width && surface.height) return {width: Number(surface.width), height: Number(surface.height)};
    return {width: Number(state.current?.width || 1280), height: Number(state.current?.height || 800)};
  }
  function setLens(mode) {
    const allowed = new Set(['sync', 'fit', 'crop', 'pixel', 'zoom']);
    state.lensMode = allowed.has(mode) ? mode : 'fit';
    if (state.lensMode !== 'zoom') state.zoom = 1;
    if (state.lensMode === 'sync') { state.lensMode = 'fit'; syncSize(true); return; }
    applyLens();
  }
  function resetView(apply = true) { state.lensMode = 'fit'; state.zoom = 1; if (apply) applyLens(); }
  function setZoom(value) {
    state.lensMode = 'zoom'; state.zoom = Math.max(0.5, Math.min(2.5, Math.round(value * 10) / 10)); applyLens();
  }
  function scheduleLens() {
    if (state.lensFrame) cancelAnimationFrame(state.lensFrame);
    state.lensFrame = requestAnimationFrame(() => { state.lensFrame = 0; applyLens(); });
  }
  function applyLens() {
    const surface = viewerSurface();
    const host = document.getElementById('pda-viewer');
    if (!surface || !host) return;
    const remote = remoteDimensions(surface);
    const rect = host.getBoundingClientRect();
    const region = state.current?.application_region || {};
    const useApplication = state.viewMode === 'application' && region.available && surface.tagName === 'CANVAS';
    if (useApplication) {
      const geometryMode = state.lensMode === 'crop' ? 'fill' : state.lensMode;
      const result = ViewerGeometry?.applyRegion(surface, host, {
        mode: geometryMode, zoom: state.zoom, fallback: remote, region, resizeInFlight: state.resizeInFlight,
      });
      if (!result) return;
      state.pointerMapping = result;
      const shown = state.lensMode === 'pixel' ? 1 : state.lensMode === 'zoom' ? state.zoom : result.scale / Math.max(result.fitScale, 0.0001);
      const label = document.getElementById('pda-zoom-label'); if (label) label.textContent = Math.round(shown * 100) + '%';
      document.getElementById('pda-lens')?.setAttribute('data-mode', state.lensMode);
      root.querySelectorAll('[data-lens]').forEach(button => button.classList.toggle('active', button.dataset.lens === state.lensMode));
      return;
    }
    const geometryMode = state.lensMode === 'crop' ? 'fill' : state.lensMode;
    let result = ViewerGeometry ? ViewerGeometry.applySurface(surface, host, {mode: geometryMode, zoom: state.zoom, fallback: remote, resizeInFlight: state.resizeInFlight}) : null;
    if (!result) {
      const fit = Math.min(rect.width / remote.width, rect.height / remote.height);
      const fill = Math.max(rect.width / remote.width, rect.height / remote.height);
      const scale = geometryMode === 'fill' ? fill : geometryMode === 'pixel' ? 1 : geometryMode === 'zoom' ? fit * state.zoom : fit;
      surface.style.position = 'absolute'; surface.style.left = '50%'; surface.style.top = '50%'; surface.style.width = remote.width + 'px'; surface.style.height = remote.height + 'px'; surface.style.maxWidth = 'none'; surface.style.maxHeight = 'none'; surface.style.transformOrigin = 'center center'; surface.style.transform = `translate(-50%, -50%) scale(${Math.max(0.05, scale)})`;
      result = {scale, fitScale: fit};
    }
    state.pointerMapping = result;
    const shown = state.lensMode === 'pixel' ? 1 : state.lensMode === 'zoom' ? state.zoom : result.scale / Math.max(result.fitScale, 0.0001);
    const label = document.getElementById('pda-zoom-label'); if (label) label.textContent = Math.round(shown * 100) + '%';
    document.getElementById('pda-lens')?.setAttribute('data-mode', state.lensMode);
    root.querySelectorAll('[data-lens]').forEach(button => button.classList.toggle('active', button.dataset.lens === state.lensMode));
  }

  function watchViewerSurface(screen) {
    if (!window.MutationObserver) return;
    state.canvasObserver = new MutationObserver(scheduleLens);
    state.canvasObserver.observe(screen, {childList: true, subtree: true, attributes: true, attributeFilter: ['width', 'height']});
    let attempts = 0;
    const wait = () => { if (!screen.isConnected || attempts++ > 40) return; if (screen.querySelector('canvas')) applyLens(); else setTimeout(wait, 100); };
    wait();
  }
  function watchResize() {
    if (!window.ResizeObserver) return;
    state.observer = new ResizeObserver(scheduleLens);
    state.observer.observe(document.getElementById('pda-viewer'));
  }
  function syncSize(force) {
    clearTimeout(state.resizeTimer);
    state.resizeTimer = setTimeout(async () => {
      if (!state.current || state.resizeInFlight || !confirm('Resize the remote desktop to the current viewer? Some scientific applications may rearrange their windows.')) return;
      const size = viewportSize();
      const key = size.width + 'x' + size.height;
      if (!force && key === state.lastResizeKey) return;
      state.lastResizeKey = key; state.resizeInFlight = true; setBusy(true);
      try {
        const next = await api('sessions/' + encodeURIComponent(state.current.session_id) + '/resize', {method: 'POST', body: size});
        state.current = next; updateSessionStatus(); resetView();
        const app = next.diagnostics?.resize?.application_window;
        if (app && !app.success) showError(next.message || 'Remote desktop resized, but the application is not fully contained.');
      } catch (error) { showError('Remote desktop resize failed: ' + error.message); }
      finally { state.resizeInFlight = false; setBusy(false); setTimeout(applyLens, 60); }
    }, force ? 0 : 300);
  }
  function setImmersive(value) {
    state.immersive = Boolean(value);
    const shell = root.querySelector('.pda-shell');
    if (shell) shell.dataset.immersive = String(state.immersive);
    requestAnimationFrame(applyLens); setTimeout(applyLens, 120);
  }
  function toggleImmersive() { setImmersive(!state.immersive); }
  async function toggleFullscreen() {
    if (window.parent && window.parent !== window) {
      try {
        const frame = window.frameElement;
        const parentDocument = window.parent.document;
        if (frame?.requestFullscreen && parentDocument) {
          if (parentDocument.fullscreenElement === frame) await parentDocument.exitFullscreen();
          else await frame.requestFullscreen({navigationUI: 'hide'});
          return;
        }
      } catch (_) {}
      try { window.parent.postMessage({type: 'jupyter-workdeck-fullscreen-request'}, '*'); return; }
      catch (_) {}
    }
    const shell = root.querySelector('.pda-shell');
    try { if (!document.fullscreenElement) await shell.requestFullscreen({navigationUI: 'hide'}); else await document.exitFullscreen(); }
    catch (error) { showError(error.message); }
  }
  function setFullscreenState(active) {
    state.fullscreen = Boolean(active);
    const shell = root.querySelector('.pda-shell');
    if (shell) shell.dataset.fullscreen = String(state.fullscreen);
    scheduleLens(); setTimeout(scheduleLens, 80); setTimeout(scheduleLens, 240);
  }
  function handleFullscreenChange() { setFullscreenState(Boolean(document.fullscreenElement)); }
  function handleParentMessage(event) {
    const data = event.data || {};
    if (event.source !== window.parent || data.type !== 'jupyter-workdeck-fullscreen-state') return;
    if (data.error) { showError('Fullscreen failed: ' + data.error); return; }
    setFullscreenState(Boolean(data.active));
  }
  function handleViewerKeydown(event) {
    if (event.key !== 'Escape'||root.querySelector('dialog[open]')) return;
    if (state.immersive) { event.preventDefault(); setImmersive(false); return; }
    if (state.fullscreen) { event.preventDefault(); toggleFullscreen(); }
  }

  if (Shell) Shell.subscribe(change => {
    if (change.name === 'style') { state.style = Shell.normalizeStyle(change.value); render(); }
    else if (change.name === 'appearance') { state.appearance = Shell.normalizeAppearance(change.value); render(); }
    else if (change.name === 'density') { state.density = Shell.normalizeDensity(change.value); render(); }
    else if (change.name === 'system-appearance' && state.appearance === 'system') render();
  });
  document.addEventListener('fullscreenchange', handleFullscreenChange);
  window.addEventListener('message', handleParentMessage);
  window.addEventListener('keydown', handleViewerKeydown, true);
  document.addEventListener('fullscreenerror', event => showError('Fullscreen failed: ' + (event?.message || 'browser rejected the request')));
  document.addEventListener('visibilitychange', () => { if (!document.hidden) pollSessions(); });
  window.addEventListener('pagehide', () => disconnectViewer(true));
  window.addEventListener('beforeunload', () => disconnectViewer(true));

  if (globalThis.__WORKDECK_APPS_TEST_HOOKS__) {
    Object.assign(globalThis.__WORKDECK_APPS_TEST_HOOKS__, {
      manifestFromForm,
      validateAppForm,
      saveAppFromForm,
      setBusy,
      reconcileCurrentSession,
      mountViewer,
      waitForViewerReady,
      updateSessionStatus,
      viewerTransition,
      state,
    });
  }

  async function initialize() {
    renderBootShell();
    try { await refreshAll(false, false); }
    catch (error) {
      root.querySelector('.pda-boot span')?.replaceChildren(document.createTextNode('Initialization failed: ' + (error?.message || String(error))));
    }
    state.pollTimer = setInterval(pollSessions, POLL_INTERVAL_MS);
    const host=P.managed&&window.parent?.WorkdeckHost;
    if(host){
      globalThis.workdeckAppFolder=path=>{state.folder=path;openLibrary();};
      globalThis.workdeckOpenSession=id=>{state.folder='';openSession(id);};
      if(host.appFolder?.())globalThis.workdeckAppFolder(host.appFolder());
    }
    const sessionId=P.sessionId||(host&&host.app());
    if (sessionId && (P.sessionId||state.sessions.some(s=>s.session_id===sessionId))) {
      setTimeout(() => openSession(sessionId), 0);
    }
    if(host)setInterval(()=>{if(!state.busy)host.setApp(state.current?.session_id||'');},1300);
  }
  initialize();
})();
