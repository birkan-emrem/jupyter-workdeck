/* Local canvas projections. No tiles, telemetry or external resources. */
(() => {
  'use strict';
  const X = globalThis.WDX,
    { el, button, select, row, input } = X;
  function surface(host, paint, rotate = false) {
    const c = el('canvas', '', 'wx-space');
    c.width = 900;
    c.height = 640;
    c.tabIndex = 0;
    const g = c.getContext('2d');
    const v = { x: 0, y: 0, a: 0.5, b: -0.35, z: 1 };
    let pending = false;
    function draw() {
      if (pending) return;
      pending = true;
      requestAnimationFrame(() => {
        pending = false;
        g.fillStyle = '#132237';
        g.fillRect(0, 0, 900, 640);
        g.save();
        g.translate(450 + v.x, 320 + v.y);
        g.scale(v.z, v.z);
        paint(g, v);
        g.restore();
      });
    }
    c.onwheel = (e) => {
      e.preventDefault();
      v.z = Math.min(25, Math.max(0.15, v.z * Math.exp(-e.deltaY * 0.001)));
      draw();
    };
    c.onpointerdown = (e) => c.setPointerCapture(e.pointerId);
    c.onpointermove = (e) => {
      if (c.hasPointerCapture(e.pointerId)) {
        if (rotate && !e.shiftKey) {
          v.a += e.movementX * 0.01;
          v.b += e.movementY * 0.01;
        } else {
          v.x += e.movementX / Math.min(c.clientWidth / 900, c.clientHeight / 640);
          v.y += e.movementY / Math.min(c.clientWidth / 900, c.clientHeight / 640);
        }
        draw();
      }
    };
    const reset = button('Reset', () => {
      Object.assign(v, { x: 0, y: 0, a: 0.5, b: -0.35, z: 1 });
      draw();
    });
    const png = button('PNG', () => {
      const a = el('a');
      a.download = 'view.png';
      a.href = c.toDataURL();
      a.click();
    });
    host.append(
      c,
      row(
        reset,
        png,
        el(
          'span',
          rotate ? 'Drag to rotate · Shift-drag to pan · Scroll to zoom' : 'Drag to pan · Scroll to zoom',
          'wx-muted',
        ),
      ),
    );
    draw();
    return { draw, c, v };
  }
  function map(host, obj) {
    const shapes = [],
      points = [];
    function walk(o, props = {}) {
      if (!o || typeof o !== 'object') return;
      if (o.type === 'FeatureCollection') {
        o.features?.forEach((f) => walk(f));
        return;
      }
      if (o.type === 'Feature') {
        walk(o.geometry, o.properties || {});
        return;
      }
      if (o.type === 'GeometryCollection') {
        o.geometries?.forEach((f) => walk(f, props));
        return;
      }
      const coords = o.coordinates;
      if (!Array.isArray(coords)) return;
      if (o.type.startsWith('Multi')) {
        coords.forEach((c) => walk({ type: o.type.slice(5), coordinates: c }, props));
        return;
      }
      const rings = o.type === 'Polygon' ? coords : o.type === 'Point' ? [[coords]] : [coords];
      const paths = rings.map((r) =>
        r.filter(
          (pt) =>
            Array.isArray(pt) &&
            Number.isFinite(pt[0]) &&
            Number.isFinite(pt[1]) &&
            Math.abs(pt[0]) <= 180 &&
            Math.abs(pt[1]) <= 90,
        ),
      );
      for (const path of paths) points.push(...path);
      shapes.push({ paths, props, type: o.type });
    }
    walk(obj);
    if (!points.length) {
      host.textContent = 'No valid longitude and latitude pairs.';
      return;
    }
    const lon = points.map((p) => p[0]),
      lat = points.map((p) => p[1]),
      a = Math.min(...lon),
      b = Math.max(...lon),
      d = Math.min(...lat),
      e = Math.max(...lat);
    const s = Math.min(790 / (b - a || 0.001), 540 / (e - d || 0.001)),
      x = (p) => s * (p[0] - (a + b) / 2),
      y = (p) => -s * (p[1] - (d + e) / 2);
    const info = el(
      'div',
      shapes.length + ' geometries · Longitude / latitude · Click a feature for details',
      'wx-foot',
    );
    let chosen = null;
    const view = surface(host, (g, v) => {
      g.strokeStyle = '#253b56';
      g.lineWidth = 1 / v.z;
      for (let i = -720; i <= 720; i += 80) {
        g.beginPath();
        g.moveTo(i, -480);
        g.lineTo(i, 480);
        g.moveTo(-720, i);
        g.lineTo(720, i);
        g.stroke();
      }
      for (const f of shapes) {
        g.beginPath();
        g.fillStyle = chosen === f ? '#f6ba52' : '#46c7c594';
        g.strokeStyle = chosen === f ? '#ffbf68' : '#74deef';
        g.lineWidth = 2 / v.z;
        for (const path of f.paths) {
          path.forEach((p, i) => {
            if (f.type === 'Point') g.arc(x(p), y(p), 6 / v.z, 0, Math.PI * 2);
            else if (!i) g.moveTo(x(p), y(p));
            else g.lineTo(x(p), y(p));
          });
          if (f.type === 'Polygon') g.closePath();
        }
        if (f.type !== 'LineString') g.fill('evenodd');
        g.stroke();
      }
    });
    view.c.onclick = (ev) => {
      const scale = Math.min(view.c.clientWidth / 900, view.c.clientHeight / 640);
      const px = ((ev.offsetX - view.c.clientWidth / 2) / scale - view.v.x) / view.v.z,
        py = ((ev.offsetY - view.c.clientHeight / 2) / scale - view.v.y) / view.v.z;
      let best = Infinity;
      for (const f of shapes) {
        let inside = false;
        for (const path of f.paths)
          path.forEach((p, i) => {
            const q = path[i ? i - 1 : path.length - 1];
            const dx = x(q) - x(p),
              dy = y(q) - y(p);
            const u =
              !i && f.type === 'LineString'
                ? 0
                : Math.min(1, Math.max(0, ((px - x(p)) * dx + (py - y(p)) * dy) / (dx * dx + dy * dy || 1)));
            const dist = (x(p) + u * dx - px) ** 2 + (y(p) + u * dy - py) ** 2;
            if (dist < best) {
              best = dist;
              chosen = f;
            }
            if (f.type === 'Polygon' && y(p) > py !== y(q) > py && px < x(p) + (dx * (py - y(p))) / dy)
              inside = !inside;
          });
        if (inside) {
          chosen = f;
          best = 0;
        }
      }
      info.textContent = chosen.type + ' · ' + JSON.stringify(chosen.props).slice(0, 500);
      view.draw();
    };
    host.append(info);
  }
  function volume(host, v, req) {
    let mesh = null,
      axis = 2,
      plane = 0;
    const direction = select('Section normal', ['a', 'b', 'c'], 'c', (val) => {
      axis = 'abc'.indexOf(val);
      reset();
    });
    const slider = input('Grid plane', '0', 'range'),
      level = input('Isovalue', String(Number(((v.min + v.max) / 2).toPrecision(6))), 'number');
    level.step = 'any';
    const status = el('div', '', 'wx-foot');
    const details = el(
      'div',
      v.label + ' · ' + v.shape.join(' × ') + ' → ' + v.sample.join(' × ') + ' · First field · ' + v.unit,
      'wx-foot',
    );
    const iso = button('Isosurface', async (b) => {
      b.disabled = true;
      status.textContent = 'Computing surface…';
      try {
        mesh = await req('surface', { level: Number(level.value) });
        status.textContent =
          mesh.faces.length.toLocaleString() + ' triangles · ' + mesh.atoms.length + ' atom markers';
        view.draw();
      } catch (e) {
        status.textContent = e.message;
      } finally {
        b.disabled = false;
      }
    });
    host.append(
      details,
      row(
        direction,
        slider,
        level,
        iso,
        button('Slice', () => reset()),
      ),
    );
    const view = surface(
      host,
      (g, state) => {
        if (mesh) {
          const vertices = mesh.vertices;
          const mins = [0, 1, 2].map((j) => Math.min(...vertices.map((p) => p[j]))),
            maxs = [0, 1, 2].map((j) => Math.max(...vertices.map((p) => p[j])));
          const factor = 500 / Math.max(...maxs.map((n, j) => n - mins[j]), 1e-10);
          const a = Math.sin(state.a),
            b = Math.cos(state.a),
            c = Math.sin(state.b),
            d = Math.cos(state.b);
          function project(p) {
            const [x, y, z] = p.map((n, j) => factor * (n - (mins[j] + maxs[j]) / 2));
            const z1 = z * b - x * a;
            return [x * b + z * a, y * d - z1 * c, z1 * d + y * c];
          }
          const pos = vertices.map(project);
          const shapes = mesh.faces.map(([i, j, k]) => ({
            points: [pos[i], pos[j], pos[k]],
            depth: (pos[i][2] + pos[j][2] + pos[k][2]) / 3,
          }));
          for (const atom of mesh.atoms) {
            const point = project(atom.slice(1));
            shapes.push({ point, depth: point[2] });
          }
          shapes.sort((a, b) => a.depth - b.depth);
          for (const face of shapes) {
            if (face.point) {
              g.beginPath();
              g.fillStyle = '#ffc674';
              g.arc(face.point[0], face.point[1], 5, 0, Math.PI * 2);
              g.fill();
              continue;
            }
            const [p, q, r] = face.points,
              dx = q[0] - p[0],
              dy = q[1] - p[1],
              dz = q[2] - p[2],
              ex = r[0] - p[0],
              ey = r[1] - p[1],
              ez = r[2] - p[2];
            const nx = dy * ez - dz * ey,
              ny = dz * ex - dx * ez,
              nz = dx * ey - dy * ex;
            const shade = Math.abs(0.3 * nx - 0.5 * ny + 0.8 * nz) / (Math.hypot(nx, ny, nz) || 1);
            g.fillStyle = g.strokeStyle =
              'hsl(' + (Number(level.value) < 0 ? 24 : 185) + ' 61% ' + Math.round(25 + 48 * shade) + '%)';
            g.lineWidth = 0.55;
            g.beginPath();
            g.moveTo(...p.slice(0, 2));
            g.lineTo(...q.slice(0, 2));
            g.lineTo(...r.slice(0, 2));
            g.closePath();
            g.fill();
            g.stroke();
          }
          return;
        }
        const col = (axis + 1) % 3,
          r = (axis + 2) % 3,
          n = v.sample[col],
          m = v.sample[r],
          idx = [0, 0, 0];
        idx[axis] = plane;
        for (let i = 0; i < n; i++)
          for (let j = 0; j < m; j++) {
            idx[col] = i;
            idx[r] = j;
            const z = v.values[(idx[0] * v.sample[1] + idx[1]) * v.sample[2] + idx[2]],
              f = (z - v.min) / (v.max - v.min || 1);
            g.fillStyle = 'hsl(' + (226 - 210 * f) + ' 78% ' + (26 + 42 * f) + '%)';
            g.fillRect(-266 + (532 * i) / n, 266 - (532 * (j + 1)) / m, 532 / n + 0.8, 532 / m + 0.8);
          }
      },
      true,
    );
    function reset() {
      mesh = null;
      slider.min = 0;
      slider.max = v.sample[axis] - 1;
      slider.value = Math.floor(v.sample[axis] / 2);
      slide();
    }
    function slide() {
      mesh = null;
      plane = Number(slider.value);
      status.textContent =
        'Plane ' +
        (v.axes[axis][plane] + 1) +
        ' / ' +
        v.shape[axis] +
        ' · Index grid · Low ' +
        v.min.toPrecision(5) +
        ' → high ' +
        v.max.toPrecision(5);
      view.draw();
    }
    slider.oninput = slide;
    host.append(status);
    reset();
  }
  Object.assign(X, { map, volume });
})();
