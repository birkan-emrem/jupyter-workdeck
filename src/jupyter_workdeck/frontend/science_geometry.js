/* Coordinates stay in Cartesian Å. Periodic links store the image translation
   so the renderer can show both ends without drawing through the entire box. */
(() => {
  'use strict';
  const maxAtoms = 100000;
  const elements = {
    H: ['#e4f2ff', 0.31, 1.2],
    He: ['#b9ecfc', 0.28, 1.4],
    Li: ['#b985ff', 1.28, 1.82],
    Be: ['#a4df32', 0.96, 1.53],
    B: ['#ec8e8e', 0.84, 1.92],
    C: ['#8295ab', 0.76, 1.7],
    N: ['#4686ff', 0.71, 1.55],
    O: ['#fc5362', 0.66, 1.52],
    F: ['#7fde91', 0.57, 1.47],
    Ne: ['#a3d8e6', 0.58, 1.54],
    Na: ['#af7aed', 1.66, 2.27],
    Mg: ['#8ad94a', 1.41, 1.73],
    Al: ['#c9bacd', 1.21, 1.84],
    Si: ['#e3ac83', 1.11, 2.1],
    P: ['#fb8b3c', 1.07, 1.8],
    S: ['#f9c345', 1.05, 1.8],
    Cl: ['#5cdb79', 1.02, 1.75],
    Ar: ['#6ec0d1', 1.06, 1.88],
    K: ['#965dd5', 2.03, 2.75],
    Ca: ['#59df8e', 1.76, 2.31],
    Sc: ['#c2c7d5', 1.7, 2.15],
    Ti: ['#9caec2', 1.6, 2.15],
    V: ['#a4a9af', 1.53, 2.05],
    Cr: ['#9cb3db', 1.39, 2.05],
    Mn: ['#ba86ce', 1.39, 2.05],
    Fe: ['#ef8649', 1.32, 2],
    Co: ['#f77d98', 1.26, 2],
    Ni: ['#72c67d', 1.24, 1.97],
    Cu: ['#da915b', 1.32, 1.96],
    Zn: ['#8396d8', 1.22, 2.01],
    Ga: ['#bd97ad', 1.22, 1.87],
    Ge: ['#87aeae', 1.2, 2.11],
    As: ['#cd91e9', 1.19, 1.85],
    Se: ['#ffa743', 1.2, 1.9],
    Br: ['#cb5d3f', 1.2, 1.85],
    Zr: ['#6ad4d9', 1.75, 2.23],
    Nb: ['#7499db', 1.64, 2.18],
    Mo: ['#31b6de', 1.54, 2.1],
    Ru: ['#7ebfcc', 1.46, 2.05],
    Pd: ['#9dbbcf', 1.39, 2.05],
    Ag: ['#becddd', 1.45, 2.03],
    Cd: ['#e7d77f', 1.44, 2.18],
    Sn: ['#97a5bc', 1.39, 2.17],
    I: ['#be70cf', 1.39, 1.98],
    W: ['#5c98d5', 1.62, 2.1],
    Pt: ['#d4d7e1', 1.36, 2.05],
    Au: ['#ffbd3e', 1.36, 2.1],
    Pb: ['#8d929c', 1.46, 2.02],
  };
  elements.D = elements.T = elements.H;
  const palette = ['#4fced3', '#ed9264', '#9989f9', '#e8c35e', '#6dd098', '#e782ae', '#7bbaff'];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const times = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const length = (a) => Math.hypot(...a);
  const cart = (cell, t) => add(add(times(cell[0], t[0]), times(cell[1], t[1])), times(cell[2], t[2]));
  const coord = (basis, p) => basis.map((a) => dot(a, p));
  const volume = (cell) => dot(cell[0], cross(cell[1], cell[2]));
  function inverse(cell) {
    const v = volume(cell);
    if (!Number.isFinite(v) || Math.abs(v) < 1e-10) return null;
    return cell.map((_, i) => times(cross(cell[(i + 1) % 3], cell[(i + 2) % 3]), 1 / v));
  }
  function measure(points) {
    if (points.length === 2) return length(sub(points[0], points[1]));
    if (points.length !== 3) return null;
    const a = sub(points[0], points[1]),
      b = sub(points[2], points[1]);
    return length(a) * length(b) > 1e-12
      ? (Math.atan2(length(cross(a, b)), dot(a, b)) * 180) / Math.PI
      : null;
  }
  const metals = new Set(
    'Li Be Na Mg Al K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Zr Nb Mo Ru Pd Ag Cd Sn W Pt Au Pb'.split(' '),
  );
  function bonds(atoms, cell, pbc, trace = false, cutoff = 0) {
    const links = [];
    let checks = 0,
      limited = false,
      periodic = 0;
    const result = () => ({ links, checks, limited, periodic });
    if (trace) {
      const previous = new Map();
      for (let i = 0; i < atoms.length; i++) {
        const atom = atoms[i],
          key = atom.site[0] + ' ' + atom.site[3],
          prev = previous.get(key);
        if (prev !== undefined) {
          const d = length(sub(atom.p, atoms[prev].p));
          if (d > 1 && d < (atom.site[3] === 'CA' ? 4.6 : 8.5)) links.push([prev, i]);
        }
        previous.set(key, i);
      }
      return result();
    }
    if (!atoms.length) return result();
    // Use the largest possible pair cutoff as the grid width.
    const radius = atoms.reduce((r, a) => Math.max(a.r, r), 0.1);
    const width = radius * 2.35 + 0.08,
      grid = new Map();
    const cellIndex = (x) => Math.floor(x / width);
    const key = (x, y, z) => x + ',' + y + ',' + z;
    for (let i = 0; i < atoms.length; i++) {
      const k = key(...atoms[i].p.map(cellIndex));
      if (!grid.has(k)) grid.set(k, []);
      grid.get(k).push(i);
    }
    const inv = cell && pbc.some(Boolean) ? inverse(cell) : null;
    if (cell && pbc.some(Boolean) && !inv) limited = true;
    const offsets = [[0, 0, 0]];
    if (inv) {
      for (let axis = 0; axis < 3; axis++)
        if (pbc[axis]) {
          const reach = length(inv[axis]) * width;
          if (reach > 2) limited = true;
          for (const v of offsets.slice())
            for (const k of reach > 1 ? [-2, -1, 1, 2] : [-1, 1]) {
              const next = v.slice();
              next[axis] = k;
              offsets.push(next);
            }
        }
    }
    const shifts = offsets.map((v) => (cell ? cart(cell, v) : v));
    const tol = inv?.map((n) => length(n) * width + 1e-7);
    for (let i = 0; i < atoms.length; i++) {
      const a = atoms[i],
        frac = inv ? coord(inv, a.p) : null;
      if (frac && frac.some((v, j) => pbc[j] && (v < -1e-6 || v > 1.000001))) limited = true;
      for (let m = 0; m < offsets.length; m++) {
        const off = offsets[m];
        if (m && off.some((v, j) => (v > 0 ? frac[j] + v > 1 + tol[j] : v < 0 && frac[j] + v < -tol[j])))
          continue;
        const target = m ? add(a.p, shifts[m]) : a.p;
        const [x, y, z] = target.map(cellIndex);
        for (let u = x - 1; u <= x + 1; u++)
          for (let v = y - 1; v <= y + 1; v++)
            for (let w = z - 1; w <= z + 1; w++) {
              const neighbors = grid.get(key(u, v, w));
              if (!neighbors) continue;
              for (const j of neighbors) {
                if (++checks > 8000000 || links.length >= 320000) {
                  limited = true;
                  return result();
                }
                if (j < i || (j === i && (!m || off.find(Boolean) < 0))) continue;
                const b = atoms[j];
                if (a.site?.[4] && b.site?.[4] && a.site[4] !== b.site[4]) continue;
                // A narrower tolerance avoids linking second-shell metal neighbors in layered crystals.
                const inferred =
                  metals.has(a.e) && metals.has(b.e) ? (a.r + b.r) * 1.02 : (a.r + b.r) * 1.17 + 0.075;
                const limit = cutoff > 0 ? Math.min(cutoff, inferred) : inferred;
                const delta = sub(target, b.p),
                  d = dot(delta, delta);
                if (d > 0.16 && d <= limit * limit) {
                  if (m) {
                    links.push([i, j, times(shifts[m], -1)]);
                    periodic++;
                  } else links.push([i, j]);
                }
              }
            }
      }
    }
    return result();
  }
  function scene(data, options = {}) {
    const frame = options.frame || 0,
      source = data.frames[frame],
      sites = data.sites?.[frame];
    const cell = data.cells ? data.cells[frame] : data.cell;
    const pbc = data.periodicity?.[frame] || data.pbc || [false, false, false];
    const reps = cell
      ? (options.reps || [1, 1, 1]).map((n) => Math.max(1, Math.min(16, Math.floor(n) || 1)))
      : [1, 1, 1];
    const trace = !!sites && options.mode === 'Trace';
    const base = [];
    const inv = cell ? inverse(cell) : null;
    const chains = new Map();
    for (let i = 0; i < source.length; i++) {
      const [e, x, y, z] = source[i],
        site = sites?.[i];
      if (options.element && options.element !== e) continue;
      if (site) {
        if (!chains.has(site[0])) chains.set(site[0], palette[chains.size % palette.length]);
        if (options.chain && site[0] !== options.chain) continue;
        if (options.residue && site[1] !== options.residue) continue;
        if (options.alt && site[4] && site[4] !== options.alt) continue;
        if (
          trace &&
          (site[5] || !['CA', 'P'].includes(site[3]) || (site[4] && site[4] !== (options.alt || 'A')))
        )
          continue;
        if (options.hideWater && ['HOH', 'WAT', 'DOD'].includes(site[1])) continue;
      }
      const [color, r, vdw] = elements[e] || ['#c591d5', 1, 1.9];
      let p = [x, y, z];
      if (options.wrap && inv)
        p = cart(
          cell,
          coord(inv, p).map((v, j) => (pbc[j] ? v - Math.floor(v + 1e-10) : v)),
        );
      base.push({
        e,
        p,
        site,
        i,
        r,
        vdw,
        color: site && (trace || options.byChain) ? chains.get(site[0]) : color,
      });
    }
    if (base.length * reps[0] * reps[1] * reps[2] > maxAtoms)
      throw new Error('Reduce repeats or filter atoms. Maximum 100,000 visible atoms.');
    const atoms = [];
    for (let a = 0; a < reps[0]; a++)
      for (let b = 0; b < reps[1]; b++)
        for (let c = 0; c < reps[2]; c++) {
          const rep = [a, b, c],
            offset = cell ? cart(cell, rep) : [0, 0, 0];
          for (const atom of base) atoms.push({ ...atom, p: add(atom.p, offset), rep });
        }
    const box = cell?.map((row, i) => times(row, reps[i]));
    const topology =
      options.bonds === false || options.mode === 'Space fill'
        ? { links: [], limited: false, checks: 0, periodic: 0 }
        : bonds(atoms, box, options.periodic === false ? [false, false, false] : pbc, trace, options.cutoff);
    const corners = box
      ? Array.from({ length: 8 }, (_, i) => cart(box, [i & 1, (i >> 1) & 1, (i >> 2) & 1]))
      : [];
    return { atoms, box, cell, inv, pbc, reps, corners, count: source.length, trace, ...topology };
  }
  globalThis.WorkdeckGeometry = Object.freeze({
    scene,
    bonds,
    maxAtoms,
    measure,
    cart,
    inverse,
    coord,
    volume,
    times,
    add,
    sub,
    dot,
    cross,
    length,
  });
})();
