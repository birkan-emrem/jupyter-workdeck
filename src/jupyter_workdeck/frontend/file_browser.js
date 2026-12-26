/* Directory updates, file selections and transfers share one navigation generation. */
(() => {
  'use strict';
  function install(env) {
    const { config: P, state: s, api, actions: A } = env;
    const host = P.managed ? window.parent.WorkdeckHost : null;
    const find = (q) => document.querySelector(q);
    const rows = () => Array.from(document.querySelectorAll('.filelist .row[data-path]'));
    const say = (message) => {
      s.msg = message;
      env.renderStatus();
    };
    const complain = (e) => {
      const message = e.message || String(e);
      say(message);
      env.notice(message, 5500);
    };
    let epoch = 0,
      busy = false,
      navigating = false,
      queued = false,
      syncing = false,
      lastLens = Date.now();
    let selected = new Set(),
      pivot = '',
      clipboard = null,
      focusTimer = 0,
      lastDir = s.path;

    document.documentElement.classList.toggle('wd-managed', !!P.managed);
    s.showHidden = false;
    s.searchEpoch = 0;
    s.pageInfo = P.listing;
    s.offset = 0;
    const signature = (items) => JSON.stringify(items.map((i) => [i.path, i.type, i.stamp, i.blocked]));
    const allSelected = () => s.items.filter((it) => selected.has(it.path));
    const validSelection = () => allSelected().filter((it) => !it.blocked && !it.is_symlink);
    const hidden = () => document.hidden || window.frameElement?.hidden;
    function anchor() {
      const box = find('.filelist');
      if (!box) return null;
      const top = box.getBoundingClientRect().top;
      const row = rows().find((r) => r.getBoundingClientRect().bottom > top + 1);
      return {
        scroll: box.scrollTop,
        path: row?.dataset.path,
        dy: row ? row.getBoundingClientRect().top - top : 0,
        focus: box.contains(document.activeElement) ? document.activeElement?.dataset.path : null,
      };
    }
    function afterList(saved) {
      const box = find('.filelist');
      if (!box) return;
      if (lastDir !== s.path) {
        saved = null;
        lastDir = s.path;
      }
      if (saved) {
        const visibleRows = rows();
        const match = visibleRows.find((r) => r.dataset.path === saved.path);
        box.scrollTop = saved.scroll;
        if (match)
          box.scrollTop += match.getBoundingClientRect().top - box.getBoundingClientRect().top - saved.dy;
        if (saved.focus)
          visibleRows.find((r) => r.dataset.path === saved.focus)?.focus({ preventScroll: true });
      } else box.scrollTop = 0;
      env.drag();
      installTools();
      paintSelection();
    }
    function paintSelection() {
      const items = new Set(env.list().map((it) => it.path));
      selected = new Set([...selected].filter((path) => items.has(path)));
      for (const row of rows()) {
        const on = selected.has(row.dataset.path);
        row.classList.toggle('selected', on);
        row.setAttribute('aria-selected', String(on));
      }
      const tray = find('.wd-items');
      if (!tray) return;
      const n = selected.size;
      if (s.selected && !items.has(s.selected.path)) s.selected = null;
      const toggle = tray.querySelector('[data-fcmd="select"]');
      const label = n ? String(n) + ' selected' : String(items.size) + ' items';
      if (toggle.textContent !== label) toggle.textContent = label;
      const parent = s.pageInfo || {};
      const info = tray.querySelector('.wd-page');
      const pageText =
        parent.truncated || s.offset
          ? s.offset + 1 + '–' + (s.offset + s.items.length) + ' / ' + parent.total
          : '';
      if (info.textContent !== pageText) info.textContent = pageText;
      tray.querySelector('[data-fcmd="prev"]').hidden = !s.offset;
      tray.querySelector('[data-fcmd="next"]').hidden = !parent.truncated;
      tray.querySelector('[data-fcmd="hidden"]').setAttribute('aria-pressed', String(!!s.showHidden));
      tray.querySelector('[data-fcmd="bookmark"]').setAttribute('aria-pressed', String(env.pinned(s.path)));
      tray.querySelector('[data-fcmd="paste"]').hidden = !clipboard;
      tray.querySelector('[data-fcmd="paste"]').title = clipboard
        ? 'Paste ' + clipboard.paths.length + ' items'
        : 'Paste';
      const box = find('.filelist');
      if (box) box.setAttribute('aria-multiselectable', 'true');
    }
    function clear() {
      selected.clear();
      pivot = '';
      s.selected = null;
    }
    function setSelection(it, extra, range) {
      const list = env.list();
      if (range && pivot) {
        const a = list.findIndex((i) => i.path === pivot),
          b = list.findIndex((i) => i.path === it.path);
        if (a >= 0 && b >= 0) {
          if (!extra) selected.clear();
          for (const row of list.slice(Math.min(a, b), Math.max(a, b) + 1)) selected.add(row.path);
        }
      } else {
        pivot = it.path;
        if (!extra) selected.clear();
        if (extra && selected.has(it.path)) selected.delete(it.path);
        else selected.add(it.path);
      }
      s.selected = selected.has(it.path) ? it : allSelected().at(-1) || null;
      paintSelection();
      say(
        selected.size === 1
          ? s.selected.name + ' selected · double-click to open'
          : selected.size + ' items selected',
      );
    }
    function updateSummary() {
      const badge = find('.wd-live');
      if (badge) {
        badge.classList.toggle('failed', !!s.listError);
        const desc =
          s.listError || (P.watch ? 'Watching' : 'Refreshed') + ' · ' + new Date().toLocaleTimeString();
        badge.title = desc;
        badge.setAttribute('aria-label', desc);
      }
    }
    function markChanged() {
      const tabs = Array.from(document.querySelectorAll('.tabbar .tab'));
      s.tabs.forEach((tab, i) => {
        const el = tabs[i];
        if (!el) return;
        el.classList.toggle('wd-outside', !!tab.external);
        if (tab.external) el.title = tab.external + ' · ' + tab.path;
      });
      const tab = env.activeTab();
      const panel = find('.preview');
      let strip = find('.wd-outside-note');
      if (!panel || !tab?.external) {
        strip?.remove();
        return;
      }
      if (strip?.dataset.key === tab.id + tab.external + String(!!tab.dirty)) return;
      strip?.remove();
      strip = document.createElement('div');
      strip.className = 'wd-outside-note';
      strip.dataset.key = tab.id + tab.external + String(!!tab.dirty);
      strip.setAttribute('role', 'status');
      strip.append(tab.external + (tab.dirty ? ' · Your draft is preserved.' : ' '));
      if (tab.external !== 'Missing on disk') {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'btn';
        button.textContent = tab.dirty ? 'Review' : 'Reload';
        button.onclick = async () => {
          if (tab.dirty) {
            env.review();
            return;
          }
          if (tab.saving) return;
          const it = { path: tab.path, name: tab.name, type: 'file', stamp: tab.newStamp };
          if (tab.kind === 'editor') await env.read(it);
          else await env.preview(it);
        };
        strip.append(button);
      }
      const close = document.createElement('button');
      close.type = 'button';
      close.className = 'btn';
      close.textContent = 'Dismiss';
      close.onclick = () => {
        tab.dismissedStamp = tab.newStamp;
        delete tab.external;
        markChanged();
      };
      strip.append(close);
      panel.insertBefore(strip, panel.querySelector('.tabpanes') || null);
    }
    async function checkTabs(generation) {
      const tabs = s.tabs
        .filter(
          (t) =>
            !t.untitled &&
            !t.generatedReport &&
            ['editor', 'preview'].includes(t.kind) &&
            t.path?.startsWith('/'),
        )
        .slice(0, 64);
      if (!tabs.length) return;
      const revisions = new Map(tabs.map((t) => [t, [t.stamp, t.path]]));
      const { stamps } = await api(A.CHANGES, { files: tabs.map((t) => t.path) });
      if (generation !== epoch) return;
      for (const t of tabs) {
        if (t.stamp !== revisions.get(t)[0] || t.path !== revisions.get(t)[1]) continue;
        if (!s.tabs.includes(t) || t.saving || !(t.path in stamps)) continue;
        const now = stamps[t.path];
        if (t.stamp === undefined) t.stamp = now;
        if ((now === t.stamp || t.dismissedStamp === now) && !(t.live && t.stamp !== now)) {
          if (!t.restoreConflict) delete t.external;
          continue;
        }
        t.newStamp = now;
        t.external = now === null ? 'Missing on disk' : 'Changed on disk';
        if (t.kind === 'preview' && t.live && now && t === env.activeTab()) {
          const before = t.preview;
          const params=before.viewer?{inspector:'open',topology:t.topology,sheet:before.viewer.sheet,dataset:t.dataset,tail:true}:{};
          const next = await api(A.PREVIEW, { path: t.path,...params });
          if (
            generation !== epoch ||
            !t.live ||
            t !== env.activeTab() ||
            t.preview !== before ||
            t.kind !== 'preview' ||
            !s.tabs.includes(t)
          )
            continue;
          const raw=['Raw','Hex'].includes(t.mode);
          if (!raw && (next.viewer?.notice || (before.view==='atoms' && next.view!=='atoms') ||
              (before.log&&!next.log) || (before.viewer?.positions&&!next.viewer?.positions) ||
              (before.viewer?.table&&!next.viewer?.table))) {
            t.external='Waiting for complete data';
            continue;
          }
          if (next.log || next.viewer) {
            t.preview = next;
            t.stamp = now;
            delete t.external;
            env.redraw(t);
          }
        }
      }
      markChanged();
    }
    function setListing(j, reset = false, force = false) {
      reset = reset || !!s.pageInfo?.deferred;
      const dirty = signature(j.items || []) !== signature(s.items);
      s.path = j.path;
      s.items = j.items || [];
      s.offset = j.offset || 0;
      s.pageInfo = j;
      s.listError = '';
      env.sync();
      for (const [name, enabled] of [
        ['goUp', env.canGoUp()],
        ['goBack', s.hidx > 0],
        ['goForward', s.hidx < s.history.length - 1],
      ]) {
        const button = find('.toolbar button[onclick="' + name + '()"]');
        if (button) button.disabled = !enabled;
      }
      if (reset) {
        clear();
        env.resetBase();
        s.filter = '';
        const input = find('.search');
        if (input) input.value = '';
      } else {
        if (s.selected) s.selected = s.items.find((it) => it.path === s.selected.path) || null;
        if (P.watch || P.snapshot) env.changed();
      }
      if (dirty || reset || force) {
        env.paint();
        if (reset) {
          env.sidebar();
          if (find('.filelist')) find('.filelist').scrollTop = 0;
        }
        if (!P.managed && P.watch) env.live();
      } else paintSelection();
      updateSummary();
    }
    async function poll(force = false) {
      if (!force && (hidden() || s.menu || s.dialog || find('dialog[open]'))) return;
      if (navigating || busy) {
        queued = queued || force;
        return;
      }
      busy = true;
      const generation = epoch,
        path = s.path;
      try {
        const j = await api(A.LIST, {
          path,
          offset: s.offset,
          known: force ? null : s.pageInfo?.fingerprint,
        });
        if (epoch !== generation || s.path !== path) return;
        if (j.unchanged) {
          s.listError = '';
          updateSummary();
        } else setListing(j, false, force);
        await checkTabs(generation);
        const interval = P.managed ? 30000 : Number(P.refresh) * 1000;
        if (P.sessionLens && (Date.now() - lastLens >= interval || s.sessionOpen)) {
          lastLens = Date.now();
          env.stats().catch(() => {});
        }
      } catch (e) {
        if (epoch === generation) {
          s.listError = e.message;
          updateSummary();
          if (force) complain(e);
        }
      } finally {
        busy = false;
        if (queued && !navigating) {
          queued = false;
          poll(true);
        }
      }
    }
    async function navigate(path = s.path, push = false, offset = null) {
      const moved = path !== s.path;
      if (!moved && offset === null) {
        await poll(true);
        return;
      }
      const generation = ++epoch;
      navigating = true;
      try {
        const j = await api(A.LIST, { path, offset: offset || 0 });
        if (generation !== epoch) return;
        if (push && moved) {
          s.history = s.history.slice(0, s.hidx + 1);
          s.history.push(j.path);
          s.hidx = s.history.length - 1;
        }
        setListing(j, true, true);
        say('Opened ' + (j.path.split('/').pop() || '/'));
        window.workdeckCheckpoint?.();
      } catch (e) {
        if (generation === epoch) complain(e);
      } finally {
        if (generation === epoch) {
          navigating = false;
          if (queued) {
            queued = false;
            poll(true);
          }
        }
      }
    }
    function regain() {
      if (hidden()) return;
      clearTimeout(focusTimer);
      focusTimer = setTimeout(() => {
        if (P.watch) poll();
      }, 110);
    }
    function toggleHidden() {
      s.showHidden = !s.showHidden;
      ++s.searchEpoch;
      s.wsSearchLoading = false;
      s.wsSearchResults = null;
      s.wsSearchQuery = '';
      navigate(s.path, false, 0);
    }
    function pick() {
      const items = validSelection();
      if (!items.length || items.length !== selected.size)
        throw new Error('Select ordinary, accessible files or folders.');
      return items;
    }
    function stage(op) {
      if (!P.actions) return;
      const items = pick();
      if (
        op === 'move' &&
        s.tabs.some(
          (t) =>
            items.some((i) => t.path === i.path || t.path?.startsWith(i.path + '/')) && (t.dirty || t.saving),
        )
      )
        throw new Error('Save or close drafts before cutting their files.');
      clipboard = { paths: items.map((i) => i.path), op };
      say(items.length + (op === 'copy' ? ' copied' : ' cut') + ' · Choose a destination and paste');
      paintSelection();
    }
    async function paste() {
      if (!P.actions || !clipboard || syncing) return;
      const { paths, op } = clipboard;
      if (
        op === 'move' &&
        s.tabs.some(
          (t) => paths.some((p) => t.path === p || t.path?.startsWith(p + '/')) && (t.dirty || t.saving),
        )
      )
        throw new Error('Save or close drafts before moving their files.');
      syncing = true;
      try {
        const data = await api(A.TRANSFER, { path: s.path, sources: paths, operation: op });
        if (op === 'move') {
          for (const entry of data.completed) env.moved(entry.source, entry.path);
          window.workdeckCheckpoint?.();
          clipboard = null;
        }
        await poll(true);
        const summary = data.completed.length + ' items ' + (op === 'move' ? 'moved' : 'copied');
        if (data.partial) throw new Error(summary + ' · Stopped. ' + data.message);
        say(summary);
      } finally {
        syncing = false;
      }
    }
    async function download(explicit) {
      const items = Array.isArray(explicit)?explicit:pick();
      say('Preparing download…');
      const res = await fetch(env.endpoint() + '/' + A.DOWNLOAD, {
        method: 'POST',
        headers: env.headers(),
        credentials: 'same-origin',
        body: JSON.stringify({ session_id: P.sessionId, sources: items.map((i) => i.path) }),
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.error || 'Download failed');
      }
      if (res.redirected || !res.headers.get('Content-Disposition')?.startsWith('attachment;')) {
        throw new Error('Expected a file download. Check the Jupyter login and proxy.');
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download =
        items.length > 1
          ? 'workdeck-selection.zip'
          : items[0].name + (items[0].type === 'directory' ? '.zip' : '');
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 20000);
      say('Download ready · ' + a.download);
    }
    async function upload(files) {
      if (!P.actions || syncing || !files.length) return;
      const path = s.path;
      syncing = true;
      let done = 0;
      try {
        for (const file of files) {
          if (file.size > 16777216) throw new Error('16 MiB per file. Use JupyterLab for larger uploads.');
          say('Uploading ' + file.name + '…');
          const bytes = new Uint8Array(await file.arrayBuffer());
          let text = '';
          for (let i = 0; i < bytes.length; i += 32768)
            text += String.fromCharCode(...bytes.subarray(i, i + 32768));
          await api(A.UPLOAD, { path, name: file.name, content: btoa(text) });
          done++;
        }
        say('Uploaded ' + done + ' file' + (done === 1 ? '' : 's'));
      } catch (e) {
        complain(new Error(done + ' uploaded · ' + e.message));
      } finally {
        syncing = false;
        if (path === s.path) await poll(true);
      }
    }

    const picker = document.createElement('input');
    picker.type = 'file';
    picker.multiple = true;
    picker.hidden = true;
    picker.id = 'wd-upload';
    picker.onchange = () => {
      upload([...picker.files]);
      picker.value = '';
    };
    document.body.appendChild(picker);
    const run = (fn) => {
      try {
        Promise.resolve(fn()).catch(complain);
      } catch (e) {
        complain(e);
      }
    };
    const currentFolder = () => ({
      type: 'directory',
      path: s.path,
      name: s.path.split('/').pop() || 'Root',
    });
    async function terminal() {
      const target =
        allSelected().length === 1 && allSelected()[0].type === 'directory' ? allSelected()[0].path : s.path;
      if (host?.shellHere) await host.shellHere(target);
    }
    function action(text, fn, tip = text) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = text;
      b.title = tip;
      b.setAttribute('aria-label', tip);
      b.onclick = (event) => {
        event.stopPropagation();
        run(fn);
      };
      return b;
    }
    // Remember only explicit choices for this project and this launcher definition.
    function association(it){
      const ext=it.name.includes('.')?it.name.split('.').pop():it.name;
      return 'workdeck-open:'+env.endpoint()+':'+P.safeRoot+':'+ext.toLowerCase();
    }
    function launcherKey(app){
      return JSON.stringify([app.id,app.origin,app.source,app.command,app.modules,app.conda_env,app.availability?.executable]);
    }
    let pendingLaunch=false;
    async function openWith(it,automatic=false){
      if(!host||!it||it.type!=='file')return false;
      const key=association(it);
      let saved='';
      try{saved=localStorage.getItem(key);}catch(_){}
      if(automatic&&!saved)return false;
      if(pendingLaunch)return true;
      if(s.tabs.some(t=>t.path===it.path&&t.dirty)){
        if(automatic)return false;
        say('Save your draft before opening this file in another app.');return true;
      }
      pendingLaunch=true;
      const base=env.endpoint()+'/apps/api/v1/';
      async function request(route,body){
        const res=await fetch(base+route,{method:body?'POST':'GET',headers:env.headers(),credentials:'same-origin',cache:'no-store',body:body?JSON.stringify(body):undefined});
        const data=await res.json();
        if(!res.ok||data.ok===false)throw new Error(data.message||'Application unavailable');
        return data;
      }
      async function launch(app,remember){
        const result=await request('launch',{app_id:app.id,open_file:it.path,session_id:P.sessionId,mode:'auto'});
        if(remember)try{localStorage.setItem(key,launcherKey(app));}catch(_){say('Preference could not be saved.');}
        host.viewApp(result.session_id);
      }
      try{
        const catalog=await request('catalog');
        let hidden=[];
        try{hidden=JSON.parse(localStorage.getItem('workdeck-hidden:'+env.endpoint())||'[]');}catch(_){}
        const apps=catalog.apps.filter(a=>a.availability?.available&&a.metadata?.accepts_files===true&&!hidden.includes(a.id));
        const matched=apps.find(a=>launcherKey(a)===saved);
        if(automatic&&matched){await launch(matched,false);return true;}
        if(automatic&&!matched){say('Preferred app unavailable. Using Workdeck.');return false;}
        const dlg=document.createElement('dialog');
        dlg.className='wd-open-with';dlg.setAttribute('aria-label','Open with');
        const el=(tag,txt)=>{const a=document.createElement(tag);a.textContent=txt;dlg.append(a);return a;};
        el('strong','Open '+it.name+' with');
        const lab=el('label',' Always use this choice for this file type');
        const remember=document.createElement('input');remember.type='checkbox';lab.prepend(remember);
        el('button','Workdeck preview').onclick=()=>{
          if(remember.checked)try{localStorage.removeItem(key);}catch(_){}
          dlg.close();env.preview(it);
        };
        function suggested(a){
          const cmd=a.command[0].split('/').pop().toLowerCase();
          const type=it.name.split('.').pop().toLowerCase();
          return [
            ['csv tsv ods xls xlsx docx odt pptx odp','libreoffice soffice'],
            ['png jpeg jpg gif svg tif tiff','eog gimp inkscape krita'],
            ['py txt md json js yaml','code codium kate gedit geany spyder mousepad'],
            ['pdf','okular evince'],['pdb xyz gro','pymol vmd ovito'],['poscar contcar vasp cif','vesta ovito'],
            ['vtk vtu','paraview'],['wav mp4 mp3','vlc']
          ].some(([types,commands])=>types.split(' ').includes(type)&&commands.split(' ').includes(cmd));
        }
        for(const a of apps.sort((a,b)=>Number(suggested(b))-Number(suggested(a)))){
          const label=a.conda_env||a.modules?.join(', ')||'Host';
          const b=el('button',a.title+' · '+label+(suggested(a)?' · Suggested':''));
          b.onclick=async()=>{
            if(pendingLaunch)return;
            pendingLaunch=true;
            dlg.querySelectorAll('button').forEach(x=>x.disabled=true);
            try{await launch(a,remember.checked);dlg.close();}
            catch(e){el('p',e.message);dlg.querySelectorAll('button').forEach(x=>x.disabled=false);}
            finally{pendingLaunch=false;}
          };
        }
        if(!apps.length)el('p','In Apps, enable “Show in Files → Open with” on a trusted file viewer.');
        el('button','Cancel').onclick=()=>dlg.close();
        dlg.oncancel=e=>{if(pendingLaunch)e.preventDefault();};
        dlg.onclose=()=>dlg.remove();document.body.append(dlg);dlg.showModal();
        return true;
      }catch(e){complain(e);return !automatic;}
      finally{pendingLaunch=false;}
    }
    function closeTools() {
      find('.wd-file-menu')?.remove();
    }
    function more(button) {
      if (find('.wd-file-menu')) {
        closeTools();
        return;
      }
      const menu = document.createElement('div');
      menu.className = 'wd-file-menu';
      menu.setAttribute('role', 'group');
      const add = (name, fn, disabled = false) => {
        const b = action(name, () => {
          closeTools();
          return fn();
        });
        b.disabled = disabled;
        menu.appendChild(b);
      };
      if (P.actions) {
        add('Copy   Ctrl+C', () => stage('copy'), !selected.size);
        add('Cut   Ctrl+X', () => stage('move'), !selected.size);
        add('Paste   Ctrl+V', paste, !clipboard);
        add('Upload files…', () => picker.click());
      }
      add('Download selection', download, !selected.size);
      if(selected.size===1&&validSelection()[0]?.type==='file')add('Inspect file',()=>env.preview(pick()[0]));
      if(host&&selected.size===1&&validSelection()[0]?.type==='file')add('Open with…',()=>openWith(pick()[0]));
      if(selected.size>=2)add('Compare selection',()=>env.compare(pick()),selected.size>6);
      add('Git overview',()=>env.git(s.path));
      if(host)add('Apps in this folder',()=>host.appsHere(s.path));
      if (host) add('Open terminal here', terminal);
      add(s.showHidden ? 'Hide hidden files' : 'Show hidden files', toggleHidden);
      add('Refresh folder', () => poll(true));
      const pins = env.pins().filter(
        (x) =>
          s.showHidden ||
          !x.path
            .slice(P.safeRoot.length)
            .split('/')
            .some((part) => part.startsWith('.')),
      );
      if (pins.length) {
        const label = document.createElement('strong');
        label.textContent = 'Bookmarks';
        menu.append(label);
        for (const pin of pins) add(pin.name, () => env.open(pin));
      }
      document.body.appendChild(menu);
      const rect = button.getBoundingClientRect();
      menu.style.left = Math.max(6, Math.min(window.innerWidth - menu.offsetWidth - 6, rect.left)) + 'px';
      menu.style.top =
        Math.max(6, Math.min(window.innerHeight - menu.offsetHeight - 6, rect.bottom + 3)) + 'px';
    }
    const icons = {
      hidden: 'M2 12Q12 -3 22 12Q12 27 2 12 M15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12',
      bookmark: 'M6 3H18V21L12 16L6 21Z',
      terminal: 'M2 4H22V20H2Z M6 9L9 12L6 15M12 15H17',
      upload: 'M4 15V20H20V15 M12 16V4M7 9L12 4L17 9',
      paste: 'M8 5H4V21H20V5H16 M8 3H16V8H8Z M8 12H16 M8 16H13',
      more: 'M5 6H19M5 12H19M5 18H19',
    };
    let wideActive = null,
      reading = false;
    function compactTools() {
      const shell = find('.window'),
        body = shell?.querySelector('.body');
      if (!body) return;
      const active = env.activeTab();
      if (!active) reading = false;
      else if (active.id !== wideActive) reading = true;
      wideActive = active?.id || null;
      let nav = shell.querySelector('.wd-switch');
      if (!nav) {
        nav = document.createElement('div');
        nav.className = 'wd-switch';
        nav.setAttribute('role', 'group');
        nav.setAttribute('aria-label', 'Panel');
        const files = action('Files', () => {
          reading = false;
          compactTools();
        });
        const preview = action('Preview', () => {
          reading = true;
          compactTools();
        });
        nav.append(files, preview);
        body.before(nav);
      }
      shell.classList.toggle('wd-reading', reading);
      const [files, preview] = nav.children;
      files.setAttribute('aria-pressed', String(!reading));
      preview.setAttribute('aria-pressed', String(reading));
      preview.disabled = !active;
      const title = active ? 'Preview · ' + active.name : 'Preview';
      if (preview.textContent !== title) preview.textContent = title;
    }
    function showPreview() {
      reading = true;
      compactTools();
    }

    function installTools() {
      compactTools();
      const fl = find('.filelist');
      if (!fl || find('.wd-items')) return;
      const tray = document.createElement('div');
      tray.className = 'wd-items';
      const add = (id, text, tip, fn) => {
        const b = action(text, fn, tip);
        b.dataset.fcmd = id;
        if (icons[id])
          b.innerHTML = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[id]}"/></svg>`;
        tray.append(b);
        return b;
      };
      const dot = document.createElement('span');
      dot.className = 'wd-live';
      dot.hidden = !P.watch;
      tray.append(dot);
      add('select', 'Items', 'Select all or clear selection', () => {
        if (selected.size) clear();
        else {
          selected = new Set(env.list().map((it) => it.path));
          s.selected = allSelected()[0] || null;
        }
        paintSelection();
      });
      add('prev', '‹', 'Previous page', () =>
        navigate(s.path, false, Math.max(0, s.offset - s.pageInfo.limit)),
      );
      const info = document.createElement('span');
      info.className = 'wd-page';
      tray.append(info);
      add('next', '›', 'Next page', () => navigate(s.path, false, s.offset + s.pageInfo.limit));
      const grow = document.createElement('span');
      grow.style.flex = '1';
      tray.append(grow);
      add('bookmark', '☆', 'Bookmark current folder', () => {
        env.bookmark(currentFolder());
        paintSelection();
      });
      add('hidden', '◉', 'Show hidden files (Ctrl+H)', toggleHidden);
      if (P.actions) add('upload', '↑', 'Upload files', () => picker.click());
      if (host) add('terminal', '>_', 'Open terminal here', terminal);
      add('paste', 'Paste', 'Paste', paste);
      const b = add('more', '…', 'File actions and bookmarks', () => more(b));
      fl.before(tray);
      paintSelection();
      updateSummary();
    }
    document.addEventListener(
      'pointerdown',
      (e) => {
        if (!e.target.closest('.wd-file-menu,[data-fcmd="more"]')) closeTools();
      },
      true,
    );
    document.addEventListener(
      'click',
      (e) => {
        const row = e.target.closest('.filelist .row');
        if (!row) return;
        const it = s.items.find((item) => item.path === row.dataset.path);
        if (!it) return;
        e.stopPropagation();
        setSelection(it, e.ctrlKey || e.metaKey, e.shiftKey);
      },
      true,
    );
    document.addEventListener(
      'contextmenu',
      (e) => {
        const row = e.target.closest('.filelist .row');
        if (!row) return;
        if (!selected.has(row.dataset.path)) {
          selected = new Set([row.dataset.path]);
          pivot = row.dataset.path;
        }
        setTimeout(paintSelection, 0);
      },
      true,
    );
    window.addEventListener(
      'keydown',
      (e) => {
        if (e.key === 'Escape') {
          closeTools();
          return;
        }
        if (e.target.closest?.('input,textarea,select,dialog,[contenteditable=true]') || s.dialog || s.menu)
          return;
        const key = e.key.toLowerCase();
        if (!(e.ctrlKey || e.metaKey)) {
          if (key === 'delete' && selected.size > 1) {
            e.preventDefault();
            e.stopImmediatePropagation();
            say('Select one item to delete.');
          }
          if (key === 'arrowup' || key === 'arrowdown')
            setTimeout(() => {
              if (s.selected) {
                selected = new Set([s.selected.path]);
                pivot = s.selected.path;
                paintSelection();
              }
            }, 0);
          return;
        }
        const commands = {
          h: toggleHidden,
          a: () => {
            selected = new Set(env.list().map((t) => t.path));
            paintSelection();
          },
        };
        if (P.actions) Object.assign(commands, { c: () => stage('copy'), x: () => stage('move'), v: paste });
        if (
          !commands[key] ||
          e.shiftKey ||
          e.altKey ||
          ((key === 'c' || key === 'x') && (!selected.size || String(window.getSelection())))
        )
          return;
        if (key === 'v' && !clipboard) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        run(commands[key]);
      },
      true,
    );
    const localDrag = (e) => Array.from(e.dataTransfer?.types || []).includes('Files');
    document.addEventListener('dragover', (e) => {
      if (!localDrag(e)) return;
      e.preventDefault();
      if (P.actions) find('.filelist')?.classList.add('wd-receive');
    });
    document.addEventListener('dragleave', (e) => {
      if (!e.relatedTarget) find('.filelist')?.classList.remove('wd-receive');
    });
    document.addEventListener('drop', (e) => {
      if (!localDrag(e)) return;
      e.preventDefault();
      find('.filelist')?.classList.remove('wd-receive');
      if (!P.actions) {
        say('Enable file actions to upload.');
        return;
      }
      if (Array.from(e.dataTransfer.items || []).some((i) => i.webkitGetAsEntry?.()?.isDirectory)) {
        complain(new Error('Drop individual files. Folder uploads are unavailable.'));
        return;
      }
      upload([...e.dataTransfer.files]);
    });
    document.addEventListener('visibilitychange', regain);
    window.addEventListener('focus', regain);
    window.addEventListener('pageshow', regain);
    document.addEventListener('pointerenter', regain, { passive: true });
    const observer = new MutationObserver((records) => {
      if (
        !records.some((r) =>
          Array.from(r.addedNodes).some(
            (el) =>
              el.nodeType === 1 &&
              (el.matches?.('.window,.tab,.tabbar,.row,.filelist,.tabpane,.browser') ||
                el.querySelector?.('.filelist,.tabbar')),
          ),
        )
      )
        return;
      installTools();
      paintSelection();
      markChanged();
    });
    observer.observe(document.getElementById('app'), { childList: true, subtree: true });
    installTools();
    paintSelection();
    return {
      openWith,
      watch: !!P.watch,
      search: () => { reading = false; compactTools(); env.search(); },
      appearance: () => { reading = false; compactTools(); env.appearance(); },
      newFile: () => { if (P.actions) env.newFile(); },
      newFolder: () => { if (P.actions) return env.newFolder(); },
      showPreview,
      poll,
      navigate,
      regain,
      beforeList: anchor,
      afterList,
      markChanged,
      toggleHidden,
      bookmarks: () => find('[data-fcmd="more"]')?.click(),
      stage,
      paste,
      download,
      folder: () => s.path,
      reveal: (path) => navigate(path, true),
      changeSelection: (it) => setSelection(it, false, false),
    };
  }
  globalThis.WorkdeckFileBrowser = Object.freeze({ install });
})();
