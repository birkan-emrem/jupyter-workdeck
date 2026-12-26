'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
require('../src/jupyter_workdeck/frontend/editor_state.js');
require('../src/jupyter_workdeck/frontend/viewer_resize.js');
const editor = globalThis.WorkdeckEditor;
const geometry = globalThis.WorkdeckViewerGeometry;
function opened() {
  return {path:'project/input',content:'revision 1',revision:'disk 0',dirty:true};
}

test('saving acknowledges the disk revision while retaining later local typing', async () => {
  const tab = opened();
  const request = editor.capture(tab);
  let deliver;
  const pending = editor.commit(tab,request,()=>new Promise(resolve=>{deliver=resolve;}));
  editor.change(tab,'revision 2');
  deliver({mtime:13,revision:'disk 1'});
  assert.equal(await pending,false);
  assert.equal(tab.revision,'disk 1');
  assert.equal(tab.content,'revision 2');
  assert.equal(tab.dirty,true);
  assert.equal(tab.saving,false);
  assert.equal(await editor.commit(tab,editor.capture(tab),async()=>({revision:'disk 2'})),true);
  assert.equal(tab.dirty,false);
});

test('outdated reviews cannot issue writes even if text is changed back', async () => {
  const tab = opened();
  const review = editor.capture(tab);
  editor.change(tab,'revision 2');
  editor.change(tab,review.content);
  await assert.rejects(editor.commit(tab,review,()=>assert.fail('stale write')),/out of date/);
  assert.equal(tab.dirty,true);
});

test('failed and duplicate saves preserve the draft',async()=>{
  const tab = opened();
  const review = editor.capture(tab);
  let fail;
  const first = editor.commit(tab,review,()=>new Promise((resolve,reject)=>{fail=reject;}));
  await assert.rejects(editor.commit(tab,review,()=>assert.fail('duplicate')),/progress/);
  fail(new Error('external modification'));
  await assert.rejects(first,/external modification/);
  assert.deepEqual([tab.dirty,tab.saving,tab.content,tab.revision],[true,false,'revision 1','disk 0']);
});

test('rename during a save never assigns the former path revision to the new path',async()=>{
  const tab = opened();
  const pending=editor.commit(tab,editor.capture(tab),async()=>({revision:'disk 1'}));
  tab.path='project/new';
  assert.equal(await pending,false);
  assert.equal(tab.revision,'disk 0');
  assert.equal(tab.dirty,true);
});

test('noVNC input follows CSS fit, crop, fullscreen and subsequent resize',()=>{
  let scale=1;
  const canvas={width:1600,height:1000,getBoundingClientRect:()=>({width:1600*scale,height:1000*scale})};
  const display={scale:1,absX:x=>Math.floor(x),absY:y=>Math.floor(y)};
  const rfb={_display:display,_canvas:canvas};
  assert.ok(geometry.bindInput(rfb));
  assert.ok(geometry.bindInput(rfb));
  for (scale of [1,1.5,1.435,1.45,.68]) {
    assert.equal(display.absX(700*scale),700);
    assert.equal(display.absY(400*scale),400);
    assert.equal(display.absX(-1),0);
    assert.equal(display.absY(1000*scale),999);
  }
  assert.equal(geometry.bindInput({}),false);
});
