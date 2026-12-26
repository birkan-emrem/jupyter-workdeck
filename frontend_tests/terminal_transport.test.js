const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const src = fs.readFileSync(path.join(__dirname, '../src/jupyter_workdeck/frontend/terminal.js'), 'utf8');
const input = src.slice(src.indexOf('let maxInputBytes='), src.indexOf('let outputOffset='));
const output = src.slice(src.indexOf('async function poll()'), src.indexOf('async function stopTerm()'));

function terminal(fallback) {
  const sent = [], writes = [], reads = [], display = [], errors = [];
  const ctx = vm.createContext({
    performance, clearTimeout, setTimeout: () => 1,
    http: fallback ? {} : null, termId:'one', alive:true, inputBuffer:'', pollTimer:null,
    socketReady:!fallback, WebSocket:{OPEN:1}, outputOffset:0,
    socket:{readyState:1, send:data=>sent.push(JSON.parse(data).data), close(){}},
    transportMode:fallback?'http-fallback':'websocket',
    setTransport:err=>errors.push(err), terminalWrite:text=>display.push(text),
    api(action, body){
      return new Promise((resolve,reject)=>{
        if(action==='terminal_input'){sent.push(body.data);writes.push({resolve,reject});}
        else reads.push({resolve,reject});
      });
    }
  });
  vm.runInContext(input+output+';maxInputBytes=1024;',ctx);
  return {ctx,sent,writes,reads,display,errors};
}
const tick = () => new Promise(resolve=>setImmediate(resolve));

test('UTF-8 paste chunks respect the server limit and never lose a surrogate',()=>{
  const {ctx,sent,errors}=terminal(false);
  const text='界'.repeat(340)+'🎛'+'Z'.repeat(68000);
  ctx.sendQueued(text);
  assert.equal(sent.join(''),text);
  assert.ok(sent.every(part=>Buffer.byteLength(part)<=1024 && !part.includes('\ufffd') && Buffer.from(part).toString()===part));
  ctx.sendQueued('x'.repeat(262145));
  assert.equal(sent.join(''),text);
  assert.equal(errors.length,1);
});

test('HTTP writes are serialized and a slow read gets a single follow-up',async()=>{
  const {ctx,sent,writes,reads,display}=terminal(true);
  ctx.sendQueued('x');ctx.sendQueued('y');ctx.sendQueued('z');
  assert.deepEqual(sent,['x']);
  writes[0].resolve({});await tick();
  assert.deepEqual(sent,['x','yz']);
  writes[1].resolve({});await tick();
  assert.equal(reads.length,1);
  assert.equal(ctx.http.repeat,true);
  ctx.closeTransport();
  reads[0].resolve({alive:true,offset:99,output:'late'});await tick();
  assert.equal(ctx.outputOffset,0);
  assert.deepEqual(display,[]);
});

test('unacknowledged writes are never replayed into another shell',async()=>{
  const {ctx,sent,writes,errors}=terminal(true);
  ctx.sendQueued('test');ctx.sendQueued('line');
  writes[0].reject(new Error('interrupted'));await tick();
  assert.equal(ctx.inputBuffer,'');
  assert.equal(errors.length,1);
  assert.deepEqual(sent,['test']);
});

test('output retry preserves offset, resets on success and stops after three retries',async()=>{
  const {ctx,reads,sent,display,errors}=terminal(true);
  const timers=[];
  ctx.setTimeout=(fn,delay)=>{timers.push({fn,delay});return 1;};
  ctx.outputOffset=42;
  ctx.poll();
  reads[0].reject(new Error('interrupted'));await tick();
  assert.equal(ctx.outputOffset,42);
  timers.shift().fn();
  reads[1].resolve({alive:true,offset:44,output:'ok'});await tick();
  assert.deepEqual(display,['ok']);
  assert.equal(ctx.outputOffset,44);
  for(const delay of [250,500,1000,null]){
    timers.shift().fn();
    reads.at(-1).reject(new Error('interrupted'));await tick();
    assert.equal(timers[0]?.delay??null,delay);
  }
  assert.equal(errors.length,1);
  assert.deepEqual(sent,[]);
});
