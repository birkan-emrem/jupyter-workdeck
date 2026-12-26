/* View selection and paged text. View state stays local to the open tab. */
(() => {
  'use strict';
  function el(tag, text = '', cls = '') {
    const e = document.createElement(tag);
    e.className = cls;
    e.textContent = text;
    return e;
  }
  function row(...nodes) {
    const r = el('div', '', 'wx-row');
    r.append(...nodes);
    return r;
  }
  function button(name, run, title = name) {
    const b = el('button', name, 'btn');
    b.type = 'button';
    b.title = title;
    b.onclick = async () => {
      try {
        await run(b);
      } catch (e) {
        let dest = b.closest('.tabpane')?.querySelector('.wx-error');
        if (dest) dest.textContent = e.message;
        else b.title = e.message;
      }
    };
    return b;
  }
  function input(label, value = '', type = 'text') {
    const e = el('input');
    e.type = type;
    e.value = value;
    e.placeholder = label;
    e.setAttribute('aria-label', label);
    e.title = label;
    return e;
  }
  function select(label, values, selected, change) {
    const s = el('select');
    s.setAttribute('aria-label', label);
    s.title = label;
    for (const v of values) {
      const [value, name] = Array.isArray(v) ? v : [v, v];
      const opt = el('option', name);
      opt.value = value;
      s.append(opt);
    }
    if (selected != null) s.value = selected;
    s.onchange = () => change?.(s.value);
    return s;
  }
  function save(name, data, type = 'text/plain') {
    const a = el('a');
    a.download = name;
    a.href = URL.createObjectURL(new Blob([data], { type }));
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  }
  function stored(key, value) {
    try {
      if (value != null) localStorage.setItem('workdeck.views.' + key, value);
      return localStorage.getItem('workdeck.views.' + key);
    } catch {
      return null;
    }
  }
  function tree(host, obj) {
    const panel = el('div', '', 'wx-scroll wx-tree');
    function draw(node, key, value, depth) {
      if (value === null || typeof value !== 'object') {
        const line = el('div');
        line.append(el('strong', key + '  '), el('span', JSON.stringify(value)));
        node.append(line);
        return;
      }
      const entries = Object.entries(value),
        d = el('details'),
        sum = el(
          'summary',
          key + '  ' + (Array.isArray(value) ? '[' + entries.length + ']' : '{' + entries.length + '}'),
        );
      d.append(sum);
      let at = 0;
      function more() {
        const end = Math.min(at + 100, entries.length);
        for (; at < end; at++) draw(d, ...entries[at], depth + 1);
        if (at < entries.length)
          d.append(
            button('Show more', (b) => {
              b.remove();
              more();
            }),
          );
      }
      d.ontoggle = () => {
        if (d.open && !at) more();
      };
      node.append(d);
      if (!depth) d.open = true;
    }
    draw(panel, 'Root', obj, 0);
    host.append(panel);
  }
  async function matches(text, query, useRegex) {
    if (!query) return [];
    if (!useRegex) {
      const found = [];
      let at = 0;
      while ((at = text.indexOf(query, at)) !== -1 && found.length < 1000) {
        found.push([at, query.length]);
        at += query.length;
      }
      return found;
    }
    const source =
      "onmessage=({data:[s,p]})=>{try{const re=new RegExp(p,'gmu'),out=[];for(const m of s.matchAll(re)){if(m[0])out.push([m.index,m[0].length]);if(out.length>=1000)break;}postMessage(out);}catch(e){postMessage(e.message);}}";
    const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
    try {
      return await new Promise((resolve, reject) => {
        const w = new globalThis.Worker(url);
        const end = (result) => {
          clearTimeout(timer);
          w.terminate();
          if (typeof result === 'string') reject(new Error(result));
          else resolve(result);
        };
        const timer = setTimeout(() => end('Regex time limit exceeded'), 700);
        w.onmessage = (e) => end(e.data);
        w.onerror = () => end('Regular expressions unavailable in this browser.');
        w.postMessage([text, query]);
      });
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  function codeLine(line) {
    const out = el('span');
    for (const part of line.split(
      /(#[^\n]*|\/\/[^\n]*|"[^"]*"|'[^']*'|\b(?:if|for|try|class|function|const|let|import|from|def|return|while|else|true|false|None|in|as|yield|async|await)\b|\b\d+(?:\.\d+)?\b)/g,
    )) {
      out.append(
        el(
          'span',
          part,
          /^(#|\/\/)/.test(part)
            ? 'wx-comment'
            : /^["']/.test(part)
              ? 'wx-string'
              : /^\w+$/.test(part)
                ? 'wx-key'
                : '',
        ),
      );
    }
    return out;
  }
  async function raw(host, t, req, hex) {
    const state = hex ? (t.hex ??= {}) : (t.raw ??= {});
    const query = input('Find on page', state.query || '');
    const status = el('span', '', 'wx-muted');
    const jump = input(hex ? 'Byte' : 'Line', '', 'number');
    jump.min = hex ? '0' : '1';
    jump.style.width = '78px';
    const body = el('div', '', 'wx-scroll wx-raw');
    let page,
      seq = 0,
      index = -1,
      hits = [];
    const info = el('div', '', 'wx-foot'),
      regex = button(
        '.*',
        (b) => {
          state.regex = !state.regex;
          b.setAttribute('aria-pressed', String(state.regex));
          search();
        },
        'Regular expression',
      );
    regex.setAttribute('aria-pressed', String(!!state.regex));
    function render() {
      const fragment = document.createDocumentFragment();
      let pos = 0,
        hit = 0;
      const lines = page.text.split('\n');
      if (!lines.at(-1)) lines.pop();
      if (lines.length > 5000) {
        body.textContent = page.text;
        if (!info.textContent.includes('Dense page')) info.textContent += ' · Dense page, plain text';
        return;
      }
      for (const [i, line] of lines.entries()) {
        const num = page.first != null ? page.first + i : '+' + (i + 1);
        const lineEl = el('div', '', 'wx-line'),
          text = el('span');
        lineEl.append(el('span', String(num), 'wx-number'), text);
        let at = pos;
        while (hit < hits.length && hits[hit][0] <= pos + line.length) {
          const [start, len] = hits[hit];
          text.append(page.text.slice(at, start));
          const mark = el('mark', page.text.slice(start, start + len));
          if (hit === index) mark.className = 'wx-current';
          text.append(mark);
          at = start + len;
          hit++;
        }
        if (!hits.length && state.syntax && line.length < 2500) text.append(codeLine(line));
        else text.append(page.text.slice(at, pos + line.length) || ' ');
        pos += line.length + 1;
        fragment.append(lineEl);
      }
      body.replaceChildren(fragment);
      body.classList.toggle('wx-wrap', !!state.wrap);
      body.querySelector('.wx-current')?.scrollIntoView({ block: 'center', inline: 'nearest' });
    }
    async function search() {
      if (!page) return;
      state.query = query.value;
      const n = ++seq;
      try {
        const found = await matches(page.text, query.value, state.regex);
        if (n !== seq) return;
        hits = found;
        index = found.length ? 0 : -1;
        status.textContent = query.value
          ? found.length + (found.length === 1000 ? '+' : '') + ' matches'
          : '';
        render();
      } catch (e) {
        status.textContent = e.message;
      }
    }
    function move(step) {
      if (!hits.length) return;
      index = (index + step + hits.length) % hits.length;
      status.textContent = index + 1 + ' / ' + hits.length;
      render();
    }
    const prev = button('‹', () => load('previous', page.start), 'Previous page'),
      next = button('›', () => load('next', page.end), 'Next page');
    prev.disabled = next.disabled = true;
    async function load(direction, offset = 0, first = null) {
      const id = ++seq;
      status.textContent = 'Reading…';
      const data = await req(hex ? 'hex' : 'raw', { direction, offset });
      if (id !== seq) return;
      page = data;
      page.first ??= first;
      state.offset = page.start;
      state.first = page.first;
      state.tail = direction === 'tail';
      prev.disabled = !page.start;
      next.disabled = page.end >= page.size;
      info.textContent =
        'Bytes ' +
        page.start.toLocaleString() +
        '–' +
        page.end.toLocaleString() +
        ' of ' +
        page.size.toLocaleString() +
        (page.redacted ? ' · Secrets redacted' : '') +
        (page.partial ? ' · Partial line' : '') +
        (page.first == null && !hex ? ' · Page-relative lines' : '');
      status.textContent = '';
      if (hex) {
        const lines = [];
        for (let i = 0; i < page.bytes.length; i += 16) {
          const bytes = page.bytes.slice(i, i + 16);
          lines.push(
            (page.start + i).toString(16).padStart(10, '0') +
              '   ' +
              bytes
                .map((b) => b.toString(16).padStart(2, '0'))
                .join(' ')
                .padEnd(47) +
              '   ' +
              bytes.map((b) => (b >= 32 && b < 127 ? String.fromCharCode(b) : '.')).join(''),
          );
        }
        body.textContent = lines.join('\n');
      } else await search();
      if (!query.value) body.scrollTop = state.tail ? body.scrollHeight : 0;
    }
    const go = button('Go', async (b) => {
      if (!jump.value || !jump.checkValidity()) return;
      if (hex) return load('next', Number(jump.value));
      const token = ++seq;
      b.disabled = true;
      try {
        let part = { offset: 0, current: 1 };
        do {
          status.textContent = 'Scanning from line ' + part.current;
          part = await req('line', { line: Number(jump.value), offset: part.offset, current: part.current });
          if (token !== seq || !body.isConnected) return;
        } while (part.more);
        await load('next', part.offset, part.current);
      } finally {
        b.disabled = false;
      }
    });
    jump.onkeydown = (e) => {
      if (e.key === 'Enter') go.click();
    };
    let scanning = false;
    const scan = button(
      'Scan next',
      async (b) => {
        if (scanning) {
          scanning = false;
          return;
        }
        if (!query.value || !page) return;
        scanning = true;
        b.textContent = 'Stop';
        const pattern = query.value,
          regular = state.regex;
        const token = ++seq;
        try {
          let at = page.end;
          while (scanning && body.isConnected && at < page.size && token === seq) {
            status.textContent = 'Scanning · ' + Math.floor((100 * at) / page.size) + '%';
            const candidate = await req('raw', { offset: at, direction: 'next' });
            if (!scanning || token !== seq || !body.isConnected) return;
            if ((await matches(candidate.text, pattern, regular)).length) {
              if (scanning && token === seq) await load('next', at);
              return;
            }
            if (candidate.end <= at) break;
            at = candidate.end;
          }
          if (token === seq) status.textContent = scanning ? 'No later matches' : 'Stopped';
        } finally {
          scanning = false;
          b.textContent = 'Scan next';
        }
      },
      'Search following pages until the next match or end of file',
    );
    const nav = row(
      button('Head', () => load('next')),
      prev,
      next,
      button('Tail', () => load('tail')),
      jump,
      go,
      button('Copy page', () => navigator.clipboard.writeText(hex ? body.textContent : page.text)),
    );
    host.append(nav);
    if (!hex) {
      query.onkeydown = (e) => {
        if (e.key === 'Enter') {
          if (query.value !== state.query) search();
          else move(e.shiftKey ? -1 : 1);
        }
      };
      query.oninput = () => {
        clearTimeout(query.delay);
        query.delay = setTimeout(search, 250);
      };
      const toggle = (label, key) => {
        const b = button(label, () => {
          state[key] = !state[key];
          b.setAttribute('aria-pressed', String(state[key]));
          render();
        });
        b.setAttribute('aria-pressed', String(!!state[key]));
        return b;
      };
      host.append(
        row(
          query,
          regex,
          button('↑', () => move(-1)),
          button('↓', () => move(1)),
          scan,
          toggle('Wrap', 'wrap'),
          toggle('Syntax', 'syntax'),
          status,
        ),
      );
    }
    host.append(body, info);
    await load(t.live || state.tail ? 'tail' : 'next', state.offset || 0, state.first);
  }
  function decorate(pane, t, env) {
    const req = (inspector, args = {}) => env.request({ path: t.path, inspector, ...args });
    const error = el('div', '', 'wx-error');
    if (t.kind === 'editor') {
      globalThis.WDX.editor(pane, t, env, req);
      return;
    }
    if (t.kind === 'comparison' || t.kind === 'repository') {
      const host = el('div', '', 'wx-host');
      pane.replaceChildren(
        row(
          el('strong', t.name),
          button('Close', () => env.close(t.id)),
        ),
        error,
        host,
      );
      globalThis.WDX.tools(host, t, req, env).catch((e) => (error.textContent = e.message));
      return;
    }
    const p = t.preview,
      v = p?.viewer;
    if (t.kind !== 'preview' || !v) return;
    const modes = [];
    if (v.geo) modes.push('Map');
    if (v.volume) modes.push('Volume');
    if (v.media) modes.push('Play');
    if (v.document) modes.push('Document');
    if (
      p.kind === 'science' ||
      (!v.table && !v.media && !v.volume && !v.document && !('tree' in v) && !v.binary && !p.large_text)
    )
      modes.push('Preview');
    if (v.positions) modes.push('Atoms');
    if (v.table) modes.push('Table', 'Plot', 'Statistics');
    if ('tree' in v) modes.push('Tree');
    if ((!modes.length && !p.large_text) || p.kind === 'pdf' || p.kind === 'image' || p.kind === 'json')
      modes.push('Preview');
    if (!v.binary) modes.push('Raw');
    modes.push('Hex');
    const key = 'mode-' + (t.name.includes('.') ? t.name.split('.').pop().toLowerCase() : 'plain');
    const prefs = stored('preferred') || 'Smart';
    const init =
      prefs === 'Remember' ? stored(key) : prefs === 'Raw first' ? (v.binary ? 'Hex' : 'Raw') : null;
    if (!modes.includes(t.mode)) t.mode = modes.includes(init) ? init : modes[0];
    const native = Array.from(pane.children).filter((x) => !x.matches('.previewbar'));
    const panel = el('div', '', 'wx-host');
    const label = select('View', modes, t.mode, (value) => {
      t.mode = value;
      if (stored('preferred') === 'Remember') stored(key, value);
      env.redraw(t);
    });
    const toolbar = row(label);
    function toggle(name, mode) {
      if (mode === t.mode || !modes.includes(mode)) return;
      toolbar.append(
        button(name, () => {
          label.value = mode;
          label.onchange();
        }),
      );
    }
    toggle(
      t.mode === 'Raw' || t.mode === 'Hex' ? modes[0] : v.binary ? 'Hex' : 'Raw',
      t.mode === 'Raw' || t.mode === 'Hex' ? modes[0] : v.binary ? 'Hex' : 'Raw',
    );
    if (t.mode === 'Table') toggle('Plot', 'Plot');
    async function reload(args = {}) {
      const next = await req('open', { sheet: v.sheet, dataset: t.dataset, topology: t.topology, ...args });
      if (p !== t.preview || t.kind !== 'preview') return;
      if (next.viewer?.notice) {
        error.textContent = next.viewer.notice;
        return;
      }
      Object.assign(t, args);
      t.preview = next;
      t.stamp = next.viewer.stamp;
      env.redraw(t);
    }
    if (v.sheets?.length)
      toolbar.append(
        select(
          'Worksheet',
          v.sheets.map((s, i) => [i, s]),
          v.sheet,
          (i) => reload({ sheet: Number(i) }).catch((e) => (error.textContent = e.message)),
        ),
      );
    if (v.datasets?.length)
      toolbar.append(
        select('Dataset', [['', 'Dataset…'], ...v.datasets], t.dataset || '', (dataset) => {
          if (dataset) reload({ dataset, mode: 'Table' }).catch((e) => (error.textContent = e.message));
        }),
      );
    if (v.trajectory)
      toolbar.append(
        button('Topology', () => {
          const name = prompt('Matching GRO or PDB path, relative to this file', t.topology || '');
          if (name !== null) return reload({ topology: name, mode: 'Preview' });
        }),
      );
    if (
      !(p.log && t.mode === 'Preview') &&
      !v.media &&
      !v.volume &&
      !v.document &&
      !['pdf', 'image'].includes(p.kind)
    ) {
      const watch = globalThis.workdeckFiles?.watch;
      const live = button(
        watch ? 'Live' : 'Refresh',
        async () => {
          if (!watch) return reload();
          t.live = !t.live;
          live.setAttribute('aria-pressed', String(t.live));
          if (t.live) {
            env.redraw(t);
            await globalThis.workdeckFiles.poll(true);
          }
        },
        watch ? 'Follow changes while this file is active' : 'Reload from disk',
      );
      live.setAttribute('aria-pressed', String(!!t.live));
      toolbar.append(live);
    }
    toolbar.append(
      select('Default view', ['Smart', 'Raw first', 'Remember'], prefs, (value) => {
        stored('preferred', value);
        if (value === 'Remember') stored(key, t.mode);
      }),
      button('Download', () =>
        globalThis.workdeckFiles.download([{ path: t.path, name: t.name, type: 'file' }]),
      ),
    );
    const bar = pane.querySelector('.previewbar');
    if (
      bar &&
      env.editable &&
      !v.binary &&
      v.size <= 1000000 &&
      !bar.querySelector('[onclick*="editFile"]')
    ) {
      toolbar.append(button('Edit', () => env.edit({ name: t.name, path: t.path, type: 'file' })));
    }
    if (bar) bar.after(toolbar, error);
    else pane.prepend(toolbar, error);
    if (v.notice) error.textContent = v.notice;
    if (t.mode === 'Preview') return;
    bar?.querySelectorAll('.viewercontrols').forEach((node) => node.remove());
    native.forEach((n) => n.remove());
    pane.append(panel);
    async function draw() {
      switch (t.mode) {
        case 'Hex':
        case 'Raw':
          return raw(panel, t, req, t.mode === 'Hex');
        case 'Tree':
          return tree(panel, v.tree);
        case 'Document':
          panel.append(el('article', v.document, 'wx-scroll wx-document'));
          break;
        case 'Play': {
          const media = el(v.media.mime.split('/')[0]);
          media.controls = true;
          media.preload = 'metadata';
          media.src = 'data:' + v.media.mime + ';base64,' + v.media.content;
          media.onerror = () =>
            (error.textContent = 'This browser cannot play this file. Download to use an external player.');
          panel.append(media);
          break;
        }
        case 'Map':
          return globalThis.WDX.map(panel, v.tree);
        case 'Volume':
          return globalThis.WDX.volume(panel, v.volume, req);
        case 'Atoms': {
          const host = el('div', '', 'sci');
          host.dataset.science = t.id;
          panel.append(host);
          break;
        }
        default:
          return globalThis.WDX.data(panel, t, v.table);
      }
    }
    draw().catch((e) => (error.textContent = e.message));
  }
  globalThis.WDX = { el, row, input, button, select, save, decorate, tree };
})();
