/* Scientific preview widgets. All file-derived strings are set as text. */
(() => {
  'use strict';
  function el(name, text = '', cls = '') {
    const node = document.createElement(name);
    node.textContent = text;
    node.className = cls;
    return node;
  }
  function button(label, fn) {
    const b = el('button', label, 'btn');
    b.type = 'button';
    b.onclick = fn;
    return b;
  }
  function surface(host, draw) {
    const canvas = el('canvas');
    canvas.tabIndex = 0;
    host.append(canvas);
    const ctx = canvas.getContext('2d');
    function repaint() {
      const w = canvas.clientWidth,
        h = canvas.clientHeight;
      if (!w || !h) return;
      const scale = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(w * scale);
      canvas.height = Math.round(h * scale);
      ctx.scale(scale, scale);
      draw(ctx, w, h, window.getComputedStyle(host));
    }
    const observer = new ResizeObserver(repaint);
    observer.observe(canvas);
    host.dispose = () => observer.disconnect();
    return { canvas, repaint };
  }
  function molecule(host, p, tab) {
    const G = globalThis.WorkdeckGeometry;
    const canvas = el('canvas'),
      renderer = globalThis.WorkdeckRenderer.create(canvas);
    canvas.tabIndex = 0;
    canvas.setAttribute(
      'aria-label',
      'Structure. Drag to rotate, Shift and drag to pan, scroll to zoom, click atoms to measure. Arrow keys rotate. Home resets.',
    );
    const controls = el('div', '', 'sci-controls'),
      details = el('div', '', 'sci-settings'),
      status = el('div', '', 'sci-status'),
      info = el('div', '', 'sci-info'),
      summary = el('div', '', 'sci-summary'),
      error = el('div', '', 'sci-error');
    let scene,
      view,
      picks = [],
      drawId = 0,
      timer = 0,
      dead = false,
      started = null,
      playing = false;
    let opts = {
      mode: p.frames[0].length > 5000 ? 'Wireframe' : 'Ball & stick',
      frame: tab.live ? p.frames.length-1 : 0,
      reps: [1, 1, 1],
      cell: !!p.cell && !p.sites,
      periodic: true,
      wrap: false,
      bonds: true,
      labels: false,
    };
    const bound = [];
    function repaint() {
      if (!drawId && !dead)
        drawId = requestAnimationFrame(() => {
          drawId = 0;
          tab.camera = {...view, drag:false};
          tab.displayOptions = {...opts};
          renderer.paint(view, picks);
          const title = canvas.dataset.engine;
          if (title && summary.dataset.engine !== title) {
            summary.dataset.engine = title;
            describe();
          }
        });
    }
    function reset() {
      view = { x: 0.53, y: -0.39, panX: 0, panY: 0, zoom: 1, drag: false };
      renderer.refit();
      repaint();
    }
    function describe() {
      const n = scene.atoms.length;
      const facts = [n.toLocaleString('en-US') + ' atoms'];
      if (n !== scene.count) facts.push(scene.count.toLocaleString('en-US') + ' source records');
      if (opts.bonds && opts.mode !== 'Space fill')
        facts.push(
          scene.links.length.toLocaleString('en-US') + (scene.trace ? ' trace links' : ' estimated bonds'),
        );
      if (scene.periodic) facts.push(scene.periodic + ' periodic');
      if (opts.reps.some((x) => x > 1)) facts.push(opts.reps.join(' × '));
      if (p.frames.length > 1) facts.push('Frame ' + (opts.frame + 1) + ' / ' + p.frames.length);
      if (canvas.dataset.engine) facts.push(canvas.dataset.engine);
      summary.textContent = facts.join(' · ');
      error.textContent = [
        !n ? 'No matching atoms. Change filters.' : '',
        p.note,
        scene.limited ? 'Bond search limited. Check wrapping, lattice size or pair limits.' : '',
        opts.labels && n > 400 ? 'Filter to 400 atoms or fewer for labels.' : '',
      ]
        .filter(Boolean)
        .join(' ');
      host.dataset.count = String(n);
      host.dataset.links = String(scene.links.length);
      if (scene.cell) {
        const fmt = (x) => x.toFixed(3);
        const params = scene.cell.map(G.length).map(fmt);
        cellText.textContent =
          'a, b, c   ' +
          params.join(' · ') +
          ' Å   |   ' +
          fmt(Math.abs(G.volume(scene.cell))) +
          ' Å³   |   ' +
          (scene.pbc.some(Boolean)
            ? 'Periodic ' + ['a', 'b', 'c'].filter((_, i) => scene.pbc[i]).join(', ')
            : 'Cell only');
      }
    }
    function update(changes = {}, refit = true) {
      const next = { ...opts, ...changes };
      try {
        const fresh = G.scene(p, next);
        scene = fresh;
        opts = next;
        renderer.set(scene, opts, refit);
        if (!('frame' in changes) || picks.some((i) => i >= scene.atoms.length)) picks = [];
        if (!view || refit) reset();
        describe();
        selection();
        repaint();
      } catch (e) {
        error.textContent = e.message;
        stop();
      }
      for (const sync of bound) sync();
    }
    function selection() {
      info.replaceChildren();
      if (!picks.length) {
        info.textContent = 'Drag to rotate · Shift-drag to pan · Click 2 or 3 atoms to measure';
        return;
      }
      const points = picks.map((i) => scene.atoms[i].p);
      const v = G.measure(points);
      const a = scene.atoms[picks.at(-1)];
      const site = a.site;
      const coords = (x) => x.map((v) => v.toFixed(3)).join(' ');
      const names = picks.map((i) => scene.atoms[i].e + (scene.atoms[i].i + 1)).join(' – ');
      const msg = el(
        'strong',
        names +
          '    ' +
          (v == null
            ? points.length === 3
              ? 'Undefined angle'
              : ''
            : points.length === 2
              ? v.toFixed(4) + ' Å'
              : v.toFixed(2) + '°'),
      );
      const record = site
        ? [
            site[3],
            site[1] + site[2],
            site[0] ? 'chain ' + site[0] : '',
            site[4] ? 'alt ' + site[4] : '',
            'serial ' + site[6],
          ]
            .filter(Boolean)
            .join(' · ') + '    '
        : '';
      info.append(
        msg,
        button('Clear', () => {
          picks = [];
          selection();
          repaint();
        }),
        el(
          'div',
          record +
            coords(a.p) +
            ' Å' +
            (scene.inv ? '   |   frac ' + coords(G.coord(scene.inv, a.p)) : '') +
            (a.rep.some(Boolean) ? ' · image ' + a.rep.join(',') : ''),
        ),
      );
    }
    function select(key, label, values, box = details) {
      const input = el('select');
      input.setAttribute('aria-label', label);
      for (const [value, title] of values) {
        const option = el('option', title);
        option.value = value;
        input.append(option);
      }
      input.onchange = () => update({ [key]: input.value });
      bound.push(() => (input.value = opts[key] || ''));
      box.append(input);
      return input;
    }
    function toggle(key, label, box = details, desc = label, refit = true) {
      const b = button(label, () => update({ [key]: !opts[key] }, refit));
      b.title = desc;
      bound.push(() => b.setAttribute('aria-pressed', String(!!opts[key])));
      box.append(b);
    }
    function png() {
      renderer.paint(view, picks, true);
      canvas.toBlob((blob) => {
        if (!blob) {
          error.textContent = 'Could not save this view.';
          return;
        }
        const a = el('a'),
          url = URL.createObjectURL(blob);
        a.href = url;
        a.download = (p.name || 'structure') + '-frame-' + (opts.frame + 1) + '.png';
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      }, 'image/png');
      repaint();
    }
    const modes = ['Ball & stick', 'Space fill', 'Wireframe'];
    if (p.sites) modes.push('Trace');
    select(
      'mode',
      'Representation',
      modes.map((m) => [m, m]),
      controls,
    );
    controls.append(button('Reset', reset));
    if (p.cell) toggle('cell', 'Cell', controls);
    toggle('bonds', 'Bonds', controls, 'Estimated from element radii', false);
    toggle('labels', 'Labels', controls, 'Label small selections', false);
    details.hidden = true;
    const gear = button(p.sites ? 'Filters' : p.cell ? 'Repeat' : 'Options', () => {
      details.hidden = !details.hidden;
      gear.setAttribute('aria-expanded', String(!details.hidden));
    });
    controls.append(gear, button('PNG', png));
    const maxLength = el('input');
    maxLength.type = 'number';
    maxLength.placeholder = 'Auto';
    maxLength.min = '.4';
    maxLength.step = '.1';
    maxLength.max = '6';
    maxLength.setAttribute('aria-label', 'Maximum bond length in Å');
    maxLength.onchange = () => update({ cutoff: Math.max(0, +maxLength.value || 0) }, false);
    bound.push(() => (maxLength.value = opts.cutoff || ''));
    const limit = el('label', 'Max bond Å ');
    limit.append(maxLength);
    details.append(limit);
    const cellText = el('div', '', 'sci-cell');
    if (p.cell) {
      details.append(el('span', 'Repeat'));
      ['a', 'b', 'c'].forEach((axis, j) => {
        const input = el('input');
        input.type = 'number';
        input.min = '1';
        input.max = '16';
        input.step = '1';
        input.title = 'Repeat ' + axis;
        input.setAttribute('aria-label', input.title);
        input.onchange = () => {
          const reps = opts.reps.slice();
          reps[j] = Math.min(16, Math.max(1, Math.floor(+input.value) || 1));
          update({ reps });
        };
        bound.push(() => (input.value = String(opts.reps[j])));
        const label = el('label', axis + ' ');
        label.append(input);
        details.append(label);
      });
      if (p.pbc?.some(Boolean)) {
        toggle(
          'periodic',
          'Periodic links',
          details,
          'Teal half-bonds cross the displayed boundary. Link estimates cover adjacent cells.',
          false,
        );
        toggle('wrap', 'Wrap', details, 'Map periodic coordinates into the cell');
      }
      details.append(cellText);
    }
    function choices(key, title, items) {
      const values = [...new Set(items.filter(Boolean))].sort();
      if (values.length)
        select(key, title, [
          ['', 'All ' + title],
          ...values.map((v) => [v, title === 'alt sites' ? 'Blank + ' + v : v]),
        ]);
    }
    choices(
      'element',
      'elements',
      p.frames[0].map((a) => a[0]),
    );
    if (p.sites) {
      const sites = p.sites[0];
      choices(
        'chain',
        'chains',
        sites.map((s) => s[0]),
      );
      choices(
        'residue',
        'residues',
        sites.map((s) => s[1]),
      );
      choices(
        'alt',
        'alt sites',
        sites.map((s) => s[4]),
      );
      toggle('hideWater', 'Hide water');
      toggle('byChain', 'Color by chain', details, 'Use a distinct palette by chain', false);
    }
    details.append(
      button('Clear filters', () =>
        update({ chain: '', residue: '', element: '', alt: '', hideWater: false, reps: [1, 1, 1] }),
      ),
    );
    const top = button('Top', () => {
      view.x = 0;
      view.y = 0;
      repaint();
    });
    top.title = 'Look down Cartesian z';
    details.append(
      top,
      button('Side', () => {
        view.x = Math.PI / 2;
        view.y = 0;
        repaint();
      }),
    );
    host.append(controls, details, canvas);
    const player = el('div', '', 'sci-controls sci-player'),
      fps = el('select');
    const play = button('Play', () => {
      if (playing) stop();
      else {
        playing = true;
        play.textContent = 'Pause';
        tick();
      }
    });
    function stop() {
      clearTimeout(timer);
      playing = false;
      play.textContent = 'Play';
    }
    function tick() {
      if (!playing || dead) return;
      if (document.hidden || window.frameElement?.hidden || !canvas.clientHeight) {
        stop();
        return;
      }
      update({ frame: (opts.frame + 1) % p.frames.length }, false);
      if (playing) timer = setTimeout(tick, 1000 / +fps.value);
    }
    if (p.frames.length > 1) {
      const slider = el('input');
      slider.type = 'range';
      slider.min = 0;
      slider.max = p.frames.length - 1;
      slider.value = 0;
      slider.setAttribute('aria-label', 'Trajectory frame');
      bound.push(() => (slider.value = opts.frame));
      slider.oninput = () => {
        stop();
        update({ frame: +slider.value }, false);
      };
      fps.setAttribute('aria-label', 'Playback speed');
      for (const speed of [1, 2, 5, 10, 20, 30]) {
        const opt = el('option', speed + ' fps');
        opt.value = speed;
        fps.append(opt);
      }
      fps.value = '5';
      player.append(play, slider, fps);
      host.append(player);
    }
    status.append(summary, info, error);
    host.append(status);
    canvas.onpointerdown = (e) => {
      if (e.button !== 0) return;
      canvas.focus({ preventScroll: true });
      canvas.setPointerCapture(e.pointerId);
      started = { x: e.clientX, y: e.clientY, view: { ...view }, pan: e.shiftKey };
    };
    canvas.onpointermove = (e) => {
      if (!started) return;
      const dx = e.clientX - started.x,
        dy = e.clientY - started.y;
      if (!view.drag && Math.hypot(dx, dy) < 3) return;
      view.drag = true;
      if (started.pan) {
        view.panX = started.view.panX + dx;
        view.panY = started.view.panY + dy;
      } else {
        view.x = started.view.x + dy * 0.013;
        view.y = started.view.y + dx * 0.013;
      }
      repaint();
    };
    canvas.onpointerup = (e) => {
      if (started && !view.drag) {
        const i = renderer.pick(e.offsetX, e.offsetY);
        if (i < 0) picks = [];
        else {
          if (picks.length === 3) picks = [];
          if (picks.at(-1) !== i) picks.push(i);
        }
        selection();
      }
      started = null;
      view.drag = false;
      repaint();
    };
    canvas.onpointercancel = () => {
      started = null;
      view.drag = false;
      repaint();
    };
    const zoom = (k) => {
      view.zoom = Math.min(80, Math.max(0.05, view.zoom * k));
      repaint();
    };
    canvas.onwheel = (e) => {
      e.preventDefault();
      zoom(Math.exp(Math.min(1, Math.max(-1, -0.0017 * e.deltaY))));
    };
    canvas.onkeydown = (e) => {
      if (e.key === 'Home') reset();
      else if (e.key === 'ArrowRight') view.y += 0.12;
      else if (e.key === 'ArrowLeft') view.y -= 0.12;
      else if (e.key === 'ArrowUp') view.x -= 0.12;
      else if (e.key === 'ArrowDown') view.x += 0.12;
      else if (['=', '+', '-'].includes(e.key)) zoom(e.key === '-' ? 0.85 : 1.18);
      else if (e.key === 'Escape') {
        picks = [];
        selection();
      } else return;
      e.preventDefault();
      e.stopPropagation();
      repaint();
    };
    const observer = new ResizeObserver(repaint);
    host.dispose = () => {
      dead = true;
      stop();
      observer.disconnect();
      cancelAnimationFrame(drawId);
      renderer.dispose();
    };
    if(tab.live&&tab.displayOptions)opts={...opts,...tab.displayOptions,frame:p.frames.length-1};
    update();
    if(tab.live&&tab.camera)view={...tab.camera};
    observer.observe(canvas);
  }

  function chart(host, p) {
    const data = p.series,
      values = data.filter(Number.isFinite);
    if (!values.length) {
      host.append(el('p', 'No finite values.'));
      return;
    }
    const lo = Math.min(...values),
      hi = Math.max(...values);
    const status = el('div', '', 'sci-status');
    let active = data.length - 1;
    const x = (i, w) => 80 + (w - 100) * (data.length === 1 ? 0.5 : i / (data.length - 1));
    const y = (v, h) => 16 + (h - 53) * (hi === lo ? 0.5 : (hi - v) / (hi - lo));
    function draw(c, w, h, style) {
      c.font = '11px monospace';
      c.strokeStyle = '#7999ac65';
      c.lineWidth = 1;
      c.fillStyle = style.color;
      for (let j = 0; j <= 4; j++) {
        const v = lo + ((hi - lo) * j) / 4,
          b = 16 + (h - 53) * (1 - j / 4);
        c.beginPath();
        c.moveTo(80, b);
        c.lineTo(w - 18, b);
        c.stroke();
        c.fillText(v.toPrecision(6), 3, b + 4);
      }
      c.strokeStyle = '#22a9c5';
      c.lineWidth = 2;
      c.beginPath();
      let start = true;
      data.forEach((v, i) => {
        if (v === null) {
          start = true;
          return;
        }
        if (start) c.moveTo(x(i, w), y(v, h));
        else c.lineTo(x(i, w), y(v, h));
        start = false;
      });
      c.stroke();
      const xx = x(active, w);
      c.fillStyle = '#f59d36';
      c.fillRect(xx, 10, 1, h - 42);
      if (data[active] !== null) {
        c.beginPath();
        c.arc(xx, y(data[active], h), 4.5, 0, 2 * Math.PI);
        c.fill();
      }
      c.fillStyle = style.color;
      c.fillText(p.unit === 'Value' ? 'Flat index' : 'Record', 80, h - 11);
      c.textAlign = 'right';
      c.fillText(String((data.length - 1) * (p.step || 1) + p.offset), w - 20, h - 11);
      status.textContent =
        active * (p.step || 1) +
        p.offset +
        '  ·  ' +
        (data[active] ?? 'non-finite') +
        ' ' +
        p.unit +
        '  ·  ' +
        data.length +
        ' samples';
    }
    const { canvas, repaint } = surface(host, draw);
    canvas.setAttribute('aria-label', p.label + ' · Use left and right arrow keys to inspect values.');
    const select = (i) => {
      active = Math.min(data.length - 1, Math.max(0, i));
      repaint();
    };
    canvas.onpointermove = (e) =>
      select(Math.round(((e.offsetX - 80) / Math.max(1, canvas.clientWidth - 100)) * (data.length - 1)));
    canvas.onkeydown = (e) => {
      if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
        e.preventDefault();
        select(active + (e.key === 'ArrowLeft' ? -1 : 1));
      }
    };
    host.append(status);
    repaint();
  }
  function archive(host, p) {
    const tools = el('div', '', 'sci-controls');
    const input = el('input');
    input.type = 'search';
    input.placeholder = 'Filter member paths';
    input.setAttribute('aria-label', 'Filter member paths');
    const summary = el('span'),
      table = el('table'),
      prev = button('Previous', () => {
        page--;
        paint();
      }),
      next = button('Next', () => {
        page++;
        paint();
      });
    let page = 0;
    function paint() {
      const q = input.value.toLowerCase(),
        items = p.entries.filter((row) => row[0].toLowerCase().includes(q));
      const offset = page * 100;
      const tr = el('tr');
      for (const s of ['Member path', 'Kind', 'Bytes']) tr.append(el('th', s));
      table.replaceChildren(tr);
      for (const [name, kind, n] of items.slice(offset, offset + 100)) {
        const row = table.insertRow();
        for (const v of [name, kind, n.toLocaleString('en-US')]) row.insertCell().textContent = v;
      }
      summary.textContent =
        (items.length
          ? offset + 1 + '–' + Math.min(offset + 100, items.length) + ' of ' + items.length
          : 'No matching entries') +
        ' · Index only' +
        (p.hidden ? ' · ' + p.hidden + ' hidden' : '');
      prev.hidden = !page;
      next.hidden = offset + 100 >= items.length;
    }
    input.oninput = () => {
      page = 0;
      paint();
    };
    tools.append(input, prev, next, summary);
    host.append(tools, table);
    paint();
  }

  function mount(host, p, tab = {}) {
    if (!host || host.dataset.ready) return;
    host.dataset.ready = 'true';
    if (p.view === 'archive') archive(host, p);
    else if (p.view === 'atoms') {
      host.classList.add('sci-atoms');
      molecule(host, p, tab);
    } else if (p.view === 'plot') {
      if (!p.log) chart(host, p);
      else {
        const tools = el('div', '', 'sci-controls'),
          selector = el('select');
        selector.setAttribute('aria-label', 'Output series');
        for (const t of p.traces) {
          const op = el('option', t.label + ' (' + t.unit + ')');
          op.value = t.label;
          selector.append(op);
        }
        const graph = el('div', '', 'sci-chart');
        const live = button('Live', () => {
          tab.live = !tab.live;
          live.setAttribute('aria-pressed', String(tab.live));
          globalThis.workdeckFiles?.poll(true);
        });
        live.title = 'Update automatically when this file changes in the active Files pane';
        live.setAttribute('aria-pressed', String(!!tab.live));
        if (!globalThis.workdeckFiles?.watch) {
          live.textContent = 'Refresh';
          live.title = 'Check the log once. Use watch=True for automatic updates.';
          live.onclick = async () => {
            if (live.disabled) return;
            live.disabled = true;
            tab.live = true;
            try {
              await globalThis.workdeckFiles?.poll(true);
            } finally {
              tab.live = false;
              live.disabled = false;
            }
          };
        }
        tools.append(selector, live);
        host.append(tools, graph);
        const show = () => {
          graph.dispose?.();
          graph.replaceChildren();
          const source = p.traces.find((t) => t.label === tab.series) || p.traces[0];
          selector.value = source.label;
          chart(graph, source);
          const data = source.series;
          if (data.length > 1)
            graph.append(
              el(
                'div',
                'Latest change   ' +
                  (data.at(-1) - data.at(-2)).toPrecision(6) +
                  ' ' +
                  source.unit +
                  ' · ' +
                  data.length +
                  ' records in view',
                'sci-info',
              ),
            );
        };
        selector.onchange = () => {
          tab.series = selector.value;
          show();
        };
        show();
        host.dispose = () => graph.dispose?.();
      }
    } else if (p.view === 'table') {
      const table = el('table');
      const tr = table.insertRow();
      for (const s of p.label === 'Slurm directives'
        ? ['Directive', 'Value', '']
        : ['Dataset', 'Shape', 'Type'])
        tr.append(el('th', s));
      for (const row of p.rows) {
        const r = table.insertRow();
        for (const cell of row) r.insertCell().textContent = cell;
      }
      host.append(table);
    } else host.append(el('p', p.message));
    if (p.limited) host.append(el('div', 'Partial preview · data sampled or truncated', 'sci-status'));
  }
  globalThis.WorkdeckScience = Object.freeze({ mount });
})();
