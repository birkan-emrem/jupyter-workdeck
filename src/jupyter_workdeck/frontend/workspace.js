/* The frame host owns the layout. Switching tools never reparents a child. */
(() => {
  'use strict';
  const P=JSON.parse(document.getElementById('payload').textContent);
  const api=globalThis.WorkdeckAPI(P), shell=globalThis.WorkdeckShell;
  const $=id=>document.getElementById(id);
  const root=$('app');
  let scheduler=true, appFolder='';
  const labels={desktop:'Files',terminal:'Terminal',terminal2:'Shell 2',terminal3:'Shell 3',apps:'Apps',browser:'Browser',jobs:'Jobs',monitor:'Monitor'};
  const paths={
    back:'M19 12H5 M11 6l-6 6 6 6',next:'M9 6l6 6-6 6',
    workspace:'M3 7h18v13H3z M9 7V4h6v3 M3 12h18 M11 12v2h2v-2',
    view:'M3 4h18v16H3z M3 9h18 M10 9v11',
    rail:'M3 4H21V20H3Z M9 4V20 M6 8V13',
    commands:'M5 6L10 11L5 16 M12 17H20',
    system:'M3 5H21V17H3Z M8 21H16 M12 17V21 M6 11H9L11 8L14 14L16 11H18',
    desktop:'M2 5h8l2 3h10v12H2z M2 11h20',
    terminal:'M3 5h18v14H3z M6 9l3 3-3 3m6 0h5',
    apps:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
    browser:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18 M12 3c-6 6-6 12 0 18 6-6 6-12 0-18',
    jobs:'M6 4h15v4H6z M6 11h11v4H6z M6 18h8v3H6z M2 4v17',
    monitor:'M2 13h5l3-9 4 16 3-7h5',
    single:'M3 4h18v16H3z',columns:'M3 4h18v16H3z M12 4v16',rows:'M3 4h18v16H3z M3 12h18',
    full:'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6',
    swap:'M3 7h17l-4-4 M21 17H4l4 4',save:'M4 3h13l4 4v14H4z M8 3v6h8V3M8 21v-8h9v8',
  };
  const icon=id=>`<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[id]||paths.terminal}"/></svg>`;
  root.dataset.workdeckShell='workspace';
  const apply=()=>shell.apply(root,shell.resolveStyle(P.style),shell.resolveAppearance(P.appearance),shell.resolveDensity(P.density));
  apply();shell.subscribe(apply);
  root.innerHTML=`<header><button id="rail" title="Toggle navigation" aria-label="Toggle navigation">${icon('rail')}</button><div class="brand"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path fill="#66e5d6" d="M2 4h5l3 11 2-7h4l-4 13H7zM17 4h5l-5 17h-4z"/></svg>Workdeck</div><div class="sep"></div><strong id="project"></strong><small id="access"></small>
    <div class="tools"><button id="palette" title="Commands · Ctrl+Shift+P" aria-label="Commands">${icon('commands')}<span>Commands</span></button><div id="layouts" role="group" aria-label="Layout"></div><button id="save" title="Save workspace layout and drafts" aria-label="Save workspace">${icon('save')}<span>Checkpoint</span></button><button id="full" title="Toggle fullscreen" aria-label="Toggle fullscreen">${icon('full')}</button></div></header>
    <nav><div id="tabs"></div><button id="system" aria-label="System diagnostics" title="System diagnostics">${icon('system')}<span>System</span></button></nav>
    <div id="message" hidden role="status"></div>
    <div id="error" role="alert" hidden></div>
    <main id="stage"><div id="starting">Opening your workspace…</div>
    <div id="divider" tabindex="0" role="separator" aria-label="Resize split" aria-valuemin="25" aria-valuemax="75" hidden></div></main>
    <footer><span id="path"></span><span id="state" role="status">Loading</span></footer>`;
  $('project').textContent=P.name;$('path').textContent=P.safeRoot;$('path').title=P.safeRoot;
  $('access').textContent=P.editor?'Editor enabled':'Files read only';
  if(!P.editor&&P.actions)$('access').textContent='File actions enabled';
  const panels=new Map();
  let state={first:'desktop',second:'',layout:'single',ratio:50,files:{},app:'',monitorRefresh:10};
  let revision=0,loaded=false,requested=false,inFlight=false,delay=0,dirty=false,blocked=false;
  let monitorTime=0,monitorBusy=false;
  const fail=message=>{$('error').hidden=!message;$('error').textContent=message;};
  const status=msg=>{$('state').textContent=msg;};
  // JupyterLab may hide the entire notebook when it opens an uploaded file.
  if(globalThis.IntersectionObserver){
    const viewport=new globalThis.IntersectionObserver(entries=>{
      if(entries.some(entry=>entry.isIntersecting))panels.get('desktop')?.contentWindow?.workdeckFiles?.regain();
    });
    viewport.observe(root);
  }
  const saved=()=>status('Checkpoint '+revision+' · '+new Date().toLocaleTimeString());
  async function save(){
    if(!loaded||blocked)return;
    panels.get("desktop")?.contentWindow?.workdeckCheckpoint?.();
    clearTimeout(delay);
    if(inFlight){requested=true;return;}
    inFlight=true;dirty=false;status('Saving workspace…');
    try{
      const data=await api('workspace_save',{revision,state});
      revision=data.revision;
      if(!dirty)saved();
      fail('');
    }catch(error){
      dirty=true;blocked=/newer checkpoint/.test(error.message);
      fail(error.message);status('Checkpoint failed');
    }finally{
      inFlight=false;
      if(requested){requested=false;save();}
    }
  }
  function changed(){
    if(!loaded||blocked)return;
    dirty=true;status('Changes pending');clearTimeout(delay);delay=setTimeout(save,480);
  }
  globalThis.workdeckDirty=()=>dirty||inFlight||Boolean(panels.get('desktop')?.contentWindow?.workdeckDirty?.());
  window.addEventListener('beforeunload',event=>{
    if(dirty||inFlight||(blocked&&globalThis.workdeckDirty())){event.preventDefault();event.returnValue='';}
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&dirty)save();});
  const slotIds=['terminal','terminal2','terminal3'];
  const starts=new Map(), reserved=new Set();
  let followed='';
  function safeFolder(path){
    return path===P.safeRoot||path.startsWith(P.safeRoot.replace(/\/$/,'')+'/');
  }
  function message(text){
    $('message').textContent=text;
    $('message').hidden=false;
    clearTimeout(message.timer);
    message.timer=setTimeout(()=>$('message').hidden=true,4700);
  }
  function dialog(id,title){
    const node=document.createElement('dialog');node.id=id;
    const header=document.createElement('div');header.className='dialog-head';
    const name=document.createElement('h2');name.textContent=title;
    const close=document.createElement('button');close.type='button';close.textContent='×';close.title='Close';
    close.setAttribute('aria-label','Close dialog');close.onclick=()=>node.close();
    header.append(name,close);node.append(header);
    node.onclose=()=>node.remove();root.append(node);return node;
  }
  function updateLabels(){
    for(const slot of slotIds){
      const name=state.labels?.[slot]||labels[slot];
      const b=$('tabs').querySelector('[data-tool="'+slot+'"]');
      b.querySelector('span').textContent=name;b.setAttribute('aria-label',name);
      b.title=name+' · Right-click or double-click to rename';
      const frame=panels.get(slot);
      if(frame){frame.title=name;frame.contentWindow?.WorkdeckTerminal?.identity();}
    }
  }
  function rename(slot){
    if(!slotIds.includes(slot))return;
    const node=dialog('rename-shell','Rename shell');
    const form=document.createElement('form');
    const input=document.createElement('input');input.type='text';input.maxLength=32;input.required=true;
    input.setAttribute('aria-label','Shell name');input.value=state.labels?.[slot]||labels[slot];
    const save=document.createElement('button');save.className='primary';save.textContent='Rename';
    form.append(input,save);node.append(form);
    form.onsubmit=e=>{
      e.preventDefault();const name=input.value.trim();
      if(!name||slotIds.some(id=>id!==slot&&(state.labels?.[id]||labels[id])===name)){
        input.setCustomValidity('Choose a unique shell name.');input.reportValidity();return;
      }
      state.labels={...state.labels,[slot]:name};
      input.setCustomValidity('');updateLabels();node.close();changed();
    };
    input.oninput=()=>input.setCustomValidity('');
    node.showModal();input.select();
  }
  function secondary(id){
    if(id===state.first)return;
    state.second=id;
    if(state.layout==='single')state.layout=root.clientWidth<1140?'rows':'columns';
    show();changed();
  }
  async function shellHere(path){
    if(!safeFolder(path))throw new Error('Choose a workspace folder.');
    const {active}=await api('workspace_slots');
    let slot=slotIds.find(k=>active[k]?.cwd===path);
    const reuse=!!slot;
    if(!slot)slot=slotIds.find(k=>!active[k]&&!reserved.has(k)&&!panels.has(k))||
      slotIds.find(k=>!active[k]&&!reserved.has(k));
    if(!slot){message('All three shells are in use. Stop an unused shell to open another folder.');return;}
    reserved.add(slot);
    starts.set(slot,path);
    try{
      const current=panels.get(slot)?.contentWindow?.WorkdeckTerminal;
      if(current&&!reuse)await current.startAt(path);
      if(state.first==='desktop')secondary(slot);
      else if(state.second==='desktop'){state.first=slot;show();changed();}
      else choose(slot);
      message((reuse?'Reattached to ':'Opening ')+(state.labels?.[slot]||labels[slot])+' · '+path);
    }finally{reserved.delete(slot);}
  }
  function reveal(slot,path,automatic=false){
    if(!safeFolder(path)){if(!automatic)message('The shell is outside the Files root.');return;}
    if(automatic&&followed!==slot)return;
    if(!automatic&&state.first!=='desktop'&&state.second!=='desktop')secondary('desktop');
    const frame=panels.get('desktop');
    if(!frame)return;
    const go=()=>{
      const f=frame.contentWindow.workdeckFiles;if(!f||f.folder()===path)return;
      f.reveal(path);
    };
    if(frame.contentWindow.workdeckFiles)go();
    else frame.addEventListener('load',go,{once:true});
  }
  function follow(slot,on){
    if(on&&followed&&followed!==slot)panels.get(followed)?.contentWindow?.WorkdeckTerminal?.unfollow();
    followed=on?slot:'';
    message(on?'Files will follow this shell inside the workspace.':'Directory following paused.');
  }
  function rail(){
    state.rail=!(root.clientWidth<=740?!root.classList.contains('expanded'):state.rail);
    root.classList.toggle('collapsed',state.rail);root.classList.toggle('expanded',!state.rail);
    $('rail').setAttribute('aria-expanded',String(!state.rail));changed();
  }
  // Only dispatch after the Files frame has restored its working directory.
  async function fileCommand(run){
    if(!panels.has('desktop')||panels.get('desktop').hidden)choose('desktop');
    const frame=panels.get('desktop');
    for(let i=0;i<200;i++){
      if(frame.hidden)return;
      const view=frame.contentWindow;
      if(view.workdeckFiles&&!view.document.getElementById('app')?.inert){
        try{await run(view.workdeckFiles);}catch(e){message(e.message);}
        return;
      }
      await new Promise(resolve=>setTimeout(resolve,50));
    }
    message('Files is still loading. Try the command again when the folder opens.');
  }
  function restoreCheckpoint(){
    const node=dialog('restore-checkpoint','Restore checkpoint');
    const frame=window.frameElement;
    const hint=tag('p','');
    const restore=tag('button','Restore latest checkpoint');
    restore.className='primary';
    function check(){
      const busy=globalThis.workdeckDirty()||panels.get('desktop')?.contentDocument?.getElementById('app')?.inert;
      restore.disabled=!revision||busy||!frame?.srcdoc;
      hint.textContent=!revision?'No checkpoint yet. Save a checkpoint first.':
        busy?'Save open edits and wait for pending changes before restoring.':
        !frame?.srcdoc?'Rerun the same workspace cell to restore your latest checkpoint.':
        'Reopen this workspace from its most recent automatic or manual save? Unsaved browser pages and panel state will close. Running shells stay on the server.';
      return !restore.disabled;
    }
    restore.onclick=()=>{if(check())frame.srcdoc=frame.srcdoc;};
    node.append(hint,restore);check();node.showModal();
  }
  function palette(){
    if(!loaded||findDialog())return;
    const node=dialog('commands','Commands');
    const title=node.querySelector('h2');
    title.id='commands-title';node.setAttribute('aria-labelledby',title.id);
    const back=button('back','Back to commands',()=>goBack());
    node.querySelector('.dialog-head').prepend(back);
    const input=document.createElement('input');input.type='search';input.placeholder='Search all commands';
    input.setAttribute('aria-label','Search commands');
    const list=tag('div','');list.className='choices';
    const current=tag('span','');current.className='command-current';current.setAttribute('role','status');
    node.append(input,list,current);
    const action=(name,run,keywords='',keys='')=>({name,run,keywords,keys});
    const group=(name,items,symbol='',keywords='')=>({name,items,symbol,keywords});
    const file=(name,run,keywords,keys)=>action(name,()=>fileCommand(run),keywords,keys);
    const tool=id=>action(state.labels?.[id]||labels[id],()=>choose(id),labels[id],'Alt Shift '+(Object.keys(labels).indexOf(id)+1));
    const appearance=file('Appearance',f=>f.appearance(),'theme design style density light dark');
    const sidebar=action('Show or hide navigation',rail,'sidebar');
    const settings=group('Workspace settings',[appearance,sidebar,
      action('Save reusable layout',()=>{
        try{
          const {first,second,layout,ratio,rail}=state;
          localStorage.setItem('workdeck.layout.v1',JSON.stringify({first,second,layout,ratio,rail}));
          message('Layout saved for this browser.');
        }catch{message('Browser storage is unavailable.');}
      }),
      action('Apply reusable layout',()=>{
        try{
          const item=JSON.parse(localStorage.getItem('workdeck.layout.v1')||'null');
          const valid=id=>Object.hasOwn(labels,id)&&(id!=='jobs'||scheduler);
          if(!item||!valid(item.first)||(item.second&&(!valid(item.second)||item.first===item.second))||
            !['single','columns','rows'].includes(item.layout)||!Number.isFinite(item.ratio)||
            (item.layout==='single')!==!item.second)throw new Error();
          Object.assign(state,{first:item.first,second:item.second||'',layout:item.layout,ratio:Math.max(25,Math.min(75,item.ratio)),rail:!!item.rail});
          root.classList.toggle('collapsed',state.rail);
          $('rail').setAttribute('aria-expanded',String(!state.rail));show();changed();
        }catch{message('Save a compatible layout in this browser first.');}
      }),
    ]);
    const switches=group('Switch shell',slotIds.map(tool));
    const renames=group('Rename shell',slotIds.map(id=>action(state.labels?.[id]||labels[id],()=>rename(id))));
    const monitorTool=tool('monitor');
    monitorTool.keywords+=' session information activity resources';
    const groups=[
      group('Files',[
        tool('desktop'),file('Search files',f=>f.search(),'find'),
        ...(P.actions?[file('New file',f=>f.newFile(),'create'),file('New folder',f=>f.newFolder(),'create directory')]:[]),
        file('Refresh Files',f=>f.poll(true),'reload'),
        file('Show or hide hidden files',f=>f.toggleHidden(),'dotfiles','Ctrl H'),
      ],'desktop'),
      group('Terminal',[
        file('Terminal in current folder',f=>shellHere(f.folder()),'open terminal here'),
        switches,renames,
      ],'terminal'),
      group('Workspace',[
        action('Save checkpoint',save),action('Restore checkpoint…',restoreCheckpoint),
        settings,tool('apps'),tool('browser'),
      ],'workspace'),
      group('View',[
        group('Layout',[
          action('Single view',()=>layout('single')),action('Split left and right',()=>layout('columns'),'columns'),
          action('Split top and bottom',()=>layout('rows'),'rows'),action('Swap panes',()=>layout('swap')),
        ]),sidebar,action('Toggle fullscreen',()=>$('full').click()),appearance,
      ],'view'),
      group('System',[
        action('System diagnostics',diagnostics,'python kernel packages'),monitorTool,...(scheduler?[tool('jobs')]:[]),
      ],'system'),
    ];
    // Keep individual shell and layout shortcuts addressable from global search.
    const all=[...new Set(groups.flatMap(g=>g.items.flatMap(a=>a.items&&a!==renames?[a,...a.items]:[a])))];
    const renameTargets=slotIds.map(id=>action('Rename '+(state.labels?.[id]||labels[id]),()=>rename(id),'rename '+labels[id]));
    let index=0,buttons=[];
    const stack=[];
    function goBack(){
      input.value='';
      const last=stack.pop();
      renderMenu(last?.index||0);input.focus();
    }
    function highlight(){
      buttons.forEach((b,i)=>b.classList.toggle('chosen',i===index));
      current.textContent=buttons[index]?.title||'';
      buttons[index]?.scrollIntoView({block:'nearest'});
    }
    function results(query){
      const words=query.split(/\s+/);
      const matches=a=>words.every(word=>(a.name+' '+a.keywords).toLowerCase().includes(word));
      const found=all.filter(matches);
      if(query.includes('rename')&&!matches(renames))found.push(...renameTargets.filter(matches));
      const rank=a=>a.name.toLowerCase()===query?2:Number(a.name.toLowerCase().startsWith(query));
      return found.sort((a,b)=>rank(b)-rank(a));
    }
    function renderMenu(selected=0){
      const query=input.value.trim().toLowerCase();
      const page=stack.at(-1)?.page;
      const entries=query?results(query):page?.items||groups;
      title.textContent=query||!page?'Commands':page.name;
      back.hidden=!page||!!query;
      back.title=stack.length>1?'Back to '+stack.at(-2).page.name:'Back to commands';
      back.setAttribute('aria-label',back.title);
      list.replaceChildren();list.scrollTop=0;buttons=[];index=selected;
      if(!query&&page===settings){
        list.append(tag('p',P.name+' · '+P.safeRoot),tag('p','File actions '+(P.actions?'on':'off')+' · Editor '+(P.editor?'on':'off')+' · Job controls '+(P.jobsControl?'on':'off')));
      }
      entries.forEach((entry,i)=>{
        const b=tag('button','');b.type='button';
        if(entry.symbol)b.innerHTML=icon(entry.symbol);
        const label=tag('span',entry.name);b.append(label);b.title=entry.name;
        if(entry.items){
          const arrow=tag('span','');arrow.innerHTML=icon('next');b.append(arrow);
        }else if(entry.keys)b.append(tag('small',entry.keys));
        b.onclick=()=>{
          if(!entry.items){node.close();entry.run();return;}
          if(query)stack.length=0;
          stack.push({page:entry,index:query?0:i});
          input.value='';renderMenu();input.focus();
        };
        b.onfocus=()=>{index=i;highlight();};
        buttons.push(b);list.append(b);
      });
      if(!buttons.length){const empty=tag('p','No matching commands.');empty.setAttribute('role','status');list.append(empty);}
      highlight();
    }
    input.oninput=()=>renderMenu();
    node.onkeydown=e=>{
      if(e.isComposing)return;
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){
        e.preventDefault();index=Math.max(0,Math.min(buttons.length-1,index+(e.key==='ArrowDown'?1:-1)));
        input.focus();highlight();
      }else if(e.key==='Enter'&&e.target===input){e.preventDefault();buttons[index]?.click();}
      else if(e.key==='Backspace'&&e.target===input&&!input.value&&stack.length){e.preventDefault();goBack();}
      else if(e.key==='Escape'&&(input.value||stack.length)){
        e.preventDefault();
        if(input.value){input.value='';renderMenu();input.focus();}else goBack();
      }
    };
    renderMenu();node.showModal();input.focus();
  }
  function findDialog(){return root.querySelector('dialog[open]');}
  async function diagnostics(){
    if(findDialog())return;
    const node=dialog('diagnostics','System diagnostics');
    const body=tag('div','Checking the Jupyter server…');body.className='diag-body';node.append(body);node.showModal();
    const run=async probe=>{
      try{
        const data=await api('workspace_diagnostics',{probe});
        if(!node.isConnected)return;
        body.replaceChildren();
        const section=name=>{body.append(tag('h3',name));};
        const line=(name,value,tone='')=>{
          const el=tag('div','');el.className='diag-row '+tone;el.append(tag('strong',name),tag('span',value));body.append(el);
        };
        const a=data.server,k=P.kernel;
        section('Python environments');
        line('Server',a.host+' · Python '+a.version+' · '+a.python);
        line('Kernel',k.host+' · Python '+k.version+' · '+k.python);
        const same=a.python===k.python&&a.host===k.host&&a.workdeck===k.workdeck;
        line('Workdeck','Server '+a.workdeck+' · Kernel '+k.workdeck+(same?' · Same interpreter path':' · Check both environments'),same?'good':'warn');
        for(const [role,id] of [['Server',a],['Kernel',k]]){
          const versions=id.metadata||[];
          if(versions.length&&(versions.length>1||versions[0]!==id.workdeck))line(role+' metadata','Found '+versions.join(', ')+' · Imported '+id.workdeck+'. Check the package location and use a consistent environment.','bad');
        }
        line('Project',data.root+' · '+(data.writable?'Writable by account':'Read only on disk'));
        line('Files access',P.actions?'Actions enabled':'Actions disabled');
        section('Connection');
        line('Server API','Connected · '+globalThis.WorkdeckShell.resolveBaseUrl(),'good');
        for(const slot of slotIds){
          const t=panels.get(slot)?.contentWindow?.WorkdeckTerminal?.transport();
          line(state.labels?.[slot]||labels[slot],!t?'Open this shell to test its WebSocket':t.alive?t.mode+' · '+t.stage:'Stopped',t?.mode==='http-fallback'?'warn':'');
        }
        section('Optional packages');
        body.append(tag('p','Installed versions can differ from working imports. The check runs in a fresh server Python process and leaves current kernels untouched.'));
        const check=tag('button',probe?'Check again':'Check imports');check.className='primary';
        check.onclick=()=>{check.textContent='Checking imports…';check.disabled=true;run(true);};body.append(check);
        for(const [name,value] of Object.entries(a.packages)){
          const test=data.imports[name];
          line(name,'Server '+(value||'absent')+' · Kernel '+(k.packages[name]||'absent')+
            (test?(test.ok?' · Import OK · '+test.location:' · '+test.error):''),test?(test.ok?'good':'bad'):'');
        }
        if(probe&&Object.values(data.imports).some(v=>!v.ok)){
          body.append(tag('p','Only install packages needed by your files. For spreadsheets check openpyxl. For CIF check NumPy, SciPy and ASE together. After a repair, open a fresh Jupyter server.','warn'));
        }
        const loaded=Object.entries(data.loaded);
        if(loaded.length){
          section('Already loaded in server');
          for(const [name,path] of loaded)line(name,path,path==='No module file'?'warn':'');
        }
        if(probe){
          const broken=Object.values(data.imports).some(t=>!t.ok);
          body.append(tag('p',broken?'Check missing packages in the server Python. Built-in VASP, PDB and XYZ readers still work independently.':'If an old import error persists, reopen the file in a new Jupyter session. Leave active work running.'));
        }
        section('Host commands');
        for(const [command,path] of Object.entries(data.commands))line(command,path||'Unavailable on server PATH',path?'':'warn');
        body.append(tag('p','Availability only. This check runs no GPU tools, GUI applications or scheduler commands.'));
      }catch(e){body.replaceChildren(tag('p',e.message));}
    };
    await run(false);
  }


  globalThis.WorkdeckHost={
    rename,shellHere,reveal,follow,
    name:slot=>state.labels?.[slot]||labels[slot],
    font:(slot,size)=>{if(size){state.fonts={...state.fonts,[slot]:size};changed();}return state.fonts?.[slot]||13;},
    startPath:slot=>starts.get(slot)||P.safeRoot,
    files:()=>state.files,
    storeFiles:value=>{state.files=value;changed();},
    appsHere:path=>{
      appFolder=path;choose('apps');
      panels.get('apps')?.contentWindow?.workdeckAppFolder?.(path);
    },
    browseApps:path=>api('list',{path:path||P.safeRoot}),
    viewApp:id=>{
      state.app=id;appFolder='';choose('apps');
      panels.get('apps')?.contentWindow?.workdeckOpenSession?.(id);
    },
    appFolder:()=>appFolder,
    app:()=>state.app,
    setApp:id=>{if(state.app!==id){state.app=id;changed();}},
    show:tool=>choose(tool),
    shortcuts:event=>shortcut(event),
  };
  function button(id,title,action){
    const b=document.createElement('button');b.innerHTML=icon(id);b.title=title;b.setAttribute('aria-label',title);b.onclick=action;return b;
  }
  function choose(id){
    if(!loaded||!labels[id]||(id==='jobs'&&!scheduler))return;
    if(id===state.second){
      [state.first,state.second]=[state.second,state.first];
    }else if(id!==state.first)state.first=id;
    show();changed();
  }
  function layout(name){
    if(!loaded)return;
    if(name==='swap'){if(state.second)choose(state.second);return;}
    state.layout=name;
    if(name==='single')state.second='';
    else if(!state.second)state.second=state.first==='terminal'?'desktop':'terminal';
    show();changed();
  }
  for(const [id,title] of Object.entries(labels)){
    const b=button(id,title,event=>{
      if(event.detail>1&&slotIds.includes(id))return;
      if(event.shiftKey&&loaded&&state.first!==id){
        state.second=id;if(state.layout==='single')state.layout='columns';show();changed();
      }else choose(id);
    });b.dataset.tool=id;
    const label=document.createElement('span');label.textContent=title;b.append(label);
    if(slotIds.includes(id)){
      b.ondblclick=()=>rename(id);
      b.oncontextmenu=e=>{e.preventDefault();rename(id);};
    }
    $('tabs').append(b);
  }
  for(const [id,title] of Object.entries({single:'Single view',columns:'Split left and right',rows:'Split top and bottom',swap:'Swap panes'})){
    const b=button(id,title,()=>layout(id));b.dataset.layout=id;$('layouts').append(b);
  }
  $('rail').onclick=rail;$('palette').onclick=palette;$('system').onclick=diagnostics;
  $('save').onclick=save;
  $('full').onclick=async()=>{
    try{
      const frame=window.frameElement;
      if(frame?.ownerDocument.fullscreenElement===frame)await frame.ownerDocument.exitFullscreen();
      else if(frame)await frame.requestFullscreen();
      else if(document.fullscreenElement)await document.exitFullscreen();
      else await root.requestFullscreen();
    }catch(error){fail('Fullscreen unavailable. '+error.message);}
  };
  function shortcut(event){
    if(event.shiftKey&&(event.ctrlKey||event.metaKey)&&event.code==='KeyP'){
      event.preventDefault();event.stopPropagation();palette();return;
    }
    if(!event.altKey||!event.shiftKey||event.ctrlKey||event.metaKey)return;
    const index=Number(event.code?.replace('Digit',''))-1;
    const name=Object.keys(labels)[index];
    if(name){event.preventDefault();event.stopPropagation();choose(name);}
  }
  window.addEventListener('keydown',shortcut,true);
  function open(id){
    if(panels.has(id))return panels.get(id);
    let frame;
    if(id==='monitor'){
      frame=document.createElement('section');frame.id='monitor';
      frame.innerHTML=`<div class="monitor-head"><h2>Session activity</h2><label>Refresh <select id="interval"><option value="5">5 s</option><option value="10">10 s</option><option value="30">30 s</option><option value="60">60 s</option></select></label><button id="now">Update</button></div><div id="numbers"></div><div id="activity"></div><p id="last"></p>`;
      $('stage').append(frame);$('interval').value=String(state.monitorRefresh);
      $('interval').onchange=()=>{state.monitorRefresh=Number($('interval').value);changed();};
      $('now').onclick=monitor;
    }else{
      frame=document.createElement('iframe');frame.title=state.labels?.[id]||labels[id];frame.dataset.workdeckKind=id.replace(/[23]$/,'');
      frame.allow='fullscreen; clipboard-read; clipboard-write';
      frame.srcdoc=P.panels[id];
      frame.addEventListener('load',()=>{
        try{frame.contentWindow.addEventListener('keydown',shortcut,true);}catch(_){}
      });
      $('stage').append(frame);
    }
    panels.set(id,frame);return frame;
  }
  function show(){
    $('starting')?.remove();
    const stage=$('stage');stage.dataset.layout=state.layout;
    stage.style.setProperty('--ratio',state.ratio+'%');
    const bar=$('divider');bar.hidden=!state.second;
    bar.setAttribute('aria-orientation',state.layout==='rows'?'horizontal':'vertical');
    bar.setAttribute('aria-valuenow',state.ratio);
    open(state.first);if(state.second)open(state.second);
    for(const [id,panel] of panels){
      panel.hidden=id!==state.first&&id!==state.second;
      panel.style.gridArea=id===state.first?'first':'second';
      if(!panel.hidden&&id==='monitor')monitor();
      if(!panel.hidden&&id==='desktop')panel.contentWindow?.workdeckFiles?.regain();
      if(!panel.hidden&&panel.contentWindow){
        window.requestAnimationFrame(()=>panel.contentWindow.dispatchEvent(new Event('resize')));
      }
    }
    for(const b of $('tabs').children){
      b.setAttribute('aria-pressed',String(b.dataset.tool===state.first));
      b.classList.toggle('secondary',b.dataset.tool===state.second);
      b.title=(state.labels?.[b.dataset.tool]||labels[b.dataset.tool])+' · Shift-click for secondary pane · Alt+Shift+'+(Object.keys(labels).indexOf(b.dataset.tool)+1);
      if(slotIds.includes(b.dataset.tool))b.title+=' · Right-click or double-click to rename';
    }
    for(const b of $('layouts').children){
      b.setAttribute('aria-pressed',String(b.dataset.layout===state.layout));
      if(b.dataset.layout==='swap')b.disabled=!state.second;
    }
  }
  function changeRatio(value){
    state.ratio=Math.min(75,Math.max(25,Math.round(value)));
    $('stage').style.setProperty('--ratio',state.ratio+'%');
    $('divider').setAttribute('aria-valuenow',state.ratio);changed();
  }
  $('divider').onpointerdown=e=>$('divider').setPointerCapture(e.pointerId);
  $('divider').onpointermove=e=>{
    if(!$('divider').hasPointerCapture(e.pointerId))return;
    const r=$('stage').getBoundingClientRect();
    changeRatio(100*(state.layout==='rows'?(e.clientY-r.top)/r.height:(e.clientX-r.left)/r.width));
  };
  $('divider').onkeydown=e=>{
    if(['ArrowLeft','ArrowUp','ArrowDown','ArrowRight'].includes(e.key)){
      e.preventDefault();changeRatio(state.ratio+(['ArrowLeft','ArrowUp'].includes(e.key)?-3:3));
    }
  };
  const tag=(name,value)=>{const t=document.createElement(name);t.textContent=value;return t;};
  async function monitor(){
    if(monitorBusy)return;
    monitorBusy=true;monitorTime=Date.now();
    try{
      const data=await api('session',{path:P.safeRoot});
      const w=data.workspace,m=data.cell_monitor;
      const metrics=[['Files',w.files+(w.truncated?'+':'')],['Monitored cells',m.cell_events||0],
        ['Terminals',data.terminal.total_sessions],['Errors',data.activity.error_events],
        ['Disk free',(data.disk.free_bytes/1073741824).toFixed(1)+' GB']];
      $('numbers').replaceChildren(...metrics.map(([label,value])=>{
        const div=document.createElement('div');div.append(tag('span',label),tag('strong',value));return div;
      }));
      const rows=data.activity.events.map(e=>{
        const row=document.createElement('div');row.className='event';
        row.append(tag('time',new Date(1000*e.timestamp).toLocaleTimeString()),tag('b',e.label),tag('span',e.summary||e.status));
        if(e.status==='error')row.classList.add('failed');return row;
      });
      $('activity').replaceChildren(...(rows.length?rows:[tag('p','No activity recorded yet.')]));
      $('last').textContent=(m.enabled?'Cell monitor active':'Set monitor_cells=True in the workspace cell to track cells')+' · '+new Date().toLocaleTimeString()+' '+data.warnings.join(' ');
    }catch(error){$('last').textContent=error.message;}
    finally{monitorBusy=false;}
  }
  setInterval(()=>{if(!document.hidden&&panels.has('monitor')&&!panels.get('monitor').hidden&&Date.now()-monitorTime>=state.monitorRefresh*1000)monitor();},1000);
  (async()=>{
    try{
      const data=await api('workspace_load');
      revision=data.revision;state={...state,...data.state};loaded=true;
      scheduler=data.scheduler!==false;
      if(!scheduler){
        $('tabs').querySelector('[data-tool="jobs"]')?.remove();
        if(state.first==='jobs'){state.first=state.second||'desktop';state.second='';state.layout='single';}
        if(state.second==='jobs'){state.second='';state.layout='single';}
      }
      if(!revision)state.rail=root.clientWidth<1120;
      root.classList.toggle('collapsed',!!state.rail);
      $('rail').setAttribute('aria-expanded',String(!state.rail));updateLabels();
      status(revision?'Restored checkpoint '+revision:'New workspace');
      show();
    }catch(error){
      fail(error.message);status('Cannot restore workspace');
      const start=$('starting');if(!start)return;
      start.textContent='Check the connection and rerun this cell. You can also use a temporary layout while keeping the saved checkpoint intact. ';
      const temp=document.createElement('button');temp.textContent='Open without checkpoints';
      temp.onclick=()=>{
        blocked=true;loaded=false;
        state={first:'desktop',second:'',layout:'single',ratio:50,files:{},app:'',monitorRefresh:10};
        $('save').disabled=true;fail('Temporary workspace. Save edits to files before leaving. The previous checkpoint is preserved.');
        status('Checkpoints off');show();
      };
      start.append(temp);
    }
  })();
})();
