'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
require('../src/jupyter_workdeck/frontend/science_geometry.js');
require('../src/jupyter_workdeck/frontend/science_renderer.js');
const G = globalThis.WorkdeckGeometry;
const sheet = {
  frames: [
    [
      ['Mo', 0, 1.8244, 7],
      ['S', 1.58, 0.9122, 8.568],
      ['S', 1.58, 0.9122, 5.432],
    ],
  ],
  cell: [
    [3.16, 0, 0],
    [-1.58, 2.73664, 0],
    [0, 0, 14],
  ],
  pbc: [true, true, true],
};
test('oblique cell roundtrip', () => {
  const x = [0.123, -0.775, 2.32],
    v = G.coord(G.inverse(sheet.cell), G.cart(sheet.cell, x));
  assert.ok(G.length(G.sub(x, v)) < 1e-12);
  assert.equal(
    G.inverse([
      [0, 0, 0],
      [1, 1, 1],
      [0, 1, 1],
    ]),
    null,
  );
});
test('image counts and link multiplicities', () => {
  for (const r of [1, 2, 6]) {
    const s = G.scene(sheet, { reps: [r, r, 1] });
    assert.equal(s.atoms.length, 3 * r * r);
    assert.equal(s.links.length, 6 * r * r);
    assert.equal(s.periodic, 4 * r);
    assert.equal(s.limited, false);
    for (const [a, b, t] of s.links) {
      const l = G.length(G.sub(s.atoms[a].p, G.add(s.atoms[b].p, t || [0, 0, 0])));
      assert.ok(l > 2.4 && l < 2.41);
    }
  }
  assert.equal(G.scene(sheet, { periodic: false }).links.length, 2);
  assert.equal(G.scene(sheet, { cutoff: 2 }).links.length, 0);
  assert.equal(G.scene(sheet, { mode: 'Space fill' }).links.length, 0);
});
test('partial periodicity and wrapping', () => {
  const model = {
    frames: [
      [
        ['C', 0.4, 0, 0],
        ['C', 3, 0, 0],
      ],
    ],
    cell: [
      [4, 0, 0],
      [0, 4, 0],
      [0, 0, 4],
    ],
    pbc: [false, true, true],
  };
  assert.equal(G.scene(model).links.length, 0);
  model.pbc[0] = true;
  assert.equal(G.scene(model).periodic, 1);
  model.frames[0][1][1] = -1;
  assert.deepEqual(G.scene(model, { wrap: true }).atoms[1].p, [3, 0, 0]);
});
test('angle and distance use displayed image coordinates', () => {
  const o = [0, 0, 0],
    a = [1, 0, 0];
  assert.equal(G.measure([o, [3, 4, 0]]), 5);
  assert.equal(G.measure([o, o, a]), null);
  assert.equal(G.measure([a, o, [0, 1, 0]]), 90);
  assert.equal(G.measure([a, o, [-1, 0, 0]]), 180);
});
test('PDB metadata, residue, alternate positions, chain-break filtering', () => {
  const p = {
    frames: [
      [
        ['C', 0, 0, 0],
        ['C', 3.8, 0, 0],
        ['C', 4, 0, 0],
        ['C', 15, 0, 0],
        ['O', 3, 3, 3],
      ],
    ],
    sites: [
      [
        ['A', 'GLY', '1', 'CA', '', false],
        ['A', 'LEU', '2', 'CA', 'A', false],
        ['A', 'LEU', '2', 'CA', 'B', false],
        ['A', 'GLY', '9', 'CA', '', false],
        ['B', 'HOH', '1', 'O', '', true],
      ],
    ],
  };
  assert.equal(G.scene(p, { mode: 'Trace' }).links.length, 1);
  assert.equal(G.scene(p, { chain: 'A', alt: 'A' }).atoms.length, 3);
  assert.equal(G.scene(p, { hideWater: true }).atoms.length, 4);
  assert.equal(G.scene(p, { residue: 'GLY' }).atoms.length, 2);
  assert.equal(G.scene(p, { element: 'O' }).atoms.length, 1);
});
test('camera rotation is orthonormal', () => {
  const v = [3, 4, 5],
    matrix = globalThis.WorkdeckRenderer.rotation(0.35, 0.91);
  assert.ok(Math.abs(G.length(G.coord(matrix, v)) - G.length(v)) < 1e-10);
});
test('oversized expansions and dense scans are bounded', () => {
  const base = { ...sheet, frames: [Array(3000).fill(['C', 0, 0, 0])] };
  assert.throws(() => G.scene(base, { reps: [16, 16, 16] }), /100,000/);
  const dense = G.scene(base, { periodic: false });
  assert.ok(dense.limited && dense.checks <= 8000001);
});
