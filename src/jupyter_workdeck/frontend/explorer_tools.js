/* Editor tools and nonpersistent comparison tabs. */
(() => {
  'use strict';
  const X = globalThis.WDX,
    { el, button, input, select, row, grid, plot, num } = X;
  function outline(text) {
    const list = [];
    let offset = 0;
    for (const [i, line] of text.split('\n').entries()) {
      const match = line.match(
        /^\s*(?:(?:export\s+)?(?:async\s+)?(?:def|class|function|interface|struct|enum|trait|fn|subroutine|module|type)\s+[\w$]+|(?:const|let|var)\s+[\w$]+\s*=.*=>|[\w.]+\s*<-\s*function|#{1,5}\s+.+|[A-Za-z_]\w*\s*\(\)\s*\{)/i,
      );
      if (match) list.push([offset, i + 1 + ' · ' + match[0].trim().slice(0, 82)]);
      offset += line.length + 1;
      if (list.length === 500) break;
    }
    return list;
  }
  function editor(pane, t, env) {
    const box = pane.querySelector('textarea.editor'),
      bar = pane.querySelector('.editorbar');
    if (!box || !bar) return;
    const toggle = button('Tools', () => {
      const existing = pane.querySelector('.wx-editor');
      if (existing) {
        existing.remove();
        return;
      }
      function jump(at, len = 0) {
        box.focus();
        box.setSelectionRange(at, at + len);
        box.scrollTop = Math.max(
          0,
          (box.value.slice(0, at).split('\n').length - 3) *
            parseFloat(window.getComputedStyle(box).lineHeight),
        );
        box.dispatchEvent(new Event('scroll'));
      }
      const symbols = select('Outline', [['', 'Outline'], ...outline(box.value)], '', (value) => {
        if (value !== '') jump(Number(value));
      });
      const go = input('Line', '', 'number');
      go.style.width = '76px';
      go.min = '1';
      go.onkeydown = (e) => {
        if (e.key === 'Enter' && go.value)
          jump(
            box.value
              .split('\n')
              .slice(0, Math.max(0, Number(go.value) - 1))
              .reduce((n, line) => n + line.length + 1, 0),
          );
      };
      const complete = button('Complete', () => {
        const prefix = box.value.slice(0, box.selectionStart).match(/[A-Za-z_$][\w$]*$/)?.[0];
        if (!prefix) {
          message.textContent = 'Type a prefix in the editor first.';
          return;
        }
        const choices = [...new Set(box.value.match(/[A-Za-z_$][\w$]*/g) || [])]
          .filter((x) => x.startsWith(prefix) && x !== prefix)
          .slice(0, 80);
        message.replaceChildren();
        if (!choices.length) {
          message.textContent = 'No local matches.';
          return;
        }
        const at = box.selectionStart;
        const list = select('Completions', [['', 'Choose…'], ...choices], '', (name) => {
          if (!name || box.value.slice(at - prefix.length, at) !== prefix) return;
          box.setRangeText(name, at - prefix.length, at, 'end');
          box.dispatchEvent(new Event('input', { bubbles: true }));
          message.replaceChildren();
          box.focus();
        });
        message.append(list);
        list.focus();
      });
      const message = el('span', '', 'wx-muted');
      const r = row(symbols, go, complete);
      if (!t.untitled) {
        r.append(
          button('Inspect', () => {
            if (t.dirty) {
              message.textContent = 'Save edits before inspecting the file.';
              return;
            }
            return env.preview({ type: 'file', name: t.name, path: t.path });
          }),
          button('Git', () => env.git(t.path)),
        );
      }
      r.append(message);
      r.classList.add('wx-editor');
      bar.after(r);
    });
    bar.prepend(toggle);
  }
  function diffPanel(host, result, left, right) {
    const info = el('div', result.summary + (result.limited ? ' · Partial comparison' : ''), 'wx-foot');
    const area = el('div', '', 'wx-scroll');
    host.append(info, area);
    if (!result.rows.length) return;
    if (result.folders) {
      area.append(grid(['Name', left, right, 'Status'], result.rows));
      return;
    }
    const table = grid(
      ['#', left, '#', right],
      result.rows.map((r) => r.slice(1)),
    );
    table.classList.add('wx-diff');
    result.rows.forEach((r, i) => (table.tBodies[0].rows[i].dataset.change = r[0]));
    const changes = button('Changes only', (b) => {
      const on = table.classList.toggle('wx-only');
      b.setAttribute('aria-pressed', String(on));
    });
    info.append(changes);
    area.append(table);
  }
  async function tools(host, t, req, env) {
    host.textContent = 'Reading…';
    if (t.kind === 'repository') {
      const data = await req('git', { path: t.source });
      host.replaceChildren();
      const main = el('div', '', 'wx-scroll');
      host.append(
        row(
          el('strong', data.branch || 'Git'),
          button('Refresh', () => env.redraw(t)),
        ),
        main,
      );
      main.append(
        el('div', data.status || 'Tracked changes · first 300 index entries', 'wx-foot'),
        el('div', 'Branches · ' + (data.branches.join(' · ') || 'No commits'), 'wx-foot'),
      );
      if (data.changes.length) main.append(grid(['File', 'Status'], data.changes));
      main.append(grid(['Commit', 'Recent history'], data.history));
      if (data.diff) diffPanel(main, data.diff, 'HEAD', 'Disk');
      return;
    }
    const [a, b] = t.sources;
    const result = await req('compare', { path: a.path, other: b.path });
    host.replaceChildren();
    const diff = el('div', '', 'wx-host');
    host.append(diff);
    diffPanel(diff, result, a.name, b.name);
    if (result.folders) return;
    const overlay = el('div', '', 'wx-scroll');
    let cache = [];
    const toggle = button('Overlay plots', async (btn) => {
      if (overlay.isConnected) {
        overlay.replaceWith(diff);
        btn.textContent = 'Overlay plots';
        return;
      }
      if (!cache.length) {
        const previews = await Promise.all(t.sources.map((s) => req('open', { path: s.path })));
        cache = previews.map((p) => p.viewer?.table);
      }
      if (cache.some((c) => !c)) throw new Error('Choose files with tabular or numerical data.');
      overlay.replaceChildren();
      diff.replaceWith(overlay);
      btn.textContent = 'Text diff';
      const columns = cache[0].columns.filter((k) => cache.every((d) => d.columns.includes(k)));
      if (!columns.length) {
        overlay.textContent = 'No matching columns.';
        return;
      }
      const numeric = columns.filter((k) =>
        cache.every((d) => d.rows.some((r) => Number.isFinite(num(r[d.columns.indexOf(k)])))),
      );
      const chart = el('div'),
        xs = select(
          'Overlay X',
          ['Row number', ...numeric],
          numeric.length > 1 ? numeric[0] : 'Row number',
          draw,
        ),
        ys = select('Overlay Y', numeric, numeric[1] || numeric[0], draw);
      function draw() {
        chart.replaceChildren();
        const series = cache.map((d, i) => ({
          name: t.sources[i].name,
          points: d.rows
            .map((r, j) => [
              xs.value === 'Row number' ? j + 1 : num(r[d.columns.indexOf(xs.value)]),
              num(r[d.columns.indexOf(ys.value)]),
            ])
            .filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y)),
        }));
        plot(chart, series, 'Line', xs.value, ys.value);
      }
      overlay.append(
        row(xs, ys),
        chart,
        el('div', 'Sampled rows · Check units and alignment before comparing.', 'wx-foot'),
      );
      draw();
    });
    host.prepend(row(toggle, el('span', t.sources.length + ' files · Diff uses the first two', 'wx-muted')));
  }
  Object.assign(X, { editor, tools, outline });
})();
