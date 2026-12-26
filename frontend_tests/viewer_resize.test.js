const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'src/jupyter_workdeck/frontend/viewer_resize.js'), 'utf8');

function load() {
  const context = {globalThis:null};
  context.globalThis = context;
  vm.runInNewContext(source, context);
  return context.WorkdeckViewerGeometry;
}

test('shared viewer geometry calculates fit, fill, and aligned framebuffer dimensions', () => {
  const geometry = load();
  assert.deepEqual({...geometry.viewportSize({getBoundingClientRect(){return {width:1389,height:583};}})}, {width:1388,height:582});
  const fit = geometry.calculate({width:1388,height:582}, {width:1100,height:650}, 'fit', 1);
  const fill = geometry.calculate({width:1388,height:582}, {width:1100,height:650}, 'fill', 1);
  assert.ok(fit.scale < fill.scale);
  assert.equal(geometry.calculate({width:1000,height:500}, {width:1000,height:500}, 'pixel', 1).scale, 1);
});
