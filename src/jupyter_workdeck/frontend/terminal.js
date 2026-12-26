
const P=JSON.parse(document.getElementById('payload').textContent);const WorkdeckUIShell=globalThis.WorkdeckShell||null;let uiStyle=WorkdeckUIShell?WorkdeckUIShell.resolveStyle(P.style):'horizon';let uiAppearance=WorkdeckUIShell?WorkdeckUIShell.resolveAppearance(P.appearance):'system';let uiDensity=WorkdeckUIShell?WorkdeckUIShell.resolveDensity(P.density):'comfortable';let terminalPalette=String(P.palette||'auto');let termId=null;let alive=false;let pollTimer=null;let statusTimer=null;let changeText='';let changesOpen=false;let transportOpen=false;let transportEndpointText='not resolved';let transportStage='initializing';let transportClose='none';let term=null;let fitAddon=null;let outputRaw='';let fallbackOutput='';let usingXterm=false;let socket=null;let socketReady=false;let socketIntentional=false;let transportMode='starting';let inputBuffer='';let http=null;let statusText='starting…';let statusClass='';let transportText='transport starting';let transportClass='warn';let terminalFocused=false;
function esc(s){return String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function cls(){return 'terminal-window'+(uiDensity==='compact'?' compact':'')}
function styleOptions(){return WorkdeckUIShell.STYLES.map(v=>`<option value='${v}' ${uiStyle===v?'selected':''}>${WorkdeckUIShell.label('style',v)}</option>`).join('')}
function appearanceOptions(){return WorkdeckUIShell.APPEARANCES.map(v=>`<option value='${v}' ${uiAppearance===v?'selected':''}>${WorkdeckUIShell.label('appearance',v)}</option>`).join('')}
function paletteOptions(){return ['auto','workdeck','solarized-dark','solarized-light','gruvbox-dark','nord'].map(v=>`<option value='${v}' ${terminalPalette===v?'selected':''}>${v}</option>`).join('')}
function syncUiControls(){let style=document.querySelector('[aria-label="Interface style"]');if(style)style.value=uiStyle;let appearance=document.querySelector('[aria-label="Appearance"]');if(appearance)appearance.value=uiAppearance;let density=document.getElementById('workdeck-terminal-density');if(density)density.textContent=uiDensity==='compact'?'Compact':'Comfortable';let palette=document.querySelector('[aria-label="Terminal palette"]');if(palette)palette.value=terminalPalette}
function applyUi(){let win=document.querySelector('.terminal-window');if(!win)return;win.classList.toggle('compact',uiDensity==='compact');if(WorkdeckUIShell)WorkdeckUIShell.apply(win,uiStyle,uiAppearance,uiDensity);syncUiControls();if(term){let c=vars();term.options.theme={foreground:c.fg,background:c.bg,cursor:c.cursor};fitTerminal()}}
function setUiStyle(value){uiStyle=WorkdeckUIShell.setStyle(value);applyUi();setStatus('interface style: '+WorkdeckUIShell.label('style',uiStyle));focusTerminal()}
function setUiAppearance(value){uiAppearance=WorkdeckUIShell.setAppearance(value);applyUi();setStatus('appearance: '+WorkdeckUIShell.label('appearance',uiAppearance));focusTerminal()}
function setPalette(value){terminalPalette=String(value||'auto');applyUi();setStatus('terminal palette: '+terminalPalette);focusTerminal()}
function toggleUiDensity(){uiDensity=uiDensity==='compact'?'comfortable':'compact';if(WorkdeckUIShell)WorkdeckUIShell.setDensity(uiDensity);applyUi();let b=document.getElementById('workdeck-terminal-density');if(b)b.textContent=uiDensity==='compact'?'Compact':'Comfortable';focusTerminal()}
function vars(){let s=getComputedStyle(document.querySelector('.terminal-window')||document.body);let base={fg:s.getPropertyValue('--terminal-fg').trim()||'#172033',bg:s.getPropertyValue('--screen').trim()||'#fbfdff',cursor:s.getPropertyValue('--cursor').trim()||'#64d9e2'};let palettes={'solarized-dark':{fg:'#839496',bg:'#002b36',cursor:'#93a1a1'},'solarized-light':{fg:'#657b83',bg:'#fdf6e3',cursor:'#586e75'},'gruvbox-dark':{fg:'#ebdbb2',bg:'#282828',cursor:'#fabd2f'},nord:{fg:'#d8dee9',bg:'#2e3440',cursor:'#88c0d0'}};return terminalPalette==='auto'||terminalPalette==='workdeck'?base:(palettes[terminalPalette]||base)}
function renderStatus(){let el=document.getElementById('state');if(!el)return;const clsName=transportClass==='err'?'err':(statusClass||transportClass||'');const suffix=transportText?' · '+transportText:'';el.innerHTML=clsName?`<span class='${clsName}'>${esc(statusText+suffix)}</span>`:esc(statusText+suffix);let cue=document.getElementById('focusCue');if(cue){const show=alive&&(!terminalFocused||!socketReady&&transportMode!=='http-fallback');cue.classList.toggle('show',show);cue.textContent=!terminalFocused?'Click to focus terminal':transportMode==='starting'?'Connecting input…':'Focus terminal'}}
function setStatus(s, clsName=''){statusText=String(s||'');statusClass=clsName;renderStatus()}
function setTransport(s, clsName=''){transportText=String(s||'');transportClass=clsName;renderStatus()}
function setFocusState(value){terminalFocused=!!value;renderStatus()}
function apiBase(){return WorkdeckUIShell&&WorkdeckUIShell.resolveBaseUrl?WorkdeckUIShell.resolveBaseUrl(P.apiBase||'/workdeck'):String(P.apiBase||'/workdeck').replace(/\/$/,'')}
function apiEndpoint(action){return apiBase()+'/'+String(action||'').replace(/^\/+/, '')}
function websocketEndpoint(){const endpoint=apiEndpoint(P.terminalWsPath||'terminal_ws');if(WorkdeckUIShell&&WorkdeckUIShell.websocketUrl)return WorkdeckUIShell.websocketUrl(endpoint);const base=document.referrer||window.parent?.location?.href||window.location.href;const url=new URL(endpoint,base);url.protocol=url.protocol==='https:'?'wss:':'ws:';return url.toString()}
function safeTransportEndpoint(value){try{const url=new URL(String(value||''));return url.protocol+'//'+url.host+url.pathname}catch(_e){return 'unresolved'}}
function renderTransportDiagnostics(){let el=document.getElementById('transportDetails');if(!el)return;el.className='transport-details'+(transportOpen?' show':'');el.textContent=`Transport: ${transportMode}\nProxy stage: ${transportStage}\nWebSocket endpoint: ${transportEndpointText}\nLast close: ${transportClose}`}
function toggleTransport(){transportOpen=!transportOpen;renderTransportDiagnostics();focusTerminal()}
function cleanHtmlError(raw,status,contentType,endpoint){raw=String(raw||'');const looksHtml=raw.trim().startsWith('<!DOCTYPE')||raw.includes('<html');if(looksHtml)return `Workdeck Terminal API returned HTML from ${endpoint} (HTTP ${status}, ${contentType||'unknown content type'}). The server extension may be mounted below a different Jupyter/OOD base URL.`;return raw.slice(0,500)||`Workdeck Terminal API failed at ${endpoint} (HTTP ${status}).`}
function xsrf(){let m=document.cookie.match(/(?:^|; )_xsrf=([^;]+)/);return m?decodeURIComponent(m[1]):''}
function reqHeaders(){let h={'Content-Type':'application/json'};let t=xsrf();if(t)h['X-XSRFToken']=t;if(P.capability)h['X-Workdeck-Token']=P.capability;return h}
async function api(action, body={}){const endpoint=apiEndpoint(action);let r;try{r=await fetch(endpoint,{method:'POST',headers:reqHeaders(),credentials:'same-origin',cache:'no-store',body:JSON.stringify(Object.assign({session_id:P.sessionId,path:P.safeRoot},body))})}catch(error){throw new Error(`Workdeck Terminal could not reach ${endpoint}: ${error&&error.message?error.message:error}`)}let text=await r.text();let data=null;const contentType=r.headers.get('content-type')||'';try{data=JSON.parse(text)}catch(e){throw new Error(cleanHtmlError(text,r.status,contentType,endpoint))}if(!r.ok||data.ok===false)throw new Error(`${data.error||data.message||('HTTP '+r.status)} [${endpoint}]`);return data}
/* Shell controls use xterm's local scrollback. No shell commands are injected. */
const wdHost=P.managed?window.parent.WorkdeckHost:null;
const slot=P.slot||'terminal';
let wdFont=wdHost?.font?.(slot)||13;
let wdCwd=P.safeRoot,wdMachine='',wdEnvironment='',wdPrompt=false,followFiles=false;
const tEl=id=>document.getElementById(id);
function wdIdentity(){
  const target=tEl('wd-identity');
  if(!target)return;
  target.textContent=[wdMachine,wdEnvironment].filter(Boolean).join(' · ');
  target.title=wdCwd+' · '+(wdPrompt?'Bash prompt environment':'Launch environment');
  const label=tEl('wd-term-name');
  label.textContent=wdHost?.name(slot)||'Workdeck Terminal';
  if(tEl('wd-cwd')){tEl('wd-cwd').textContent=shortPath(wdCwd);tEl('wd-cwd').title=wdCwd;}
}
function wdPromptHook(){
  term.parser.registerOscHandler(777,data=>{
    if(!data.startsWith('wd-env:'))return false;
    wdPrompt=true;wdEnvironment=data.slice(7).split('/').pop().slice(0,40);
    wdIdentity();return true;
  });
}
function wdFontSize(delta){
  wdFont=Math.max(9,Math.min(28,wdFont+delta));
  if(usingXterm)term.options.fontSize=wdFont;
  tEl('wd-font').textContent=wdFont+' px';
  wdHost?.font(slot,wdFont);
  window.dispatchEvent(new Event('resize'));
}
let lastQuery='',foundAt=-1,foundCount=0;
function wdFind(direction=1,reset=false){
  if(!usingXterm)return;
  const query=tEl('wd-search').value.toLowerCase(),buf=term.buffer.active;
  const counter=tEl('wd-hits');
  if(!query){counter.textContent='';term.clearSelection();return;}
  const matches=[];
  for(let y=0;y<buf.length;y++){
    const line=buf.getLine(y);if(!line)continue;
    const value=line.translateToString(true).toLowerCase();
    let x=value.indexOf(query);
    while(x!==-1){
      matches.push({y,x});
      x=value.indexOf(query,x+query.length);
    }
  }
  if(!matches.length){counter.textContent='No matches';term.clearSelection();lastQuery=query;foundCount=0;return;}
  if(reset||lastQuery!==query||foundCount!==matches.length)foundAt=matches.length-1;
  else foundAt=(foundAt+direction+matches.length)%matches.length;
  const match=matches[foundAt],row=buf.getLine(match.y);
  const position=end=>{
    let column=0,n=0;
    while(column<row.length&&n<end){
      const cell=row.getCell(column);n+=(cell?.getChars()||' ').length;
      column+=Math.max(1,cell?.getWidth()||1);
    }
    return column;
  };
  const start=position(match.x);term.select(start,match.y,position(match.x+query.length)-start);
  term.scrollToLine(Math.max(0,match.y-Math.floor(term.rows/2)));
  lastQuery=query;foundCount=matches.length;counter.textContent=(foundAt+1)+' / '+matches.length;
}
function wdSearch(visible){
  const node=tEl('wd-find');node.hidden=!visible;
  if(visible){tEl('wd-search').focus();tEl('wd-search').select();wdFind(1,true);}
  else{term?.clearSelection();focusTerminal();}
}
function wdTermControls(){
  const bar=document.querySelector('.bar');
  const label=bar.querySelector('.title');
  label.id='wd-term-name';
  if(wdHost){
    label.role='button';label.tabIndex=0;label.title='Rename shell';
    label.onclick=()=>wdHost.rename(slot);
    label.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();label.click();}};
  }
  const opts=tEl('term-options');
  opts.insertAdjacentHTML('beforeend',`<div class="wd-font-controls">
    <button class="btn" type="button" aria-label="Decrease font size" onclick="wdFontSize(-1)">A−</button>
    <output id="wd-font">${wdFont} px</output>
    <button class="btn" type="button" aria-label="Increase font size" onclick="wdFontSize(1)">A+</button>
    </div>${wdHost?'<button class="btn" type="button" id="wd-reveal">Show in Files</button><label class="wd-follow"><input type="checkbox" id="wd-follow"> Follow directory</label>':''}`);
  bar.insertAdjacentHTML('afterend',`<div id="wd-dir"><span id="wd-identity"></span>
    <span id="wd-cwd"></span><button type="button" class="btn" aria-label="Find in terminal" title="Find in terminal · Ctrl+Shift+F" onclick="wdSearch(true)">Find</button></div>
    <div id="wd-find" hidden><input type="search" aria-label="Search scrollback" placeholder="Search scrollback" id="wd-search">
    <span id="wd-hits" role="status"></span><button class="btn" onclick="wdFind(-1)" aria-label="Previous result">↑</button><button class="btn" onclick="wdFind(1)" aria-label="Next result">↓</button><button class="btn" aria-label="Close search" onclick="wdSearch(false)">×</button></div>`);
  wdIdentity();
  tEl('wd-search').oninput=()=>wdFind(1,true);
  tEl('wd-search').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();wdFind(e.shiftKey?-1:1);}if(e.key==='Escape')wdSearch(false);};
  if(wdHost){
    tEl('wd-reveal').onclick=async()=>{toggleOptions(false);await loadTermStatus();wdHost.reveal(slot,wdCwd);};
    tEl('wd-follow').onchange=e=>{followFiles=e.target.checked;wdHost.follow(slot,followFiles);if(followFiles)wdHost.reveal(slot,wdCwd);};
  }
}
function wdUpdateCwd(directory){
  if(directory===wdCwd)return;
  wdCwd=directory;wdIdentity();
  if(followFiles)wdHost?.reveal(slot,wdCwd,true);
}
window.WorkdeckTerminal={
  identity:wdIdentity,
  unfollow:()=>{followFiles=false;if(tEl('wd-follow'))tEl('wd-follow').checked=false;},
  search:()=>wdSearch(true),
  transport:()=>({stage:transportStage,mode:transportMode,alive,pid:tEl('state').textContent.match(/pid (\d+)/)?.[1]||''}),
  startAt:directory=>{if(alive)throw new Error('Shell already running.');termId=null;return startTerm(directory);}
};
window.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='f'){e.preventDefault();e.stopImmediatePropagation();wdSearch(true);}
},true);


function toggleOptions(force){
  const button=document.querySelector('.term-tools');
  const menu=document.getElementById('term-options');
  const open=menu.classList.toggle('open',force??!menu.classList.contains('open'));
  button.setAttribute('aria-expanded',String(open));
}
document.addEventListener('pointerdown',event=>{
  if(!event.target.closest('.term-options,.term-tools'))toggleOptions(false);
});
document.addEventListener('keydown',event=>{
  if(event.key==='Escape')toggleOptions(false);
});
function render(){document.getElementById('app').innerHTML=`<div class='${cls()}' data-workdeck-shell='terminal'><div class='bar'><span class='title'>Workdeck Terminal</span><span class='badge'>v${esc(P.version)}</span><span class='badge'>PTY · WebSocket</span><span class='path'>${esc(P.safeRoot)}</span><button type='button' class='btn term-tools' aria-expanded='false' aria-controls='term-options' onclick='toggleOptions()'>Tools</button><div class='term-options' id='term-options'><select class='workdeck-terminal-select' aria-label='Interface style' onchange='setUiStyle(this.value)'>${styleOptions()}</select><select class='workdeck-terminal-select' aria-label='Appearance' onchange='setUiAppearance(this.value)'>${appearanceOptions()}</select><select class='workdeck-terminal-select' aria-label='Terminal palette' onchange='setPalette(this.value)'>${paletteOptions()}</select><button id='workdeck-terminal-density' class='btn' onclick='toggleUiDensity()'>${uiDensity==='compact'?'Compact':'Comfortable'}</button><button class='btn' onclick='toggleChanges()'>Files</button><button class='btn' onclick='toggleTransport()'>Transport</button><button class='btn' onclick='resetFiles()'>Reset files</button></div><button class='btn' onclick='restartTerm()'>Restart</button><button class='btn' onclick='copyOut()'>Copy</button><button class='btn' onclick='clearOut()'>Clear</button><button class='btn danger' onclick='stopTerm()'>Stop</button></div><div class='main'><div id='screen' class='screen' tabindex='0' spellcheck='false' aria-label='Workdeck terminal'></div><button id='focusCue' class='focus-cue' type='button' onclick='focusTerminal()'>Click to focus terminal</button></div><div id='changes' class='changes'></div><div id='transportDetails' class='transport-details'></div><div class='status'><span id='state'>starting…</span><span id='fileState' class='pill'>files +0 ~0 -0</span><span class='help'>Local xterm.js · persistent WebSocket · arrows, Tab, Ctrl+C, paste and editors.</span></div></div>`;applyUi();renderChanges();renderTransportDiagnostics();renderStatus();wdTermControls()}
async function bootXterm(){try{if(typeof Terminal==='undefined')throw new Error('Bundled xterm.js is unavailable');let colors=vars();term=new Terminal({cursorBlink:true,convertEol:false,scrollback:5000,fontFamily:'ui-monospace, SFMono-Regular, Menlo, Consolas, "DejaVu Sans Mono", monospace',fontSize:wdFont,theme:{foreground:colors.fg,background:colors.bg,cursor:colors.cursor}});if(typeof FitAddon!=='undefined'){fitAddon=new FitAddon.FitAddon();term.loadAddon(fitAddon)}term.open(document.getElementById('screen'));wdPromptHook();const screen=document.getElementById('screen');usingXterm=true;term.onData(data=>{if(alive&&termId)sendQueued(data)});screen.addEventListener('focusin',()=>setFocusState(true));screen.addEventListener('focusout',()=>setFocusState(false));screen.addEventListener('mousedown',()=>setTimeout(focusTerminal,0));fitTerminal();term.focus();return true}catch(e){usingXterm=false;let el=document.getElementById('screen');el.classList.add('fallback-screen');el.innerHTML='';fallbackWrite('Workdeck could not initialize bundled xterm.js; using the limited fallback terminal. '+e.message+'\n');wireFallback();return false}}
function fitTerminal(){if(!usingXterm||!term)return {rows:24,cols:100};try{if(fitAddon){fitAddon.fit();return {rows:term.rows,cols:term.cols}}}catch(_e){}let cols=Math.max(80,Math.floor((document.body.clientWidth-36)/8));let rows=Math.max(8,Math.floor((document.body.clientHeight-(uiDensity==='compact'?50:82))/18));try{term.resize(cols,rows)}catch(_e){}return {rows,cols}}
function plain(s){return String(s||'').replace(/\x1b\][^\x07]*(\x07|\x1b\\)/g,'').replace(/\x1b\[[0-?]*[ -/]*[@-~]/g,'')}
function terminalWrite(s){if(!s)return;outputRaw+=s;if(outputRaw.length>500000)outputRaw=outputRaw.slice(-400000);if(usingXterm&&term)term.write(s);else fallbackWrite(plain(s))}
function fallbackWrite(s){fallbackOutput+=s;if(fallbackOutput.length>250000)fallbackOutput=fallbackOutput.slice(-200000);let el=document.getElementById('screen');if(el){el.textContent=fallbackOutput+(alive?'█':'');el.scrollTop=el.scrollHeight}}
function fileSummary(files){files=files||{};return {c:(files.created||[]).length,m:(files.modified||[]).length,d:(files.deleted||[]).length}}
function formatFiles(files){files=files||{};let parts=[];for(let [label,arr] of [['Created',files.created||[]],['Modified',files.modified||[]],['Deleted',files.deleted||[]]]){parts.push(label+':');if(!arr.length){parts.push('  none');continue}for(let x of arr.slice(0,20)){parts.push('  '+(x.path||''))}if(arr.length>20)parts.push('  … '+(arr.length-20)+' more')}return parts.join('\n')}
function renderChanges(){let el=document.getElementById('changes');if(!el)return;el.className='changes'+(changesOpen?' show':'');el.textContent=changeText||'No file changes yet.'}
function toggleChanges(){changesOpen=!changesOpen;renderChanges();focusTerminal()}
function focusTerminal(){if(usingXterm&&term)term.focus();else{let s=document.getElementById('screen');if(s)s.focus()}setFocusState(true)}
function shortPath(p){p=String(p||'');let root=String(P.safeRoot||'');if(p.startsWith(root))p='.'+p.slice(root.length);if(p.length>42)p='…'+p.slice(-41);return p||'.'}
async function loadTermStatus(){if(!termId)return;const id=termId;try{let d=await api('terminal_status',{terminal_id:id});if(id!==termId||socketIntentional)return;wdUpdateCwd(d.cwd||d.root);let sum=fileSummary(d.files);let f=document.getElementById('fileState');if(f)f.textContent=`pid ${d.pid||'?'} · cwd ${shortPath(d.cwd||d.root)} · files +${sum.c} ~${sum.m} -${sum.d} · cmds ${d.command_count||0}`;changeText=formatFiles(d.files);renderChanges();if(!d.alive){alive=false;setStatus('stopped, exit code '+d.returncode,'warn')}}catch(_e){}}
async function resetFiles(){if(!termId)return;try{await api('terminal_reset_snapshot',{terminal_id:termId});changeText='File snapshot reset.';let f=document.getElementById('fileState');if(f)f.textContent='files +0 ~0 -0';renderChanges();setStatus('file snapshot reset')}catch(e){setStatus(e.message,'err')}focusTerminal()}
function keyToSeq(e){if(e.ctrlKey&&!e.metaKey){let k=e.key.toLowerCase();if(k==='c')return '\x03';if(k==='d')return '\x04';if(k==='l')return '\x0c';if(k==='u')return '\x15';if(k==='a')return '\x01';if(k==='e')return '\x05';if(k==='k')return '\x0b';if(k==='w')return '\x17'}if(e.key==='Enter')return '\r';if(e.key==='Backspace')return '\x7f';if(e.key==='Delete')return '\x1b[3~';if(e.key==='Tab')return '\t';if(e.key==='ArrowUp')return '\x1b[A';if(e.key==='ArrowDown')return '\x1b[B';if(e.key==='ArrowRight')return '\x1b[C';if(e.key==='ArrowLeft')return '\x1b[D';if(e.key==='Home')return '\x1b[H';if(e.key==='End')return '\x1b[F';if(e.key==='PageUp')return '\x1b[5~';if(e.key==='PageDown')return '\x1b[6~';if(e.key==='Escape')return '\x1b';if(e.key&&e.key.length===1&&!e.metaKey&&!e.altKey)return e.key;return null}
function wireFallback(){let screen=document.getElementById('screen');screen.addEventListener('keydown',e=>{let seq=keyToSeq(e);if(seq===null||!alive||!termId)return;e.preventDefault();e.stopPropagation();if(e.stopImmediatePropagation)e.stopImmediatePropagation();if(seq==='\x0c')clearOut();sendQueued(seq)},true);screen.addEventListener('paste',e=>{e.preventDefault();e.stopPropagation();let t=(e.clipboardData||window.clipboardData).getData('text');sendQueued(t)},true);screen.addEventListener('mousedown',()=>setTimeout(()=>screen.focus(),0));screen.addEventListener('focus',()=>setFocusState(true));screen.addEventListener('blur',()=>setFocusState(false));screen.focus()}
let maxInputBytes=65536;
function takeInput(){
  // UTF-8 needs at most three bytes per UTF-16 code unit. Never split a pair.
  let end=Math.min(inputBuffer.length,Math.floor(maxInputBytes/3));
  if(end<inputBuffer.length){
    const last=inputBuffer.charCodeAt(end-1);
    if(last>=0xd800&&last<=0xdbff)end--;
  }
  const data=inputBuffer.slice(0,end);
  inputBuffer=inputBuffer.slice(end);
  return data;
}
function flushSocketInput(){
  if(!socketReady||!socket||socket.readyState!==WebSocket.OPEN)return;
  while(inputBuffer)socket.send(JSON.stringify({type:'input',data:takeInput()}));
}
async function flushHttpInput(){
  const connection=http;
  if(!connection||connection.writing||!inputBuffer||!alive||!termId)return;
  connection.writing=true;
  try{
    while(http===connection&&alive&&inputBuffer){
      const data=takeInput();
      await api('terminal_input',{terminal_id:termId,data});
      if(http===connection){
        connection.activeUntil=performance.now()+120;
        poll();
      }
    }
  }catch(e){
    // A failed response may still have reached the shell. Never replay it.
    if(http===connection){inputBuffer='';setTransport('input failed: '+e.message,'err')}
  }finally{connection.writing=false}
}
function sendQueued(data){
  const incoming=String(data||'');
  if(inputBuffer.length+incoming.length>262144){
    setTransport('Input too large. Paste a smaller block.','err');
    return Promise.resolve();
  }
  inputBuffer+=incoming;
  if(socketReady)flushSocketInput();
  else if(transportMode==='http-fallback')flushHttpInput();
  return Promise.resolve();
}
let outputOffset=0;
function handleSocketMessage(event){let message;try{message=JSON.parse(String(event.data||''))}catch(_e){transportStage='invalid-message';renderTransportDiagnostics();setTransport('invalid WebSocket message','err');return}if(message.type==='ready'){socketReady=true;transportMode='websocket';transportStage=String(message.proxy_stage||'authenticated');renderTransportDiagnostics();setTransport('WebSocket connected','');flushSocketInput();focusTerminal()}else if(message.type==='output'){outputOffset=message.offset||0;terminalWrite(message.data||'')}else if(message.type==='exit'){alive=false;setStatus('stopped, exit code '+message.returncode,'warn')}else if(message.type==='error'){transportStage='server-error';renderTransportDiagnostics();setTransport(message.message||'terminal WebSocket error','err')}else if(message.type==='pong'){} }
function startHttpFallback(reason){if(transportMode==='http-fallback')return;socketReady=false;transportMode='http-fallback';transportStage='http-fallback';transportClose=String(reason||'WebSocket unavailable');renderTransportDiagnostics();setTransport('HTTP fallback'+(reason?' · '+reason:''),'warn');http={writing:false,reading:false,repeat:false,activeUntil:0};poll();flushHttpInput()}
function connectTransport(){return new Promise((resolve,reject)=>{socketIntentional=false;transportMode='starting';transportStage='resolving-url';setTransport('connecting WebSocket','warn');let settled=false;const id=termId;let timer=setTimeout(()=>{if(settled)return;if(termId!==id||socketIntentional){resolve();return}settled=true;transportStage='connection-timeout';renderTransportDiagnostics();try{socket?.close()}catch(_e){}reject(new Error('WebSocket connection timed out'))},5000);try{const endpoint=websocketEndpoint();transportEndpointText=safeTransportEndpoint(endpoint);transportStage='websocket-opening';renderTransportDiagnostics();socket=new WebSocket(endpoint);const current=socket;socket.addEventListener('open',()=>{if(socket!==current||http)return;transportStage='socket-open-authenticating';renderTransportDiagnostics();socket.send(JSON.stringify({type:'authenticate',capability:P.capability,session_id:P.sessionId,path:P.safeRoot,terminal_id:termId,offset:outputOffset}))});socket.addEventListener('message',event=>{if(socket!==current||http)return;handleSocketMessage(event);if(!settled&&socketReady){settled=true;clearTimeout(timer);resolve()}});socket.addEventListener('error',()=>{if(socket!==current)return;transportStage='websocket-error';renderTransportDiagnostics();if(!settled){settled=true;clearTimeout(timer);reject(new Error('WebSocket connection failed'))}});socket.addEventListener('close',event=>{if(socket!==current){clearTimeout(timer);resolve();return}socketReady=false;transportClose=`code ${event.code||0}${event.reason?' · '+event.reason:''}`;renderTransportDiagnostics();if(!settled){settled=true;clearTimeout(timer);reject(new Error(event.reason||'WebSocket closed before authentication'));return}if(alive&&!socketIntentional)startHttpFallback(event.reason||'WebSocket disconnected')})}catch(error){transportStage='url-construction-failed';renderTransportDiagnostics();clearTimeout(timer);reject(error)}})}
async function startTerm(startDir){try{setStatus('loading bundled terminal emulator…');if(!term)await bootXterm();let size=fitTerminal();setStatus('starting…');let d=await api('terminal_start',{start_dir:startDir||wdHost?.startPath(slot)||P.safeRoot,shell:P.shell||null,rows:size.rows,cols:size.cols});termId=d.terminal_id;maxInputBytes=Math.max(1024,Number(d.max_input_bytes)||65536);wdCwd=d.cwd||d.root;wdEnvironment=d.environment||'';wdMachine=d.host||'';wdPrompt=false;wdIdentity();outputOffset=d.offset||0;alive=true;terminalWrite(`${d.reused?'Reconnected to the existing shell in':'Workdeck terminal started in'} ${wdCwd}\r\nShell: ${d.shell}\r\nRuns as your current Jupyter/OOD user. Same permissions as your normal terminal.\r\nFile changes under this workspace are tracked from terminal start.\r\n\r\n`);if(d.history){const text=plain(d.history).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g,'');terminalWrite(text)}setStatus('running · pid '+d.pid);try{await connectTransport()}catch(error){if(termId!==d.terminal_id||socketIntentional)return;startHttpFallback(error.message)}if(termId!==d.terminal_id||socketIntentional)return;focusTerminal();if(statusTimer)clearInterval(statusTimer);statusTimer=setInterval(loadTermStatus,3000);loadTermStatus()}catch(e){setStatus(e.message,'err');terminalWrite('\r\nERROR: '+e.message+'\r\n')}}
async function poll(){
  const connection=http;
  if(!connection||!termId||!alive)return;
  clearTimeout(pollTimer);
  if(connection.reading){connection.repeat=true;return}
  connection.reading=true;
  connection.repeat=false;
  try{
    const d=await api('terminal_read',{terminal_id:termId,max_bytes:65536,offset:outputOffset});
    if(http!==connection)return;
    connection.failures=0;
    outputOffset=d.offset||0;
    terminalWrite(d.output||'');
    alive=!!d.alive;
    if(!alive){setStatus('stopped, exit code '+d.returncode,'warn');return}
  }catch(e){
    if(http!==connection||!alive)return;
    connection.failures=(connection.failures||0)+1;
    if(connection.failures<=3){
      pollTimer=setTimeout(()=>{if(http===connection)poll()},250*2**(connection.failures-1));
    }else setTransport('HTTP output failed: '+e.message,'err');
    return
  }finally{connection.reading=false}
  const delay=performance.now()<connection.activeUntil?16:100;
  pollTimer=setTimeout(poll,connection.repeat?0:delay);
}
function closeTransport(intentional=true){socketIntentional=!!intentional;socketReady=false;clearTimeout(pollTimer);http=null;inputBuffer='';try{socket?.close(1000,intentional?'terminal lifecycle':'')}catch(_e){}socket=null}
async function stopTerm(){if(!termId)return;try{if(statusTimer)clearInterval(statusTimer);closeTransport(true);await api('terminal_stop',{terminal_id:termId});alive=false;setStatus('stopped','warn');setTransport('transport closed','');terminalWrite('\r\n[terminal stopped]\r\n')}catch(e){setStatus(e.message,'err')}}
async function restartTerm(){await stopTerm().catch(()=>{});termId=null;alive=false;inputBuffer='';terminalWrite('\r\n[restarting]\r\n');startTerm()}
function clearOut(){outputRaw='';fallbackOutput='';if(usingXterm&&term)term.clear();else{let el=document.getElementById('screen');if(el)el.textContent=''}focusTerminal()}
async function copyOut(){try{let text=(usingXterm&&term&&term.hasSelection())?term.getSelection():plain(outputRaw);await navigator.clipboard.writeText(text);setStatus('output copied')}catch(e){setStatus('copy failed','err')}}
window.addEventListener('resize',()=>{if(!termId||!alive)return;let size=fitTerminal();if(socketReady&&socket){socket.send(JSON.stringify({type:'resize',rows:size.rows,cols:size.cols}))}else api('terminal_resize',{terminal_id:termId,rows:size.rows,cols:size.cols}).catch(()=>{})});
function stopOnUnload(){if(!P.stopOnUnload||!termId||!alive)return;closeTransport(true);try{fetch(apiEndpoint('terminal_stop'),{method:'POST',headers:reqHeaders(),credentials:'same-origin',keepalive:true,body:JSON.stringify({session_id:P.sessionId,path:P.safeRoot,terminal_id:termId})})}catch(_e){}}
window.addEventListener('pagehide',stopOnUnload);window.addEventListener('beforeunload',stopOnUnload);if(WorkdeckUIShell){WorkdeckUIShell.subscribe(change=>{if(change.name==='style'){uiStyle=WorkdeckUIShell.normalizeStyle(change.value);applyUi()}else if(change.name==='appearance'){uiAppearance=WorkdeckUIShell.normalizeAppearance(change.value);applyUi()}else if(change.name==='system-appearance'){if(uiAppearance==='system')applyUi()}else if(change.name==='density'){uiDensity=WorkdeckUIShell.normalizeDensity(change.value);applyUi()}})}render();startTerm();
