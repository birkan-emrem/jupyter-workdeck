'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
require('../src/jupyter_workdeck/frontend/path_utils.js');
const {normPath,isInsideRoot,parentOf}=globalThis.WorkdeckPathUtils;

test('normalizes trailing separators',()=>{
  assert.equal(normPath('/tmp/work/'),'/tmp/work');
  assert.equal(normPath('/'),'/');
});

test('checks root containment without prefix confusion',()=>{
  assert.equal(isInsideRoot('/tmp/work/a','/tmp/work'),true);
  assert.equal(isInsideRoot('/tmp/work2','/tmp/work'),false);
});

test('returns stable parent paths',()=>{
  assert.equal(parentOf('/tmp/work/a'),'/tmp/work');
  assert.equal(parentOf('/'),'/');
});
