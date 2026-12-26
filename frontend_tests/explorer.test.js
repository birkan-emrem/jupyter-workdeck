'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
require('../src/jupyter_workdeck/frontend/explorer.js');
require('../src/jupyter_workdeck/frontend/explorer_data.js');
require('../src/jupyter_workdeck/frontend/explorer_tools.js');
const {stats,num,outline}=globalThis.WDX;

test('Statistics keep missing values, numeric samples and distinct text separate',()=>{
  assert.deepEqual(stats(['1','2','3','','NA','cat']),[2,4,3,'1','2','2','3','1']);
  assert.deepEqual(stats(['','N/A']),[2,0,0,'—','—','—','—','—']);
  assert.equal(num('-2.5D-02'),-.025);
  assert.ok(Number.isNaN(num('  ')));
});
test('Editor outline stores original offsets and supports multiple languages',()=>{
  const text='def foo():\n    pass\nclass Bar:\n  pass\n';
  assert.deepEqual(outline(text),[[0,'1 · def foo'],[text.indexOf('class'),'3 · class Bar']]);
  assert.equal(outline('function init() {}\nconst cb = (x) => x;').length,2);
  assert.equal(outline('estimate <- function(x) x').length,1);
});
