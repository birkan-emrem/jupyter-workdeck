/* Table transformations are local and never change the source on disk. */
(() => {
  'use strict';
  const X = globalThis.WDX,
    { el, button, input, select, row, save } = X;
  const missing = (v) => v == null || /^(?:na|n\/a|nan|null|none|-)?$/i.test(String(v).trim());
  const num = (v) =>
    missing(v)
      ? NaN
      : Number(
          String(v)
            .trim()
            .replace(/(\d)[dD]([+-]?\d+)$/, '$1e$2'),
        );
  const fmt = (x) => (Number.isFinite(x) ? Number(x.toPrecision(6)).toString() : '—');
  const colors = ['#2679c9', '#df7753', '#069982', '#ad64ce', '#c48b12', '#5572dc'];
  function stats(values) {
    const a = values
        .map(num)
        .filter(Number.isFinite)
        .sort((a, b) => a - b),
      n = a.length;
    const average = a.reduce((s, x) => s + x, 0) / n;
    return [
      values.filter(missing).length,
      new Set(values.filter((x) => !missing(x))).size,
      n,
      fmt(a[0]),
      fmt(n % 2 ? a[n >> 1] : (a[n / 2 - 1] + a[n / 2]) / 2),
      fmt(average),
      fmt(a[n - 1]),
      fmt(n > 1 ? Math.sqrt(a.reduce((s, x) => s + (x - average) ** 2, 0) / (n - 1)) : NaN),
    ];
  }
  function grid(names, rows, sort) {
    const table = el('table', '', 'wx-table'),
      head = table.createTHead().insertRow(),
      body = table.createTBody();
    for (const [i, name] of names.entries()) {
      const th = el('th');
      th.append(sort ? button(name, () => sort(i), 'Sort by ' + name) : el('span', name));
      head.append(th);
    }
    for (const cells of rows) {
      const tr = body.insertRow();
      for (const v of cells) {
        const td = tr.insertCell();
        td.textContent = v ?? '';
        td.title = td.textContent;
        if (missing(v)) td.className = 'wx-missing';
      }
    }
    return table;
  }
  function plot(host, series, kind = 'Line', xlabel = 'Row', ylabel = 'Value') {
    const canvas = el('canvas', '', 'wx-plot');
    canvas.width = 1080;
    canvas.height = 600;
    canvas.setAttribute('aria-label', kind + ' plot of ' + ylabel + ' by ' + xlabel);
    const g = canvas.getContext('2d');
    const points = series.flatMap((s) => s.points);
    if (!points.length) {
      host.append(el('div', 'No numeric pairs in this selection.', 'wx-foot'));
      return;
    }
    const xs = points.map((p) => p[0]),
      ys = points.map((p) => p[1]);
    let x0 = Math.min(...xs),
      x1 = Math.max(...xs),
      y0 = Math.min(...ys),
      y1 = Math.max(...ys);
    if (kind === 'Histogram' || kind === 'Bar') {
      y0 = Math.min(0, y0);
      y1 = Math.max(0, y1);
    }
    if ((kind === 'Bar' || kind === 'Histogram') && x1 !== x0) {
      const pad = (x1 - x0) / Math.max(4, points.length * 2);
      x0 -= pad;
      x1 += pad;
    }
    if (x0 === x1) {
      x0 -= 0.5;
      x1 += 0.5;
    }
    if (y0 === y1) {
      y0 -= 0.5;
      y1 += 0.5;
    }
    const x = (v) => 130 + (880 * (v - x0)) / (x1 - x0),
      y = (v) => 500 - (435 * (v - y0)) / (y1 - y0);
    g.fillStyle = '#f9fbfe';
    g.fillRect(0, 0, 1080, 600);
    g.font = '18px system-ui';
    g.fillStyle = '#39516a';
    g.textAlign = 'left';
    g.fillText(ylabel, 28, 34, 1010);
    g.strokeStyle = '#dbe4ed';
    g.lineWidth = 1.5;
    for (let i = 0; i <= 5; i++) {
      const Y = 500 - 87 * i;
      g.beginPath();
      g.moveTo(130, Y);
      g.lineTo(1010, Y);
      g.stroke();
      g.textAlign = 'right';
      g.fillText(fmt(y0 + ((y1 - y0) * i) / 5), 116, Y + 6, 108);
    }
    const labels = new Map(points.map(([a, , label]) => [a, label ?? fmt(a)]));
    const ticks = Array.from(labels.keys()).sort((a, b) => a - b);
    const stride = Math.max(1, Math.ceil((ticks.length - 1) / 5));
    let previous = -Infinity;
    g.textAlign = 'center';
    for (let i = 0; i < ticks.length; i++) {
      if (i % stride && i !== ticks.length - 1) continue;
      const value = ticks[i],
        px = x(value);
      if (px - previous < 125) continue;
      previous = px;
      g.beginPath();
      g.moveTo(px, 65);
      g.lineTo(px, 500);
      g.stroke();
      const label = String(labels.get(value));
      g.fillText(label.length > 18 ? label.slice(0, 17) + '…' : label, px, 534, 122);
    }
    g.fillText(xlabel, 570, 580, 930);
    const legend = el('div', '', 'wx-foot');
    for (const [i, s] of series.entries()) {
      const color = colors[i % colors.length];
      g.strokeStyle = color;
      g.fillStyle = color;
      g.lineWidth = 3;
      if (kind === 'Line') {
        g.beginPath();
        for (const [a, b] of s.points) g.lineTo(x(a), y(b));
        g.stroke();
      }
      if (kind === 'Histogram' || kind === 'Bar') {
        const width = Math.max(1, Math.min(50, 820 / s.points.length));
        for (const [a, b] of s.points) g.fillRect(x(a) - width / 2, y(b), width, y(0) - y(b));
      } else if (kind === 'Scatter' || s.points.length < 150) {
        for (const [a, b] of s.points) {
          g.beginPath();
          g.arc(x(a), y(b), 4.6, 0, Math.PI * 2);
          g.fill();
        }
      }
      const label = el('span', '● ' + s.name + '  ');
      label.style.color = color;
      legend.append(label);
    }
    const tip = el('span', 'Move over the chart to inspect values.');
    canvas.onpointermove = (e) => {
      const r = canvas.getBoundingClientRect(),
        px = ((e.clientX - r.left) * 1080) / r.width,
        py = ((e.clientY - r.top) * 600) / r.height;
      let distance = Infinity;
      for (const s of series)
        for (const [a, b, label] of s.points) {
          const d = (px - x(a)) ** 2 + (py - y(b)) ** 2;
          if (d < distance) {
            distance = d;
            tip.textContent = s.name + ' · ' + (label ?? fmt(a)) + ' → ' + fmt(b);
          }
        }
    };
    const exportBtn = button('PNG', () => {
      const a = el('a');
      a.download = 'plot.png';
      a.href = canvas.toDataURL();
      a.click();
    });
    host.append(canvas, legend, row(tip, exportBtn));
  }
  function data(host, t, d) {
    const opt = (t.tableState ??= {}),
      names = d.columns,
      filter = input('Filter rows', opt.filter || ''),
      only = button('Missing', (b) => {
        opt.missing = !opt.missing;
        b.setAttribute('aria-pressed', String(!!opt.missing));
        opt.page = 0;
        update();
      });
    only.setAttribute('aria-pressed', String(!!opt.missing));
    const area = el('div', '', 'wx-scroll'),
      top = row(filter, only),
      foot = el('div', '', 'wx-foot');
    const columns = names.map((name, i) => [i, name]),
      numeric = columns.filter(([i]) => d.rows.some((r) => Number.isFinite(num(r[i]))));
    const yDefault = numeric.length > 1 ? numeric[1][0] : (numeric[0]?.[0] ?? 0);
    if (opt.y == null || opt.y >= names.length) opt.y = yDefault;
    if (opt.x == null || opt.x >= names.length) opt.x = numeric.length > 1 ? numeric[0][0] : -1;
    const graph = select(
      'Plot type',
      ['Line', 'Scatter', 'Bar', 'Histogram', 'Heatmap'],
      opt.kind || 'Line',
      (v) => {
        opt.kind = v;
        update();
      },
    );
    const xs = select('X column', [[-1, 'Row'], ...columns], opt.x, (v) => {
      opt.x = Number(v);
      update();
    });
    const ys = select('Y column', columns, opt.y, (v) => {
      opt.y = Number(v);
      update();
    });
    const second = select('Second series', [[-1, '+ Series'], ...columns], opt.other ?? -1, (v) => {
      opt.other = Number(v);
      update();
    });
    let rows = [];
    function output() {
      const quote = (v) => {
        let s = String(v ?? '');
        if (!Number.isFinite(num(s)) && /^\s*[=+@-]/.test(s)) s = "'" + s;
        return '"' + s.replaceAll('"', '""') + '"';
      };
      save('selection.csv', [names, ...rows].map((r) => r.map(quote).join(',')).join('\r\n'), 'text/csv');
    }
    top.append(button('Export CSV', output, 'Save filtered sample as CSV'));
    host.append(top);
    if (t.mode === 'Plot') host.append(row(graph, el('span', 'X'), xs, el('span', 'Y'), ys, second));
    host.append(area, foot);
    function update() {
      opt.filter = filter.value;
      const term = opt.filter.toLowerCase();
      rows = d.rows.filter(
        (r) =>
          (!term || r.some((v) => String(v).toLowerCase().includes(term))) &&
          (!opt.missing || r.some(missing)),
      );
      if (opt.sort != null)
        rows.sort((a, b) => {
          const u = a[opt.sort],
            v = b[opt.sort];
          return (
            opt.dir *
            (Number.isFinite(num(u)) && Number.isFinite(num(v))
              ? num(u) - num(v)
              : String(u).localeCompare(String(v), undefined, { numeric: true }))
          );
        });
      area.replaceChildren();
      foot.textContent =
        d.label +
        ' · ' +
        rows.length +
        ' of ' +
        d.rows.length +
        ' rows' +
        (d.total ? ' · ' + d.total.toLocaleString() + ' in file' : '') +
        (d.limited ? ' · Partial sample' : '');
      if (t.mode === 'Statistics') {
        const sets = names.map((name, i) => [name, ...stats(rows.map((r) => r[i]))]);
        area.append(
          grid(
            ['Column', 'Missing', 'Distinct', 'Numeric', 'Min', 'Median', 'Mean', 'Max', 'Sample SD'],
            sets,
          ),
        );
        return;
      }
      if (t.mode === 'Plot') {
        const kind = graph.value;
        second.hidden = !['Scatter', 'Line'].includes(kind);
        xs.disabled = ['Histogram', 'Heatmap'].includes(kind);
        ys.disabled = kind === 'Heatmap';
        if (kind === 'Heatmap') {
          const c = el('canvas', '', 'wx-plot');
          c.width = 960;
          c.height = 550;
          const g = c.getContext('2d'),
            nums = rows.flatMap((r) => r.map(num)).filter(Number.isFinite);
          if (!nums.length) {
            area.textContent = 'No numeric cells.';
            return;
          }
          const lo = Math.min(...nums),
            hi = Math.max(...nums);
          rows.forEach((r, i) =>
            r.forEach((v, j) => {
              let z = (num(v) - lo) / (hi - lo || 1);
              g.fillStyle = Number.isFinite(z)
                ? 'hsl(' + (222 - 195 * z) + ' 75% ' + (36 + 28 * z) + '%)'
                : '#aaa';
              g.fillRect(
                (j * c.width) / names.length,
                (i * c.height) / rows.length,
                Math.ceil(c.width / names.length),
                Math.ceil(c.height / rows.length),
              );
            }),
          );
          const tip = el(
            'div',
            'Low ' + fmt(lo) + ' · High ' + fmt(hi) + ' · Gray means nonnumeric',
            'wx-foot',
          );
          c.onpointermove = (e) => {
            const r = rows[Math.floor((rows.length * e.offsetY) / c.clientHeight)],
              j = Math.floor((names.length * e.offsetX) / c.clientWidth);
            tip.textContent = names[j] + ' · ' + r?.[j];
          };
          area.append(c, tip);
          return;
        }
        if (kind === 'Histogram') {
          const values = rows.map((r) => num(r[opt.y])).filter(Number.isFinite),
            n = Math.min(40, Math.ceil(Math.sqrt(values.length))),
            min = Math.min(...values),
            max = Math.max(...values);
          const step = (max - min || 1) / (n || 1),
            counts = Array(n).fill(0);
          for (const v of values) counts[Math.min(n - 1, Math.floor((v - min) / step))]++;
          plot(
            area,
            [
              {
                name: names[opt.y],
                points: counts.map((v, i) => [
                  min + (i + 0.5) * step,
                  v,
                  fmt(min + i * step) + '–' + fmt(min + (i + 1) * step),
                ]),
              },
            ],
            kind,
            names[opt.y],
            'Count',
          );
          return;
        }
        const columnsY = opt.other >= 0 && kind !== 'Bar' ? [opt.y, opt.other] : [opt.y];
        const dates =
          opt.x >= 0 &&
          rows.length &&
          rows.every(
            (r) => /^\d{4}-\d\d-\d\d(?:$|[T ])/.test(r[opt.x]) && Number.isFinite(Date.parse(r[opt.x])),
          );
        const category = opt.x >= 0 && (kind === 'Bar' || (!dates && !numeric.some(([i]) => i === opt.x)));
        const series = columnsY.map((i) => ({
          name: names[i],
          points: rows
            .map((r, j) => [
              opt.x < 0 || category ? j + 1 : dates ? Date.parse(r[opt.x]) : num(r[opt.x]),
              num(r[i]),
              category || dates ? r[opt.x] : undefined,
            ])
            .filter(([a, b]) => Number.isFinite(a) && Number.isFinite(b)),
        }));
        plot(
          area,
          series,
          kind,
          xs.selectedOptions[0].textContent + (category ? ' · row order' : dates ? ' · UTC' : ''),
          series.map((s) => s.name).join(' / '),
        );
        return;
      }
      const last = Math.max(0, Math.ceil(rows.length / 100) - 1);
      opt.page = Math.min(opt.page || 0, last);
      const title = names.map((name, i) => name + (i === opt.sort ? (opt.dir > 0 ? ' ↑' : ' ↓') : ''));
      area.append(
        grid(title, rows.slice(opt.page * 100, opt.page * 100 + 100), (i) => {
          opt.dir = opt.sort === i ? -opt.dir : 1;
          opt.sort = i;
          opt.page = 0;
          update();
        }),
      );
      if (last) {
        const prev = button('‹', () => {
            opt.page--;
            update();
          }),
          next = button('›', () => {
            opt.page++;
            update();
          });
        prev.disabled = !opt.page;
        next.disabled = opt.page === last;
        foot.append(prev, el('span', opt.page + 1 + ' / ' + (last + 1)), next);
      }
    }
    filter.oninput = () => {
      opt.page = 0;
      update();
    };
    update();
  }
  Object.assign(X, { grid, plot, data, num, stats });
})();
