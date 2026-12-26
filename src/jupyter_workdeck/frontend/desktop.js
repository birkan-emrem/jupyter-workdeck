
const P=JSON.parse(document.getElementById('payload').textContent);
const WorkdeckUIShell=globalThis.WorkdeckShell||null;
let state={path:P.currentPath,items:P.listing.items||[],selected:null,tabs:[],active:null,msg:'Ready',filter:'',menu:null,dialog:null,history:[P.currentPath],hidx:0,style:WorkdeckUIShell?WorkdeckUIShell.resolveStyle(P.style):(P.style||'horizon'),appearance:WorkdeckUIShell?WorkdeckUIShell.resolveAppearance(P.appearance):(P.appearance||'system'),density:WorkdeckUIShell?WorkdeckUIShell.resolveDensity(P.density):(P.density||'comfortable'),leftWidth:520,resizing:false,untitledSeq:1,sessionOpen:false,sessionData:null,sessionErr:null,baseline:null,changes:{added:[],modified:[],deleted:[],sizeDelta:0},watchTimer:null,sessionTimer:null,activityFilter:'all',designMenu:false,pdPinned:Boolean(P.pin)};
function publishCurrentPath(){try{if(window.parent){window.parent.__workdeck_last_current_path=state.path;window.parent.__workdeck_last_root=P.safeRoot}}catch(e){}}
publishCurrentPath();
let clickTimer=null;
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const dataJson=value=>esc(JSON.stringify(value));
function xsrf(){let m=document.cookie.match(/(?:^|; )_xsrf=([^;]+)/);return m?decodeURIComponent(m[1]):''}
function fmt(n){if(n==null)return'';if(n<1024)return n+' B';if(n<1048576)return(n/1024).toFixed(1)+' KB';if(n<1073741824)return(n/1048576).toFixed(1)+' MB';return(n/1073741824).toFixed(1)+' GB'}
const TYPES={'.py':['🐍','Python script','python'],'.ipynb':['📓','Jupyter notebook','json'],'.md':['📝','Markdown document','markdown'],'.txt':['📄','Text file','text'],'.json':['⚙️','JSON data','json'],'.yaml':['⚙️','YAML file','yaml'],'.yml':['⚙️','YAML file','yaml'],'.toml':['⚙️','TOML config','toml'],'.sh':['🐚','Shell script','shell'],'.slurm':['🧮','Slurm job script','shell'],'.sbatch':['🧮','Slurm job script','shell'],'.csv':['📊','CSV table','csv'],'.tsv':['📊','TSV table','csv'],'.log':['📜','Log file','text'],'.out':['📜','Output log','text'],'.err':['📜','Error log','text'],'.html':['🌐','HTML document','html'],'.css':['🎨','CSS stylesheet','css'],'.js':['🟨','JavaScript file','javascript'],'.ts':['🟦','TypeScript file','typescript'],'.png':['🖼️','PNG image','image'],'.jpg':['🖼️','JPEG image','image'],'.jpeg':['🖼️','JPEG image','image'],'.gif':['🖼️','GIF image','image'],'.webp':['🖼️','WebP image','image'],'.pdf':['📕','PDF document','pdf']};
const TEMPLATES={python:['🐍','Python script','untitled.py',`from pathlib import Path\n\n\ndef main():\n    print('Hello from Workdeck')\n\n\nif __name__ == '__main__':\n    main()\n`],markdown:['📝','Markdown','untitled.md','# Notes\n\n'],text:['📄','Text file','untitled.txt',''],json:['⚙️','JSON','untitled.json','{\n  "name": "untitled"\n}\n'],yaml:['⚙️','YAML','untitled.yaml','name: untitled\n'],slurm:['🧮','Slurm script','job.slurm','#!/bin/bash\n#SBATCH --job-name=my_job\n#SBATCH --time=01:00:00\n#SBATCH --mem=4G\n\npython script.py\n'],shell:['🐚','Shell script','script.sh','#!/bin/bash\nset -euo pipefail\n\n'],csv:['📊','CSV','data.csv','col1,col2\n'],empty:['📄','Empty file','untitled.txt','']};
function ext(name){let i=name.lastIndexOf('.');return i>0?name.slice(i).toLowerCase():''}
function typeInfo(name,type){if(type==='directory')return ['📁','Folder','folder'];return TYPES[ext(name)]||['📄','File','text']}
function icon(it){return it.emoji||typeInfo(it.name,it.type)[0]}
function kind(it){return it.kind||typeInfo(it.name,it.type)[1]}
function langOfName(n){return typeInfo(n,'file')[2]}
function isEditableName(name){return /\.(py|md|txt|json|ya?ml|toml|sh|slurm|sbatch|csv|log|out|err|ini|cfg|conf|rst|tex|html|css|js|ts)$/i.test(name)}
const {normPath,isInsideRoot,parentOf}=globalThis.WorkdeckPathUtils;
function canGoUp(){let parent=parentOf(state.path);return isInsideRoot(parent,P.safeRoot) && normPath(parent)!==normPath(state.path)}
const ACTIONS=Object.freeze({
  BACKUPS:'backups',
  DELETE:'delete',
  DIFF_BACKUP:'diff_backup',
  DUPLICATE:'duplicate',
  LIST:'list',
  CHANGES:'changes',
  DOWNLOAD:'download',
  TRANSFER:'transfer',
  UPLOAD:'upload',
  MKDIR:'mkdir',
  PREVIEW:'preview',
  PREVIEW_SAVE:'preview_save',
  PROPERTIES:'properties',
  READ:'read',
  RENAME:'rename',
  RESTORE_BACKUP:'restore_backup',
  RESTORE:'restore',
  TRASH:'trash',
  SEARCH:'search',
  SESSION:'session',
  SESSION_EXPORT:'session_export',
  SNIPPET:'snippet',
  TOUCH:'touch',
  WRITE:'write',
});
const JUPYTER_WORKDECK_ACTION_SET=new Set(Object.values(ACTIONS));
function normalizeAction(action){let name=String(action||'');if(!JUPYTER_WORKDECK_ACTION_SET.has(name))throw new Error('Unknown Workdeck frontend action: '+name);return name}
function workdeckErrorMessage(err, fallback='Workdeck action failed'){let msg=err&&err.message?String(err.message):String(err||'');return msg||fallback}
function reqHeaders(){let h={'Content-Type':'application/json'};let t=xsrf();if(t)h['X-XSRFToken']=t;if(P.capability)h['X-Workdeck-Token']=P.capability;return h}
function cleanServerError(text, status){
  let raw=String(text||'');
  let looksHtml=/<!doctype html|<html|Jupyter Server|404:\s*Not Found/i.test(raw);
  if(looksHtml && /workdeck/i.test(raw)){
    return 'Workdeck server API is not available. Enable the server extension, restart Jupyter, then rerun the notebook cell: python -m jupyter_workdeck config enable';
  }
  if(looksHtml){
    return 'Jupyter returned an HTML error page instead of Workdeck JSON. The Workdeck server extension is probably not loaded. Run: python -m jupyter_workdeck config enable, restart Jupyter, then rerun the workspace cell.';
  }
  if(raw.length>500) return raw.slice(0,500)+'…';
  return raw || ('HTTP '+status);
}
function apiBase(){
  if(WorkdeckUIShell&&WorkdeckUIShell.resolveBaseUrl)return WorkdeckUIShell.resolveBaseUrl(P.apiBase||'/workdeck');
  return String(P.apiBase||'/workdeck').replace(/\/$/,'');
}
function safeFetch(url,opt){return fetch(url,opt).then(async r=>{let t=await r.text();let j;try{j=JSON.parse(t)}catch{j={error:cleanServerError(t,r.status)}};if(!r.ok)throw new Error(j.error||j.message||cleanServerError(t,r.status));return j})}
async function api(action,args={}){
  let name=normalizeAction(action);
  if(name===ACTIONS.LIST||name===ACTIONS.SEARCH){
    args={...args,show_hidden:!!state.showHidden};
    if(name===ACTIONS.LIST&&!('offset' in args))args.offset=args.path===state.path?(state.offset||0):0;
  }
  const response=await safeFetch(apiBase()+'/'+name,{method:'POST',headers:reqHeaders(),credentials:'same-origin',body:JSON.stringify({...args,session_id:P.sessionId})});
  if(response.error)throw new Error(response.error);
  return response;
}
function activeTab(){return state.tabs.find(t=>t.id===state.active)||null}
function pdActivePane(){
  try{
    let sp=window.__pdStablePreview;
    if(sp&&sp.panes&&state.active&&sp.panes[state.active]&&sp.panes[state.active].isConnected)return sp.panes[state.active];
  }catch(e){}
  return document.querySelector(`.tabpane.activepane[data-tab-id="${cssEsc(state.active||'')}"]`) || document.querySelector('.tabbody') || document;
}
function pdActiveEditorBox(){
  let pane=pdActivePane();
  return (pane&&pane.querySelector&&(pane.querySelector('#editorbox')||pane.querySelector('textarea.editor'))) || document.querySelector('.tabpane.activepane #editorbox') || document.querySelector('.tabpane.activepane textarea.editor') || null;
}
function newId(){return 't'+Math.random().toString(36).slice(2)}
function tabIcon(t){return typeInfo(t.name,'file')[0]}
function tabKind(t){return t.typeKind||typeInfo(t.name,'file')[1]}
function tabLang(t){return t.lang||typeInfo(t.name,'file')[2]}

function openTab(tab){
  // One file = one tab. Reopening a file activates its existing tab instead of creating duplicates.
  let existing=state.tabs.find(t=>t.path===tab.path && !t.untitled);
  if(existing){
    // Never clobber unsaved editor content. If preview is requested for an already-open editor, just activate it.
    if(existing.kind==='editor' && existing.dirty){state.active=existing.id;globalThis.workdeckFiles?.showPreview?.();state.msg='Already open with unsaved changes: '+existing.name;render();return}
    // Double-click/edit may upgrade an existing preview tab to an editor tab.
    if(tab.kind==='editor' || tab.kind==='preview' || existing.kind!=='editor'){
      if(existing.kind!==tab.kind){delete existing.preview;delete existing.mode;delete existing.live;delete existing.raw;delete existing.tableState;}
      delete existing.external;delete existing.newStamp;delete existing.dismissedStamp;
      Object.assign(existing, tab, {id: existing.id, zoom: existing.zoom||tab.zoom||1, fit: existing.fit??tab.fit??false, scrollLeft: existing.scrollLeft||0, scrollTop: existing.scrollTop||0});
    }
    state.active=existing.id;
    globalThis.workdeckFiles?.showPreview?.();
    pd136RefreshTabPane(existing.id);
    render();
    return;
  }
  tab.id=newId();
  tab.zoom=tab.zoom??1;tab.fit=tab.fit??false;tab.pan=tab.pan??false;tab.scrollLeft=tab.scrollLeft??0;tab.scrollTop=tab.scrollTop??0;
  state.tabs.push(tab);state.active=tab.id;render()
}

function closeTab(id){let i=state.tabs.findIndex(t=>t.id===id);if(i<0)return;let t=state.tabs[i];if(t.dirty&&!confirm('Close unsaved tab '+t.name+'?'))return;state.tabs.splice(i,1);if(state.active===id){let n=state.tabs[Math.max(0,i-1)]||state.tabs[0];state.active=n?n.id:null}render()}
async function refresh(path=state.path,push=false){try{let j=await api(ACTIONS.LIST,{path});state.path=j.path;state.items=j.items||[];publishCurrentPath();state.msg='Refreshed';if(push){state.history=state.history.slice(0,state.hidx+1);state.history.push(state.path);state.hidx=state.history.length-1}render();return}catch(e){state.msg=e.message;render();return}}
async function goUp(){if(!canGoUp()){state.msg='Workdeck boundary reached. This widget is limited to its starting folder.';render();return}await refresh(parentOf(state.path),true)}
async function goBack(){if(state.hidx<=0){state.msg='No previous folder';renderStatusOnly();return}state.hidx--;await refresh(state.history[state.hidx],false);state.msg='Back: '+state.path;renderStatusOnly()}
async function goForward(){if(state.hidx>=state.history.length-1){state.msg='No forward folder';renderStatusOnly();return}state.hidx++;await refresh(state.history[state.hidx],false);state.msg='Forward: '+state.path;renderStatusOnly()}
function setStyle(value){state.style=String(value);state.designMenu=false;render()}
function setAppearance(value){state.appearance=String(value);state.designMenu=false;render()}
function setDensity(value){state.density=String(value);state.designMenu=false;render()}
function toggleDesignMenu(ev){if(ev){ev.preventDefault();ev.stopPropagation()}state.designMenu=!state.designMenu;render()}
function renderDesignPicker(){return `<div class='designbox'><button class='btn' onclick='toggleDesignMenu(event)'>Interface ▾</button></div>`}
function pdCanEditFile(it){return !!(it && it.type==='file' && P.editor && isEditableName(it.name||''))}
async function openItem(it){if(clickTimer){clearTimeout(clickTimer);clickTimer=null}closeMenuOnly();state.selected=it;if(!it)return;if(it.type==='directory'){await refresh(it.path,true);return}if(P.managed&&await globalThis.workdeckFiles?.openWith?.(it,true))return;if(/(?:\.(?:out|log|pw|scf|slurm|sbatch|csv|tsv|tab|dat|data|xvg|ener|xyz|gro|dump|json|yaml|yml|xml|md|jsonl|ndjson|geojson|ipynb|cube|xsf)$|^(?:OUTCAR|OSZICAR|CHGCAR|CHG|AECCAR\d|ELFCAR|PARCHG|LOCPOT|DOSCAR|EIGENVAL|CONTCAR|POSCAR|XDATCAR)(?:\.|$)|^log\.lammps)/i.test(it.name)||it.size>500000)return preview({...it,autoEdit:true});if(/\.txt$/i.test(it.name))it={...it,detectText:true};if(pdCanEditFile(it))return editFile(it);await preview(it)}
async function preview(it){state.selected=it;try{let j=await api(ACTIONS.PREVIEW,{path:it.path,inspector:'open'});if(j.kind==='text'&&!j.viewer?.table&&!j.viewer?.notice&&!j.viewer?.tree&&!j.viewer?.volume&&!/\.(?:md|csv|tsv|log|out|json|xml|yaml|yml)$/i.test(it.name)&&it.autoEdit&&pdCanEditFile(it))return editFile(it);openTab({kind:'preview',path:it.path,name:it.name,typeKind:kind(it),lang:typeInfo(it.name,it.type)[2],preview:j,stamp:j.viewer?.stamp??it.stamp,dirty:false});state.msg='Preview: '+it.name}catch(e){openTab({kind:'preview',path:it.path,name:it.name,typeKind:kind(it),lang:typeInfo(it.name,it.type)[2],preview:{kind:'error',message:e.message},dirty:false})}}
async function editFile(it){closeMenuOnly();if(!P.editor){state.msg='Editor requires workspace(editor=True).';renderStatusOnly();return}if(!pdCanEditFile(it)){state.msg='This file type is not editable in Workdeck.';renderStatusOnly();return}try{let j=await api(ACTIONS.READ,{path:it.path});
if(it.detectText&&/\.txt$/i.test(it.name)&&/(?:total energy|TOTEN|SCF Done|ENERGY\||final single point|Potential Energy|ATOMIC_POSITIONS|TOTAL-FORCE|(?:loss|acc|accuracy|residual)\s*[:=]|^\s*[-+.\d]+[ \t]+[-+.\d]+)/im.test(j.content))return preview({...it,detectText:false,autoEdit:true});
openTab({kind:'editor',path:j.path,name:it.name,typeKind:kind(it),lang:typeInfo(it.name,it.type)[2],content:j.content,mtime:j.mtime,stamp:j.stamp,revision:j.revision,dirty:false});state.msg='Editing '+it.name;setTimeout(()=>{let b=pdActiveEditorBox();if(b)b.focus()},80)}catch(e){state.msg=e.message;render()}}

async function saveActive(){let t=activeTab();if(!t||t.kind!=='editor')return;let box=pdActiveEditorBox();let content=box?box.value:t.content;t.content=content;
  if(t.untitled){state.dialog={type:'saveas',tabId:t.id,name:t.name||defaultFor(t.saveAsKind||'empty')};render();return}
  try{
    const clean=await globalThis.WorkdeckEditor.commit(t,globalThis.WorkdeckEditor.capture(t),request=>api(ACTIONS.WRITE,request));
    state.msg=clean?'Saved '+t.name:'Saved previous version. Newer edits are still unsaved.';
    updateDraftStatus(t);
    renderStatusOnly();
  }catch(e){state.msg='Save failed: '+e.message;renderStatusOnly()}
}

function updateDraftStatus(t){
  if(t===activeTab()){
    const badge=pdActivePane()?.querySelector('.editorbar .pd-secondary-actions span:last-child');
    if(badge){badge.textContent=t.dirty?'Unsaved ●':'Saved';badge.className=t.dirty?'warn':'ok'}
  }
  const tabs=document.querySelectorAll('.tabbar .tab');
  const current=tabs[state.tabs.indexOf(t)];
  if(current){
    const dot=current.querySelector('.dot');
    if(t.dirty&&!dot){
      const marker=document.createElement('span');marker.className='dot';marker.textContent='●';
      current.insertBefore(marker,current.querySelector('.close'));
    }else if(!t.dirty&&dot)dot.remove();
  }
  window.workdeckCheckpoint?.();
}

function draftInput(box){
  const t=activeTab();if(!t||t.kind!=='editor')return;
  globalThis.WorkdeckEditor.change(t,box.value);
  const g=pdActivePane()?.querySelector('.gutter');if(g)g.textContent=lineNums(box.value);
  updateDraftStatus(t);renderStatusOnly();
}
window.workdeckDirty=()=>state.tabs.some(t=>t.dirty||t.saving);

async function insert(kind,it){try{let j=await api(ACTIONS.SNIPPET,{path:it.path,kind});let result=await writeNextCell(j.code);state.msg=result.status==='inserted'?'Inserted a new notebook cell: '+kind:result.status==='copied'?'Snippet copied for the next cell: '+kind:'Open the snippet preview and copy it manually';renderStatusOnly()}catch(e){state.msg=e.message;renderStatusOnly()}}
function notebookBridgeRequest(code){return new Promise(resolve=>{let requestId='wd-'+Date.now()+'-'+Math.random().toString(16).slice(2);let settled=false;let finish=result=>{if(settled)return;settled=true;window.removeEventListener('message',onMessage);clearTimeout(timer);resolve(result)};let onMessage=event=>{let data=event.data||{};if(event.source!==window.parent||data.type!=='jupyter-workdeck-notebook-response'||data.requestId!==requestId)return;finish({status:String(data.status||'unavailable'),message:String(data.message||''),adapter:String(data.adapter||'')})};window.addEventListener('message',onMessage);let timer=setTimeout(()=>finish({status:'unavailable',message:'Notebook bridge did not respond.'}),1800);try{window.parent.postMessage({type:'jupyter-workdeck-notebook-request',requestId,action:'insert-cell',code:String(code||'')},'*')}catch(e){finish({status:'unavailable',message:e.message||String(e)})}})}
async function writeNextCell(code){let result=await notebookBridgeRequest(code);if(result.status==='inserted')return result;if(result.status!=='copied'){try{await navigator.clipboard?.writeText(String(code||''));result={status:'copied',adapter:'iframe-clipboard',message:'Direct notebook insertion is unavailable. The snippet was copied to the clipboard.'}}catch(_e){result={status:'unavailable',adapter:'none',message:result.message||'Direct insertion and clipboard access are unavailable.'}}}openTab({kind:'preview',path:'snippet',name:result.status==='copied'?'snippet copied':'snippet preview',typeKind:'Snippet',lang:'python',preview:{kind:'text',text:String(code||''),warning:result.message||'Paste this snippet into a new notebook cell.'}});return result}
function showMenu(ev,it){ev.preventDefault();ev.stopPropagation();state.selected=it;document.querySelectorAll('.row.selected').forEach(r=>r.classList.remove('selected'));let row=document.querySelector(`.row[data-path=\"${cssEsc(it.path)}\"]`);if(row)row.classList.add('selected');state.msg=it.name;renderStatusOnly();state.menu={x:ev.clientX,y:ev.clientY,it};drawMenuOverlay()}
function showBackgroundMenu(ev){ev.preventDefault();ev.stopPropagation();state.menu={x:ev.clientX,y:ev.clientY,bg:true};drawMenuOverlay()}
function cssEsc(s){return String(s).replace(/\\/g,'\\\\').replace(/"/g,'\\"')}
function drawMenuOverlay(){let layer=document.getElementById('menu-layer');if(layer)layer.innerHTML=renderMenu()}
function closeMenuOnly(){state.menu=null;let layer=document.getElementById('menu-layer');if(layer)layer.innerHTML=''}
function menuMetrics(m){
  if(!m)return {w:280,h:40};
  let buttons=m.bg?(P.actions?4:2):(m.it&&m.it.type==='file'?(P.actions?11:8):(P.actions?7:4));
  let hrs=m.bg?(P.actions?1:0):(P.actions?2:1);
  return {w:280,h:Math.min(420, 10 + buttons*34 + hrs*8)};
}
function menuStyle(m){
  let mm=menuMetrics(m);
  let margin=8;
  let vw=Math.max(document.documentElement.clientWidth||0, window.innerWidth||0);
  let vh=Math.max(document.documentElement.clientHeight||0, window.innerHeight||0);
  let left=m.x, top=m.y;
  if(left+mm.w+margin>vw) left=Math.max(margin, vw-mm.w-margin);
  if(top+mm.h+margin>vh) top=Math.max(margin, m.y-mm.h);
  let maxH=Math.max(120, vh-2*margin);
  return `left:${left}px;top:${top}px;max-height:${maxH}px;overflow:auto`;
}
function starterFor(kind){return TEMPLATES[kind]?.[3]||''}
function defaultFor(kind){return TEMPLATES[kind]?.[2]||'untitled.txt'}
function uniqueNameFrom(name){let used=new Set(state.items.map(x=>x.name));if(!used.has(name))return name;let e=ext(name);let base=e?name.slice(0,-e.length):name;for(let i=2;i<10000;i++){let c=base+' '+i+e;if(!used.has(c))return c}return base+' '+Date.now()+e}
function showNewFileDialog(kind='python'){state.dialog={type:'new',kind,name:uniqueNameFrom(defaultFor(kind)),starter:false,open:true};render()}
function newUntitled(kind='python'){
  let tpl=TEMPLATES[kind]||TEMPLATES.empty;
  let name='Untitled '+(state.untitledSeq++)+ext(tpl[2]);
  let content='';
  openTab({kind:'editor',path:'untitled://'+newId(),name:name,typeKind:tpl[1],lang:langOfName(tpl[2]),content:content,mtime:null,dirty:true,untitled:true,saveAsKind:kind});
  state.msg='Untitled buffer created. Press Ctrl+S to choose a filename.';
  setTimeout(()=>{let b=pdActiveEditorBox();if(b)b.focus()},80)
}

function showRenameDialog(it){state.dialog={type:'rename',it,name:it.name};render()}
function closeDialog(){state.dialog=null;render()}
function updateDialogField(k,v){if(!state.dialog)return;state.dialog[k]=v;render()}
async function createFromDialog(){let d=state.dialog;if(!d||d.type!=='new')return;let name=(d.name||'').trim();if(!name){state.msg='Name is required';renderStatusOnly();return}let content=d.starter?starterFor(d.kind):'';state.dialog=null;state.msg='Creating '+name+'…';render();try{let j=await api(ACTIONS.TOUCH,{path:state.path+'/'+name,content});await refresh();let it={path:j.path,name:name,type:'file',kind:typeInfo(name,'file')[1],lang:langOfName(name)};state.msg='Created '+name;if(d.open&&isEditableName(name))await editFile(it);else render()}catch(e){state.msg='Create failed: '+e.message;render()}}
async function createFolder(){let name=uniqueNameFrom('New Folder');state.msg='Creating '+name+'…';renderStatusOnly();try{await api(ACTIONS.MKDIR,{path:state.path+'/'+name});await refresh();state.msg='Created folder '+name;renderStatusOnly()}catch(e){state.msg='Create folder failed: '+e.message;render()}}
function pdRelated(path,base){return path===base||String(path||'').startsWith(base+'/');}
function pdMoved(source,target){
  const next=path=>pdRelated(path,source)?target+path.slice(source.length):path;
  for(const tab of state.tabs){
    if(!pdRelated(tab.path,source))continue;
    tab.path=next(tab.path);
    if(!tab.generatedReport){
      tab.name=wfNameFromPath(tab.path);
      tab.typeKind=typeInfo(tab.name,'file')[1];tab.lang=langOfName(tab.name);
    }
    if(!tab.dirty&&!tab.saving)pd136RefreshTabPane(tab.id);
  }
  for(const bucket of ['recent','pins']){
    const items=wfLoad(bucket).filter(x=>typeof x?.path==='string');
    if(items.some(x=>pdRelated(x.path,source)))wfSave(bucket,items.map(x=>pdRelated(x.path,source)?{...x,path:next(x.path),name:wfNameFromPath(next(x.path))}:x));
  }
  state.history=state.history.map(next);
  window.workdeckCheckpoint?.();
}
async function renameFromDialog(){
  const d=state.dialog;if(!d||d.type!=='rename')return;
  const it=d.it,name=(d.name||'').trim();
  state.dialog=null;
  if(!name||name===it.name){render();return;}
  if(state.tabs.some(t=>pdRelated(t.path,it.path)&&(t.dirty||t.saving))){
    state.msg='Save or close modified tabs before renaming this item.';renderStatusOnly();return;
  }
  try{
    const r=await api(ACTIONS.RENAME,{path:it.path,new_name:name});
    pdMoved(it.path,r.path);
    state.msg='Renamed '+it.name+' → '+name;await refresh();
  }catch(e){state.msg='Rename failed: '+e.message;render();}
}
async function saveAsFromDialog(){let d=state.dialog;if(!d||d.type!=='saveas')return;let t=state.tabs.find(x=>x.id===d.tabId);if(!t)return;let name=(d.name||'').trim();if(!name){state.msg='Name is required';renderStatusOnly();return}try{let target=state.path+'/'+name;const submitted=t.content||'';let j=await api(ACTIONS.TOUCH,{path:target,content:submitted});t.path=j.path;t.name=name;t.typeKind=typeInfo(name,'file')[1];t.lang=langOfName(name);t.untitled=false;t.mtime=j.mtime||null;t.revision=j.revision;t.stamp=j.stamp;t.dirty=t.content!==submitted;state.dialog=null;state.msg='Saved as '+name;await refresh(state.path,false)}catch(e){state.msg='Save as failed: '+e.message;render()}}

async function renameItem(it){showRenameDialog(it)}
async function deleteItem(it){if(!confirm('Delete '+it.name+'?'))return;try{await api(ACTIONS.DELETE,{path:it.path});state.tabs=state.tabs.filter(t=>t.path!==it.path);state.selected=null;await refresh()}catch(e){state.msg=e.message;render()}}
async function duplicateItem(it){try{await api(ACTIONS.DUPLICATE,{path:it.path});await refresh()}catch(e){state.msg=e.message;render()}}
function selectItem(it,el){state.selected=it;state.msg=it.name;document.querySelectorAll('.row.selected').forEach(r=>r.classList.remove('selected'));if(el)el.classList.add('selected');renderStatusOnly();if(clickTimer){clearTimeout(clickTimer)};if(it.type==='file'){clickTimer=setTimeout(()=>{preview(it);clickTimer=null},180)}}
function lineNums(text){let n=(text.match(/\n/g)||[]).length+1;let out=[];for(let i=1;i<=n;i++)out.push(i);return out.join('\n')}
function highlight(text,lang){let s=esc(text||'');if(lang==='python'||lang==='shell'){s=s.replace(/(#.*)$/gm,'<span class="com">$1</span>');s=s.replace(/("[^"\n]*"|'[^'\n]*')/g,'<span class="str">$1</span>');s=s.replace(/\b(import|from|def|class|return|if|elif|else|for|while|try|except|with|as|in|is|not|and|or|print|True|False|None)\b/g,'<span class="kw">$1</span>');s=s.replace(/\b(\d+(?:\.\d+)?)\b/g,'<span class="num">$1</span>')}else if(lang==='json'){s=s.replace(/(&quot;[^&]*?&quot;)(\s*:)/g,'<span class="key">$1</span>$2').replace(/\b(true|false|null)\b/g,'<span class="kw">$1</span>')}else if(lang==='markdown'){s=s.replace(/^(#{1,6} .*)$/gm,'<span class="heading">$1</span>')}return s}
function renderTabContent(){let t=activeTab();if(!t)return `<div class='empty'>Select a file, or double-click to open it.<br><span class='hint'>Files open as tabs. Text/code files open in the editor.</span></div>`;let tkind=tabKind(t), tlang=tabLang(t), ticon=tabIcon(t);if(t.kind==='editor'){return `<div class='previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${t.dirty?"<span class='warn'>Unsaved ●</span>":"<span class='ok'>Saved</span>"}<button class='btn' onclick='saveActive()'>${t.untitled?'Save as':'Save'}</button>${t.untitled?'':`<button class='btn' onclick='showRenameDialog(activeTab())'>Rename</button>`}<button class='btn' onclick='closeTab(state.active)'>Close</button><span class='hint'>Ctrl+S saves · mode: ${esc(tlang)}</span></div><div class='editorwrap'><div class='gutter' id='gutter'>${lineNums(t.content)}</div><textarea id='editorbox' class='editor mode-${esc(tlang)}' spellcheck='false' oninput='draftInput(this)'>${esc(t.content)}</textarea></div>`}
let p=t.preview||{};let warn=p.warning?`<span class='warn'>${esc(p.warning)}</span>`:'';let bar=`<div class='previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${warn}<button class='btn' onclick='closeTab(state.active)'>Close</button></div>`;if(p.kind==='image')return `${bar}<div class='previewcontent'><img class='previewimg' src='data:${p.mime};base64,${p.data}'></div>`;if(p.kind==='csv')return `${bar}<div class='previewcontent'><table>${p.rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')}</table></div>`;if(p.kind==='text'||p.kind==='json')return `${bar}<div class='previewcontent'><pre class='code'>${highlight(p.text||'',tlang)}</pre></div>`;if(p.kind==='error')return `<div class='previewcontent danger'>${esc(p.message)}</div>`;return `${bar}<div class='previewcontent'><pre class='code'>${esc(JSON.stringify(p,null,2))}</pre></div>`}
function renderTabs(){if(!state.tabs.length)return `<div class='tabbar'><span class='hint'>No open files</span></div>`;return `<div class='tabbar'>${state.tabs.map(t=>`<div class='tab ${t.id===state.active?'active':''}' title='${esc(tabKind(t)+' · '+t.path)}' onclick='if(state.active!=="${t.id}"){state.active="${t.id}";render()}else{state.msg="Tab already active";renderStatusOnly()}'><span>${tabIcon(t)} ${esc(t.name)}</span>${t.dirty?'<span class="dot">●</span>':''}<span class='close' onclick='event.stopPropagation();closeTab("${t.id}")'>×</span></div>`).join('')}</div>`}
function renderMenu(){let m=state.menu;if(!m)return'';if(m.bg){return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${P.actions?`<button onclick='showNewFileDialog();state.menu=null'>New file…</button><button onclick='createFolder();state.menu=null'>New folder</button><div class='hr'></div>`:''}<button onclick='refresh();state.menu=null'>Refresh</button><button onclick='navigator.clipboard.writeText(state.path);state.msg="Copied current folder path";state.menu=null;render()'>Copy folder path</button></div>`}let it=m.it;let file=it.type==='file';return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${file?`<button onclick='preview(state.menu.it);state.menu=null'>Open preview tab</button><button onclick='editFile(state.menu.it);state.menu=null'>Open editor tab</button><button onclick='insert("content",state.menu.it);state.menu=null'>Insert full content into next cell</button><button onclick='insert("load",state.menu.it);state.menu=null'>Insert load-code snippet</button><button onclick='insert("path",state.menu.it);state.menu=null'>Insert Path(...) code</button>`:`<button onclick='openItem(state.menu.it);state.menu=null'>Open folder</button>`}<button onclick='navigator.clipboard.writeText(state.menu.it.path);state.msg="Copied path";state.menu=null;render()'>Copy path</button>${P.actions?`<div class='hr'></div><button onclick='showRenameDialog(state.menu.it);state.menu=null'>Rename</button><button onclick='duplicateItem(state.menu.it);state.menu=null'>Duplicate</button><button class='danger' onclick='deleteItem(state.menu.it);state.menu=null'>Delete</button>`:''}<div class='hr'></div><button onclick='openTab({kind:"preview",path:state.menu.it.path,name:"Properties",typeKind:"Properties",lang:"json",preview:{kind:"text",text:JSON.stringify(state.menu.it,null,2)}});state.menu=null'>Properties</button></div>`}
function renderDialog(){let d=state.dialog;if(!d)return'';if(d.type==='new'){let opts=Object.entries(TEMPLATES).map(([k,v])=>`<option value='${k}' ${d.kind===k?'selected':''}>${v[0]} ${v[1]}</option>`).join('');return `<div class='dialog' onclick='event.stopPropagation()'><h3>Create new file</h3><label>Name</label><input class='field' id='newname' value='${esc(d.name)}' oninput='state.dialog.name=this.value'><label>Kind</label><select class='select' onchange='let old=state.dialog.kind;state.dialog.kind=this.value;if(!state.dialog.name||state.dialog.name===defaultFor(old))state.dialog.name=uniqueNameFrom(defaultFor(this.value));render()'>${opts}</select><label><input type='checkbox' ${d.starter?'checked':''} onchange='state.dialog.starter=this.checked'> Add starter template</label><label><input type='checkbox' ${d.open?'checked':''} onchange='state.dialog.open=this.checked'> Open after create</label><div class='hint'>Default is an empty file. Enable starter template only if you want boilerplate.</div><div class='dialogrow'><button class='btn' onclick='closeDialog()'>Cancel</button><button class='btn' onclick='createFromDialog()'>Create</button></div></div>`}
if(d.type==='rename'){return `<div class='dialog' onclick='event.stopPropagation()'><h3>Rename</h3><label>New name</label><input class='field' id='renamename' value='${esc(d.name)}' oninput='state.dialog.name=this.value'><div class='dialogrow'><button class='btn' onclick='closeDialog()'>Cancel</button><button class='btn' onclick='renameFromDialog()'>Rename</button></div></div>`}
if(d.type==='saveas'){return `<div class='dialog' onclick='event.stopPropagation()'><h3>Save untitled file</h3><label>File name</label><input class='field' id='renamename' value='${esc(d.name)}' oninput='state.dialog.name=this.value'><div class='hint'>Saved inside the current Workdeck folder.</div><div class='dialogrow'><button class='btn' onclick='closeDialog()'>Cancel</button><button class='btn' onclick='saveAsFromDialog()'>Save</button></div></div>`}return''}
function renderStatusOnly(){let s=$('.status-left');let t=activeTab();if(s)s.textContent=((t&&t.dirty)?'Unsaved changes · ':'')+state.msg}
function rowHtml(it){let sel=state.selected&&state.selected.path===it.path?'selected':'';return `<div class='row ${sel}' data-path='${esc(it.path)}'><div class='iconcell'>${icon(it)}</div><div class='name'>${esc(it.name)}</div><div>${fmt(it.size)}</div><div class='muted'>${it.mtime?new Date(it.mtime*1000).toLocaleString():''}</div><div class='kind'>${esc(kind(it))}</div></div>`}
function itemByPath(path){return state.items.find(it=>it.path===path)}
function bindRows(){document.querySelectorAll('.row[data-path]').forEach(row=>{row.onclick=(ev)=>{let it=itemByPath(row.dataset.path);if(it)selectItem(it,row)};row.ondblclick=(ev)=>{ev.preventDefault();let it=itemByPath(row.dataset.path);if(it)openItem(it)};row.oncontextmenu=(ev)=>{let it=itemByPath(row.dataset.path);if(it)showMenu(ev,it)}});let fl=document.querySelector('.filelist');if(fl){fl.oncontextmenu=(ev)=>{if(!ev.target.closest('.row'))showBackgroundMenu(ev)}}}

function breadcrumbHtml(){let parts=pathPartsForBreadcrumb(state.path);return parts.map((p,i)=>`<span class='bcseg' title='${esc(p.path)}'>${esc(p.label)}</span>${i<parts.length-1?'<span class="bcsep">›</span>':''}`).join('')}
function render(){let filtered=state.items.filter(it=>!state.filter||it.name.toLowerCase().includes(state.filter.toLowerCase())||kind(it).toLowerCase().includes(state.filter.toLowerCase()));let badge=`<span class='badge safe' title='Workdeck UI access is limited to the selected workspace root. This is not an operating-system sandbox.'>ROOT-SCOPED</span>`;document.getElementById('app').innerHTML=`<div class='window density-${esc(state.density)}' data-workdeck-shell='desktop' data-workdeck-style='${esc(state.style)}' data-workdeck-appearance='${esc(state.appearance)}' data-workdeck-density='${esc(state.density)}' onclick='if(state.menu){event.stopPropagation();closeMenuOnly()}else if(state.designMenu){state.designMenu=false;render()}'>
<div class='titlebar'><span class='title'>Workdeck</span>${badge}<span class='crumb'>v${P.version} · cwd root</span></div><div class='toolbar'><button class='btn' onclick='goBack()' ${state.hidx>0?'':'disabled'}>←</button><button class='btn' onclick='goForward()' ${state.hidx<state.history.length-1?'':'disabled'}>→</button><button class='btn' onclick='goUp()' ${canGoUp()?'':'disabled'}>↑</button><button class='btn' onclick='refresh()'>⟳</button>${P.actions?`<button class='btn' onclick='showNewFileDialog()'>+ File</button><button class='btn' onclick='createFolder()'>+ Folder</button><button class='btn' onclick='showTrash()'>Trash</button>`:''}<div class='pathbar' title='Workspace root: ${esc(P.safeRoot)}\nCalled as: ${esc(P.rootInput)}\nStandalone base: ${esc(P.launchRoot||"not recorded")}\nPython cwd: ${esc(P.pythonCwd)}'>${breadcrumbHtml()}<span class='rootmeta'>called: ${esc(P.rootInput)}</span></div>${renderDesignPicker()}<input class='search' placeholder='Search name or kind' value='${esc(state.filter)}' oninput='pd134FilterInput(this)'></div>
<div class='body compact-body'><div class='sidebar rail'><button class='railbtn active' title='Workspace root: ${esc(P.safeRoot)} | called as ${esc(P.rootInput)}'>📍</button><button class='railbtn' title='Sandboxed to selected folder'>🛡</button><button class='railbtn' title='Actions: ${P.actions?'enabled':'static'}'>⚙</button><button class='railbtn' title='Open tabs: ${state.tabs.length}'>▣</button><button class='railbtn' title='Workdeck v${P.version}'>ℹ</button><div class='railfly'><b>Sandbox root</b><br>${esc(P.safeRoot)}<br><br><b>Called as</b><br>${esc(P.rootInput)}<br><br><b>Standalone base</b><br>${esc(P.launchRoot||'not recorded')}<br><br><b>Python cwd</b><br>${esc(P.pythonCwd)}<br><br><b>Base used</b><br>${esc(P.baseUsed||'')}<br><br><b>Literal root</b><br>${esc(P.literalRoot||'')}<br><br><b>Project root</b><br>${esc(P.projectRoot||'not found')}<br><br><b>Root strategy</b><br>${esc(P.rootStrategy||'cwd-only')}<br>${esc(P.rootReason||'')}<br><br>Scope: selected folder + subfolders<br>Actions: ${P.actions?'enabled':'static'}<br>Open tabs: ${state.tabs.length}<br>v${P.version}<br><span class='hint'>F2 rename · Ctrl+S save · Enter open</span></div></div><div class='content'><div class='browser'><div class='filehead'><div></div><div>Name</div><div>Size</div><div>Modified</div><div>Kind</div></div><div class='filelist'>${filtered.map(rowHtml).join('')||'<div class="empty">No items</div>'}</div></div><div class='preview'>${renderTabs()}<div class='tabbody'>${renderTabContent()}</div></div></div></div><div class='status'><span class='status-left'>${esc(state.msg)}</span><span>${filtered.length} items</span></div><div id='menu-layer'></div>${renderDialog()}</div>`;bindRows();drawMenuOverlay();setTimeout(()=>{let n=$('#newname')||$('#renamename');if(n){n.focus();n.select()}},10)}
window.addEventListener('keydown',e=>{let tag=(e.target&&e.target.tagName?e.target.tagName.toLowerCase():'');let editingTarget=tag==='textarea'||tag==='input'||tag==='select'||(e.target&&e.target.isContentEditable);if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();saveActive()}else if(!editingTarget&&e.key==='F2'&&state.selected){e.preventDefault();showRenameDialog(state.selected)}else if(!editingTarget&&e.key==='Enter'&&state.selected&&!state.dialog){e.preventDefault();openItem(state.selected)}else if(e.key==='Escape'&&(state.dialog||state.menu)){state.dialog=null;state.menu=null;render()}else if(e.key==='Escape'){try{window.frameElement&&window.frameElement.blur(); window.parent&&window.parent.document&&window.parent.document.body.focus()}catch(_e){}}});
// ---- v1.6 viewer, zoom, splitter, and interface polish overrides ----
function tabZoom(t){return t.zoom||1}
function zoomPct(t){return Math.round(tabZoom(t)*100)+'%'}
function setZoom(value){let t=activeTab();if(!t)return;t.fit=false;t.zoom=Math.max(.25,Math.min(6,value));state.msg='Zoom '+zoomPct(t);render()}
function zoomBy(delta){let t=activeTab();if(!t)return;setZoom(tabZoom(t)+delta)}
function zoomReset(){let t=activeTab();if(!t)return;t.fit=false;t.zoom=1;state.msg='Actual size';render()}
function fitActive(){let t=activeTab();if(!t)return;t.fit=true;t.zoom=1;state.msg='Fit view';render()}
function fitWidthActive(){let t=activeTab();if(!t)return;t.fit='width';t.zoom=1;state.msg='Fit width';render()}
function togglePan(){let t=activeTab();if(!t)return;t.pan=!t.pan;state.msg=t.pan?'Pan mode on':'Pan mode off';render()}
function viewerControls(t,kind){if(!t)return'';let plus=`<button class='btn' onclick='zoomBy(.1)' title='Zoom in'>+</button>`;let minus=`<button class='btn' onclick='zoomBy(-.1)' title='Zoom out'>−</button>`;let reset=`<button class='btn' onclick='zoomReset()' title='Actual size'>100%</button>`;let fit=`<button class='btn' onclick='fitActive()' title='Fit view'>Fit</button>`;let fitw=`<button class='btn' onclick='fitWidthActive()' title='Fit width'>Fit width</button>`;let pan=`<button class='btn' onclick='togglePan()' title='Drag to pan'>${t.pan?'✋ On':'✋ Pan'}</button>`;let label=`<span class='zoomlabel'>${zoomPct(t)}</span>`;if(['image','pdf','csv','text','json','editor'].includes(kind))return `<span class='viewercontrols'>${minus}${label}${plus}${reset}${(kind==='image'||kind==='pdf'||kind==='csv')?fitw+fit:''}${(kind==='image'||kind==='pdf')?pan:''}</span>`;return''}
// v1.9 openTab already handles zoom defaults and one-file-one-tab identity.
renderTabContent=function(){let t=activeTab();if(!t)return `<div class='empty'>Select a file, or double-click to open it.<br><span class='hint'>Files open as tabs. Text/code files open in the editor.</span></div>`;let tkind=tabKind(t), tlang=tabLang(t), ticon=tabIcon(t);let z=tabZoom(t);if(t.kind==='editor'){return `<div class='previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${t.dirty?"<span class='warn'>Unsaved ●</span>":"<span class='ok'>Saved</span>"}<button class='btn' onclick='saveActive()'>${t.untitled?'Save as':'Save'}</button>${t.untitled?'':`<button class='btn' onclick='showRenameDialog(activeTab())'>Rename</button>`}<button class='btn' onclick='closeTab(state.active)'>Close</button><span class='hint'>Ctrl+S saves · mode: ${esc(tlang)}</span>${viewerControls(t,'editor')}</div><div class='editorwrap'><div class='gutter' id='gutter' style='font-size:${13*z}px;line-height:1.45'>${lineNums(t.content)}</div><textarea id='editorbox' class='editor mode-${esc(tlang)}' spellcheck='false' style='font-size:${13*z}px;line-height:1.45' oninput='draftInput(this)'>${esc(t.content)}</textarea></div>`}
let p=t.preview||{};let warn=p.warning?`<span class='warn'>${esc(p.warning)}</span>`:'';let bar=(kind)=>`<div class='previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${warn}<button class='btn' onclick='closeTab(state.active)'>Close</button>${viewerControls(t,kind)}</div>`;if(p.kind==='image'){let style=t.fit?`max-width:100%;width:auto;height:auto;transform:none`:`width:${Math.round(100*z)}%;max-width:none;max-height:none`;return `${bar('image')}<div class='previewcontent imagebox panviewer' title='Drag to scroll when zoomed' onmousedown='startPan(event)' onwheel='wheelPan(event)'><img class='previewimg zoomed' style='${style}' src='data:${p.mime};base64,${p.data}'>${t.pan?'<div class="panhint">drag to pan · Shift+wheel moves sideways</div>':''}</div>`}
if(p.kind==='pdf'){let w=t.fit?100:Math.round(100*z), h=t.fit?700:Math.round(700*z);return `${bar('pdf')}<div class='previewcontent pdfbox panviewer' title='Drag empty viewer area or use scrollbars to move' onmousedown='startPan(event)' onwheel='wheelPan(event)'><iframe class='pdfembed' style='width:${w}%;height:${h}px' src='data:application/pdf;base64,${p.data}'></iframe>${t.pan?'<div class="panhint">drag to pan · Shift+wheel moves sideways</div>':''}</div>`}
if(p.kind==='csv'){let fs=Math.round(13*z);return `${bar('csv')}<div class='previewcontent tablewrap panviewer' onwheel='wheelPan(event)' style='font-size:${fs}px'><table>${p.rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')}</table></div>`}
if(p.kind==='text'||p.kind==='json'){let fs=Math.round(13*z);return `${bar(p.kind)}<div class='previewcontent panviewer' onwheel='wheelPan(event)'><pre class='code' style='font-size:${fs}px'>${highlight(p.text||'',tlang)}</pre></div>`}
if(p.kind==='error')return `<div class='previewcontent danger'>${esc(p.message)}</div>`;return `${bar('metadata')}<div class='previewcontent'><pre class='code'>${esc(JSON.stringify(p,null,2))}</pre></div>`}
renderTabs=function(){if(!state.tabs.length)return `<div class='tabbar'><span class='hint'>No open files</span></div>`;return `<div class='tabbar'>${state.tabs.map(t=>{let z=(t.zoom&&t.zoom!==1&&['image','pdf','csv'].includes(tabLang(t)))?' · '+zoomPct(t):'';return `<div class='tab ${t.id===state.active?'active':''}' title='${esc(tabKind(t)+' · '+t.path)}' onclick='if(state.active!=="${t.id}"){state.active="${t.id}";render()}else{state.msg="Tab already active";renderStatusOnly()}'><span>${tabIcon(t)} ${esc(t.name)}${z}</span>${t.dirty?'<span class="dot">●</span>':''}<span class='close' onclick='event.stopPropagation();closeTab("${t.id}")'>×</span></div>`}).join('')}</div>`}
const oldRender_v16=render;
render=function(){oldRender_v16();applySplitter()}
function applySplitter(){let content=document.querySelector('.content');if(!content)return;let browser=content.querySelector('.browser');let preview=content.querySelector('.preview');if(!browser||!preview)return;let splitter=content.querySelector('.splitter');if(!splitter){splitter=document.createElement('div');splitter.className='splitter';content.insertBefore(splitter,preview);splitter.addEventListener('mousedown',startResize);splitter.addEventListener('touchstart',startResize,{passive:false});splitter.addEventListener('dblclick',()=>{let r=content.getBoundingClientRect();state.leftWidth=Math.max(320,Math.round((r.width-9)*0.42));applySplitter();state.msg='Pane split reset';renderStatusOnly()})}let r=content.getBoundingClientRect();let maxLeft=Math.max(280,Math.round(r.width-330));state.leftWidth=Math.max(240,Math.min(maxLeft,state.leftWidth||Math.round((r.width-9)*0.42)||520));content.style.gridTemplateColumns=`minmax(220px,${state.leftWidth}px) 9px minmax(260px,1fr)`;content.style.position='relative'}
function startResize(ev){ev.preventDefault();ev.stopPropagation();let e=ev.touches?ev.touches[0]:ev;let content=document.querySelector('.content');let splitter=document.querySelector('.splitter');if(!content)return;let rect=content.getBoundingClientRect();let startX=e.clientX;let startW=state.leftWidth||Math.round((rect.width-9)*0.42);let overlay=document.createElement('div');overlay.className='resize-overlay';document.body.appendChild(overlay);document.body.style.cursor='col-resize';document.querySelector('.window')?.classList.add('resizing');splitter?.classList.add('dragging');state.resizing=true;function clientX(evt){return evt.touches?evt.touches[0].clientX:evt.clientX}function move(evt){if(!state.resizing)return;evt.preventDefault();let maxLeft=Math.max(280,Math.round(rect.width-330));state.leftWidth=Math.max(240,Math.min(maxLeft,startW+(clientX(evt)-startX)));applySplitter()}function up(evt){state.resizing=false;document.body.style.cursor='';document.querySelector('.window')?.classList.remove('resizing');splitter?.classList.remove('dragging');overlay.remove();document.removeEventListener('mousemove',move,true);document.removeEventListener('mouseup',up,true);document.removeEventListener('touchmove',move,true);document.removeEventListener('touchend',up,true);state.msg='Pane width: '+state.leftWidth+'px';renderStatusOnly()}document.addEventListener('mousemove',move,true);document.addEventListener('mouseup',up,true);document.addEventListener('touchmove',move,{capture:true,passive:false});document.addEventListener('touchend',up,true)}

function startPan(ev){let t=activeTab();if(!t)return;if(ev.button!==0)return;let box=ev.currentTarget;ev.preventDefault();box.classList.add('panning');let sx=ev.clientX, sy=ev.clientY, sl=box.scrollLeft, st=box.scrollTop;function move(e){box.scrollLeft=sl-(e.clientX-sx);box.scrollTop=st-(e.clientY-sy)}function up(){box.classList.remove('panning');document.removeEventListener('mousemove',move);document.removeEventListener('mouseup',up)}document.addEventListener('mousemove',move);document.addEventListener('mouseup',up)}
function wheelPan(ev){if(ev.shiftKey){ev.currentTarget.scrollLeft+=ev.deltaY;ev.preventDefault()}}

// ---- v1.7 mini-IDE: breadcrumbs, find, properties, log viewer ----
function pathPartsForBreadcrumb(path){let root=normPath(P.safeRoot);let p=normPath(path);let parts=[];let rel=p===root?'':p.slice(root.length).replace(/^\//,'');parts.push({label:'Root',path:root,root:true});if(rel){let acc=root;rel.split('/').filter(Boolean).forEach(seg=>{acc=acc.replace(/\/$/,'')+'/'+seg;parts.push({label:seg,path:acc})})}return parts}
function breadcrumbHtml(){return `<div class='breadcrumbs'>${pathPartsForBreadcrumb(state.path).map((c,i)=>`${i?'<span class="crumbsep">›</span>':''}<button class='crumbbtn ${c.root?'crumbroot':''}' title='${esc(c.path)}' data-crumb='${esc(c.path)}'>${esc(c.label)}</button>`).join('')}</div>`}
function bindCrumbs(){document.querySelectorAll('[data-crumb]').forEach(b=>{b.onclick=()=>refresh(b.dataset.crumb,true)})}
function enhanceV17(){let pb=document.querySelector('.pathbar');if(pb){pb.classList.add('breadcrumbbar');pb.innerHTML=breadcrumbHtml();bindCrumbs()} }
function propertiesRows(obj){let rows=[['Name',obj.name],['Kind',obj.type],['Path',obj.path],['Parent',obj.parent],['Extension',obj.extension||'—'],['Size',fmt(obj.size)],['Modified',obj.modified?new Date(obj.modified*1000).toLocaleString():''],['Created/ctime',obj.created?new Date(obj.created*1000).toLocaleString():''],['Permissions',obj.permissions],['Owner',obj.owner],['Group',obj.group],['MIME',obj.mime||''],['Lines',obj.line_count??'—'],['Symlink',obj.is_symlink?'yes':'no'],['Resolved path',obj.resolved]];return `<div class='props'><h3>Properties</h3><div class='propgrid'>${rows.map(r=>`<div>${esc(r[0])}</div><div>${esc(r[1])}</div>`).join('')}</div></div>`}
async function showProperties(it){try{let j=P.actions?await api(ACTIONS.PROPERTIES,{path:it.path}):{name:it.name,path:it.path,type:it.type,size:it.size,modified:it.mtime,extension:ext(it.name),parent:parentOf(it.path),permissions:'',owner:'',group:'',mime:'',line_count:'',is_symlink:false,resolved:it.path};openTab({kind:'properties',path:it.path+'#properties',name:'Properties: '+it.name,typeKind:'Properties',lang:'text',properties:j,dirty:false});state.msg='Properties: '+it.name}catch(e){state.msg='Properties failed: '+e.message;render()}}
function toggleFind(){let t=activeTab();if(!t)return;t.findOpen=!t.findOpen;t.findQuery=t.findQuery||'';t.findIndex=0;render();setTimeout(()=>{let f=document.getElementById('findbox');if(f){f.focus();f.select()}},50)}
function setFind(q){let t=activeTab();if(!t)return;t.findQuery=q;t.findIndex=0;render()}
function findNext(dir=1){let t=activeTab();if(!t||!t.findQuery)return;let text=t.kind==='editor'?t.content:((t.preview&&t.preview.text)||'');let rx=new RegExp(escapeReg(t.findQuery),'gi');let hits=[...text.matchAll(rx)];if(!hits.length){state.msg='No matches';renderStatusOnly();return}t.findIndex=((t.findIndex||0)+dir+hits.length)%hits.length;state.msg=(t.findIndex+1)+' / '+hits.length;renderStatusOnly();render()}
function escapeReg(s){return String(s).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}
function markFind(text,t){let q=t&&t.findQuery;if(!q)return esc(text);let rx=new RegExp(escapeReg(q),'gi');let idx=0;return esc(text).replace(rx,m=>`<span class='findhit ${idx++===(t.findIndex||0)?'active':''}'>${m}</span>`)}
function logHighlight(text,t){let html=markFind(text,t);return html.split('\n').map(line=>{let l=line.toLowerCase();let cls=l.includes('traceback')?'log-trace':(l.includes('error')||l.includes('failed')||l.includes('exception'))?'log-err':(l.includes('warn'))?'log-warn':(l.includes('done')||l.includes('success'))?'log-ok':'';return `<span class='logline ${cls}'>${line}</span>`}).join('\n')}
function findBar(t){if(!t||!t.findOpen)return'';return `<div class='findbar'><b>Find</b><input id='findbox' value='${esc(t.findQuery||'')}' oninput='setFind(this.value)' onkeydown='if(event.key==="Enter"){event.preventDefault();findNext(event.shiftKey?-1:1)}'><button class='btn' onclick='findNext(-1)'>Prev</button><button class='btn' onclick='findNext(1)'>Next</button><button class='btn' onclick='toggleFind()'>Close</button></div>`}
const oldRenderMenu_v17=renderMenu;
renderMenu=function(){let m=state.menu;if(!m)return'';if(m.bg){return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${P.actions?`<button onclick='showNewFileDialog();state.menu=null'>New file…</button><button onclick='createFolder();state.menu=null'>New folder</button><div class='hr'></div>`:''}<button onclick='refresh();state.menu=null'>Refresh</button><button onclick='navigator.clipboard.writeText(state.path);state.msg="Copied current folder path";state.menu=null;render()'>Copy folder path</button></div>`}let it=m.it;let file=it.type==='file';return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${file?`<button onclick='preview(state.menu.it);state.menu=null'>Open preview tab</button><button onclick='editFile(state.menu.it);state.menu=null'>Open editor tab</button><button onclick='insert("content",state.menu.it);state.menu=null'>Insert full content into next cell</button><button onclick='insert("load",state.menu.it);state.menu=null'>Insert load-code snippet</button><button onclick='insert("path",state.menu.it);state.menu=null'>Insert Path(...) code</button>`:`<button onclick='openItem(state.menu.it);state.menu=null'>Open folder</button>`}<button onclick='navigator.clipboard.writeText(state.menu.it.path);state.msg="Copied path";state.menu=null;render()'>Copy path</button>${P.actions?`<div class='hr'></div><button onclick='showRenameDialog(state.menu.it);state.menu=null'>Rename</button><button onclick='duplicateItem(state.menu.it);state.menu=null'>Duplicate</button><button class='danger' onclick='deleteItem(state.menu.it);state.menu=null'>Delete</button>`:''}<div class='hr'></div><button onclick='showProperties(state.menu.it);state.menu=null'>Properties</button></div>`}
const oldRenderTabContent_v17=renderTabContent;
renderTabContent=function(){let t=activeTab();if(t&&t.kind==='properties'){return `<div class='previewbar'><b>ℹ️ ${esc(t.name)}</b><span class='typebadge'>Properties</span><button class='btn' onclick='closeTab(state.active)'>Close</button></div>${propertiesRows(t.properties||{})}`}
if(t&&t.kind==='editor'){let z=tabZoom(t), tkind=tabKind(t), tlang=tabLang(t), ticon=tabIcon(t);return `<div class='previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${t.dirty?"<span class='warn'>Unsaved ●</span>":"<span class='ok'>Saved</span>"}<button class='btn' onclick='saveActive()'>${t.untitled?'Save as':'Save'}</button>${t.untitled?'':`<button class='btn' onclick='showRenameDialog(activeTab())'>Rename</button>`}<button class='btn' onclick='toggleFind()'>Find</button><button class='btn' onclick='closeTab(state.active)'>Close</button><span class='hint'>Ctrl+S saves · Ctrl+F find · mode: ${esc(tlang)}</span>${viewerControls(t,'editor')}</div>${findBar(t)}<div class='editorwrap'><div class='gutter' id='gutter' style='font-size:${13*z}px;line-height:1.45'>${lineNums(t.content)}</div><textarea id='editorbox' class='editor mode-${esc(tlang)}' spellcheck='false' style='font-size:${13*z}px;line-height:1.45' oninput='draftInput(this)'>${esc(t.content)}</textarea></div>`}
let p=t&&t.preview?t.preview:null; if(t&&p&&(p.kind==='text'||p.kind==='json')){let z=tabZoom(t), tlang=tabLang(t), tkind=tabKind(t), ticon=tabIcon(t), warn=p.warning?`<span class='warn'>${esc(p.warning)}</span>`:'';let isLog=/\.(log|out|err)$/i.test(t.name);let body=isLog?logHighlight(p.text||'',t):markFind(p.text||'',t);return `<div class='previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${warn}<button class='btn' onclick='toggleFind()'>Find</button><button class='btn' onclick='closeTab(state.active)'>Close</button>${viewerControls(t,p.kind)}</div>${findBar(t)}<div class='previewcontent panviewer' onwheel='wheelPan(event)'><pre class='code' style='font-size:${Math.round(13*z)}px'>${body}</pre></div>`}
return oldRenderTabContent_v17()}
window.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){let t=activeTab();if(t&&(t.kind==='editor'||(t.preview&&(t.preview.kind==='text'||t.preview.kind==='json')))){e.preventDefault();toggleFind()}}});
const oldRender_v17=render;
render=function(){oldRender_v17();enhanceV17()}

// ---- v1.7.2 layout cleanup: compact controls and natural scrolling ----
viewerControls=function(t,kind){if(!t)return'';let minus=`<button class='btn' onclick='zoomBy(-.1)' title='Zoom out'>−</button>`;let plus=`<button class='btn' onclick='zoomBy(.1)' title='Zoom in'>+</button>`;let reset=`<button class='btn' onclick='zoomReset()' title='Actual size'>100%</button>`;let fitw=`<button class='btn' onclick='fitWidthActive()' title='Fit width'>Fit width</button>`;let fit=`<button class='btn' onclick='fitActive()' title='Fit view'>Fit</button>`;let drag='';let label=`<span class='zoomlabel'>${zoomPct(t)}</span>`;if(['image','pdf','csv','text','json','editor'].includes(kind))return `<span class='viewercontrols'>${minus}${label}${plus}${reset}${(kind==='image'||kind==='pdf'||kind==='csv')?fitw+fit:''}</span>`;return''};
function compactBar(t,kind,warn=''){let tkind=tabKind(t), ticon=tabIcon(t);return `<div class='previewbar compact-previewbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${warn}<button class='btn' onclick='closeTab(state.active)'>Close</button>${viewerControls(t,kind)}</div>`}
const oldRenderTabContent_v171 = renderTabContent;
renderTabContent=function(){let t=activeTab();if(!t)return oldRenderTabContent_v171();if(t.kind==='properties')return oldRenderTabContent_v171();if(t.kind==='editor')return oldRenderTabContent_v171();let p=t.preview||{};let z=tabZoom(t), tkind=tabKind(t), tlang=tabLang(t), warn=p.warning?`<span class='warn'>${esc(p.warning)}</span>`:'';if(p.kind==='image'){let style=t.fit?`max-width:100%;width:auto;height:auto;transform:none`:`width:${Math.round(100*z)}%;max-width:none;max-height:none`;return `${compactBar(t,'image',warn)}<div class='previewcontent imagebox panviewer' title='Drag to scroll when zoomed' onmousedown='startPan(event)' onwheel='wheelPan(event)'><img class='previewimg zoomed' style='${style}' src='data:${p.mime};base64,${p.data}'></div>`}
if(p.kind==='pdf'){let w=t.fit?100:Math.round(100*z), h=t.fit?720:Math.round(720*z);return `${compactBar(t,'pdf',warn)}<div class='previewcontent pdfbox panviewer' title='Drag empty viewer area or use scrollbars to move' onmousedown='startPan(event)' onwheel='wheelPan(event)'><iframe class='pdfembed' style='width:${w}%;height:${h}px' src='data:application/pdf;base64,${p.data}'></iframe></div>`}
if(p.kind==='csv'){let fs=Math.round(13*z);return `${compactBar(t,'csv',warn)}<div class='previewcontent tablewrap panviewer' onwheel='wheelPan(event)' style='font-size:${fs}px'><table>${p.rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')}</table></div>`}
if(p.kind==='text'||p.kind==='json'){return oldRenderTabContent_v171()}return oldRenderTabContent_v171()};

// ---- v1.7.2 interaction cleanup ----
const oldRenderTabs_v172 = renderTabs;
renderTabs=function(){
  if(!state.tabs.length)return `<div class='tabbar'><span class='hint'>No open files</span></div>`;
  return `<div class='tabbar'>${state.tabs.map(t=>{let z=(t.zoom&&t.zoom!==1&&['image','pdf','csv'].includes(tabLang(t)))?' · '+zoomPct(t):'';return `<div class='tab ${t.id===state.active?'active':''}' title='${esc(tabKind(t)+' · '+t.path)}' onclick='if(state.active!=="${t.id}"){state.active="${t.id}";render()}else{state.msg="Active tab: ${esc(t.name)}";renderStatusOnly()}'><span>${tabIcon(t)} ${esc(t.name)}${z}</span>${t.dirty?'<span class="dot">●</span>':''}<span class='close' onclick='event.stopPropagation();closeTab("${t.id}")'>×</span></div>`}).join('')}</div>`
};
const oldRenderTabContent_v172 = renderTabContent;
renderTabContent=function(){
  let t=activeTab();
  if(t&&t.kind==='editor'){
    let z=tabZoom(t), tkind=tabKind(t), tlang=tabLang(t), ticon=tabIcon(t);
    return `<div class='previewbar compact-previewbar editorbar'><b>${ticon} ${esc(t.name)}</b><span class='typebadge'>${esc(tkind)}</span>${t.dirty?"<span class='warn'>Unsaved ●</span>":"<span class='ok'>Saved</span>"}<button class='btn' onclick='toggleFind()'>Find</button><button class='btn' onclick='saveActive()'>${t.untitled?'Save as':'Save'}</button>${t.untitled?'':`<button class='btn' onclick='showRenameDialog(activeTab())'>Rename</button>`}<button class='btn' onclick='closeTab(state.active)'>Close</button><span class='hint'>Ctrl+S · Ctrl+F · ${esc(tlang)}</span>${viewerControls(t,'editor')}</div>${findBar(t)}<div class='editorwrap'><div class='gutter' id='gutter' style='font-size:${13*z}px;line-height:1.5'>${lineNums(t.content)}</div><textarea id='editorbox' class='editor mode-${esc(tlang)}' spellcheck='false' style='font-size:${13*z}px;line-height:1.5' oninput='draftInput(this)'>${esc(t.content)}</textarea></div>`
  }
  return oldRenderTabContent_v172();
};



// ---- v1.8.3: no right-pane refresh after create/folder actions + stronger scrolling ----
function filteredItems(){return state.items.filter(it=>!state.filter||it.name.toLowerCase().includes(state.filter.toLowerCase())||kind(it).toLowerCase().includes(state.filter.toLowerCase()))}
function updateFileListOnly(){
  const anchor=globalThis.workdeckFiles?.beforeList();
  let filtered=filteredItems();
  let fl=document.querySelector('.filelist');
  if(fl){fl.innerHTML=filtered.map(rowHtml).join('')||'<div class="empty">No items</div>'; bindRows();}
  let c=document.querySelector('.status span:last-child'); if(c)c.textContent=filtered.length+' items';
  let s=document.querySelector('.status-left'); if(s)s.textContent=state.msg;
  let pb=document.querySelector('.pathbar'); if(pb){pb.innerHTML=breadcrumbHtml(); bindCrumbs();}
  globalThis.workdeckFiles?.afterList(anchor);
}
async function refreshListOnly(path=state.path){
  if(globalThis.workdeckFiles && path===state.path)return globalThis.workdeckFiles.poll(true);
  try{
    let j=await api(ACTIONS.LIST,{path});
    if(state.path!==j.path)return;state.pageInfo=j;state.offset=j.offset||0;state.items=j.items||[];publishCurrentPath();
    updateFileListOnly();
  }catch(e){state.msg=e.message;renderStatusOnly()}
}
createFromDialog=async function(){
  let d=state.dialog;if(!d||d.type!=='new')return;
  let name=(d.name||'').trim();
  if(!name){state.msg='Name is required';renderStatusOnly();return}
  let content=d.starter?starterFor(d.kind):'';
  state.dialog=null; closeMenuOnly(); state.msg='Creating '+name+'…'; renderStatusOnly();
  try{
    let j=await api(ACTIONS.TOUCH,{path:state.path+'/'+name,content});
    await refreshListOnly(state.path);
    let it={path:j.path,name:name,type:'file',kind:typeInfo(name,'file')[1],lang:langOfName(name),size:(content||'').length,mtime:Date.now()/1000};
    state.selected=it; state.msg='Created '+name; updateFileListOnly();
    if(d.open&&isEditableName(name)) await editFile(it);
  }catch(e){state.msg='Create failed: '+e.message;renderStatusOnly()}
}
createFolder=async function(){
  let name=uniqueNameFrom('New Folder');
  state.msg='Creating '+name+'…';renderStatusOnly();
  try{
    await api(ACTIONS.MKDIR,{path:state.path+'/'+name});
    await refreshListOnly(state.path);
    state.msg='Created folder '+name;renderStatusOnly();
  }catch(e){state.msg='Create folder failed: '+e.message;renderStatusOnly()}
}
// final viewer renderer: PDF wrapper gets real outer scrollbars when zoomed, while list keeps independent scrolling.
const renderTabContent_before_v183 = renderTabContent;
renderTabContent=function(){
  let t=activeTab();
  if(!t)return renderTabContent_before_v183();
  if(t.kind==='editor'||t.kind==='properties')return renderTabContent_before_v183();
  let p=t.preview||{};let warn=p.warning?`<span class='warn'>${esc(p.warning)}</span>`:'';let z=tabZoom(t);
  if(p.kind==='pdf'){
    let w=t.fit?100:Math.round(100*z), h=t.fit?720:Math.round(720*z);
    return `${compactBar(t,'pdf',warn)}<div class='previewcontent pdfbox panviewer' tabindex='0' title='Use the bottom scrollbar for left/right movement. Shift+wheel also scrolls sideways.' onmousedown='startPan(event)' onwheel='wheelPan(event)'><div class='pdfwrap' style='width:${w}%;height:${h}px;min-width:${w}%;'><iframe class='pdfembed' style='width:100%;height:100%;' src='data:application/pdf;base64,${p.data}'></iframe></div></div>`;
  }
  if(p.kind==='image'){
    let style=t.fit?`max-width:100%;width:auto;height:auto;transform:none`:`width:${Math.round(100*z)}%;max-width:none;max-height:none`;
    return `${compactBar(t,'image',warn)}<div class='previewcontent imagebox panviewer' tabindex='0' title='Use scrollbars or drag to move when zoomed.' onmousedown='startPan(event)' onwheel='wheelPan(event)'><img class='previewimg zoomed' style='${style}' src='data:${p.mime};base64,${p.data}'></div>`;
  }
  return renderTabContent_before_v183();
}
// Better drag-scroll: ignore actual form controls/editors; allow dragging a viewer background without switching modes.
startPan=function(ev){
  if(ev.button!==0)return;
  let target=ev.target;
  if(target && ['TEXTAREA','INPUT','SELECT','BUTTON'].includes(target.tagName))return;
  let box=ev.currentTarget;
  ev.preventDefault();
  box.classList.add('panning');
  let sx=ev.clientX, sy=ev.clientY, sl=box.scrollLeft, st=box.scrollTop;
  function move(e){box.scrollLeft=sl-(e.clientX-sx);box.scrollTop=st-(e.clientY-sy)}
  function up(){box.classList.remove('panning');document.removeEventListener('mousemove',move,true);document.removeEventListener('mouseup',up,true)}
  document.addEventListener('mousemove',move,true);document.addEventListener('mouseup',up,true)
}


// ---- v1.9.2 smart insert rules: context-aware notebook insertion ----
const DIRECT_CODE_EXTS = new Set(['.py']);
const DIRECT_EXEC_EXTS = new Set(['.sh','.slurm','.sbatch']);
const DIRECT_STRING_EXTS = new Set(['.md','.txt','.json','.yaml','.yml','.toml','.ini','.cfg','.conf','.rst','.tex']);
const LOADER_ONLY_EXTS = new Set(['.csv','.tsv','.pdf','.png','.jpg','.jpeg','.gif','.webp','.tiff','.tif','.ipynb','.parquet','.h5','.hdf5','.nc','.netcdf','.zarr','.npy','.npz','.pkl','.pickle','.pt','.pth','.zip','.tar','.gz','.bz2','.xz','.7z']);
function insertPolicy(it){let e=ext(it.name).toLowerCase();if(DIRECT_CODE_EXTS.has(e))return 'code';if(DIRECT_EXEC_EXTS.has(e))return 'executable';if(DIRECT_STRING_EXTS.has(e))return 'string';return 'blocked'}
function insertContentLabel(it){let e=ext(it.name).toLowerCase();if(e==='.py')return 'Insert Python code into next cell';if(e==='.sh')return 'Insert shell script into next cell';if(e==='.slurm'||e==='.sbatch')return 'Insert Slurm script into next cell';if(e==='.md')return 'Insert Markdown as Python string';if(e==='.json')return 'Insert JSON text as Python string';if(e==='.yaml'||e==='.yml')return 'Insert YAML text as Python string';if(e==='.toml')return 'Insert TOML text as Python string';return 'Insert text as Python string'}
function loadSnippetLabel(it){let e=ext(it.name).toLowerCase();if(e==='.csv')return 'Insert pandas read_csv cell';if(e==='.tsv')return 'Insert pandas read_tsv cell';if(['.png','.jpg','.jpeg','.gif','.webp','.tiff','.tif'].includes(e))return 'Insert image display cell';if(e==='.pdf')return 'Insert Path(...) code';if(e==='.ipynb')return 'Insert notebook inspect cell';if(e==='.json')return 'Insert json.load cell';if(e==='.parquet')return 'Insert pandas read_parquet cell';if(['.npy','.npz'].includes(e))return 'Insert NumPy load cell';if(['.h5','.hdf5'].includes(e))return 'Insert HDF5 inspect cell';if(['.log','.out','.err'].includes(e))return 'Insert log-tail cell';return 'Insert load-code snippet'}
function shouldConfirmExecutable(it){return insertPolicy(it)==='code'||insertPolicy(it)==='executable'}
const oldInsert_v192 = insert;
insert = async function(kind,it){
  if(kind==='content'){
    let policy=insertPolicy(it);
    if(policy==='blocked'){
      state.msg='Direct content insertion is disabled for '+(ext(it.name)||'this file type')+'. Use a loader snippet or Path(...) instead.';
      renderStatusOnly();
      return;
    }
    if(shouldConfirmExecutable(it)){
      let ok=confirm('This will insert executable code into the next notebook cell. It will not run automatically, but review it before executing. Continue?');
      if(!ok){state.msg='Insert cancelled';renderStatusOnly();return;}
    }
  }
  return oldInsert_v192(kind,it);
}
renderMenu=function(){
  let m=state.menu;if(!m)return'';
  if(m.bg){return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${P.actions?`<button onclick='showNewFileDialog();state.menu=null'>New file…</button><button onclick='createFolder();state.menu=null'>New folder</button><div class='hr'></div>`:''}<button onclick='refresh();state.menu=null'>Refresh</button><button onclick='navigator.clipboard.writeText(state.path);state.msg="Copied current folder path";state.menu=null;render()'>Copy folder path</button></div>`}
  let it=m.it;let file=it.type==='file';
  let fileActions='';
  if(file){
    let pol=insertPolicy(it);
    let direct = pol==='blocked' ? '' : `<button onclick='insert("content",state.menu.it);state.menu=null'>${insertContentLabel(it)}</button>`;
    {
      let e=ext(it.name).toLowerCase();
      let loader = e==='.pdf' ? '' : `<button onclick='insert("load",state.menu.it);state.menu=null'>${loadSnippetLabel(it)}</button>`;
      fileActions = `<button onclick='preview(state.menu.it);state.menu=null'>Open preview tab</button><button onclick='editFile(state.menu.it);state.menu=null'>Open editor tab</button>${direct}${loader}<button onclick='insert("path",state.menu.it);state.menu=null'>Insert Path(...) code</button>`;
    }
  } else {
    fileActions = `<button onclick='openItem(state.menu.it);state.menu=null'>Open folder</button>`;
  }
  return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${fileActions}<button onclick='navigator.clipboard.writeText(state.menu.it.path);state.msg="Copied path";state.menu=null;render()'>Copy path</button>${P.actions?`<div class='hr'></div><button onclick='showRenameDialog(state.menu.it);state.menu=null'>Rename</button><button onclick='duplicateItem(state.menu.it);state.menu=null'>Duplicate</button><button class='danger' onclick='deleteItem(state.menu.it);state.menu=null'>Delete</button>`:''}<div class='hr'></div><button onclick='showProperties(state.menu.it);state.menu=null'>Properties</button></div>`
}


// ---- v2.3 direct selected-cell companion ----
// The companion now mounts Workdeck directly near the selected cell. It does not
// insert visible workspace() code unless the browser/Jupyter DOM blocks direct mounting.
function installCellCompanion(){
  if(!P.companion) return;
  let pdoc;
  try{pdoc=window.parent && window.parent.document}catch(e){return}
  if(!pdoc || pdoc.getElementById('workdeck-cell-companion')) return;
  let style=pdoc.createElement('style');
  style.id='workdeck-cell-companion-style';
  style.textContent=`
    #workdeck-cell-companion{position:fixed;z-index:2147483000;display:none;align-items:center;gap:5px;padding:5px 8px;border:1px solid #333;background:#c0c0c0;color:#000;border-radius:3px;font:12px Tahoma,Arial,sans-serif;box-shadow:2px 2px 0 rgba(0,0,0,.35);cursor:pointer;user-select:none;max-width:230px;white-space:nowrap}
    #workdeck-cell-companion:hover{background:#d8d8d8}
    #workdeck-cell-companion .pd-mini{font-weight:bold}
    .jupyter-workdeck-direct-mount{margin:10px 8px 14px 8px;border-left:4px solid #1b61a8;background:transparent;position:relative;z-index:5;clear:both;box-sizing:border-box;width:calc(100% - 16px);max-width:100%;grid-column:1 / -1;display:block}
    .jupyter-workdeck-direct-mount:focus{outline:2px solid #4c90ff;outline-offset:2px}
    .jupyter-workdeck-direct-note{display:flex;align-items:center;gap:8px;justify-content:space-between;padding:4px 8px;background:#d7e7ff;border:1px solid #9bbce3;border-left:0;color:#102033;font:12px Tahoma,Arial,sans-serif}
    .jupyter-workdeck-direct-note button{font:12px Tahoma,Arial,sans-serif;padding:2px 8px}
    .jupyter-workdeck-direct-mount iframe{display:block;width:100%;height:${Math.max(520, Number(P.height||660))}px;border:0;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.20)}
    .jupyter-workdeck-direct-note{font:12px Tahoma,Arial,sans-serif;color:#444;background:#f2f2f2;border:1px solid #aaa;padding:4px 8px;border-bottom:0;border-radius:6px 6px 0 0;display:flex;justify-content:space-between;align-items:center}
    .jupyter-workdeck-direct-note button{font:12px Tahoma,Arial,sans-serif;border:1px solid #555;background:#ddd;padding:1px 6px;cursor:pointer}
  `;
  pdoc.head.appendChild(style);
  let btn=pdoc.createElement('button');
  btn.id='workdeck-cell-companion';
  btn.type='button';
  btn.innerHTML='<span class="pd-mini">📁 Workdeck</span>';
  pdoc.body.appendChild(btn);

  function selectedCell(){
    return pdoc.querySelector('.jp-Notebook-cell.jp-mod-selected') || pdoc.querySelector('.jp-Notebook-cell.jp-mod-active') || pdoc.querySelector('.jp-mod-selected.jp-Cell') || pdoc.querySelector('.jp-mod-active.jp-Cell');
  }
  function isOurCell(cell){
    try{let iframe=window.frameElement;return !!(iframe && cell && cell.contains(iframe))}catch(e){return false}
  }
  function cellText(cell){
    if(!cell)return '';
    return cell.querySelector('.cm-content')?.innerText || cell.querySelector('textarea')?.value || cell.innerText || '';
  }
  function normalizeCandidatePath(raw){
    if(!raw) return null;
    let s=String(raw).trim();
    if(!s || s.startsWith('http://') || s.startsWith('https://') || s.startsWith('data:')) return null;
    if(s.includes('\0') || s.includes('://')) return null;
    s=s.replace(/\\/g,'/');
    let root=P.safeRoot.replace(/\/$/,'');
    let abs=null;
    if(s.startsWith('/')){
      if(!(s===root || s.startsWith(root+'/'))) return null;
      abs=s;
    }else if(s.startsWith('~')){
      return null;
    }else{
      while(s.startsWith('./')) s=s.slice(2);
      if(s.startsWith('../')) return null;
      abs=root+'/'+s;
    }
    let parts=abs.split('/');
    let last=parts[parts.length-1]||'';
    // If this looks like a file path, open its parent folder.
    if(/\.[A-Za-z0-9_+.-]{1,12}$/.test(last)) parts.pop();
    let out=parts.join('/')||root;
    if(!(out===root || out.startsWith(root+'/'))) return null;
    return out;
  }
  function relatedFoldersFromCell(cell){
    let text=cellText(cell);
    let vals=[];
    let re=/(?:Path\s*\(|open\s*\(|read_csv\s*\(|to_csv\s*\(|savefig\s*\(|imread\s*\(|Image\s*\(|np\.load\s*\(|loadtxt\s*\(|genfromtxt\s*\(|read_text\s*\(|write_text\s*\()?\s*["']([^"'\n]{1,260})["']/g;
    let m;
    while((m=re.exec(text))){
      let val=m[1];
      if(/[\/]/.test(val) || /\.(py|ipynb|csv|tsv|txt|md|json|ya?ml|toml|png|jpe?g|pdf|log|out|err|slurm|sh|npy|npz|h5|hdf5|nc|parquet)$/i.test(val)){
        let n=normalizeCandidatePath(val);
        if(n && !vals.includes(n)) vals.push(n);
      }
    }
    return vals.slice(0,6);
  }
  function updateButton(){
    let cell=selectedCell();
    if(!cell || isOurCell(cell)){btn.style.display='none';return}
    let r=cell.getBoundingClientRect();
    if(r.bottom<0 || r.top>window.parent.innerHeight){btn.style.display='none';return}
    let left=Math.max(8, Math.min(window.parent.innerWidth-180, r.right-180));
    let top=Math.max(8, Math.min(window.parent.innerHeight-34, r.top+4));
    btn.style.left=left+'px';btn.style.top=top+'px';btn.style.display='flex';
    let cands=relatedFoldersFromCell(cell);
    btn.title=cands.length?('Open Workdeck · related folder: '+cands[0]):'Open Workdeck';
  }
  function removeExistingMount(cell){
    if(!cell) return;
    cell.querySelectorAll(':scope > .jupyter-workdeck-direct-mount').forEach(el=>el.remove());
    // Clean old v2.3 sibling mounts too, so old notebooks do not leave orphaned Workdeck blocks.
    let next=cell.nextElementSibling;
    while(next && next.classList && next.classList.contains('workdeck-direct-mount')){
      let kill=next; next=next.nextElementSibling; kill.remove();
    }
  }
  function selectedCellOutputTarget(cell){
    if(!cell) return null;
    // Mount directly under the cell container instead of inside Jupyter's
    // output wrapper. Some JupyterLab output wrappers reserve prompt/gutter
    // columns and can squeeze embedded iframes into a narrow right area.
    // Because this node is still a child of the cell, deleting the cell also
    // removes the mounted Workdeck.
    return cell;
  }
  function currentSrcdoc(){
    try{return window.frameElement && window.frameElement.getAttribute('srcdoc')}catch(e){return null}
  }
  function mountDirect(cell, targetPath){
    let src=currentSrcdoc();
    if(!src) throw new Error('Workdeck iframe source unavailable');
    // A direct-mounted Workdeck should be an embedded desk only, not another
    // companion controller. This avoids duplicated/stale companion buttons
    // after mounted cells are deleted.
    src = src.replace('"companion": true', '"companion": false').replace('"companion":true', '"companion":false');
    removeExistingMount(cell);
    let mount=pdoc.createElement('div');
    mount.className='workdeck-direct-mount';
    let note=pdoc.createElement('div');
    note.className='workdeck-direct-note';
    note.innerHTML='<span>📁 Workdeck</span>';
    let close=pdoc.createElement('button'); close.type='button'; close.textContent='Close'; close.onclick=()=>mount.remove();
    note.appendChild(close);
    let frame=pdoc.createElement('iframe');
    frame.setAttribute('sandbox','allow-scripts allow-same-origin allow-forms allow-modals allow-popups allow-clipboard-read allow-clipboard-write');
    frame.setAttribute('srcdoc',src);
    frame.style.height=(window.frameElement?.style?.height || (P.height||660)+'px');
    mount.appendChild(note); mount.appendChild(frame);
    mount.tabIndex = -1;
    let target = selectedCellOutputTarget(cell);
    target.appendChild(mount);
    frame.addEventListener('load',()=>{
      if(targetPath){
        try{frame.contentWindow.postMessage({type:'workdeck-direct-open',path:targetPath}, '*')}catch(e){}
      }
    });
    mount.scrollIntoView({behavior:'smooth',block:'nearest'});
  }
  function showChoice(cell, folders){
    // If multiple related folders are detected, choose the first for now but
    // keep this function separated so a chooser can be added later.
    return folders && folders.length ? folders[0] : null;
  }
  async function openHere(){
    let cell=selectedCell();
    if(!cell){state.msg='No selected cell for direct mount.';renderStatusOnly();return}
    try{
      let folders=relatedFoldersFromCell(cell);
      let target=showChoice(cell,folders);
      if(!target){try{let gp=window.parent.__workdeck_last_current_path;if(gp&&isInsideRoot(gp,P.safeRoot))target=gp}catch(e){}}
      if(!target) target=state.path;
      mountDirect(cell,target);
      state.msg=target?('Mounted Workdeck · '+target):'Mounted Workdeck';
      renderStatusOnly();
    }catch(e){
      state.msg='Direct mount failed: '+e.message+'. Use workspace() in a new cell.';
      renderStatusOnly();
      try{await navigator.clipboard.writeText(P.hereCode||'from jupyter_workdeck import workspace\nworkspace()')}catch(_e){}
    }
  }
  btn.addEventListener('click', ev=>{ev.preventDefault();ev.stopPropagation();openHere()});
  pdoc.addEventListener('selectionchange', updateButton, true);
  pdoc.addEventListener('click', ()=>setTimeout(updateButton,80), true);
  window.parent.addEventListener('scroll', updateButton, true);
  window.parent.addEventListener('resize', updateButton, true);
  setInterval(updateButton,900);
  updateButton();
}

window.addEventListener('message', ev=>{
  let d=ev.data||{};
  if(d && d.type==='jupyter-workdeck-pin-state'){
    state.pdPinned=Boolean(d.pinned);
    if(state.pdPinned)state.pdFocusMode=null;
    try{render()}catch(_e){}
    return;
  }
  if(d && d.type==='workdeck-direct-open' && d.path && typeof refresh==='function'){
    refresh(d.path,true).catch(()=>{});
  }
});

const render_before_v23 = render;
render = function(){render_before_v23();setTimeout(installCellCompanion,50)};


// ---- v2.7 Live Workspace: Session Lens Pro, Watch Mode, Snapshots ----
function fmtBytes(n){n=Number(n||0);let u=['B','KB','MB','GB','TB'];let i=0;while(n>=1024&&i<u.length-1){n/=1024;i++}return (i? n.toFixed(n>=10?1:2):Math.round(n))+' '+u[i]}
function itemSig(it){return {path:it.path,size:Number(it.size||0),mtime:Number(it.mtime||0),name:it.name,type:it.type}}
function itemMap(items){let m={};(items||[]).forEach(it=>m[it.path]=itemSig(it));return m}
function diffMaps(oldm,newm){let added=[],modified=[],deleted=[],oldSize=0,newSize=0;Object.values(oldm||{}).forEach(x=>oldSize+=Number(x.size||0));Object.values(newm||{}).forEach(x=>newSize+=Number(x.size||0));Object.keys(newm||{}).forEach(k=>{if(!oldm[k])added.push(newm[k]);else if(oldm[k].mtime!==newm[k].mtime||oldm[k].size!==newm[k].size)modified.push(newm[k])});Object.keys(oldm||{}).forEach(k=>{if(!newm[k])deleted.push(oldm[k])});return {added,modified,deleted,sizeDelta:newSize-oldSize}}
function ensureBaseline(){if(!state.baseline){state.baseline=itemMap(state.items);state.changes={added:[],modified:[],deleted:[],sizeDelta:0}}}
ensureBaseline();
function sessionSummary(){let d=state.sessionData;if(!d)return P.sessionLens?'Session ▸':'Session off';let p=d.process||{}, w=d.workspace||{}, disk=d.disk||{}, cm=d.cell_monitor||{};let cpu=p.cpu_percent_total!=null?Math.round(p.cpu_percent_total)+'%':(p.load_avg?'load '+p.load_avg[0]:'CPU n/a');let ram=p.memory?fmtBytes(p.memory.used_bytes):fmtBytes(p.kernel_rss_bytes||0);let free=disk.free_bytes!=null?fmtBytes(disk.free_bytes):'disk n/a';let cells=cm.enabled?` · ${cm.total_events||0} cells`:'';return `Session ▸ CPU ${cpu} · RAM ${ram} · Free ${free} · ${w.files||0} files${cells}`}
function meter(label,value){value=Math.max(0,Math.min(100,Number(value||0)));let cls=value>90?'danger':value>70?'hot':'';return `<div class='meter'><div>${esc(label)}</div><div class='meterbar'><div class='meterfill ${cls}' style='width:${value}%'></div></div><div>${Math.round(value)}%</div></div>`}
function activityPass(a){let f=state.activityFilter||'all';let c=a.file_counts||{};if(f==='all')return true;if(f==='cells')return a.type==='cell';if(f==='terminal')return a.type==='terminal';if(f==='files')return !!(c.created||c.modified||c.deleted);if(f==='errors')return a.status==='error';return true}
function setActivityFilter(f){state.activityFilter=f;if(typeof pdRenderSessionOnly==='function'){pdRenderSessionOnly();renderStatusOnly();}else{renderStatusOnly();}}
function activityFileBlock(a){let files=a.files||{};let groups=[['created','Created','+'],['modified','Modified','~'],['deleted','Deleted','-']];let html='';for(let g of groups){let arr=files[g[0]]||[];if(!arr.length)continue;html+=`<div class='activityfilegroup'><b>${g[1]}</b>`;for(let rec of arr.slice(0,8)){let path=rec.path||'';let openBtn=g[0]==='deleted'?'':`<button class='btn tinybtn' data-activity-path="${esc(path)}" onclick='openActivityPath(this.dataset.activityPath)'>Open</button>`;html+=`<div class='activityfile'><span>${g[2]} ${esc(path)}</span><span>${openBtn}<button class='btn tinybtn' data-copy-path="${esc(path)}" onclick='navigator.clipboard.writeText(this.dataset.copyPath);state.msg="Copied activity path";renderStatusOnly()'>Copy</button></span></div>`}if(arr.length>8)html+=`<div class='hint'>${arr.length-8} more ${g[1].toLowerCase()} files…</div>`;html+='</div>'}return html}
async function openActivityPath(path){if(!path)return;let name=String(path).split('/').filter(Boolean).pop()||path;try{let j=await api(ACTIONS.PREVIEW,{path,inspector:'open'});openTab({kind:'preview',path:path,name:name,typeKind:'Activity file',lang:langOfName(name),preview:j,dirty:false});state.msg='Opened activity file: '+name;render()}catch(e){state.msg='Could not open activity file: '+e.message;renderStatusOnly()}}
function renderSessionDrawer(){if(!state.sessionOpen)return'';let d=state.sessionData, err=state.sessionErr;if(err)return `<div class='sessiondrawer'><b>Session Lens</b><br><span class='danger'>${esc(err)}</span></div>`;if(!d)return `<div class='sessiondrawer'><b>Session Lens</b><br>Loading…</div>`;let p=d.process||{}, w=d.workspace||{}, disk=d.disk||{}, mem=p.memory||null, swap=p.swap||null, cm=d.cell_monitor||{};let cores=(p.cpu_percent_per_core||[]).map((v,i)=>meter('Core '+i,v)).join('')||'<div class="hint">Install workdeck[resources] for per-core CPU/RAM stats.</div>';let warnings=(d.warnings||[]).map(x=>`<div class='warnline'>⚠ ${esc(x)}</div>`).join('');let largest=(w.largest_files||[]).map(x=>`${esc(x.relative)} · ${fmtBytes(x.size)}`).join('\n')||'—';let newest=(w.newest_files||[]).slice(0,5).map(x=>`${esc(x.relative)} · ${new Date(x.mtime*1000).toLocaleTimeString()}`).join('\n')||'—';let cellRows=(cm.events||[]).slice(0,8).map(ev=>{let files=ev.files||{};let fc=(files.created||[]).length, fm=(files.modified||[]).length, fd=(files.deleted||[]).length;let fsum=(fc||fm||fd)?` · files +${fc} ~${fm} -${fd}`:'';let memDelta=ev.memory_delta_bytes==null?'mem n/a':((ev.memory_delta_bytes>=0?'+':'')+fmtBytes(ev.memory_delta_bytes));let cpu=ev.cpu_seconds?` · CPU ${(Number(ev.cpu_seconds.user||0)+Number(ev.cpu_seconds.system||0)).toFixed(2)}s`:'';let badge=ev.status==='error'?' ⚠':' OK';let code=ev.code_preview?`<div class='hint'><code>${esc(ev.code_preview)}</code></div>`:'';return `<div class='snapshotlist'><b>Cell ${esc(ev.execution_count||'?')}</b> ${badge} · ${esc(ev.duration_seconds)}s · ${memDelta}${cpu}${fsum}${code}</div>`}).join('')||'<div class="hint">Set <code>monitor_cells=True</code> in your workspace cell, then execute notebook cells to record cell activity here.</div>';let tm=d.terminal||{};let termRows=(tm.sessions||[]).slice(0,5).map(t=>{let files=t.files||{};let fc=(files.created||[]).length,fm=(files.modified||[]).length,fd=(files.deleted||[]).length;let status=t.alive?'running':'stopped';return `<div class='snapshotlist'><b>Terminal ${esc(String(t.terminal_id||'').slice(0,6))}</b> ${esc(status)} · pid ${esc(t.pid)} · cmds ${esc(t.command_count||0)} · files +${fc} ~${fm} -${fd}</div>`}).join('')||'<div class="hint">Select Terminal to open a workspace terminal. File changes from active terminals show here.</div>';let act=d.activity||{};let allRows=(act.events||[]).filter(activityPass).slice(0,12);let filterButtons=['all','cells','terminal','files','errors'].map(f=>`<button class='btn tinybtn ${state.activityFilter===f?'activefilter':''}' onclick='setActivityFilter("${f}")'>${f}</button>`).join('');let activityRows=allRows.map(a=>{let c=a.file_counts||{};let fsum=(c.created||c.modified||c.deleted)?` · files +${c.created||0} ~${c.modified||0} -${c.deleted||0}`:'';let dur=a.duration_seconds!=null?` · ${Number(a.duration_seconds).toFixed(2)}s`:'';let mem=a.memory_delta_bytes!=null?` · ${a.memory_delta_bytes>=0?'+':''}${fmtBytes(a.memory_delta_bytes)}`:'';let extra=a.type==='terminal'?` · cmds ${esc(a.command_count||0)}`:mem;let files=activityFileBlock(a);let badge=a.status==='error'?'⚠':(a.status==='running'?'●':'OK');let typeBadge=`<span class='typebadge'>${esc(a.type||'event')}</span>`;let summary=a.summary?`<div class='hint'>${esc(a.summary)}</div>`:'';return `<div class='snapshotlist activityrow'><div><b>${esc(a.label||a.type)}</b> ${typeBadge} ${badge}${dur}${extra}${fsum}</div>${summary}${files}</div>`}).join('')||'<div class="hint">Enable cell monitoring or open Terminal to build the activity timeline.</div>';return `<div class='sessiondrawer' onclick='event.stopPropagation()'><div style='display:flex;align-items:center;gap:8px'><b>Session Lens</b><button class='btn tinybtn' onclick='loadSessionLens()'>Refresh</button><button class='btn tinybtn' onclick='exportSessionReport("markdown")' title='Download a Markdown Session Report'>Export</button><button class='btn tinybtn' onclick='state.sessionOpen=false;pdRenderSessionOnly()'>Close</button></div>${warnings}<div class='sessiongrid'><div class='sessionbox activitybox'><h3>Activity Timeline</h3><div class='kv'><div>Total</div><div>${esc(act.total_events||0)}</div><div>Shown</div><div>${esc(allRows.length)}</div><div>Cells</div><div>${esc(act.cell_events||0)}</div><div>Terminals</div><div>${esc(act.terminal_sessions||0)}</div><div>File events</div><div>${esc(act.file_events||0)}</div><div>Errors</div><div>${esc(act.error_events||0)}</div></div><div class='activityfilters'>${filterButtons}</div>${activityRows}</div><div class='sessionbox'><h3>Cell Activity</h3><div class='kv'><div>Monitor</div><div>${cm.enabled?'on':'off'}</div><div>Recorded events</div><div>${esc(cm.total_events||0)}</div><div>Current cell</div><div>${cm.running?'running':'idle'}</div></div>${cellRows}</div><div class='sessionbox'><h3>Terminal Activity</h3><div class='kv'><div>Sessions</div><div>${esc(tm.total_sessions||0)}</div></div>${termRows}</div><div class='sessionbox'><h3>CPU per core</h3>${cores}</div><div class='sessionbox'><h3>Memory / Disk</h3>${mem?meter('RAM',mem.percent_used):'<div class="hint">RAM requires psutil.</div>'}${swap&&swap.total_bytes?meter('Swap',swap.percent_used):''}${meter('Disk',disk.percent_used||0)}<div class='kv'><div>Disk free</div><div>${fmtBytes(disk.free_bytes)}</div><div>Kernel RSS</div><div>${fmtBytes(p.kernel_rss_bytes||0)}</div><div>PID</div><div>${esc(p.pid)}</div></div></div><div class='sessionbox'><h3>Workspace</h3><div class='kv'><div>Root</div><div>${esc(w.root)}</div><div>Files</div><div>${esc(w.files||0)}</div><div>Folders</div><div>${esc(w.folders||0)}</div><div>Size</div><div>${fmtBytes(w.size_bytes)}</div><div>Scan</div><div>${w.truncated?'truncated':'complete'}</div><div>Mode</div><div>${d.mode&&d.mode.editor?'editable':'read-only'}</div></div></div><div class='sessionbox'><h3>Process</h3><div class='kv'><div>Python</div><div>${esc(p.python)}</div><div>CWD</div><div>${esc(p.cwd)}</div><div>psutil</div><div>${p.psutil_available?'yes':'no'}</div></div></div><div class='sessionbox'><h3>Largest files</h3><div class='snapshotlist'>${largest}</div></div><div class='sessionbox'><h3>Newest files</h3><div class='snapshotlist'>${newest}</div></div></div></div>`}
async function loadSessionLens(){if(!P.sessionLens)return;try{state.sessionErr=null;let d=await api(ACTIONS.SESSION,{path:state.path});state.sessionData=d;render()}catch(e){state.sessionErr=e.message;render()}}
async function refreshLive(){let before=itemMap(state.items);try{let j=await api(ACTIONS.LIST,{path:state.path});state.path=j.path;state.items=j.items||[];publishCurrentPath();let now=itemMap(state.items);if(P.watch||P.snapshot){state.changes=diffMaps(state.baseline||before,now)}state.msg='Live refresh · '+changeSummary();render()}catch(e){state.msg='Watch failed: '+e.message;renderStatusOnly()}if(P.sessionLens)loadSessionLens().catch(()=>{})}
function resetSnapshot(){state.baseline=itemMap(state.items);state.changes={added:[],modified:[],deleted:[],sizeDelta:0};state.msg='Snapshot reset';render()}
function changedReportMarkdown(){let c=state.changes||{added:[],modified:[],deleted:[],sizeDelta:0};let rows=[];c.added.forEach(x=>rows.push(['Added',x.name,fmtBytes(x.size),new Date(x.mtime*1000).toLocaleString()]));c.modified.forEach(x=>rows.push(['Modified',x.name,fmtBytes(x.size),new Date(x.mtime*1000).toLocaleString()]));c.deleted.forEach(x=>rows.push(['Deleted',x.name,fmtBytes(x.size),'']));let table=rows.length?rows.map(r=>`| ${r.map(String).join(' | ')} |`).join('\n'):'| None | — | — | — |';return `## Workdeck changed files\n\nRoot: \`${state.path}\`\n\nSummary: +${c.added.length}, ~${c.modified.length}, -${c.deleted.length}, size delta ${(c.sizeDelta>0?'+':'')+fmtBytes(c.sizeDelta)}\n\n| Change | File | Size | Modified |\n|---|---|---:|---|\n${table}\n`}
async function insertChangedReport(){let result=await writeNextCell(changedReportMarkdown());state.msg=result.status==='inserted'?'Inserted changed-file report into a new cell':result.status==='copied'?'Changed-file report copied to the clipboard':'Open the changed-file report preview and copy it manually';renderStatusOnly()}

function renderChangeBar(){
  let c=state.changes||{added:[],modified:[],deleted:[],sizeDelta:0};
  let a=(c.added||[]).length, m=(c.modified||[]).length, d=(c.deleted||[]).length;
  if((!P.watch || P.managed) && !P.snapshot) return '';
  if(!a && !m && !d) return `<div class='changebar'>Live workspace watch ${P.watch?'on':'off'} · snapshot ${P.snapshot?'on':'off'} · +0 ~0 -0 <button class='btn tinybtn' onclick='insertChangedReport()'>Insert report</button> <button class='btn tinybtn' onclick='resetSnapshot()'>Reset snapshot</button></div>`;
  return `<div class='changebar'>Live workspace watch ${P.watch?'on':'off'} · snapshot ${P.snapshot?'on':'off'} · +${a} ~${m} -${d} · size ${(c.sizeDelta>0?'+':'')+fmtBytes(c.sizeDelta||0)} <button class='btn tinybtn' onclick='insertChangedReport()'>Insert report</button> <button class='btn tinybtn' onclick='resetSnapshot()'>Reset snapshot</button></div>`;
}

function installLiveWorkspace(){let tb=document.querySelector('.titlebar');if(tb&&P.sessionLens&&!tb.querySelector('.sessionpill')){let pill=document.createElement('button');pill.className='sessionpill';pill.type='button';pill.textContent=sessionSummary();pill.onclick=(ev)=>{ev.stopPropagation();state.sessionOpen=!state.sessionOpen;if(state.sessionOpen&&!state.sessionData)loadSessionLens();render()};tb.appendChild(pill);let wrap=document.createElement('span');wrap.innerHTML=renderSessionDrawer();tb.appendChild(wrap)}else{let pill=tb&&tb.querySelector('.sessionpill');if(pill)pill.textContent=sessionSummary();let old=tb&&tb.querySelector('.sessiondrawer');if(old)old.remove();if(tb&&state.sessionOpen){let wrap=document.createElement('span');wrap.innerHTML=renderSessionDrawer();tb.appendChild(wrap)}}let body=document.querySelector('.body');let cb=document.querySelector('.changebar');let cbHtml=renderChangeBar();if(cb){ if(cbHtml) cb.outerHTML=cbHtml; else cb.remove(); } else if(body&&cbHtml){ body.insertAdjacentHTML('beforebegin',cbHtml); }document.querySelectorAll('.row[data-path]').forEach(row=>{let p=row.dataset.path;if((state.changes.added||[]).some(x=>x.path===p))row.classList.add('change-new');if((state.changes.modified||[]).some(x=>x.path===p))row.classList.add('change-mod')})}
const render_before_live_v27=render;render=function(){render_before_live_v27();installLiveWorkspace();};
const refresh_before_live_v27=refresh;refresh=async function(path=state.path,push=false){let oldBaseline=state.baseline;await refresh_before_live_v27(path,push);if(P.watch||P.snapshot){if(!oldBaseline)ensureBaseline();else state.changes=diffMaps(state.baseline,itemMap(state.items));render()}if(P.sessionLens)loadSessionLens().catch(()=>{})};
function startLiveTimers(){
  ensureBaseline();
  if(P.sessionLens)loadSessionLens().catch(()=>{});
  if((P.watch||P.sessionLens)&&!state.watchTimer){
    state.watchTimer=setInterval(()=>{
      if(document.hidden||(P.managed&&window.frameElement?.hidden))return;
      if(P.watch)refreshLive();
      else if(P.sessionLens)loadSessionLens().catch(()=>{});
    },Math.max(1,Number(P.refresh||3))*1000);
  }
}
startLiveTimers();

// ---- v2.8 Safe Editing: Backup History, Diff Review, Restore ----
function escHtmlLine(x){return esc(String(x||''))}
function renderDiffText(diff){
  if(!diff) return '<div class="empty">No differences.</div>';
  return '<pre class="code">'+String(diff).split('\n').map(line=>{
    let cls=line.startsWith('+')&&!line.startsWith('+++')?'add':line.startsWith('-')&&!line.startsWith('---')?'del':(line.startsWith('@@')||line.startsWith('---')||line.startsWith('+++'))?'meta':'';
    return `<div class="diffline ${cls}">${escHtmlLine(line)}</div>`;
  }).join('')+'</pre>';
}
async function showBackupHistory(it){
  try{
    let j=await api(ACTIONS.BACKUPS,{path:it.path});
    openTab({kind:'backupHistory',path:it.path,name:'History: '+it.name,typeKind:'Backups',lang:'text',backups:j.entries||[],dirty:false});
    state.msg='Backup history: '+it.name;render();
  }catch(e){state.msg='Backup history failed: '+e.message;renderStatusOnly()}
}
async function showBackupDiffForPath(path,name,backupId=null){
  try{
    let j=await api(ACTIONS.DIFF_BACKUP,{path,backup_id:backupId});
    openTab({kind:'backupDiff',path,name:'Diff: '+name,typeKind:'Diff',lang:'diff',diff:j.diff||'',backup:j.backup,message:j.message||'',dirty:false});
    state.msg=j.backup?'Diff opened':'No backup found';render();
  }catch(e){state.msg='Diff failed: '+e.message;renderStatusOnly()}
}
async function showActiveDiff(){let t=activeTab();if(!t||!t.path)return;await showBackupDiffForPath(t.path,t.name)}
async function restoreBackupForPath(path,name,backupId,newName=null){
  if(!backupId){state.msg='No backup selected';renderStatusOnly();return}
  let msg=newName?`Restore backup as ${newName}?`:`Restore backup over ${name}? Current file will be backed up first.`;
  if(!confirm(msg)) return;
  try{
    let j=await api(ACTIONS.RESTORE_BACKUP,{path,backup_id:backupId,new_name:newName});
    state.msg='Restored backup: '+j.path;
    await refresh(state.path,false);
  }catch(e){state.msg='Restore backup failed: '+e.message;renderStatusOnly()}
}
async function restoreBackupAsPrompt(path,name,backupId){
  let newName=prompt('Restore backup as filename:', 'restored-'+name);
  if(!newName)return;
  await restoreBackupForPath(path,name,backupId,newName);
}
const renderTabContent_before_v28=renderTabContent;
renderTabContent=function(){
  let t=activeTab();
  if(t&&t.kind==='backupDiff'){
    let label=t.backup?`Backup ${esc(t.backup.id||'latest')} · ${esc(t.backup.created_at||'')}`:(t.message?esc(t.message):'No backup');
    return `<div class='previewbar'><b>🛡️ ${esc(t.name)}</b><span class='typebadge'>Diff</span><span class='safetybadge'>${label}</span>${t.backup?`<button class='btn' onclick='restoreBackupForPath(activeTab().path, activeTab().name.replace(/^Diff: /,""), activeTab().backup.id)'>Restore</button><button class='btn' onclick='restoreBackupAsPrompt(activeTab().path, activeTab().name.replace(/^Diff: /,""), activeTab().backup.id)'>Restore as…</button>`:''}<button class='btn' onclick='closeTab(state.active)'>Close</button></div><div class='previewcontent'>${renderDiffText(t.diff)}</div>`;
  }
  if(t&&t.kind==='backupHistory'){
    let rows=(t.backups||[]).map(b=>`<div class='historyitem'><b>${esc(b.id)}</b><br>${esc(b.created_at||'')} · ${fmtBytes(b.size||0)}<br><span class='hint'>${esc(b.backup_path||'')}</span><div class='actions'><button class='btn tinybtn' data-history-path="${esc(t.path)}" data-history-name="${esc(t.name.replace(/^History: /,''))}" data-backup-id="${esc(b.id)}" onclick='showBackupDiffForPath(this.dataset.historyPath,this.dataset.historyName,this.dataset.backupId)'>Diff</button><button class='btn tinybtn' data-history-path="${esc(t.path)}" data-history-name="${esc(t.name.replace(/^History: /,''))}" data-backup-id="${esc(b.id)}" onclick='restoreBackupForPath(this.dataset.historyPath,this.dataset.historyName,this.dataset.backupId)'>Restore</button><button class='btn tinybtn' data-history-path="${esc(t.path)}" data-history-name="${esc(t.name.replace(/^History: /,''))}" data-backup-id="${esc(b.id)}" onclick='restoreBackupAsPrompt(this.dataset.historyPath,this.dataset.historyName,this.dataset.backupId)'>Restore as…</button></div></div>`).join('')||'<div class="empty">No backups found yet. Edit and save this file to create one.</div>';
    return `<div class='previewbar'><b>🕘 ${esc(t.name)}</b><span class='typebadge'>Backup history</span><button class='btn' onclick='closeTab(state.active)'>Close</button></div><div class='previewcontent historybox'>${rows}</div>`;
  }
  let html=renderTabContent_before_v28();
  if(t&&t.kind==='editor'&&!t.untitled){
    html=html.replace('<button class=\'btn\' onclick=\'toggleFind()\'>Find</button>', '<button class=\'btn\' onclick=\'showActiveDiff()\'>Diff backup</button><button class=\'btn\' onclick=\'showBackupHistory(activeTab())\'>History</button><button class=\'btn\' onclick=\'toggleFind()\'>Find</button>');
  }
  return html;
};
const renderMenu_before_v28=renderMenu;
renderMenu=function(){
  let m=state.menu;if(!m)return'';
  let html=renderMenu_before_v28();
  if(m.it&&m.it.type==='file'){
    html=html.replace('<div class=\'hr\'></div><button onclick=\'showProperties', '<button onclick=\'showBackupHistory(state.menu.it);state.menu=null\'>Backup history</button><button onclick=\'showBackupDiffForPath(state.menu.it.path,state.menu.it.name);state.menu=null\'>Diff latest backup</button><div class=\'hr\'></div><button onclick=\'showProperties');
  }
  return html;
};


// ---- optional review-before-write companion ----
async function openSaveReview(t, content){
  try{
    const snapshot=globalThis.WorkdeckEditor.capture(t);
    let j=await api(ACTIONS.PREVIEW_SAVE,snapshot);
    if(!globalThis.WorkdeckEditor.matches(t,snapshot))throw new Error('The draft changed. Please review again.');
    openTab({kind:'saveReview',path:t.path,name:'Review: '+t.name,typeKind:'Save review',lang:'diff',diff:j.diff||'',review:j,snapshot,content,sourceTabId:t.id,mtime:t.mtime,revision:t.revision,dirty:false});
    state.msg='Review opened. Nothing is written until Save these changes is selected.';
    render();
  }catch(e){state.msg='Review changes failed: '+e.message;renderStatusOnly()}
}
async function reviewActive(){
  let t=activeTab();
  if(!t||t.kind!=='editor'||t.untitled)return;
  let box=pdActiveEditorBox();
  let content=box?box.value:t.content;
  t.content=content;
  await openSaveReview(t,content);
}
async function applyReviewedSave(){
  let t=activeTab();
  if(!t||t.kind!=='saveReview')return;
  if(t.review&&t.review.conflict){state.msg='The file changed on disk. Reload the editor before saving.';renderStatusOnly();return}
  try{
    const src=state.tabs.find(x=>x.id===t.sourceTabId);
    const clean=await globalThis.WorkdeckEditor.commit(src,t.snapshot,request=>api(ACTIONS.WRITE,request));
    updateDraftStatus(src);
    const reviewId=t.id;
    const sourceId=t.sourceTabId;
    state.tabs=state.tabs.filter(x=>x.id!==reviewId);
    state.active=sourceId && state.tabs.some(x=>x.id===sourceId) ? sourceId : (state.tabs[0]?.id||null);
    try{let sp=window.__pdStablePreview;if(sp&&sp.panes&&sp.panes[reviewId]){sp.panes[reviewId].remove();delete sp.panes[reviewId]}}catch(e){}
    state.msg=clean?'Saved reviewed changes: '+src.name:'Newer edits are still unsaved.';
    render();renderStatusOnly();
    await refreshListOnly(state.path);
  }catch(e){state.msg='Save reviewed changes failed: '+e.message;renderStatusOnly()}
}
async function discardSaveReview(){let t=activeTab();if(!t)return;closeTab(t.id);state.msg='Review closed; no file was written.';renderStatusOnly()}
const renderTabContent_before_review=renderTabContent;
renderTabContent=function(){
  let t=activeTab();
  if(t&&t.kind==='saveReview'){
    let r=t.review||{};
    let badge=r.conflict?'<span class="danger">Conflict: file changed on disk</span>':(r.has_changes?'<span class="warn">Pending changes</span>':'<span class="ok">No content changes</span>');
    let applyBtn=(r.has_changes&&!r.conflict)?"<button class='btn' onclick='applyReviewedSave()'>Save these changes</button>":'';
    return `<div class='previewbar'><b>📝 ${esc(t.name)}</b><span class='typebadge'>Review changes</span>${badge}${applyBtn}<button class='btn' onclick='discardSaveReview()'>Close review</button></div><div class='previewcontent'><div class='hint'>This is an optional diff. The normal Save button writes directly with external-change protection.</div>${renderDiffText(t.diff)}</div>`;
  }
  return renderTabContent_before_review();
};


// ---- v3.7.2 Recent files and pinned folders ----
function wfKey(kind){
  let root='root';
  try{root=btoa(unescape(encodeURIComponent(P.safeRoot||'root'))).replace(/=+$/,'')}catch(e){root=String(P.safeRoot||'root').replace(/\W+/g,'_')}
  return 'workdeck:'+kind+':'+root;
}
function wfLoad(kind){try{let v=JSON.parse(localStorage.getItem(wfKey(kind))||'[]');return Array.isArray(v)?v:[]}catch(e){return []}}
function wfVisible(kind){
  return wfLoad(kind).filter(x=>typeof x?.path==='string'&&isInsideRoot(x.path,P.safeRoot)&&(state.showHidden||!x.path.slice(P.safeRoot.length).split('/').some(part=>part.startsWith('.'))));
}
function wfSave(kind,items){try{localStorage.setItem(wfKey(kind),JSON.stringify(items.slice(0,24)))}catch(e){}}
function wfNameFromPath(path){let p=String(path||'').replace(/\/+$/,'');let i=p.lastIndexOf('/');return i>=0?p.slice(i+1)||p:path}
function wfItem(it){return {path:String(it.path||''),name:String(it.name||wfNameFromPath(it.path)),type:String(it.type||'file'),kind:String(kind(it)||''),ts:Date.now()}}
function wfIsPinnedPath(path){return wfLoad('pins').some(x=>x.path===path)}
function wfAddRecent(it){
  if(!it||!it.path)return;
  let item=wfItem(it);let arr=wfLoad('recent').filter(x=>x.path!==item.path);
  arr.unshift(item);wfSave('recent',arr.slice(0,12));
}
function wfTogglePin(it){
  if(!it||!it.path)return;
  let item=wfItem(it);let arr=wfLoad('pins');
  if(arr.some(x=>x.path===item.path)){arr=arr.filter(x=>x.path!==item.path);state.msg='Unpinned '+item.name}
  else{arr.unshift(item);state.msg='Pinned '+item.name}
  wfSave('pins',arr.slice(0,24));render();
}
async function wfOpen(item){
  if(!item||!item.path)return;
  if(item.type==='directory'){await refresh(item.path,true);wfAddRecent(item);return}
  let it={path:item.path,name:item.name||wfNameFromPath(item.path),type:'file'};
  wfAddRecent(it);
  if(P.actions&&P.editor&&isEditableName(it.name)) await editFile(it); else await preview(it);
}
function wfClearRecent(){wfSave('recent',[]);state.msg='Recent list cleared';render()}
function wfPanelHtml(){
  let pins=wfVisible('pins');let recent=wfVisible('recent');
  let row=(x,kind)=>`<div class='wfrow' title='${esc(x.path)}'><button class='wfopen' data-wf-item="${dataJson(x)}" onclick='wfOpen(JSON.parse(this.dataset.wfItem))'>${x.type==='directory'?'📁':'📄'} ${esc(x.name||wfNameFromPath(x.path))}</button>${kind==='pins'?`<button class='wfx' title='Unpin' data-wf-item="${dataJson(x)}" onclick='wfTogglePin(JSON.parse(this.dataset.wfItem))'>×</button>`:''}</div>`;
  let pinsHtml=pins.length?pins.slice(0,8).map(x=>row(x,'pins')).join(''):`<div class='wfhint'>Right-click files or folders and choose Pin.</div>`;
  let recHtml=recent.length?recent.slice(0,8).map(x=>row(x,'recent')).join(''):`<div class='wfhint'>Open files or folders to build recents.</div>`;
  if(state.workflowCollapsed)return `<div class='wfpanel collapsed'><button class='btn tinybtn' onclick='state.workflowCollapsed=false;render()'>▸ Recent / Pins</button></div>`;
  return `<div class='wfpanel'><div class='wfhead'><b>Quick access</b><button class='btn tinybtn' onclick='state.workflowCollapsed=true;render()'>Hide</button></div><div class='wfsection'><div class='wftitle'>Pinned</div>${pinsHtml}</div><div class='wfsection'><div class='wftitle'>Recent <button class='linkbtn' onclick='wfClearRecent()'>clear</button></div>${recHtml}</div></div>`;
}
function wfInjectStyle(){
  if(document.getElementById('wfstyle'))return;
  let st=document.createElement('style');st.id='wfstyle';st.textContent=`.wfpanel{border-bottom:1px solid var(--line2);background:#f4efe4;padding:6px 7px;max-height:205px;overflow:auto}.wfpanel.collapsed{max-height:none}.wfhead{display:flex;align-items:center;justify-content:space-between;margin-bottom:4px}.wfsection{margin-top:5px}.wftitle{font-size:11px;font-weight:800;color:#5b5146;text-transform:uppercase;letter-spacing:.04em;margin:4px 0}.wfrow{display:flex;align-items:center;gap:4px;margin:2px 0}.wfopen{flex:1;text-align:left;border:1px solid transparent;background:transparent;border-radius:3px;padding:4px 5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--text);cursor:pointer}.wfopen:hover{background:#d9e8f7;border-color:#a7bdd4}.wfx{border:0;background:transparent;cursor:pointer;color:#6c665f;font-weight:800}.wfx:hover{color:#a40000}.wfhint{font-size:12px;color:#6c665f;padding:3px 2px}.linkbtn{border:0;background:transparent;color:#204a87;text-decoration:underline;cursor:pointer;font-size:11px;padding:0}`;document.head.appendChild(st);
}
function wfAugment(){wfInjectStyle();let br=document.querySelector('.browser');if(!br||br.querySelector('.wfpanel'))return;br.insertAdjacentHTML('afterbegin',wfPanelHtml())}
const openItem_before_v371=openItem;
openItem=async function(it){if(it)wfAddRecent(it);return openItem_before_v371(it)};
const preview_before_v371=preview;
preview=async function(it){if(it)wfAddRecent(it);return preview_before_v371(it)};
const editFile_before_v371=editFile;
editFile=async function(it){if(it)wfAddRecent(it);return editFile_before_v371(it)};
const renderMenu_before_v371=renderMenu;
renderMenu=function(){
  let html=renderMenu_before_v371();let m=state.menu;
  if(m&&m.it){
    let label=wfIsPinnedPath(m.it.path)?'Unpin from quick access':'Pin to quick access';
    html=html.replace('<button onclick=\'navigator.clipboard.writeText(state.menu.it.path);state.msg="Copied path";state.menu=null;render()\'>Copy path</button>', `<button onclick='wfTogglePin(state.menu.it);state.menu=null'>${label}</button><button onclick='navigator.clipboard.writeText(state.menu.it.path);state.msg="Copied path";state.menu=null;render()'>Copy path</button>`);
  }
  return html;
};
const render_before_v371=render;
render=function(){render_before_v371();wfAugment()};



/* ---- v3.7.3 Workspace name + optional content search ---- */
state.wsSearchQuery=state.wsSearchQuery||'';
state.wsSearchResults=state.wsSearchResults||null;
state.wsSearchLoading=false;
state.wsSearchContent=state.wsSearchContent||false;
function wsSearchStyle(){
  if(document.getElementById('wssearchstyle'))return;
  let st=document.createElement('style');st.id='wssearchstyle';st.textContent=`.wspanel{border-bottom:1px solid var(--line2);background:#fbf7ee;padding:6px 7px}.wshead{display:flex;align-items:center;justify-content:space-between;margin-bottom:5px}.wsrow{display:flex;gap:4px}.wsinput{flex:1;border:1px solid #a79e8c;border-radius:4px;padding:5px 7px;background:#fffaf0;color:var(--text)}.wsresults{margin-top:5px;max-height:180px;overflow:auto}.wsresult{display:flex;align-items:center;gap:4px;margin:2px 0}.wsopen{flex:1;text-align:left;border:1px solid transparent;background:transparent;border-radius:3px;padding:4px 5px;cursor:pointer;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.wsopen:hover{background:#d9e8f7;border-color:#a7bdd4}.wspath{display:block;font-size:11px;color:#6c665f;overflow:hidden;text-overflow:ellipsis}`;document.head.appendChild(st);
}
async function wsRunSearch(){
  const request=++state.searchEpoch;
  let q=(state.wsSearchQuery||'').trim();
  if(!q){state.wsSearchResults=null;state.msg='Workspace search cleared';render();return}
  state.wsSearchLoading=true;state.msg='Searching workspace for '+q+'…';render();
  try{let j=await api(ACTIONS.SEARCH,{path:P.safeRoot,query:q,max_results:80,include_content:!!state.wsSearchContent});if(request!==state.searchEpoch||q!==(state.wsSearchQuery||"").trim())return;state.wsSearchResults=j;state.msg=`Search found ${(j.results||[]).length} item(s)`;}
  catch(e){if(request!==state.searchEpoch)return;state.wsSearchResults={ok:false,error:e.message,results:[]};state.msg='Search failed: '+e.message;}
  finally{if(request===state.searchEpoch){state.wsSearchLoading=false;render()}}
}
function wsOpenResult(x){
  if(!x)return;
  let item={path:x.path,name:x.name,type:x.type==='directory'?'directory':'file',kind:x.kind||''};
  wfAddRecent(item);
  if(item.type==='directory') refresh(item.path,true); else preview(item);
}
function wsPanelHtml(){
  let r=state.wsSearchResults;let rows='';
  if(state.wsSearchLoading) rows='<div class="wfhint">Searching…</div>';
  else if(r&&r.error) rows=`<div class='wfhint danger'>${esc(r.error)}</div>`;
  else if(r&&state.wsSearchQuery){let list=r.results||[];rows=list.length?list.slice(0,12).map(x=>{let cm=(x.content_matches||[]).map(m=>`<span class='wspath'>line ${esc(m.line)}: ${esc(m.snippet)}</span>`).join('');let tag=x.match==='content'?' <span class=\"typebadge\">content</span>':'';return `<div class='wsresult'><button class='wsopen' data-ws-result="${dataJson(x)}" onclick='wsOpenResult(JSON.parse(this.dataset.wsResult))'>${x.type==='directory'?'📁':(x.emoji||'📄')} ${esc(x.name)}${tag}<span class='wspath'>${esc(x.rel||x.path)}</span>${cm}</button></div>`}).join(''):`<div class='wfhint'>No matches under this workspace.</div>`; if(r.truncated)rows+=`<div class='wfhint'>Search was truncated after ${esc(r.scanned||0)} entries.</div>`;}
  else rows='<div class="wfhint">Search file and folder names. Enable content to scan small text files safely.</div>';
  return `<div class='wspanel'><div class='wshead'><b>Workspace search</b><button class='linkbtn' onclick='state.wsSearchQuery="";state.wsSearchResults=null;render()'>clear</button></div><div class='wsrow'><input class='wsinput' placeholder='Find by name…' value='${esc(state.wsSearchQuery||'')}' oninput='state.wsSearchQuery=this.value' onkeydown='if(event.key==="Enter")wsRunSearch()'><button class='btn tinybtn' onclick='wsRunSearch()'>Search</button></div><label class='wfhint'><input type='checkbox' ${state.wsSearchContent?'checked':''} onchange='state.wsSearchContent=this.checked'> include small text file contents</label><div class='wsresults'>${rows}</div></div>`;
}
function wsAugment(){wsSearchStyle();let br=document.querySelector('.browser');if(!br||br.querySelector('.wspanel'))return;let wf=br.querySelector('.wfpanel');if(wf)wf.insertAdjacentHTML('afterend',wsPanelHtml());else br.insertAdjacentHTML('afterbegin',wsPanelHtml());}
const render_before_v372=render;
render=function(){render_before_v372();wsAugment()};

render();



/* ---- v3.7.5 Quick file templates ---- */
state.qtCollapsed=state.qtCollapsed||false;
function qtTemplates(){
  return [
    ['markdown','📝 Note','quick_note.md'],
    ['python','🐍 Python','script.py'],
    ['json','⚙️ JSON','config.json'],
    ['csv','📊 CSV','data.csv'],
    ['shell','🐚 Shell','run.sh'],
    ['slurm','🧮 Slurm','job.slurm']
  ];
}
function qtDatedName(kind){
  let d=new Date();let yyyy=d.getFullYear();let mm=String(d.getMonth()+1).padStart(2,'0');let dd=String(d.getDate()).padStart(2,'0');
  if(kind==='markdown')return `${yyyy}-${mm}-${dd}.md`;
  return defaultFor(kind);
}
function qtStyle(){
  if(document.getElementById('qtstyle'))return;
  let st=document.createElement('style');st.id='qtstyle';st.textContent=`.qtpanel{border-bottom:1px solid var(--line2);background:#f7f1e6;padding:6px 7px}.qthead{display:flex;align-items:center;justify-content:space-between;margin-bottom:5px}.qtgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px}.qtbtn{border:1px solid #b8ad9c;background:#fffaf0;border-radius:4px;padding:5px 6px;text-align:left;cursor:pointer;color:var(--text);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.qtbtn:hover{background:#d9e8f7;border-color:#a7bdd4}.qthint{font-size:11px;color:#6c665f;margin-top:4px}`;document.head.appendChild(st);
}
function qtOpen(kind,dated=false){
  if(!P.actions){state.msg='Quick templates require actions=True';renderStatusOnly();return}
  let name=uniqueNameFrom(dated?qtDatedName(kind):defaultFor(kind));
  state.dialog={type:'new',kind,name,starter:true,open:true};render();
}
function qtCreateNow(kind,dated=false){
  if(!P.actions){state.msg='Quick templates require actions=True';renderStatusOnly();return}
  let name=uniqueNameFrom(dated?qtDatedName(kind):defaultFor(kind));
  let content=starterFor(kind);
  state.msg='Creating '+name+'…';renderStatusOnly();
  api(ACTIONS.TOUCH,{path:state.path+'/'+name,content}).then(async j=>{
    await refreshListOnly(state.path);
    let it={path:j.path,name:name,type:'file',kind:typeInfo(name,'file')[1],lang:langOfName(name),size:(content||'').length,mtime:Date.now()/1000};
    state.selected=it;state.msg='Created '+name;updateFileListOnly();
    if(isEditableName(name)) await editFile(it);
  }).catch(e=>{state.msg='Quick create failed: '+e.message;renderStatusOnly()});
}
function qtPanelHtml(){
  if(!P.actions)return '';
  if(state.qtCollapsed)return `<div class='qtpanel'><button class='btn tinybtn' onclick='state.qtCollapsed=false;render()'>▸ Quick templates</button></div>`;
  let buttons=qtTemplates().map(x=>`<button class='qtbtn' title='Create ${esc(x[2])}' onclick='qtCreateNow("${x[0]}")'>${esc(x[1])}</button>`).join('');
  return `<div class='qtpanel'><div class='qthead'><b>Quick templates</b><button class='btn tinybtn' onclick='state.qtCollapsed=true;render()'>Hide</button></div><div class='qtgrid'>${buttons}<button class='qtbtn' onclick='qtCreateNow("markdown",true)'>📅 Today note</button><button class='qtbtn' onclick='showNewFileDialog();state.dialog.starter=true;render()'>＋ More…</button></div><div class='qthint'>New project folder</div><div class='qtgrid'><button class='qtbtn' onclick='wdProject("analysis")'>Data analysis</button><button class='qtbtn' onclick='wdProject("course")'>Assignment</button><button class='qtbtn' onclick='wdProject("report")'>Report</button></div><div class='qthint'>Creates inside the current folder. Uses the same desktop safety checks.</div></div>`;
}
function qtAugment(){qtStyle();let br=document.querySelector('.browser');if(!br||br.querySelector('.qtpanel'))return;let ws=br.querySelector('.wspanel');if(ws)ws.insertAdjacentHTML('afterend',qtPanelHtml());else br.insertAdjacentHTML('afterbegin',qtPanelHtml())}
const render_before_v374=render;
render=function(){render_before_v374();qtAugment()};
render();



/* ---- v3.8.4 Activity timeline style boot fix ---- */
function activityPolishStyle(){
  if(document.getElementById('pdactivitypolishstyle'))return;
  let st=document.createElement('style');
  st.id='pdactivitypolishstyle';
  st.textContent=`.activityfilters{display:flex;gap:5px;flex-wrap:wrap;margin:6px 0}.activityfilters .activefilter{background:var(--sel);font-weight:800}.activityrow{border-left:3px solid var(--blue);white-space:normal}.activityfilegroup{margin-top:6px;padding:5px;border:1px solid var(--line2);background:rgba(255,255,255,.35);border-radius:3px}.activityfile{display:flex;justify-content:space-between;gap:8px;align-items:center;padding:2px 0;font-family:ui-monospace,monospace;font-size:12px}.activityfile span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.activitybox{grid-column:span 2}`;
  document.head.appendChild(st);
}
activityPolishStyle();

/* ---- v3.7.5 Sidebar cleanup: dynamic tabs for Files / Search / Quick / Templates ---- */
state.sidebarTab = state.sidebarTab || (function(){try{return localStorage.getItem(wfKey('sidebarTab'))||'files'}catch(e){return 'files'}})();
function pdSetSidebarTab(tab){
  state.sidebarTab=tab||'files';
  try{localStorage.setItem(wfKey('sidebarTab'),state.sidebarTab)}catch(e){}
  render();
}
function pdSidebarStyle(){
  if(document.getElementById('pdsidebarstyle'))return;
  let st=document.createElement('style');st.id='pdsidebarstyle';st.textContent=`
    .pdsidetabs{display:flex;gap:3px;align-items:center;border-bottom:1px solid var(--line2);background:#e8e0d2;padding:5px 6px;flex:0 0 auto;overflow-x:auto}
    .pdtabbtn{border:1px solid #a79e8c;background:linear-gradient(#fffdf7,#ddd6c8);border-radius:4px;padding:4px 7px;cursor:pointer;color:#241f1a;font-size:12px;white-space:nowrap;box-shadow:inset 0 1px #fff}
    .pdtabbtn.active{background:#d9e8f7;border-color:#7fa7cf;color:#204a87;font-weight:800}
    .pdtabbtn:hover{background:#eef4fb}
    .pdsidepanel{border-bottom:1px solid var(--line2);max-height:230px;overflow:auto;flex:0 0 auto;background:#fbf7ee}
    .pdsidepanel .wfpanel,.pdsidepanel .wspanel,.pdsidepanel .qtpanel{border-bottom:0;max-height:none}
    .pdsidehint{padding:7px 9px;color:#6c665f;font-size:12px;background:#fbf7ee;border-bottom:1px solid var(--line2)}
  `;document.head.appendChild(st);
}
function pdRemoveOldSidebarBlocks(br){
  br.querySelectorAll(':scope > .wfpanel,:scope > .wspanel,:scope > .qtpanel,:scope > .pdsidetabs,:scope > .pdsidepanel,:scope > .pdsidehint').forEach(n=>n.remove());
}
function pdQuickPanelHtml(){
  let pins=wfVisible('pins');let recent=wfVisible('recent');
  let row=(x,kind)=>`<div class='wfrow' title='${esc(x.path)}'><button class='wfopen' data-wf-item="${dataJson(x)}" onclick='wfOpen(JSON.parse(this.dataset.wfItem))'>${x.type==='directory'?'📁':'📄'} ${esc(x.name||wfNameFromPath(x.path))}</button>${kind==='pins'?`<button class='wfx' title='Unpin' data-wf-item="${dataJson(x)}" onclick='wfTogglePin(JSON.parse(this.dataset.wfItem))'>×</button>`:''}</div>`;
  let pinsHtml=pins.length?pins.slice(0,10).map(x=>row(x,'pins')).join(''):`<div class='wfhint'>Right-click files or folders and choose Pin.</div>`;
  let recHtml=recent.length?recent.slice(0,10).map(x=>row(x,'recent')).join(''):`<div class='wfhint'>Open files or folders to build recents.</div>`;
  return `<div class='wfpanel'><div class='wfsection'><div class='wftitle'>Pinned</div>${pinsHtml}</div><div class='wfsection'><div class='wftitle'>Recent <button class='linkbtn' onclick='wfClearRecent()'>clear</button></div>${recHtml}</div></div>`;
}
function wdGit(source){
  openTab({kind:'repository',name:'Git · '+source.split('/').pop(),path:'git://'+newId(),source});
}
async function wdProject(kind){
  const templates={
    analysis:{'README.md':'# Data analysis\n\n## Question\n\n## Findings\n','data.csv':'category,value\nA,3\nB,5\n','analysis.py':'import csv\n\nwith open("data.csv", newline="") as stream:\n    rows = list(csv.DictReader(stream))\nprint(rows)\n'},
    course:{'README.md':'# Assignment\n\n## Learning goals\n\n## Instructions\n','notes.md':'# Notes\n\n','exercise.py':'# Start here\n'},
    report:{'README.md':'# Report\n\n## Summary\n\n## Findings\n\n## References\n','sources.csv':'title,author,url\n'},
  };
  const name=prompt('New project folder',kind);
  if(!name||!name.trim())return;
  if(/[\/\\]/.test(name)||['.','..'].includes(name)){state.msg='Enter a folder name.';renderStatusOnly();return;}
  const path=state.path+'/'+name.trim();
  try{
    await api(ACTIONS.MKDIR,{path});
    for(const [file,content] of Object.entries(templates[kind]))await api(ACTIONS.TOUCH,{path:path+'/'+file,content});
    await refresh(path,true);
  }catch(e){state.msg='Could not finish project · '+e.message;renderStatusOnly();}
}
function pdTemplatesPanelHtml(){
  if(!P.actions)return `<div class='pdsidehint'>Quick templates require <code>actions=True</code>.</div>`;
  let buttons=qtTemplates().map(x=>`<button class='qtbtn' title='Create ${esc(x[2])}' onclick='qtCreateNow("${x[0]}")'>${esc(x[1])}</button>`).join('');
  return `<div class='qtpanel'><div class='qtgrid'>${buttons}<button class='qtbtn' onclick='qtCreateNow("markdown",true)'>📅 Today note</button><button class='qtbtn' onclick='showNewFileDialog();state.dialog.starter=true;render()'>＋ More…</button></div><div class='qthint'>New project folder</div><div class='qtgrid'><button class='qtbtn' onclick='wdProject("analysis")'>Data analysis</button><button class='qtbtn' onclick='wdProject("course")'>Assignment</button><button class='qtbtn' onclick='wdProject("report")'>Report</button></div><div class='qthint'>Creates inside the current folder. Uses the same desktop safety checks.</div></div>`;
}
function pdSidebarTabsHtml(){
  let tab=state.sidebarTab||'files';
  let btn=(id,label)=>`<button class='pdtabbtn ${tab===id?'active':''}' onclick='pdSetSidebarTab("${id}")'>${label}</button>`;
  return `<div class='pdsidetabs'>${btn('files','Files')}${btn('search','Search')}${btn('quick','Quick')}${btn('templates','Templates')}</div>`;
}
function pdSidebarPanelHtml(){
  let tab=state.sidebarTab||'files';
  if(tab==='search')return `<div class='pdsidepanel'>${wsPanelHtml()}</div>`;
  if(tab==='quick')return `<div class='pdsidepanel'>${pdQuickPanelHtml()}</div>`;
  if(tab==='templates')return `<div class='pdsidepanel'>${pdTemplatesPanelHtml()}</div>`;
  return `<div class='pdsidehint'>File browser view. Use Search, Quick, or Templates tabs when needed.</div>`;
}
function pdSidebarAugment(){
  pdSidebarStyle();wfInjectStyle();wsSearchStyle();qtStyle();
  let br=document.querySelector('.browser');if(!br)return;
  pdRemoveOldSidebarBlocks(br);
  let filehead=br.querySelector('.filehead');
  if(!filehead)return;
  filehead.insertAdjacentHTML('beforebegin',pdSidebarTabsHtml()+pdSidebarPanelHtml());
}
const render_before_v375=render;
render=function(){render_before_v375();pdSidebarAugment()};


/* ---- v3.8.5 stable preview tabs: live refresh must not reload active previews ---- */
function pdStablePreviewStyle(){
  if(document.getElementById('pdstablepreviewstyle'))return;
  let st=document.createElement('style');
  st.id='pdstablepreviewstyle';
  st.textContent=`
    .tab{min-width:92px;max-width:230px;flex:0 1 auto;overflow:hidden}
    .tab span:first-child{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1 1 auto}
    .tab .close{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;margin-left:4px;border-radius:3px;color:var(--text);opacity:.85}
    .tab .close:hover{background:rgba(164,0,0,.18);color:var(--red)}
    .compact-previewbar{min-width:0;overflow:hidden}
    .compact-previewbar b{flex:1 1 auto;min-width:0;max-width:none!important;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .compact-previewbar .typebadge,.compact-previewbar .warn{flex:0 0 auto;white-space:nowrap}
    .compact-previewbar > .btn{flex:0 0 auto;white-space:nowrap}
    .pdfembed{background:white}
  `;
  document.head.appendChild(st);
}
function pdUpdateSessionDom(){
  try{
    let pill=document.querySelector('.sessionpill');
    if(pill) pill.textContent=sessionSummary();
    let tb=document.querySelector('.titlebar');
    if(!tb) return;
    let old=tb.querySelector('.sessiondrawer');
    if(old) old.remove();
    if(state.sessionOpen){
      let wrap=document.createElement('span');
      wrap.innerHTML=renderSessionDrawer();
      tb.appendChild(wrap);
    }
  }catch(e){}
}
loadSessionLens = async function(){
  if(!P.sessionLens)return;
  try{
    state.sessionErr=null;
    state.sessionData=await api(ACTIONS.SESSION,{path:state.path});
  }catch(e){
    state.sessionErr=e.message;
  }
  // Do not call render() here. The previous behavior rebuilt the whole right pane
  // every refresh interval, which reloaded PDF iframes and other previews.
  pdUpdateSessionDom();
};
refreshLive = async function(){
  if(globalThis.workdeckFiles)return globalThis.workdeckFiles.poll();
  let before=itemMap(state.items);
  try{
    let j=await api(ACTIONS.LIST,{path:state.path});
    state.path=j.path;
    state.items=j.items||[];
    publishCurrentPath();
    let now=itemMap(state.items);
    if(P.watch||P.snapshot){state.changes=diffMaps(state.baseline||before,now)}
    state.msg='Live refresh · '+changeSummary();
    // Update only the browser/status/changebar. Never rebuild preview/editor tabs.
    if(typeof updateFileListOnly==='function') updateFileListOnly();
    else renderStatusOnly();
    installLiveWorkspace();
  }catch(e){
    state.msg='Watch failed: '+e.message;
    renderStatusOnly();
  }
  if(P.sessionLens) loadSessionLens().catch(()=>{});
};

const render_before_v385=render;
render=function(){render_before_v385();pdStablePreviewStyle()};
pdStablePreviewStyle();

/* ---- v3.8.7 persistent preview panes: tab/design clicks must not reload PDF/object previews ---- */
window.__pdStablePreview = window.__pdStablePreview || {preview:null, panes:{}, lastActive:null, initialized:false};
function pdStableTabClick(id){
  if(state.active===id){state.msg='Active tab';renderStatusOnly();return}
  state.active=id;
  pdRenderStablePreview(true);
}
function pdStableCloseClick(ev,id){
  ev.stopPropagation();
  closeTab(id);
}
renderTabs=function(){
  if(!state.tabs.length)return `<div class='tabbar'><span class='hint'>No open files</span></div>`;
  return `<div class='tabbar'>${state.tabs.map(t=>{let z=(t.zoom&&t.zoom!==1&&['image','pdf','csv'].includes(tabLang(t)))?' · '+zoomPct(t):'';return `<div class='tab ${t.id===state.active?'active':''}' title='${esc(tabKind(t)+' · '+t.path)}' onclick='pdStableTabClick("${t.id}")'><span>${tabIcon(t)} ${esc(t.name)}${z}</span>${t.dirty?'<span class="dot">●</span>':''}<span class='close' onclick='pdStableCloseClick(event,"${t.id}")'>×</span></div>`}).join('')}</div>`
};
function pdBuildPaneFor(t){
  let pane=document.createElement('div');
  pane.className='tabpane';
  pane.dataset.tabId=t.id;
  pane.style.display='none';
  pane.innerHTML=renderTabContent();
  return pane;
}
function pdSyncStablePreview(){
  let sp=window.__pdStablePreview;
  if(!sp.preview)return;
  let tb=sp.preview.querySelector('.tabbar');
  let html=renderTabs();
  if(tb) tb.outerHTML=html; else sp.preview.insertAdjacentHTML('afterbegin',html);
  let panes=sp.preview.querySelector('.tabpanes');
  if(!panes){panes=document.createElement('div');panes.className='tabpanes';sp.preview.appendChild(panes)}
  let liveIds=new Set(state.tabs.map(t=>t.id));
  Object.keys(sp.panes).forEach(id=>{if(!liveIds.has(id)){try{sp.panes[id].remove()}catch(_e){};delete sp.panes[id]}});
  state.tabs.forEach(t=>{
    if(!sp.panes[t.id]){
      let oldActive=state.active;
      state.active=t.id;
      sp.panes[t.id]=pdBuildPaneFor(t);
      state.active=oldActive;
      panes.appendChild(sp.panes[t.id]);
    }else if(!sp.panes[t.id].parentNode){
      panes.appendChild(sp.panes[t.id]);
    }
    sp.panes[t.id].style.display=(t.id===state.active)?'flex':'none';
  });
  if(!state.tabs.length){panes.innerHTML=`<div class='tabpane' style='display:flex'><div class='empty'>Select a file, or double-click to open it.<br><span class='hint'>Files open as tabs. PDF/image previews stay mounted while you use the UI.</span></div></div>`}
  sp.lastActive=state.active;
}
function pdRenderStablePreview(forceTabSync=false){
  let sp=window.__pdStablePreview;
  if(!sp.preview){
    let pv=document.querySelector('.preview');
    if(!pv)return;
    sp.preview=pv;
    sp.initialized=true;
    let body=pv.querySelector('.tabbody');
    let panes=document.createElement('div');
    panes.className='tabpanes';
    if(body){
      let pane=document.createElement('div');
      pane.className='tabpane'; pane.dataset.tabId=state.active||''; pane.style.display='flex';
      pane.innerHTML=body.innerHTML;
      panes.appendChild(pane);
      if(state.active)sp.panes[state.active]=pane;
      body.replaceWith(panes);
    }else pv.appendChild(panes);
  }
  pdSyncStablePreview();
  renderStatusOnly();
}
const render_before_v386=render;
render=function(){
  let sp=window.__pdStablePreview;
  let keep=sp&&sp.preview&&sp.preview.isConnected?sp.preview:null;
  if(keep){
    try{keep.remove()}catch(_e){}
  }
  render_before_v386();
  if(keep){
    let fresh=document.querySelector('.preview');
    if(fresh&&fresh.parentNode){fresh.replaceWith(keep);sp.preview=keep;pdSyncStablePreview()}
    else {sp.preview=null;pdRenderStablePreview()}
  }else{
    pdRenderStablePreview();
  }
  pdStablePreviewStyle();
};
// Controls that only change active preview state should not rebuild the whole desktop.
setZoom=function(value){let t=activeTab();if(!t)return;t.fit=false;t.zoom=Math.max(.25,Math.min(6,value));state.msg='Zoom '+zoomPct(t);let sp=window.__pdStablePreview;if(sp&&sp.panes&&sp.panes[t.id]){sp.panes[t.id].innerHTML=renderTabContent();pdSyncStablePreview()}else render();renderStatusOnly()}
zoomBy=function(delta){let t=activeTab();if(!t)return;setZoom(tabZoom(t)+delta)}
zoomReset=function(){setZoom(1)}
fitActive=function(){let t=activeTab();if(!t)return;t.fit=true;t.zoom=1;state.msg='Fit view';let sp=window.__pdStablePreview;if(sp&&sp.panes&&sp.panes[t.id]){sp.panes[t.id].innerHTML=renderTabContent();pdSyncStablePreview()}else render();renderStatusOnly()}
fitWidthActive=function(){let t=activeTab();if(!t)return;t.fit='width';t.zoom=1;state.msg='Fit width';let sp=window.__pdStablePreview;if(sp&&sp.panes&&sp.panes[t.id]){sp.panes[t.id].innerHTML=renderTabContent();pdSyncStablePreview()}else render();renderStatusOnly()}
togglePan=function(){let t=activeTab();if(!t)return;t.pan=!t.pan;state.msg=t.pan?'Pan mode on':'Pan mode off';let sp=window.__pdStablePreview;if(sp&&sp.panes&&sp.panes[t.id]){sp.panes[t.id].innerHTML=renderTabContent();pdSyncStablePreview()}else render();renderStatusOnly()}


/* ---- v3.8.7 stable preview layout repair ----
   v3.8.7 kept preview DOM mounted, but anonymous/old tabbody panes could remain
   visible beside the real tab pane. This repair makes the pane container a single
   stacked panel, removes stale anonymous panes, and keeps controls inside headers.
*/
function pdStableLayoutPatchStyle(){
  if(document.getElementById('pdstablelayoutpatchstyle'))return;
  let st=document.createElement('style');
  st.id='pdstablelayoutpatchstyle';
  st.textContent=`
    .preview{display:flex!important;flex-direction:column!important;min-width:0!important;overflow:hidden!important}
    .tabpanes{flex:1 1 auto;min-height:0;display:flex!important;flex-direction:column!important;overflow:hidden!important;position:relative!important;background:var(--pane)}
    .tabpane{flex:1 1 auto;min-height:0;min-width:0;flex-direction:column!important;overflow:hidden!important;width:100%!important;height:100%!important}
    .tabpane:not(.activepane){display:none!important}
    .tabpane.activepane{display:flex!important}
    .previewbar{display:flex!important;align-items:center!important;min-width:0!important;position:relative!important;z-index:2!important}
    .previewbar b{min-width:0!important;overflow:hidden!important;text-overflow:ellipsis!important;white-space:nowrap!important;max-width:none!important;flex:1 1 auto!important}
    .previewbar .typebadge,.previewbar .warn,.previewbar .ok,.previewbar .hint{flex:0 0 auto!important;white-space:nowrap!important}
    .previewbar .btn,.viewercontrols{flex:0 0 auto!important;white-space:nowrap!important}
    .tab .close{flex:0 0 auto!important;display:inline-flex!important;align-items:center;justify-content:center;min-width:16px}
  `;
  document.head.appendChild(st);
}
function changeSummary(){
  let c=state&&state.changes?state.changes:{added:[],modified:[],deleted:[]};
  return `+${(c.added||[]).length} ~${(c.modified||[]).length} -${(c.deleted||[]).length}`;
}
function pdBuildPaneFor_v387(t){
  let pane=document.createElement('div');
  pane.className='tabpane';
  pane.dataset.tabId=t.id;
  let oldActive=state.active;
  state.active=t.id;
  pane.innerHTML=['comparison','repository'].includes(t.kind)?'':renderTabContent();
  state.active=oldActive;
  globalThis.WDX?.decorate(pane,t,{
    request:args=>api(ACTIONS.PREVIEW,args),redraw:x=>pd136RefreshTabPane(x.id),
    close:closeTab,preview:it=>preview(it),git:wdGit,editable:pdCanEditFile({type:"file",name:t.name}),edit:editFile
  });
  return pane;
}
pdBuildPaneFor=pdBuildPaneFor_v387;
function pdShouldPreserveMountedPane(t){
  if(!t)return false;
  let p=t.preview||{};
  // Keep heavyweight mounted viewers alive to avoid PDF/image/browser reloads.
  // Text editors and ordinary preview panes must be rebuilt when their tab state changes
  // so saved/dirty state, preview→editor upgrades, and renamed/saved-as tabs stay correct.
  if(['comparison','repository'].includes(t.kind)||(t.kind==='preview'&&p.viewer))return true;
  return t.kind==='browser' || (t.kind==='preview' && (p.kind==='pdf' || p.kind==='image'));
}
pdSyncStablePreview=function(){
  pdStableLayoutPatchStyle();
  let sp=window.__pdStablePreview;
  if(!sp.preview)return;
  let tb=sp.preview.querySelector('.tabbar');
  let html=renderTabs();
  if(tb) tb.outerHTML=html; else sp.preview.insertAdjacentHTML('afterbegin',html);
  let panes=sp.preview.querySelector('.tabpanes');
  if(!panes){panes=document.createElement('div');panes.className='tabpanes';sp.preview.appendChild(panes)}
  let liveIds=new Set(state.tabs.map(t=>t.id));
  // Remove anonymous panes and panes for closed tabs. This prevents old controls/content
  // from showing beside the active preview.
  Array.from(panes.children).forEach(ch=>{
    let id=ch.dataset&&ch.dataset.tabId;
    if(!id || !liveIds.has(id)){
      try{ch.remove()}catch(_e){}
      if(id && sp.panes) delete sp.panes[id];
    }
  });
  Object.keys(sp.panes||{}).forEach(id=>{if(!liveIds.has(id)){try{sp.panes[id].remove()}catch(_e){};delete sp.panes[id]}});
  if(!state.tabs.length){
    panes.innerHTML=`<div class='tabpane activepane' data-tab-id='__empty'><div class='empty'>Select a file, or double-click to open it.<br><span class='hint'>Files open as tabs. PDF/image previews stay mounted while you use the UI.</span></div></div>`;
    sp.lastActive=null;
    return;
  }
  state.tabs.forEach(t=>{
    if(sp.panes[t.id] && !pdShouldPreserveMountedPane(t)){
      let oldPane=sp.panes[t.id];
      let newPane=pdBuildPaneFor(t);
      if(oldPane.parentNode) oldPane.replaceWith(newPane);
      sp.panes[t.id]=newPane;
    }
    if(!sp.panes[t.id]) sp.panes[t.id]=pdBuildPaneFor(t);
    if(!sp.panes[t.id].parentNode) panes.appendChild(sp.panes[t.id]);
    let active=t.id===state.active;
    sp.panes[t.id].classList.toggle('activepane',active);
    sp.panes[t.id].style.display=active?'flex':'none';
  });
  sp.lastActive=state.active;
};
const render_before_v387=render;
render=function(){
  pdStableLayoutPatchStyle();
  render_before_v387();
  // render_before_v387 may replace/restore preview; normalize panes once more.
  try{pdSyncStablePreview()}catch(e){state.msg='Preview layout repair failed: '+e.message;renderStatusOnly()}
};

render();

/* ---- v3.8.11 PDF-safe UI navigation: folder/sidebar clicks must not reload mounted PDF previews ----
   The previous persistent-preview repair still detached the preview DOM during full render().
   Browser PDF viewers reload when their iframe/object is detached, even if reinserted later.
   This patch avoids full renders for common navigation/actions that do not need to rebuild
   the preview pane: folder navigation, sidebar tab switches, design changes, tab activation,
   tab close, and existing-tab activation.
*/
function pdHasMountedPdfPreview(){
  try{
    let sp=window.__pdStablePreview;
    if(!sp||!sp.preview||!sp.preview.isConnected)return false;
    return !!sp.preview.querySelector('iframe.pdfembed, object[type="application/pdf"], embed[type="application/pdf"]');
  }catch(e){return false}
}
function pdUpdateSidebarOnly(){
  try{
    let br=document.querySelector('.browser');if(!br)return;
    pdRemoveOldSidebarBlocks(br);
    let filehead=br.querySelector('.filehead');
    if(filehead)filehead.insertAdjacentHTML('beforebegin',pdSidebarTabsHtml()+pdSidebarPanelHtml());
  }catch(e){state.msg='Sidebar update failed: '+e.message;renderStatusOnly()}
}
function pdUpdateDesignOnly(){try{applyWorkdeckDesign();let box=document.querySelector('.designbox');if(box)box.outerHTML=renderDesignPicker()}catch(e){state.msg='Design update failed: '+e.message;renderStatusOnly()}}
function pdUpdateBrowserOnly(){
  try{
    updateFileListOnly();
    pdSidebarAugment();
    installLiveWorkspace();
    if(typeof applySplitter==='function')applySplitter();
  }catch(e){state.msg='Browser update failed: '+e.message;renderStatusOnly()}
}
async function pdRefreshNoPreview(path=state.path,push=false){
  try{
    let j=await api(ACTIONS.LIST,{path});
    state.path=j.path;state.items=j.items||[];publishCurrentPath();state.msg='Refreshed';
    if(push){state.history=state.history.slice(0,state.hidx+1);state.history.push(state.path);state.hidx=state.history.length-1}
    pdUpdateBrowserOnly();
    return;
  }catch(e){state.msg=e.message;renderStatusOnly();return}
}
refresh=async function(path=state.path,push=false){
  if(globalThis.workdeckFiles)return globalThis.workdeckFiles.navigate(path,push);
  if(pdHasMountedPdfPreview())return pdRefreshNoPreview(path,push);
  try{let j=await api(ACTIONS.LIST,{path});state.path=j.path;state.items=j.items||[];publishCurrentPath();state.msg='Refreshed';if(push){state.history=state.history.slice(0,state.hidx+1);state.history.push(state.path);state.hidx=state.history.length-1}render();return}catch(e){state.msg=e.message;render();return}
};
goUp=async function(){if(!canGoUp()){state.msg='Workdeck boundary reached. This widget is limited to its starting folder.';renderStatusOnly();return}await refresh(parentOf(state.path),true)};
goBack=async function(){if(state.hidx<=0){state.msg='No previous folder';renderStatusOnly();return}state.hidx--;await refresh(state.history[state.hidx],false);state.msg='Back: '+state.path;renderStatusOnly()};
goForward=async function(){if(state.hidx>=state.history.length-1){state.msg='No forward folder';renderStatusOnly();return}state.hidx++;await refresh(state.history[state.hidx],false);state.msg='Forward: '+state.path;renderStatusOnly()};
pdSetSidebarTab=function(tab){
  state.sidebarTab=tab||'files';
  try{localStorage.setItem(wfKey('sidebarTab'),state.sidebarTab)}catch(e){}
  state.msg='Sidebar: '+state.sidebarTab;
  if(pdHasMountedPdfPreview()){pdUpdateSidebarOnly();renderStatusOnly();return}
  render();
};
setStyle=function(value){state.style=value;state.designMenu=false;state.msg='Style changed: '+value;if(pdHasMountedPdfPreview()){pdUpdateDesignOnly();renderStatusOnly();return}render()};
setAppearance=function(value){state.appearance=value;state.designMenu=false;state.msg='Appearance changed: '+value;if(pdHasMountedPdfPreview()){pdUpdateDesignOnly();renderStatusOnly();return}render()};
setDensity=function(value){state.density=value;state.designMenu=false;state.msg='Density changed: '+value;if(pdHasMountedPdfPreview()){pdUpdateDesignOnly();renderStatusOnly();return}render()};
toggleDesignMenu=function(ev){if(ev){ev.preventDefault();ev.stopPropagation()}state.designMenu=!state.designMenu;if(pdHasMountedPdfPreview()){pdUpdateDesignOnly();return}render()};
pdStableTabClick=function(id){
  if(state.active===id){state.msg='Active tab';renderStatusOnly();return}
  state.active=id;
  try{pdSyncStablePreview();renderStatusOnly()}catch(e){render()}
};
openTab=function(tab){
  // Save reviews are transient companions to an editor. They must not collide
  // with the one-file/one-editor-tab rule.
  let existing=null;
  if(tab.kind==='saveReview'){
    existing=state.tabs.find(t=>t.kind==='saveReview' && t.sourceTabId===tab.sourceTabId);
  }else{
    existing=state.tabs.find(t=>t.kind!=='saveReview' && t.path===tab.path && !t.untitled);
  }
  if(existing){
    if(tab.kind==='saveReview'){
      Object.assign(existing,tab,{id:existing.id,dirty:false});
      state.active=existing.id;
      try{pdSyncStablePreview();renderStatusOnly()}catch(e){render()}
      return;
    }
    if(existing.kind==='editor' && existing.dirty){state.active=existing.id;globalThis.workdeckFiles?.showPreview?.();state.msg='Already open with unsaved changes: '+existing.name;pdSyncStablePreview();renderStatusOnly();return}
    if(tab.kind==='editor' || tab.kind==='preview' || existing.kind!=='editor'){
      if(existing.kind!==tab.kind){delete existing.preview;delete existing.mode;delete existing.live;delete existing.raw;delete existing.tableState;}
      delete existing.external;delete existing.newStamp;delete existing.dismissedStamp;
      Object.assign(existing, tab, {id: existing.id, zoom: existing.zoom||tab.zoom||1, fit: existing.fit??tab.fit??false, scrollLeft: existing.scrollLeft||0, scrollTop: existing.scrollTop||0});
      pd136RefreshTabPane(existing.id);
    }
    state.active=existing.id;
    try{pdSyncStablePreview();renderStatusOnly()}catch(e){render()}
    return;
  }
  tab.id=newId();tab.zoom=tab.zoom??1;tab.fit=tab.fit??false;tab.pan=tab.pan??false;tab.scrollLeft=tab.scrollLeft??0;tab.scrollTop=tab.scrollTop??0;
  state.tabs.push(tab);state.active=tab.id;
  try{pdSyncStablePreview();renderStatusOnly()}catch(e){render()}
};
closeTab=function(id){
  let i=state.tabs.findIndex(t=>t.id===id);if(i<0)return;let t=state.tabs[i];
  if(t.saving){state.msg='Save in progress';renderStatusOnly();return}
  if(t.dirty&&!confirm('Close unsaved tab '+t.name+'?'))return;
  state.tabs.splice(i,1);
  try{let sp=window.__pdStablePreview;if(sp&&sp.panes&&sp.panes[id]){sp.panes[id].remove();delete sp.panes[id]}}catch(e){}
  if(state.active===id){let n=state.tabs[Math.max(0,i-1)]||state.tabs[0];state.active=n?n.id:null}
  try{pdSyncStablePreview();renderStatusOnly()}catch(e){render()}
};
// The top name/kind filter must never rebuild the whole desktop while typing.
// Handle the input during capture so legacy inline handlers cannot detach/recreate it.
try{
  document.addEventListener('input', function(ev){
    let t=ev.target;
    if(!t||!t.classList||!t.classList.contains('search'))return;
    ev.stopImmediatePropagation();
    pd134FilterInput(t);
  }, true);
}catch(e){}



/* ---- v3.8.11 Session + modal lifecycle fix ----
   Session Lens must not rebuild/detach preview panes, especially mounted PDFs.
   Create-new-file dialog must close immediately after a successful create even
   when preview-preserving refresh paths avoid a full render().
*/
function pdCloseDialogDomOnly(){
  try{document.querySelectorAll('.dialog').forEach(x=>x.remove())}catch(e){}
}
function pdRenderSessionOnly(){
  try{
    let tb=document.querySelector('.titlebar');
    if(!tb)return;
    let pill=tb.querySelector('.sessionpill');
    if(pill){
      pill.textContent=sessionSummary();
      pill.onclick=(ev)=>{
        ev.preventDefault();ev.stopPropagation();
        state.sessionOpen=!state.sessionOpen;
        if(state.sessionOpen&&!state.sessionData){loadSessionLens();}
        pdRenderSessionOnly();
      };
    }
    let old=tb.querySelector('.sessiondrawer');
    if(old)old.remove();
    if(state.sessionOpen){
      let wrap=document.createElement('span');
      wrap.innerHTML=renderSessionDrawer();
      tb.appendChild(wrap);
    }
  }catch(e){state.msg='Session panel failed: '+e.message;renderStatusOnly()}
}
installLiveWorkspace=function(){
  let tb=document.querySelector('.titlebar');
  if(tb&&P.sessionLens&&!tb.querySelector('.sessionpill')){
    let pill=document.createElement('button');
    pill.className='sessionpill';
    pill.type='button';
    pill.textContent=sessionSummary();
    pill.onclick=(ev)=>{
      ev.preventDefault();ev.stopPropagation();
      state.sessionOpen=!state.sessionOpen;
      if(state.sessionOpen&&!state.sessionData){loadSessionLens();}
      pdRenderSessionOnly();
    };
    tb.appendChild(pill);
  }
  pdRenderSessionOnly();
  let body=document.querySelector('.body');
  let cb=document.querySelector('.changebar');
  let cbHtml=renderChangeBar();
  if(cb){ if(cbHtml) cb.outerHTML=cbHtml; else cb.remove(); }
  else if(body&&cbHtml){ body.insertAdjacentHTML('beforebegin',cbHtml); }
  document.querySelectorAll('.row[data-path]').forEach(row=>{
    let p=row.dataset.path;
    if((state.changes.added||[]).some(x=>x.path===p))row.classList.add('change-new');
    if((state.changes.modified||[]).some(x=>x.path===p))row.classList.add('change-mod');
  });
};
loadSessionLens=async function(){
  if(!P.sessionLens)return;
  try{state.sessionErr=null;state.sessionData=await api(ACTIONS.SESSION,{path:state.path});}
  catch(e){state.sessionErr=e.message;}
  pdRenderSessionOnly();
};
createFromDialog=async function(){
  let d=state.dialog;if(!d||d.type!=='new')return;
  let name=(d.name||'').trim();
  if(!name){state.msg='Name is required';renderStatusOnly();return}
  let content=d.starter?starterFor(d.kind):'';
  state.dialog=null; closeMenuOnly(); pdCloseDialogDomOnly(); state.msg='Creating '+name+'…'; renderStatusOnly();
  try{
    let j=await api(ACTIONS.TOUCH,{path:state.path+'/'+name,content});
    pdCloseDialogDomOnly();
    await refreshListOnly(state.path);
    let it={path:j.path,name:name,type:'file',kind:typeInfo(name,'file')[1],lang:langOfName(name),size:(content||'').length,mtime:Date.now()/1000};
    state.selected=it; state.msg='Created '+name; updateFileListOnly();
    pdCloseDialogDomOnly();
    if(d.open&&isEditableName(name)) await editFile(it);
    pdCloseDialogDomOnly(); renderStatusOnly();
  }catch(e){state.msg='Create failed: '+e.message;pdCloseDialogDomOnly();renderStatusOnly()}
};
// Replace any old session pill handler that was installed during initial render.
try{installLiveWorkspace()}catch(e){}


/* ---- v3.8.11 Create-dialog + mounted PDF fix ----
   Opening the new-file dialog and changing its Kind must not call full render()
   while a PDF/object preview is mounted. Full render detaches the iframe and the
   browser PDF viewer reloads. The dialog is now drawn as a small overlay only.
   Changing Kind also updates the suggested filename/extension.
*/
function pdExtForKind(kind){return ext(defaultFor(kind||'empty'))||''}
function pdDefaultishName(name, oldKind){
  name=String(name||'').trim();
  if(!name)return true;
  if(name===defaultFor(oldKind))return true;
  // Matches unique default names such as untitled 2.py, data 3.csv, script 4.sh.
  let d=defaultFor(oldKind||'empty');
  let e=ext(d); let base=e?d.slice(0,-e.length):d;
  let rx=new RegExp('^'+escapeReg(base)+'(?: \\d+)?'+escapeReg(e)+'$');
  if(rx.test(name))return true;
  // Most common new-file default generated from Python.
  if(/^untitled(?: \d+)?\.[A-Za-z0-9_]+$/.test(name))return true;
  return false;
}
function pdNameForKindChange(name, oldKind, newKind){
  name=String(name||'').trim();
  let newDefault=defaultFor(newKind||'empty');
  let newExt=pdExtForKind(newKind);
  if(!name || pdDefaultishName(name, oldKind))return uniqueNameFrom(newDefault);
  let oldExt=ext(name);
  if(oldExt)return name.slice(0,-oldExt.length)+newExt;
  return name+newExt;
}
function pdDialogHost(){return document.querySelector('.window')||document.getElementById('app')||document.body}
function pdRedrawDialogOnly(focus=false){
  try{
    document.querySelectorAll('.dialog').forEach(x=>x.remove());
    if(!state.dialog)return;
    let host=pdDialogHost();
    host.insertAdjacentHTML('beforeend',renderDialog());
    if(focus)setTimeout(()=>{let n=document.getElementById('newname')||document.getElementById('renamename');if(n){n.focus();n.select()}},10);
  }catch(e){state.msg='Dialog update failed: '+e.message;renderStatusOnly()}
}
function pdSetNewKind(kind){
  if(!state.dialog||state.dialog.type!=='new')return;
  let old=state.dialog.kind;
  state.dialog.kind=kind;
  state.dialog.name=pdNameForKindChange(state.dialog.name, old, kind);
  if(pdHasMountedPdfPreview()){pdRedrawDialogOnly(true);renderStatusOnly();return}
  render();
}
function pdSetDialogName(value){if(state.dialog){state.dialog.name=value;state.dialog.nameTouched=true}}
function pdSetDialogBool(key,value){if(state.dialog)state.dialog[key]=!!value}
renderDialog=function(){
  let d=state.dialog;if(!d)return'';
  if(d.type==='new'){
    let opts=Object.entries(TEMPLATES).map(([k,v])=>`<option value='${k}' ${d.kind===k?'selected':''}>${v[0]} ${v[1]}</option>`).join('');
    return `<div class='dialog' onclick='event.stopPropagation()'><h3>Create new file</h3><label>Name</label><input class='field' id='newname' value='${esc(d.name)}' oninput='pdSetDialogName(this.value)'><label>Kind</label><select class='select' onchange='pdSetNewKind(this.value)'>${opts}</select><label><input type='checkbox' ${d.starter?'checked':''} onchange='pdSetDialogBool("starter",this.checked)'> Add starter template</label><label><input type='checkbox' ${d.open?'checked':''} onchange='pdSetDialogBool("open",this.checked)'> Open after create</label><div class='hint'>Default is an empty file. Changing Kind updates the filename extension.</div><div class='dialogrow'><button class='btn' onclick='closeDialog()'>Cancel</button><button class='btn' onclick='createFromDialog()'>Create</button></div></div>`;
  }
  if(d.type==='rename')return `<div class='dialog' onclick='event.stopPropagation()'><h3>Rename</h3><label>New name</label><input class='field' id='renamename' value='${esc(d.name)}' oninput='state.dialog.name=this.value'><div class='dialogrow'><button class='btn' onclick='closeDialog()'>Cancel</button><button class='btn' onclick='renameFromDialog()'>Rename</button></div></div>`;
  if(d.type==='saveas')return `<div class='dialog' onclick='event.stopPropagation()'><h3>Save untitled file</h3><label>File name</label><input class='field' id='renamename' value='${esc(d.name)}' oninput='state.dialog.name=this.value'><div class='hint'>Saved inside the current Workdeck folder.</div><div class='dialogrow'><button class='btn' onclick='closeDialog()'>Cancel</button><button class='btn' onclick='saveAsFromDialog()'>Save</button></div></div>`;
  return'';
};
showNewFileDialog=function(kind='python'){
  state.dialog={type:'new',kind,name:uniqueNameFrom(defaultFor(kind)),starter:false,open:true,nameTouched:false};
  closeMenuOnly();
  state.msg='Create new '+(TEMPLATES[kind]?.[1]||'file');
  if(pdHasMountedPdfPreview()){pdRedrawDialogOnly(true);renderStatusOnly();return}
  render();
};
closeDialog=function(){
  state.dialog=null;
  if(pdHasMountedPdfPreview()){pdCloseDialogDomOnly();renderStatusOnly();return}
  render();
};
createFromDialog=async function(){
  let d=state.dialog;if(!d||d.type!=='new')return;
  let name=(d.name||'').trim();
  if(!name){state.msg='Name is required';renderStatusOnly();return}
  let content=d.starter?starterFor(d.kind):'';
  state.dialog=null; closeMenuOnly(); pdCloseDialogDomOnly(); state.msg='Creating '+name+'…'; renderStatusOnly();
  try{
    let j=await api(ACTIONS.TOUCH,{path:state.path+'/'+name,content});
    // Update only the browser/list. Never call full render here; it reloads PDFs.
    await refreshListOnly(state.path);
    let it={path:j.path,name:name,type:'file',kind:typeInfo(name,'file')[1],lang:langOfName(name),size:(content||'').length,mtime:Date.now()/1000};
    state.selected=it; state.msg='Created '+name; updateFileListOnly(); pdCloseDialogDomOnly();
    if(d.open&&isEditableName(name)) await editFile(it);
    pdCloseDialogDomOnly(); renderStatusOnly();
  }catch(e){state.msg='Create failed: '+e.message;pdCloseDialogDomOnly();renderStatusOnly()}
};



/* ---- v3.8.11 Session Lens stability + design-neutral styling ----
   Filter buttons affect only the Activity Timeline list inside Session Lens.
   They must not call full render(), because full render can detach mounted PDF iframes.
   Keep Session Lens readable across all Workdeck designs.
*/
function pdSessionStabilityStyle(){
  if(document.getElementById('pdsessionstabilitystyle'))return;
  let st=document.createElement('style');
  st.id='pdsessionstabilitystyle';
  st.textContent=`
  .sessiondrawer{position:absolute;right:10px;top:32px;z-index:50;width:min(560px,calc(100% - 28px));max-height:min(560px,calc(100vh - 180px));overflow:auto;background:var(--paper,#fbfaf3)!important;color:var(--fg,#111)!important;border:1px solid var(--blue,#6a9ed6)!important;box-shadow:0 8px 20px rgba(0,0,0,.18);border-radius:6px;padding:8px;font-family:ui-sans-serif,system-ui,Arial,sans-serif;font-size:12px;line-height:1.35}
  .sessiondrawer *{box-sizing:border-box}.sessiondrawer h3{margin:0 0 6px 0;font-size:13px;color:var(--fg,#111)}
  .sessiondrawer .sessiongrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;align-items:start}.sessiondrawer .activitybox{grid-column:1/-1}
  .sessiondrawer .sessionbox{background:rgba(255,255,255,.72);color:var(--fg,#111);border:1px solid var(--line2,#b9cbe2);border-radius:5px;padding:8px;min-width:0;overflow:hidden}
  .sessiondrawer .kv{display:grid;grid-template-columns:max-content 1fr;gap:2px 10px;font-family:ui-monospace,monospace;font-size:12px}.sessiondrawer .hint{color:var(--muted,#666);font-size:12px}.sessiondrawer .snapshotlist{white-space:pre-wrap;overflow-wrap:anywhere;font-family:ui-monospace,monospace;font-size:12px;margin-top:4px}
  .activityfilters{display:flex;gap:5px;flex-wrap:wrap;margin:6px 0}.activityfilters .activefilter{background:var(--sel,#d8eaff)!important;font-weight:800}.activityfilters .btn:disabled{opacity:.45;cursor:not-allowed}.activityrow{border-left:3px solid var(--blue,#6a9ed6);white-space:normal}.activityexplain{margin:4px 0 6px 0;color:var(--muted,#666)}
  .activityfilegroup{margin-top:6px;padding:5px;border:1px solid var(--line2,#bbb);background:rgba(255,255,255,.35);border-radius:3px}.activityfile{display:flex;justify-content:space-between;gap:8px;align-items:center;padding:2px 0;font-family:ui-monospace,monospace;font-size:12px}.activityfile span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  @media(max-width:900px){.sessiondrawer{left:8px;right:8px;width:auto}.sessiondrawer .sessiongrid{grid-template-columns:1fr}}
  `;
  document.head.appendChild(st);
}
pdSessionStabilityStyle();

function pdFilteredActivityRows(act){
  let events=(act&&act.events)||[];
  let filtered=events.filter(activityPass).slice(0,12);
  return filtered;
}
function pdActivityFilterCount(act,f){
  let old=state.activityFilter;
  state.activityFilter=f;
  let n=((act&&act.events)||[]).filter(activityPass).length;
  state.activityFilter=old;
  return n;
}
// Filters update only Session Lens. They do not rebuild the desktop/preview pane.
setActivityFilter=function(f){
  state.activityFilter=f||'all';
  if(typeof pdRenderSessionOnly==='function')pdRenderSessionOnly();
  renderStatusOnly();
};

// Override the filter-button builder part without changing the rest of the data model.
const pdRenderSessionDrawer_3811_base = renderSessionDrawer;
renderSessionDrawer=function(){
  let html=pdRenderSessionDrawer_3811_base();
  try{
    let d=state.sessionData;
    if(!state.sessionOpen||!d||state.sessionErr)return html;
    let act=d.activity||{};
    let total=(act.events||[]).length;
    let filters=['all','cells','terminal','files','errors'];
    let buttons=filters.map(f=>{
      let n=pdActivityFilterCount(act,f);
      let disabled=total===0||n===0;
      let label=f+(total?` ${n}`:'');
      return `<button class='btn tinybtn ${state.activityFilter===f?'activefilter':''}' ${disabled?'disabled':''} onclick='setActivityFilter("${f}")' title='Show ${f} activity timeline entries'>${label}</button>`;
    }).join('');
    let explain= total
      ? `<div class='activityexplain'>These buttons filter only the Activity Timeline entries below. CPU/RAM and workspace panels stay unchanged.</div>`
      : `<div class='activityexplain'>No timeline events yet. Set <code>monitor_cells=True</code> in your workspace cell and execute cells, or open Terminal and change files.</div>`;
    html=html.replace(/<div class='activityfilters'>[\s\S]*?<\/div>/, `<div class='activityfilters'>${buttons}</div>${explain}`);
  }catch(e){
    state.msg='Session filter render failed: '+e.message;
  }
  return html;
};

/* ---- v3.8.12 Compact Session Lens ----
   Session Lens is now a compact tabbed panel. Top-level tabs choose which
   part of the session to view. Activity filters live only in Activity.
   Updating Session Lens must not touch preview tabs/PDF iframes.
*/
state.sessionSection = state.sessionSection || 'overview';
function pdCompactSessionStyle(){
  if(document.getElementById('pdcompactsessionstyle'))return;
  let st=document.createElement('style');
  st.id='pdcompactsessionstyle';
  st.textContent=`
  .sessiondrawer{display:flex!important;flex-direction:column!important;gap:0!important;width:min(520px,calc(100% - 28px))!important;max-height:min(460px,calc(100vh - 180px))!important;padding:0!important;overflow:hidden!important;background:#f7f8fb!important;color:#111!important;border:1px solid #86a8d8!important;border-radius:8px!important;box-shadow:0 10px 24px rgba(0,0,0,.22)!important;font-family:ui-sans-serif,system-ui,Arial,sans-serif!important;font-size:12px!important;line-height:1.35!important}
  .pdsession-head{display:flex;align-items:center;gap:6px;padding:7px 8px;border-bottom:1px solid #c9d7e8;background:#eef5ff;flex:0 0 auto;color:#111}.pdsession-title{font-weight:800;margin-right:auto}.pdsession-head .btn{font-size:12px;padding:2px 8px}
  .pdsession-tabs{display:flex;gap:4px;flex-wrap:wrap;padding:6px 8px;border-bottom:1px solid #d9e1ec;background:#f7fbff;flex:0 0 auto}.pdsession-tab{border:1px solid #b7c9dd;background:#fff;border-radius:999px;padding:3px 8px;font-size:12px;cursor:pointer;color:#111}.pdsession-tab.active{background:#d9ebff;border-color:#6b9dd8;font-weight:800}.pdsession-tab:disabled{opacity:.5;cursor:not-allowed}
  .pdsession-body{padding:8px;overflow:auto;min-height:150px;max-height:340px;flex:1 1 auto;background:#fbfbfd;color:#111}.pdsession-compactgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.pdsession-card{background:#fff;border:1px solid #d2ddeb;border-radius:6px;padding:8px;min-width:0;overflow:hidden;color:#111}.pdsession-card h3{font-size:13px;margin:0 0 6px 0;color:#111}.pdsession-mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px}.pdsession-hint{color:#5f6670;font-size:12px;margin:4px 0}.pdsession-row{padding:6px 0;border-top:1px solid #edf1f6}.pdsession-row:first-child{border-top:0}.pdsession-pillrow{display:flex;gap:5px;flex-wrap:wrap;margin:4px 0 8px}.pdsession-pill{border:1px solid #b7c9dd;background:#fff;border-radius:999px;padding:3px 8px;font-size:12px;cursor:pointer}.pdsession-pill.active{background:#d9ebff;border-color:#6b9dd8;font-weight:800}.pdsession-pill:disabled{opacity:.45;cursor:not-allowed}.pdsession-files{margin-top:4px;border-left:3px solid #b7c9dd;padding-left:6px}.pdsession-file{display:flex;gap:8px;justify-content:space-between;align-items:center;font-family:ui-monospace,monospace;font-size:12px;padding:2px 0}.pdsession-file span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.pdsession-sectiontitle{font-weight:800;margin:2px 0 6px}
  @media(max-width:900px){.sessiondrawer{left:8px!important;right:8px!important;width:auto!important}.pdsession-compactgrid{grid-template-columns:1fr}.pdsession-body{max-height:320px}}
  `;
  document.head.appendChild(st);
}
pdCompactSessionStyle();

async function exportSessionReport(format='markdown'){
  if(!P.sessionLens)return;
  try{
    state.msg='Preparing Session Report…';
    renderStatusOnly();
    let report=await api(ACTIONS.SESSION_EXPORT,{path:state.path,format,event_limit:40});
    let text=String(report.text||'');
    if(!text)throw new Error('Session report was empty.');
    let mime=report.mime||'text/plain';
    let name=report.filename||('workdeck_session_report.'+(format==='json'?'json':'md'));
    let blob=new Blob([text],{type:mime});
    let url=URL.createObjectURL(blob);
    let a=document.createElement('a');
    a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
    state.msg='Exported '+name;
    renderStatusOnly();
  }catch(e){state.msg='Session Report export failed: '+workdeckErrorMessage(e);renderStatusOnly();}
}

function pdSetSessionSection(name){state.sessionSection=name||'overview';pdRenderSessionOnly();}
function pdSessionActivityFilter(name){state.activityFilter=name||'all';pdRenderSessionOnly();}
function pdKv(rows){return `<div class='kv'>${rows.map(r=>`<div>${esc(r[0])}</div><div>${r[1]}</div>`).join('')}</div>`}
function pdMiniMeter(label,val){return typeof meter==='function'?meter(label,val):`<div>${esc(label)} ${esc(val)}%</div>`}
function pdSessionFileGroups(files){
  files=files||{};
  let groups=[['Created',files.created||[]],['Modified',files.modified||[]],['Deleted',files.deleted||[]]].filter(g=>g[1].length);
  if(!groups.length)return '';
  return `<div class='pdsession-files'>${groups.map(([name,list])=>`<div class='pdsession-sectiontitle'>${esc(name)}</div>${list.slice(0,8).map(f=>{let p=typeof f==='string'?f:(f.path||f.relative||'');return `<div class='pdsession-file'><span title='${esc(p)}'>${esc(p)}</span><button class='btn tinybtn' data-copy-path="${esc(p)}" onclick='navigator.clipboard&&navigator.clipboard.writeText(this.dataset.copyPath)'>Copy</button></div>`}).join('')}`).join('')}</div>`;
}
function pdActivityEvents(act){
  let old=state.activityFilter||'all';
  let events=((act&&act.events)||[]);
  function pass(a,f){let c=a.file_counts||{};if(f==='all')return true;if(f==='cells')return a.type==='cell';if(f==='terminal')return a.type==='terminal';if(f==='files')return !!(c.created||c.modified||c.deleted);if(f==='errors')return a.status==='error';return true}
  return events.filter(a=>pass(a,old)).slice(0,24);
}
function pdActivityFilterButtons(act){
  let events=((act&&act.events)||[]);
  if(!events.length)return `<div class='pdsession-hint'>No activity yet. Set <code>monitor_cells=True</code> in your workspace cell and execute cells, or open Terminal and change files.</div>`;
  let filters=['all','cells','terminal','files','errors'];
  function count(f){let c=0;for(let a of events){let fc=a.file_counts||{};if(f==='all'||(f==='cells'&&a.type==='cell')||(f==='terminal'&&a.type==='terminal')||(f==='files'&&!!(fc.created||fc.modified||fc.deleted))||(f==='errors'&&a.status==='error'))c++;}return c}
  return `<div class='pdsession-hint'>Filters apply only to timeline entries below.</div><div class='pdsession-pillrow'>${filters.map(f=>{let n=count(f);return `<button class='pdsession-pill ${(state.activityFilter||'all')===f?'active':''}' ${n?'':'disabled'} onclick='pdSessionActivityFilter("${f}")'>${f} ${n}</button>`}).join('')}</div>`;
}
function pdRenderOverview(d){
  let p=d.process||{}, w=d.workspace||{}, disk=d.disk||{}, cm=d.cell_monitor||{}, tm=d.terminal||{}, act=d.activity||{}, mem=p.memory||{};
  return `<div class='pdsession-compactgrid'>
    <div class='pdsession-card'><h3>Resources</h3>${pdKv([['CPU',esc((p.cpu_percent_total!=null?Math.round(p.cpu_percent_total)+'%':'n/a'))],['RAM',mem.used_bytes?fmtBytes(mem.used_bytes):fmtBytes(p.kernel_rss_bytes||0)],['Disk free',fmtBytes(disk.free_bytes)],['Kernel RSS',fmtBytes(p.kernel_rss_bytes||0)]])}</div>
    <div class='pdsession-card'><h3>Workspace</h3>${pdKv([['Files',esc(w.files||0)],['Folders',esc(w.folders||0)],['Size',fmtBytes(w.size_bytes)],['Scan',esc(w.truncated?'truncated':'complete')]])}</div>
    <div class='pdsession-card'><h3>Monitor</h3>${pdKv([['Monitor',cm.enabled?'on':'off'],['Recorded',esc(cm.total_events||0)],['Current',cm.running?'running':'idle']])}<div class='pdsession-hint'>Use the Cells tab for notebook details and Activity for file changes.</div></div>
    <div class='pdsession-card'><h3>Terminal</h3>${pdKv([['Sessions',esc(tm.total_sessions||0)],['Activity',esc(act.terminal_sessions||0)]])}<div class='pdsession-hint'>Use the Terminal tab for details.</div></div>
    <div class='pdsession-card'><h3>Activity</h3>${pdKv([['Total events',esc(act.total_events||0)],['Cell events',esc(act.cell_events||0)],['File events',esc(act.file_events||0)],['Errors',esc(act.error_events||0)]])}</div>
  </div>`;
}
function pdRenderActivity(d){
  let act=d.activity||{};let rows=pdActivityEvents(act);
  let body=rows.map(a=>{let c=a.file_counts||{};let dur=a.duration_seconds!=null?` · ${Number(a.duration_seconds).toFixed(2)}s`:'';let mem=a.memory_delta_bytes!=null?` · ${a.memory_delta_bytes>=0?'+':''}${fmtBytes(a.memory_delta_bytes)}`:'';let extra=a.type==='terminal'?` · cmds ${esc(a.command_count||0)}`:mem;let badge=a.status==='error'?'⚠':(a.status==='running'?'●':'OK');let files=activityFileBlock?activityFileBlock(a):'';return `<div class='pdsession-row'><b>${esc(a.label||a.type||'event')}</b> <span class='typebadge'>${esc(a.type||'event')}</span> ${badge}${dur}${extra}${files}</div>`}).join('')||'<div class="pdsession-hint">No matching timeline entries.</div>';
  return `<div class='pdsession-card'><h3>Activity Timeline</h3>${pdKv([['Total',esc(act.total_events||0)],['Cells',esc(act.cell_events||0)],['Terminal',esc(act.terminal_sessions||0)],['Files',esc(act.file_events||0)],['Errors',esc(act.error_events||0)]])}${pdActivityFilterButtons(act)}${body}</div>`;
}
function pdRenderCells(d){
  let cm=d.cell_monitor||{};let rows=(cm.events||[]).slice(0,20).map(ev=>{let files=ev.files||{};let fc=(files.created||[]).length,fm=(files.modified||[]).length,fd=(files.deleted||[]).length;let mem=ev.memory_delta_bytes==null?'mem n/a':((ev.memory_delta_bytes>=0?'+':'')+fmtBytes(ev.memory_delta_bytes));return `<div class='pdsession-row'><b>Cell ${esc(ev.execution_count||'?')}</b> ${ev.status==='error'?'⚠':'OK'} · ${esc(ev.duration_seconds)}s · ${mem} · files +${fc} ~${fm} -${fd}${pdSessionFileGroups(files)}</div>`}).join('')||'<div class="pdsession-hint">Cell monitor is off or no cells were recorded. Set <code>monitor_cells=True</code> in your workspace cell, then execute notebook cells.</div>';
  return `<div class='pdsession-card'><h3>Cells</h3>${pdKv([['Monitor',cm.enabled?'on':'off'],['Recorded events',esc(cm.total_events||0)],['Current cell',cm.running?'running':'idle']])}${rows}</div>`;
}
function pdRenderTerminal(d){
  let tm=d.terminal||{};let rows=(tm.sessions||[]).map(t=>{let files=t.files||{};return `<div class='pdsession-row'><b>Terminal ${esc(String(t.terminal_id||'').slice(0,8))}</b> ${t.alive?'running':'stopped'} · pid ${esc(t.pid)} · cmds ${esc(t.command_count||0)} · cwd ${esc(t.cwd||'')}${pdSessionFileGroups(files)}</div>`}).join('')||'<div class="pdsession-hint">No terminal sessions yet. Select Terminal to start one.</div>';
  return `<div class='pdsession-card'><h3>Terminal</h3>${pdKv([['Sessions',esc(tm.total_sessions||0)]])}${rows}</div>`;
}
function pdRenderResources(d){
  let p=d.process||{}, disk=d.disk||{}, mem=p.memory||{}, cores=(p.cpu_percent_per_core||[]).map((v,i)=>pdMiniMeter('Core '+i,v)).join('')||'<div class="pdsession-hint">Install workdeck[resources] for per-core CPU/RAM stats.</div>';
  return `<div class='pdsession-compactgrid'><div class='pdsession-card'><h3>CPU per core</h3>${cores}</div><div class='pdsession-card'><h3>Memory / Disk</h3>${mem.percent_used!=null?pdMiniMeter('RAM',mem.percent_used):'<div class="pdsession-hint">RAM requires psutil.</div>'}${pdMiniMeter('Disk',disk.percent_used||0)}${pdKv([['Disk free',fmtBytes(disk.free_bytes)],['Kernel RSS',fmtBytes(p.kernel_rss_bytes||0)],['PID',esc(p.pid)],['Python',esc(p.python||'')]])}</div></div>`;
}
function pdRenderFiles(d){
  let w=d.workspace||{};let largest=(w.largest_files||[]).slice(0,10).map(x=>`<div class='pdsession-file'><span>${esc(x.relative)}</span><span>${fmtBytes(x.size)}</span></div>`).join('')||'<div class="pdsession-hint">No largest-file data.</div>';let newest=(w.newest_files||[]).slice(0,10).map(x=>`<div class='pdsession-file'><span>${esc(x.relative)}</span><span>${new Date(x.mtime*1000).toLocaleTimeString()}</span></div>`).join('')||'<div class="pdsession-hint">No newest-file data.</div>';
  return `<div class='pdsession-compactgrid'><div class='pdsession-card'><h3>Workspace</h3>${pdKv([['Root',esc(w.root||'')],['Files',esc(w.files||0)],['Folders',esc(w.folders||0)],['Size',fmtBytes(w.size_bytes)],['Scan',esc(w.truncated?'truncated':'complete')]])}</div><div class='pdsession-card'><h3>Largest files</h3>${largest}</div><div class='pdsession-card'><h3>Newest files</h3>${newest}</div></div>`;
}
renderSessionDrawer=function(){
  pdCompactSessionStyle();
  if(!state.sessionOpen)return'';
  let d=state.sessionData, err=state.sessionErr;
  let sections=['overview','activity','cells','terminal','resources','files'];
  if(!sections.includes(state.sessionSection))state.sessionSection='overview';
  let tabs=sections.map(s=>`<button class='pdsession-tab ${state.sessionSection===s?'active':''}' onclick='pdSetSessionSection("${s}")'>${s[0].toUpperCase()+s.slice(1)}</button>`).join('');
  let body='';
  if(err) body=`<div class='pdsession-card'><b>Session Lens error</b><br><span class='danger'>${esc(err)}</span></div>`;
  else if(!d) body=`<div class='pdsession-card'>Loading Session Lens…</div>`;
  else if(state.sessionSection==='activity') body=pdRenderActivity(d);
  else if(state.sessionSection==='cells') body=pdRenderCells(d);
  else if(state.sessionSection==='terminal') body=pdRenderTerminal(d);
  else if(state.sessionSection==='resources') body=pdRenderResources(d);
  else if(state.sessionSection==='files') body=pdRenderFiles(d);
  else body=pdRenderOverview(d);
  return `<div class='sessiondrawer' onclick='event.stopPropagation()'><div class='pdsession-head'><span class='pdsession-title'>Session Lens</span><button class='btn tinybtn' onclick='loadSessionLens()'>Refresh</button><button class='btn tinybtn' onclick='exportSessionReport("markdown")' title='Download a Markdown Session Report'>Export</button><button class='btn tinybtn' onclick='state.sessionOpen=false;pdRenderSessionOnly()'>Close</button></div><div class='pdsession-tabs'>${tabs}</div><div class='pdsession-body'>${body}</div></div>`;
};
// Preserve internal scroll position when automatic session refresh updates data.
const pdRenderSessionOnly_3812_base = pdRenderSessionOnly;
pdRenderSessionOnly=function(){
  let old=document.querySelector('.sessiondrawer .pdsession-body');
  let top=old?old.scrollTop:0;
  pdRenderSessionOnly_3812_base();
  let body=document.querySelector('.sessiondrawer .pdsession-body');
  if(body)body.scrollTop=top;
};


/* ---- v3.8.14 Session Lens Anchor Fix ----
   Session Lens is anchored to the Workdeck frame, not to the moving Session
   pill inside the title bar. Repeated clicks/refreshes must not push layout or
   drift left. The panel is appended directly under .window as an absolute
   overlay and never participates in titlebar flex layout.
*/
function pdSessionAnchorStyle(){
  if(document.getElementById('pd-session-anchor-style'))return;
  const st=document.createElement('style');st.id='pd-session-anchor-style';
  st.textContent=`
    #app .window{position:relative!important;overflow:hidden!important}
    #app .titlebar{position:relative!important;overflow:visible!important}
    #app .sessionpill{flex:0 0 auto!important;max-width:min(480px,45%)!important;overflow:hidden!important;text-overflow:ellipsis!important}
    #app .sessiondrawer.sessiondrawer-anchored{
      position:absolute!important;
      top:32px!important;
      right:10px!important;
      left:auto!important;
      bottom:auto!important;
      width:min(560px,calc(100% - 20px))!important;
      max-width:560px!important;
      max-height:calc(100% - 48px)!important;
      box-sizing:border-box!important;
      margin:0!important;
      transform:none!important;
      z-index:1000!important;
    }
    #app .session-anchor-layer{position:absolute!important;inset:0!important;pointer-events:none!important;z-index:999!important}
    #app .session-anchor-layer .sessiondrawer{pointer-events:auto!important}
    @media (max-width:720px){#app .sessiondrawer.sessiondrawer-anchored{left:8px!important;right:8px!important;width:auto!important;max-width:none!important}}
  `;
  document.head.appendChild(st);
}
function pdSessionHost(){
  pdSessionAnchorStyle();
  const win=document.querySelector('#app .window')||document.querySelector('.window');
  if(!win)return null;
  let host=win.querySelector(':scope > .session-anchor-layer');
  if(!host){host=document.createElement('div');host.className='session-anchor-layer';win.appendChild(host)}
  return host;
}
function pdCleanStraySessionDrawers(){
  const host=document.querySelector('#app .window > .session-anchor-layer');
  document.querySelectorAll('.sessiondrawer').forEach(d=>{if(!host||!host.contains(d))d.remove()});
  document.querySelectorAll('.titlebar > span').forEach(s=>{if(!s.textContent.trim()&&!s.children.length)s.remove()});
}
const renderSessionDrawer_3813_base=renderSessionDrawer;
renderSessionDrawer=function(){
  let html=renderSessionDrawer_3813_base();
  if(!html)return '';
  if(html.includes('sessiondrawer-anchored'))return html;
  return html.replace("class='sessiondrawer'","class='sessiondrawer sessiondrawer-anchored'").replace('class="sessiondrawer"','class="sessiondrawer sessiondrawer-anchored"');
};
pdRenderSessionOnly=function(){
  try{
    pdSessionAnchorStyle();
    const win=document.querySelector('#app .window')||document.querySelector('.window');
    const tb=win?win.querySelector('.titlebar'):document.querySelector('.titlebar');
    if(!tb)return;
    let pill=tb.querySelector('.sessionpill');
    if(pill){
      pill.textContent=sessionSummary();
      pill.onclick=(ev)=>{
        ev.preventDefault();ev.stopPropagation();
        state.sessionOpen=!state.sessionOpen;
        if(state.sessionOpen&&!state.sessionData){loadSessionLens();}
        pdRenderSessionOnly();
      };
    }
    pdCleanStraySessionDrawers();
    const host=pdSessionHost();
    if(!host)return;
    let oldBody=host.querySelector('.sessiondrawer .pdsession-body');
    let oldScroll=oldBody?oldBody.scrollTop:0;
    host.innerHTML='';
    if(state.sessionOpen){
      host.insertAdjacentHTML('beforeend', renderSessionDrawer());
      let body=host.querySelector('.sessiondrawer .pdsession-body');
      if(body)body.scrollTop=oldScroll;
    }
  }catch(e){state.msg='Session panel failed: '+e.message;renderStatusOnly&&renderStatusOnly()}
};
const installLiveWorkspace_3813_base=installLiveWorkspace;
installLiveWorkspace=function(){
  installLiveWorkspace_3813_base();
  pdRenderSessionOnly();
};


/* ---- v3.8.14 context-menu cleanup ---- */
function pdCloseMenusAndDialogs(){state.menu=null;try{closeMenuOnly()}catch(e){};try{document.querySelectorAll('.menu,.dialog').forEach(x=>x.remove())}catch(e){} }
const deleteItem_3814_base=deleteItem;
deleteItem=async function(it){
  if(!it)return;
  if(state.tabs.some(t=>(t.path===it.path||String(t.path||'').startsWith(it.path+'/'))&&(t.dirty||t.saving))){
    state.msg='Save or close modified tabs before deleting this item.';renderStatusOnly();return;
  }
  if(!confirm('Delete '+it.name+'?')){pdCloseMenusAndDialogs();return}
  pdCloseMenusAndDialogs();
  try{
    const removed=await api(ACTIONS.DELETE,{path:it.path});
    state.tabs=state.tabs.filter(t=>{
      if(!pdRelated(t.path,it.path))return true;
      if(!t.dirty&&!t.saving)return false;
      t.untitled=true;t.path='untitled://'+newId();t.dirty=true;return true;
    });
    if(state.active&&!state.tabs.some(t=>t.id===state.active)){let n=state.tabs[0];state.active=n?n.id:null}
    state.selected=null;state.msg='Moved to trash: '+it.name;
    pdSyncStablePreview();
    window.workdeckCheckpoint?.();
    trashNotice(removed.trash_id);
    if(typeof refreshListOnly==='function'){await refreshListOnly(state.path);updateFileListOnly();renderStatusOnly();}
    else await refresh(state.path,false);
  }catch(e){pdCloseMenusAndDialogs();state.msg='Delete failed: '+e.message;renderStatusOnly&&renderStatusOnly()}
};
const duplicateItem_3814_base=duplicateItem;
duplicateItem=async function(it){pdCloseMenusAndDialogs();return duplicateItem_3814_base(it)};
const renameFromDialog_3814_base=renameFromDialog;
renameFromDialog=async function(){pdCloseMenusAndDialogs();return renameFromDialog_3814_base()};



/* ---- v3.8.15 double-click open ---- */
const selectItem_before_v3815=selectItem;
selectItem=function(it,el){
  if(clickTimer){clearTimeout(clickTimer);clickTimer=null}
  state.selected=it;
  state.msg=(it&&it.name?it.name:'Selected')+' selected · double-click to open';
  document.querySelectorAll('.row.selected').forEach(r=>r.classList.remove('selected'));
  if(el)el.classList.add('selected');
  renderStatusOnly();
};

/* ---- v3.8.16 UI cleanup + filename hygiene ----
   - Generated names use underscores instead of spaces: untitled_2.py.
   - Remove the old vertical info rail; the sidebar tabs are now the main navigation.
   - Keep this as layout/CSS only so it cannot disturb preview/PDF lifecycle.
*/
function pdSlugNamePart(s){
  return String(s||'untitled').trim().replace(/\s+/g,'_').replace(/[^A-Za-z0-9._-]+/g,'_').replace(/_+/g,'_').replace(/^_+|_+$/g,'') || 'untitled';
}
function pdFilenameNoSpaces(name){
  name=String(name||'untitled.txt').trim();
  let e=ext(name);
  let base=e?name.slice(0,-e.length):name;
  return pdSlugNamePart(base)+(e||'');
}
uniqueNameFrom=function(name){
  name=pdFilenameNoSpaces(name);
  let used=new Set((state.items||[]).map(x=>x.name));
  if(!used.has(name))return name;
  let e=ext(name); let base=e?name.slice(0,-e.length):name;
  for(let i=2;i<10000;i++){
    let c=base+'_'+i+e;
    if(!used.has(c))return c;
  }
  return base+'_'+Date.now()+e;
};
// Accept both old space defaults and new underscore defaults as auto-generated names.
const pdDefaultishName_before_v3816 = (typeof pdDefaultishName==='function') ? pdDefaultishName : null;
pdDefaultishName=function(name, oldKind){
  name=String(name||'').trim();
  if(!name)return true;
  if(pdDefaultishName_before_v3816 && pdDefaultishName_before_v3816(name, oldKind))return true;
  let d=pdFilenameNoSpaces(defaultFor(oldKind||'empty'));
  let e=ext(d); let base=e?d.slice(0,-e.length):d;
  let rx=new RegExp('^'+escapeReg(base)+'(?:[_ ]\\d+)?'+escapeReg(e)+'$');
  if(rx.test(name))return true;
  if(/^untitled(?:[_ ]\d+)?\.[A-Za-z0-9_]+$/.test(name))return true;
  return false;
};
// Folder names should also avoid spaces when Workdeck auto-generates them.
createFolder=async function(){
  let name=uniqueNameFrom('New_Folder');
  state.msg='Creating '+name+'…';renderStatusOnly();
  try{await api(ACTIONS.MKDIR,{path:state.path+'/'+name});await refreshListOnly(state.path);state.msg='Created folder '+name;updateFileListOnly();renderStatusOnly()}
  catch(e){state.msg='Create folder failed: '+e.message;renderStatusOnly()}
};
function pdUiCleanupStyle(){
  if(document.getElementById('pduicleanup3816'))return;
  let st=document.createElement('style');
  st.id='pduicleanup3816';
  st.textContent=`
    /* Hide the old icon rail. Files/Search/Quick/Templates tabs now carry navigation. */
    #app .sidebar.rail{display:none!important;width:0!important;min-width:0!important;padding:0!important;border:0!important;overflow:hidden!important}
    #app .compact-body{grid-template-columns:1fr!important}
    #app .content{grid-column:1/-1!important}
    #app .browser{min-width:0!important}
  `;
  document.head.appendChild(st);
}
function pdRemoveLegacyRail(){
  pdUiCleanupStyle();
  try{
    document.querySelectorAll('.sidebar.rail').forEach(n=>n.remove());
    document.querySelectorAll('.compact-body').forEach(n=>n.classList.remove('compact-body'));
  }catch(e){}
}
const render_before_v3816=render;
render=function(){render_before_v3816();pdRemoveLegacyRail()};
pdRemoveLegacyRail();


/* ---- v1.0.0 desktop edit/context-menu polish ----
   Finalized edit/menu behavior is now defined in the main openItem/editFile
   implementations above. Keep only the final toolbar/menu rendering here so
   late UI features (backups, pins, snippet labels, properties) are composed in
   one place instead of chained through another v1.0.0 wrapper.
*/
function pdEditButtonForTab(t){
  if(!t || t.kind!=='preview' || !P.editor || !isEditableName(t.name||''))return '';
  return `<button class='btn' onclick='editFile({path:activeTab().path,name:activeTab().name,type:"file"})'>Edit</button>`;
}
const renderTabContent_before_v100 = renderTabContent;
renderTabContent = function(){
  let t=activeTab();
  let html=renderTabContent_before_v100();
  if(t && t.kind==='preview' && P.editor && isEditableName(t.name||'') && html.includes("<button class='btn' onclick='toggleFind()'>Find</button>")){
    html=html.replace("<button class='btn' onclick='toggleFind()'>Find</button>", pdEditButtonForTab(t)+"<button class='btn' onclick='toggleFind()'>Find</button>");
  } else if(t && t.kind==='preview' && P.editor && isEditableName(t.name||'') && html.includes("<button class='btn' onclick='closeTab(state.active)'>Close</button>")){
    html=html.replace("<button class='btn' onclick='closeTab(state.active)'>Close</button>", pdEditButtonForTab(t)+"<button class='btn' onclick='closeTab(state.active)'>Close</button>");
  }
  return html;
};
function pdMenuButton(label, js, cls=''){
  return `<button ${cls?`class='${cls}'`:''} onclick='const __pd_it=state.menu&&state.menu.it; closeMenuOnly(); ${js}'>${label}</button>`;
}
renderMenu = function(){
  let m=state.menu;if(!m)return'';
  if(m.bg){
    return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${P.actions?`${pdMenuButton('New file…','showNewFileDialog()')}${pdMenuButton('New folder','createFolder()')}<div class='hr'></div>`:''}${pdMenuButton('Refresh','refresh()')}${pdMenuButton('Copy folder path','navigator.clipboard.writeText(state.path);state.msg="Copied current folder path";renderStatusOnly()')}</div>`;
  }
  let it=m.it;let file=it&&it.type==='file';
  let fileActions='';
  if(file){
    let pol=insertPolicy(it);
    let direct = pol==='blocked' ? '' : pdMenuButton(insertContentLabel(it),'insert("content",__pd_it)');
    let e=ext(it.name).toLowerCase();
    let loader = e==='.pdf' ? '' : pdMenuButton(loadSnippetLabel(it),'insert("load",__pd_it)');
    let edit = pdCanEditFile(it) ? pdMenuButton('Open editor tab','editFile(__pd_it)') : '';
    fileActions = `${pdMenuButton('Open preview tab','preview(__pd_it)')}${P.managed?pdMenuButton('Open with…','globalThis.workdeckFiles.openWith(__pd_it)'):''}${edit}${direct}${loader}${pdMenuButton('Insert Path(...) code','insert("path",__pd_it)')}`;
  } else {
    fileActions = pdMenuButton('Open folder','openItem(__pd_it)');
  }
  let label=(typeof wfIsPinnedPath==='function' && it)?(wfIsPinnedPath(it.path)?'Unpin from quick access':'Pin to quick access'):'Pin to quick access';
  return `<div class='menu' style='${menuStyle(m)}' onclick='event.stopPropagation()'>${fileActions}${pdMenuButton(label,'wfTogglePin(__pd_it)')}${pdMenuButton('Copy path','navigator.clipboard.writeText(__pd_it.path);state.msg="Copied path";renderStatusOnly()')}${P.actions?`<div class='hr'></div>${pdMenuButton('Rename','showRenameDialog(__pd_it)')}${pdMenuButton('Duplicate','duplicateItem(__pd_it)')}${pdMenuButton('Delete','deleteItem(__pd_it)','danger')}`:''}${file?`<div class='hr'></div>${pdMenuButton('Backup history','showBackupHistory(__pd_it)')}${pdMenuButton('Diff latest backup','showBackupDiffForPath(__pd_it.path,__pd_it.name)')}`:''}<div class='hr'></div>${pdMenuButton('Properties','showProperties(__pd_it)')}</div>`;
};



/* ---- v1.0.0 final accessibility and keyboard polish ----
   This layer annotates the rendered DOM after each render instead of changing
   file/action logic. It keeps the existing behavior intact while improving
   screen-reader labels, focus targets, menu semantics, and list navigation.
*/
function pdSetAttr(el,name,value){try{if(el && el.setAttribute)el.setAttribute(name,value)}catch(e){}}
function pdFocusableRows(){return Array.from(document.querySelectorAll('.filelist .row[data-path]'))}
function pdFocusRow(row){
  if(!row)return;
  try{row.focus({preventScroll:false})}catch(e){try{row.focus()}catch(_e){}}
  let it=itemByPath(row.dataset.path);
  if(it)selectItem(it,row);
}
function pdMoveRowFocus(delta){
  let rows=pdFocusableRows();
  if(!rows.length)return false;
  let active=document.activeElement;
  let idx=rows.indexOf(active);
  if(idx<0 && state.selected)idx=rows.findIndex(r=>r.dataset.path===state.selected.path);
  if(idx<0)idx=delta>0?-1:0;
  idx=Math.max(0,Math.min(rows.length-1,idx+delta));
  pdFocusRow(rows[idx]);
  return true;
}
function pdApplyA11y(){
  try{
    let app=document.getElementById('app');
    pdSetAttr(app,'aria-label','Workdeck workspace');
    document.querySelectorAll('button:not([type])').forEach(b=>pdSetAttr(b,'type','button'));
    document.querySelectorAll('.toolbar').forEach(t=>pdSetAttr(t,'aria-label','Workdeck toolbar'));
    document.querySelectorAll('.search').forEach(s=>pdSetAttr(s,'aria-label','Search files by name or kind'));
    document.querySelectorAll('.pathbar').forEach(p=>pdSetAttr(p,'aria-label','Current Workdeck folder'));
    document.querySelectorAll('.status-left').forEach(s=>{pdSetAttr(s,'role','status');pdSetAttr(s,'aria-live','polite')});
    document.querySelectorAll('.filelist').forEach(l=>{pdSetAttr(l,'role','listbox');pdSetAttr(l,'aria-label','Files and folders')});
    pdFocusableRows().forEach(row=>{
      let it=itemByPath(row.dataset.path);
      pdSetAttr(row,'role','option');
      pdSetAttr(row,'tabindex','0');
      pdSetAttr(row,'aria-selected',state.selected&&state.selected.path===row.dataset.path?'true':'false');
      if(it)pdSetAttr(row,'aria-label',`${it.type==='directory'?'Folder':'File'} ${it.name}`);
    });
    document.querySelectorAll('.tabbar').forEach(t=>pdSetAttr(t,'role','tablist'));
    document.querySelectorAll('.tab').forEach(tab=>{pdSetAttr(tab,'role','tab');pdSetAttr(tab,'tabindex','0');pdSetAttr(tab,'aria-selected',tab.classList.contains('active')?'true':'false')});
    document.querySelectorAll('.tab .close').forEach(c=>pdSetAttr(c,'aria-label','Close tab'));
    document.querySelectorAll('.menu').forEach(m=>{pdSetAttr(m,'role','menu');m.querySelectorAll('button').forEach(b=>pdSetAttr(b,'role','menuitem'))});
    document.querySelectorAll('.dialog').forEach(d=>{pdSetAttr(d,'role','dialog');pdSetAttr(d,'aria-modal','true')});
    document.querySelectorAll('.splitter').forEach(s=>{pdSetAttr(s,'role','separator');pdSetAttr(s,'aria-orientation','vertical');pdSetAttr(s,'title','Drag to resize panes; double-click to reset')});
    document.querySelectorAll('.panviewer').forEach(v=>{if(!v.hasAttribute('tabindex'))pdSetAttr(v,'tabindex','0')});
    document.querySelectorAll('#editorbox').forEach(e=>pdSetAttr(e,'aria-label','Workdeck file editor'));
  }catch(e){}
}
function pdBindA11yRowKeyboard(){
  pdFocusableRows().forEach(row=>{
    if(row.__pdA11yBound)return;
    row.__pdA11yBound=true;
    row.addEventListener('keydown',ev=>{
      if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();let it=itemByPath(row.dataset.path);if(it)openItem(it)}
      else if(ev.key==='ArrowDown'){ev.preventDefault();pdMoveRowFocus(1)}
      else if(ev.key==='ArrowUp'){ev.preventDefault();pdMoveRowFocus(-1)}
      else if(ev.key==='Home'){ev.preventDefault();let rows=pdFocusableRows();pdFocusRow(rows[0])}
      else if(ev.key==='End'){ev.preventDefault();let rows=pdFocusableRows();pdFocusRow(rows[rows.length-1])}
      else if(ev.key==='ContextMenu'||(ev.shiftKey&&ev.key==='F10')){ev.preventDefault();let it=itemByPath(row.dataset.path);let r=row.getBoundingClientRect();if(it)showMenu({preventDefault(){},stopPropagation(){},clientX:r.left+16,clientY:r.top+16},it)}
    });
  });
}
const bindRows_before_v100_a11y=bindRows;
bindRows=function(){bindRows_before_v100_a11y();pdApplyA11y();pdBindA11yRowKeyboard()};
const render_before_v100_a11y=render;
render=function(){render_before_v100_a11y();pdApplyA11y();pdBindA11yRowKeyboard()};
pdApplyA11y();pdBindA11yRowKeyboard();

/* ---- v1.1.1 internal Focus View / maximize pane inside Workdeck ----
   This is intentionally different from pinned-panel fullscreen. The outer
   floating Workdeck window keeps its size/position. Only the internal desktop
   layout changes: the right preview/apps pane takes the full Workdeck
   content area, and Restore returns to the normal left/right split.
*/
state.pdFocusMode = state.pdFocusMode || null;
function pdFocusLabel(){return state.pdFocusMode==='right'?'↔ Restore split':'⛶ Focus pane'}
function pdToggleFocusRight(){
  if(state.pdPinned){state.pdFocusMode=null;state.msg='Focus pane is unavailable while Desktop is pinned';renderStatusOnly();return;}
  state.pdFocusMode = state.pdFocusMode==='right' ? null : 'right';
  state.msg = state.pdFocusMode==='right' ? 'Focused right pane inside Workdeck' : 'Restored left/right split';
  render();
  try{pdApplyFocusView()}catch(_e){}
}
function pdExitFocusView(){
  if(state.pdFocusMode){state.pdFocusMode=null;state.msg='Restored left/right split';render();try{pdApplyFocusView()}catch(_e){}}
}
function pdInjectFocusButton(){
  if(state.pdPinned){state.pdFocusMode=null;document.querySelectorAll('.pd-focus-toggle').forEach(x=>x.remove());return;}
  let pv=document.querySelector('.preview');
  if(!pv)return;
  pv.querySelectorAll('.pd-focus-toggle').forEach(x=>x.remove());
  let btn=document.createElement('button');
  btn.type='button';
  btn.className='pd-focus-toggle btn tinybtn';
  btn.title=state.pdFocusMode==='right'?'Return to the normal left/right Workdeck layout':'Let this pane use the full Workdeck desktop area';
  btn.textContent=pdFocusLabel();
  btn.onclick=function(ev){ev.preventDefault();ev.stopPropagation();pdToggleFocusRight()};
  let activePane=pv.querySelector('.tabpane.activepane')||pv;
  let bar=activePane.querySelector('.previewbar')||pv.querySelector('.previewbar');
  if(bar){bar.appendChild(btn);return}
  pv.appendChild(btn);
}
function pdApplyFocusView(){
  let win=document.querySelector('.window');
  if(!win)return;
  win.classList.toggle('pd-focus-right', state.pdFocusMode==='right');
  pdInjectFocusButton();
}
const pdRender_before_focusview=render;
render=function(){pdRender_before_focusview();pdApplyFocusView();if(typeof pdApplyA11y==='function')pdApplyA11y();};
window.addEventListener('keydown',function(e){
  if(e.key==='Escape' && state.pdFocusMode && !state.dialog && !state.menu){e.preventDefault();pdExitFocusView()}
},true);
try{pdApplyFocusView()}catch(_e){}


/* ---- v1.3.3 Desktop UX stabilization: find focus, scrollable properties, responsive editor toolbar ----
   This patch intentionally keeps existing behavior but reduces UI surprises:
   - Find typing updates state/highlights without rebuilding the active pane, so focus stays in the input.
   - Properties content is wrapped in a scrollable pane body.
   - Editor controls keep Save, Find, and Close visible and move secondary actions to More.
   - The confusing + Untitled toolbar shortcut is removed; + File remains the explicit creation flow.
*/
function pd133InstallUxStyle(){
  if(document.getElementById('pd133uxstyle'))return;
  let st=document.createElement('style');
  st.id='pd133uxstyle';
  st.textContent=`
    .toolbar{flex-wrap:wrap!important;min-height:0!important;overflow:visible!important}
    .toolbar .pathbar{min-width:180px!important;flex:1 1 260px!important}
    .toolbar .search{flex:0 1 220px!important;min-width:140px!important}
    .previewbar,.compact-previewbar,.editorbar{flex-wrap:wrap!important;gap:6px!important;overflow:visible!important;min-height:0!important}
    .previewbar b{flex:1 1 180px!important;min-width:120px!important;max-width:100%!important}
    .previewbar .hint{display:none!important}
    .pd-primary-actions{display:inline-flex!important;align-items:center!important;gap:6px!important;flex:0 0 auto!important;margin-left:auto!important}
    .pd-secondary-actions{display:inline-flex!important;align-items:center!important;gap:5px!important;flex:0 0 auto!important}
    .pd-more{position:relative!important;display:inline-block!important;flex:0 0 auto!important}
    .pd-more>summary{list-style:none!important;user-select:none!important}
    .pd-more>summary::-webkit-details-marker{display:none!important}
    .pd-more[open] .pd-more-menu{display:flex!important}
    .pd-more-menu{display:none!important;position:absolute!important;right:0!important;top:calc(100% + 4px)!important;z-index:80!important;min-width:190px!important;max-width:min(280px,calc(100vw - 24px))!important;max-height:calc(100vh - 120px)!important;overflow:auto!important;background:var(--panel2)!important;border:1px solid var(--line)!important;box-shadow:var(--shadow)!important;border-radius:5px!important;padding:6px!important;flex-direction:column!important;gap:4px!important}
    .pd-more-menu .btn{width:100%!important;text-align:left!important;justify-content:flex-start!important;white-space:nowrap!important}
    .pd-more-menu .viewercontrols{display:flex!important;flex-wrap:wrap!important;gap:4px!important;margin-top:4px!important}
    .pd-more-menu .viewercontrols .btn{width:auto!important;text-align:center!important}
    .propscroll{overflow:auto!important;flex:1 1 auto!important;min-height:0!important;padding:12px!important}
    .props{max-width:100%!important;padding-bottom:32px!important}
    .propgrid{display:grid!important;grid-template-columns:minmax(110px,180px) minmax(0,1fr)!important;gap:5px 10px!important;align-items:start!important}
    .propgrid>div{min-width:0!important;overflow-wrap:anywhere!important;word-break:break-word!important}
    .findbar{display:flex!important;align-items:center!important;gap:6px!important;flex-wrap:wrap!important;padding:6px 10px!important;border-bottom:1px solid var(--line2)!important;background:var(--panel2)!important}
    .findbar input{flex:1 1 180px!important;min-width:130px!important}
    @media (max-width: 900px){
      .filehead,.row{grid-template-columns:30px minmax(120px,1fr) 72px!important}
      .filehead>div:nth-child(n+4),.row>div:nth-child(n+4){display:none!important}
      .pd-secondary-actions .typebadge{display:none!important}
    }
  `;
  document.head.appendChild(st);
}
function pd133FindText(t){
  if(!t)return'';
  if(t.kind==='editor')return String(t.content||'');
  return String((t.preview&&t.preview.text)||'');
}
function pd133FindHits(t){
  let q=t&&t.findQuery;
  if(!q)return[];
  let text=pd133FindText(t);
  let rx=new RegExp(escapeReg(q),'gi');
  return [...text.matchAll(rx)];
}
function pd133UpdateFindHighlights(){
  let t=activeTab();
  if(!t)return;
  let pane=pdActivePane();
  if(!pane||!pane.querySelector)return;
  if(t.preview&&(t.preview.kind==='text'||t.preview.kind==='json')){
    let code=pane.querySelector('pre.code');
    if(code){
      let isLog=/\.(log|out|err)$/i.test(t.name||'');
      code.innerHTML=isLog?logHighlight(t.preview.text||'',t):markFind(t.preview.text||'',t);
    }
  }
  try{pane.querySelector('.findhit.active')?.scrollIntoView({block:'nearest',inline:'nearest'})}catch(_e){}
}
function pd133UpdateFindStatus(t){
  if(!t||!t.findQuery){state.msg='Find cleared';renderStatusOnly();return}
  let hits=pd133FindHits(t);
  state.msg=hits.length?((t.findIndex||0)+1)+' / '+hits.length:'No matches';
  renderStatusOnly();
}
function setFind(q){
  let t=activeTab();
  if(!t)return;
  t.findQuery=String(q||'');
  t.findIndex=0;
  pd133UpdateFindHighlights();
  pd133UpdateFindStatus(t);
}
function findNext(dir=1){
  let t=activeTab();
  if(!t||!t.findQuery)return;
  let text=pd133FindText(t);
  let hits=pd133FindHits(t);
  if(!hits.length){state.msg='No matches';renderStatusOnly();return}
  t.findIndex=((t.findIndex||0)+dir+hits.length)%hits.length;
  if(t.kind==='editor'){
    let box=pdActiveEditorBox();
    let hit=hits[t.findIndex];
    if(box&&hit){try{box.focus();box.setSelectionRange(hit.index, hit.index+String(hit[0]).length)}catch(_e){}}
  }else{
    pd133UpdateFindHighlights();
  }
  state.msg=(t.findIndex+1)+' / '+hits.length;
  renderStatusOnly();
}
function toggleFind(){
  let t=activeTab();
  if(!t)return;
  t.findOpen=!t.findOpen;
  t.findQuery=t.findQuery||'';
  t.findIndex=0;
  try{pdSyncStablePreview()}catch(_e){render()}
  setTimeout(()=>{let pane=pdActivePane();let f=(pane&&pane.querySelector&&pane.querySelector('#findbox'))||document.getElementById('findbox');if(f){f.focus();f.select()}},50);
}
function findBar(t){
  if(!t||!t.findOpen)return'';
  return `<div class='findbar'><b>Find</b><input id='findbox' value='${esc(t.findQuery||'')}' oninput='setFind(this.value)' onkeydown='if(event.key==="Enter"){event.preventDefault();findNext(event.shiftKey?-1:1)}else if(event.key==="Escape"){event.preventDefault();toggleFind()}'><button class='btn' onclick='findNext(-1)'>Prev</button><button class='btn' onclick='findNext(1)'>Next</button><button class='btn' onclick='toggleFind()'>Close</button></div>`;
}
function pd133MoreMenu(t){
  let rename=!t.untitled?`<button class='btn' onclick='showRenameDialog(activeTab())'>Rename</button>`:'';
  let backup=!t.untitled?`<button class='btn' onclick='showActiveDiff()'>Diff backup</button><button class='btn' onclick='showBackupHistory(activeTab())'>History</button>`:'';
  let focus=(!state.pdPinned&&typeof pdToggleFocusRight==='function')?`<button class='btn' onclick='pdToggleFocusRight()'>${esc(pdFocusLabel?pdFocusLabel():'Focus pane')}</button>`:'';
  return `<details class='pd-more'><summary class='btn'>More ▾</summary><div class='pd-more-menu'>${rename}${backup}${focus}<div class='hr'></div>${viewerControls(t,'editor')}</div></details>`;
}
function pd133EditorBar(t){
  let tkind=tabKind(t), tlang=tabLang(t), ticon=tabIcon(t);
  let review=t.untitled?'':"<button class='btn' onclick='reviewActive()'>Review changes</button>";
  return `<div class='previewbar compact-previewbar editorbar'><b>${ticon} ${esc(t.name)}</b><span class='pd-secondary-actions'><span class='typebadge'>${esc(tkind)}</span>${t.dirty?"<span class='warn'>Unsaved ●</span>":"<span class='ok'>Saved</span>"}</span><span class='pd-primary-actions'><button class='btn' onclick='saveActive()'>${t.untitled?'Save as':'Save'}</button>${review}<button class='btn' onclick='toggleFind()'>Find</button><button class='btn' onclick='closeTab(state.active)'>Close</button>${pd133MoreMenu(t)}</span></div>`;
}
const renderTabContent_before_v133=renderTabContent;
renderTabContent=function(){
  let t=activeTab();
  if(t&&t.kind==='properties'){
    return `<div class='previewbar compact-previewbar'><b>ℹ️ ${esc(t.name)}</b><span class='typebadge'>Properties</span><span class='pd-primary-actions'><button class='btn' onclick='closeTab(state.active)'>Close</button></span></div><div class='previewcontent propscroll'>${propertiesRows(t.properties||{})}</div>`;
  }
  if(t&&t.kind==='editor'){
    let z=tabZoom(t), tlang=tabLang(t);
    return `${pd133EditorBar(t)}${findBar(t)}<div class='editorwrap'><div class='gutter' id='gutter' style='font-size:${13*z}px;line-height:1.5'>${lineNums(t.content)}</div><textarea id='editorbox' class='editor mode-${esc(tlang)}' spellcheck='false' style='font-size:${13*z}px;line-height:1.5' oninput='draftInput(this)'>${esc(t.content)}</textarea></div>`;
  }
  return renderTabContent_before_v133();
};
const render_before_v133=render;
render=function(){render_before_v133();pd133InstallUxStyle();};
try{pd133InstallUxStyle()}catch(_e){}

/* v1.3.3: keep the standalone Focus pane button out of the editor toolbar; editor exposes it through More. */
if(typeof pdInjectFocusButton==='function'){
  pdInjectFocusButton=function(){
    if(state.pdPinned){state.pdFocusMode=null;document.querySelectorAll('.pd-focus-toggle').forEach(x=>x.remove());return;}
    let pv=document.querySelector('.preview');
    if(!pv)return;
    pv.querySelectorAll('.pd-focus-toggle').forEach(x=>x.remove());
    let activePane=pv.querySelector('.tabpane.activepane')||pv;
    if(activePane.querySelector('.editorbar .pd-more'))return;
    let btn=document.createElement('button');
    btn.type='button';
    btn.className='pd-focus-toggle btn tinybtn';
    btn.title=state.pdFocusMode==='right'?'Return to the normal left/right Workdeck layout':'Let this pane use the full Workdeck desktop area';
    btn.textContent=pdFocusLabel();
    btn.onclick=function(ev){ev.preventDefault();ev.stopPropagation();pdToggleFocusRight()};
    let bar=activePane.querySelector('.previewbar')||pv.querySelector('.previewbar');
    if(bar){bar.appendChild(btn);return}
    pv.appendChild(btn);
  };
}

/* ---- v1.4.0 Desktop interaction polish: stable search, visible Session actions, pane responsiveness ----
   - Top search filters the file list in place and keeps keyboard focus.
   - Session Refresh shows progress and a last-updated result; Export opens a report tab.
   - Pane-width classes hide secondary metadata before controls and keep primary actions usable.
*/
function pd134FilterInput(input){
  if(!input)return;
  state.filter=String(input.value||'');
  updateFileListOnly();
  state.msg=state.filter?('Filter: '+state.filter):'Filter cleared';
  renderStatusOnly();
}

state.sessionBusy=!!state.sessionBusy;
state.sessionExportBusy=!!state.sessionExportBusy;
state.sessionNotice=state.sessionNotice||'';
state.sessionUpdatedAt=state.sessionUpdatedAt||null;
function pd134SessionTime(value){
  if(!value)return'';
  try{return new Date(value).toLocaleTimeString()}catch(_e){return''}
}
function pd134RefreshSession(){return loadSessionLens(true)}
loadSessionLens=async function(manual=false){
  if(!P.sessionLens||state.sessionBusy)return;
  state.sessionBusy=true;
  state.sessionErr=null;
  if(manual)state.sessionNotice='Refreshing Session Lens…';
  pdRenderSessionOnly();
  try{
    state.sessionData=await api(ACTIONS.SESSION,{path:state.path});
    state.sessionUpdatedAt=Date.now();
    if(manual){
      state.sessionNotice='Updated '+pd134SessionTime(state.sessionUpdatedAt);
      state.msg='Session Lens refreshed';
      renderStatusOnly();
    }
  }catch(e){
    state.sessionErr=workdeckErrorMessage(e);
    state.sessionNotice='Refresh failed';
    state.msg='Session refresh failed: '+state.sessionErr;
    renderStatusOnly();
  }finally{
    state.sessionBusy=false;
    pdRenderSessionOnly();
  }
};
exportSessionReport=async function(format='markdown'){
  if(!P.sessionLens||state.sessionExportBusy)return;
  state.sessionExportBusy=true;
  state.sessionNotice='Preparing Session Report…';
  state.msg='Preparing Session Report…';
  pdRenderSessionOnly();renderStatusOnly();
  try{
    let report=await api(ACTIONS.SESSION_EXPORT,{path:state.path,format,event_limit:40});
    let text=String(report.text||'');
    if(!text)throw new Error('Session report was empty.');
    let name=report.filename||('workdeck_session_report.'+(format==='json'?'json':'md'));
    state.sessionExportBusy=false;
    state.sessionNotice='Report opened: '+name;
    state.sessionOpen=false;
    openTab({
      kind:'preview',
      path:'session-report://'+Date.now()+'/'+name,
      name:name,
      typeKind:'Session Report',
      lang:format==='json'?'json':'markdown',
      preview:{kind:format==='json'?'json':'text',text:text,warning:'Generated from the current Session Lens data.'},
      dirty:false
    });
    state.msg='Session Report opened in a right-pane tab: '+name;
    renderStatusOnly();
  }catch(e){
    state.sessionExportBusy=false;
    state.sessionNotice='Export failed';
    state.msg='Session Report export failed: '+workdeckErrorMessage(e);
    pdRenderSessionOnly();renderStatusOnly();
  }
};
const renderSessionDrawer_before_v134=renderSessionDrawer;
renderSessionDrawer=function(){
  let html=renderSessionDrawer_before_v134();
  if(!html)return html;
  let refreshText=state.sessionBusy?'Refreshing…':'Refresh';
  let exportText=state.sessionExportBusy?'Exporting…':'Export';
  let refresh=`<button class='btn tinybtn' ${state.sessionBusy?'disabled':''} onclick='pd134RefreshSession()'>${refreshText}</button>`;
  let exportButton=`<button class='btn tinybtn' ${state.sessionExportBusy?'disabled':''} onclick='exportSessionReport("markdown")' title='Open a Markdown Session Report in a right-pane tab'>${exportText}</button>`;
  html=html.replace(/<button class='btn tinybtn' onclick='loadSessionLens\(\)'>Refresh<\/button>/,refresh);
  html=html.replace(/<button class='btn tinybtn' onclick='exportSessionReport\("markdown"\)'[^>]*>Export<\/button>/,exportButton);
  let notice=state.sessionNotice||((state.sessionUpdatedAt&&!state.sessionBusy)?('Updated '+pd134SessionTime(state.sessionUpdatedAt)):'');
  if(notice){html=html.replace("<div class='pdsession-tabs'>",`<div class='pdsession-notice'>${esc(notice)}</div><div class='pdsession-tabs'>`)}
  return html;
};

function pd134ApplyResponsiveClasses(){
  let toolbar=document.querySelector('.toolbar');
  let browser=document.querySelector('.browser');
  let preview=document.querySelector('.preview');
  if(toolbar){
    let w=toolbar.getBoundingClientRect().width;
    toolbar.classList.toggle('pd134-narrow',w<900);
    toolbar.classList.toggle('pd134-compact',w<650);
  }
  if(browser){
    let w=browser.getBoundingClientRect().width;
    browser.classList.toggle('pd134-narrow',w<560);
    browser.classList.toggle('pd134-compact',w<370);
  }
  if(preview){
    let w=preview.getBoundingClientRect().width;
    preview.classList.toggle('pd134-narrow',w<600);
    preview.classList.toggle('pd134-compact',w<390);
  }
}
function pd134ObserveResponsivePanes(){
  let nodes=[document.querySelector('.toolbar'),document.querySelector('.content'),document.querySelector('.browser'),document.querySelector('.preview')].filter(Boolean);
  try{
    if(window.__pd134ResizeObserver)window.__pd134ResizeObserver.disconnect();
    if(typeof ResizeObserver==='function'){
      window.__pd134ResizeObserver=new ResizeObserver(()=>requestAnimationFrame(pd134ApplyResponsiveClasses));
      nodes.forEach(n=>window.__pd134ResizeObserver.observe(n));
    }
  }catch(_e){}
  requestAnimationFrame(pd134ApplyResponsiveClasses);
}
const applySplitter_before_v134=applySplitter;
applySplitter=function(){applySplitter_before_v134();pd134ApplyResponsiveClasses()};
const render_before_v134=render;
render=function(){render_before_v134();pd134ObserveResponsivePanes()};
window.addEventListener('resize',()=>requestAnimationFrame(pd134ApplyResponsiveClasses));
try{pd134ObserveResponsivePanes()}catch(_e){}



/* ---- v1.4.0 Session workflow and terminology cleanup ----
   - ROOT-SCOPED accurately describes the workspace boundary.
   - Session reports are saved to workdeck-reports/ and opened read-only.
   - Workspace baseline controls live inside Session Lens.
   - The permanent snapshot toolbar is removed in favor of compact change counts.
*/
renderChangeBar=function(){return ''};

function pd135ChangeSummary(){
  let changes=state.changes||{};
  return {
    added:(changes.added||[]).length,
    modified:(changes.modified||[]).length,
    deleted:(changes.deleted||[]).length,
    sizeDelta:Number(changes.sizeDelta||0)
  };
}
const sessionSummary_before_v135=sessionSummary;
sessionSummary=function(){
  let base=sessionSummary_before_v135();
  let c=pd135ChangeSummary();
  return `${base} · Changes +${c.added} ~${c.modified} -${c.deleted}`;
};

function pdWorkspaceChangesCard(){
  let c=pd135ChangeSummary();
  return `${pdKv([
    ['Added',esc(c.added)],
    ['Modified',esc(c.modified)],
    ['Deleted',esc(c.deleted)],
    ['Size delta',esc((c.sizeDelta>0?'+':'')+fmtBytes(c.sizeDelta))]
  ])}<div class='pdsession-hint'>Changes are measured against the current workspace baseline.</div><div class='pdsession-actions'><button class='btn tinybtn' onclick='insertChangedReport()'>Insert change summary</button><button class='btn tinybtn' onclick='resetSnapshot()'>Reset baseline</button></div>`;
}
const pdRenderOverview_before_v135=pdRenderOverview;
pdRenderOverview=function(d){
  let html=pdRenderOverview_before_v135(d);
  let card=`<div class='pdsession-card'><h3>Workspace Changes</h3>${pdWorkspaceChangesCard()}</div>`;
  let end=html.lastIndexOf('</div>');
  return end>=0 ? html.slice(0,end)+card+html.slice(end) : html+card;
};

resetSnapshot=function(){
  state.baseline=itemMap(state.items);
  state.changes={added:[],modified:[],deleted:[],sizeDelta:0};
  state.msg='Workspace baseline reset';
  render();
};
insertChangedReport=async function(){
  let result=await writeNextCell(changedReportMarkdown());
  state.msg=result.status==='inserted'?'Inserted workspace change summary into a new cell':result.status==='copied'?'Workspace change summary copied to the clipboard':'Open the workspace change summary preview and copy it manually';
  renderStatusOnly();
};

const pdEditButtonForTab_before_v135=pdEditButtonForTab;
pdEditButtonForTab=function(t){
  if(!t||t.readOnly||t.typeKind==='Session Report')return '';
  return pdEditButtonForTab_before_v135(t);
};

exportSessionReport=async function(format='markdown'){
  if(!P.sessionLens||state.sessionExportBusy)return;
  if(!P.actions){
    state.sessionNotice='Save report requires actions=True';
    state.msg='Saving a Session Report requires workspace(actions=True).';
    pdRenderSessionOnly();renderStatusOnly();return;
  }
  state.sessionExportBusy=true;
  state.sessionNotice='Saving Session Report…';
  state.msg='Saving Session Report…';
  pdRenderSessionOnly();renderStatusOnly();
  try{
    let report=await api(ACTIONS.SESSION_EXPORT,{path:state.path,format,event_limit:40,changes:state.changes||{}});
    let text=String(report.text||'');
    if(!text)throw new Error('Session report was empty.');
    let name=report.filename||('session-report.'+(format==='json'?'json':'md'));
    let relativePath=String(report.relative_path||report.path||name);
    state.sessionExportBusy=false;
    state.sessionNotice='Saved '+relativePath;
    state.sessionOpen=false;
    openTab({
      kind:'preview',
      path:report.path||relativePath,
      name,
      typeKind:'Session Report',
      lang:format==='json'?'json':'markdown',
      readOnly:true,
      generatedReport:true,
      preview:{kind:format==='json'?'json':'text',text,warning:'Saved as '+relativePath+' · read-only generated report'},
      dirty:false
    });
    state.msg='Session Report saved: '+relativePath;
    await refresh(state.path,false);
    renderStatusOnly();
  }catch(e){
    state.sessionExportBusy=false;
    state.sessionNotice='Save failed';
    state.msg='Session Report save failed: '+workdeckErrorMessage(e);
    pdRenderSessionOnly();renderStatusOnly();
  }
};

const renderSessionDrawer_before_v135=renderSessionDrawer;
renderSessionDrawer=function(){
  let html=renderSessionDrawer_before_v135();
  if(!html)return html;
  let exportText=state.sessionExportBusy?'Saving…':'Save report';
  let button=`<button class='btn tinybtn' ${state.sessionExportBusy?'disabled':''} onclick='exportSessionReport("markdown")' title='Save a Markdown Session Report inside the workspace'>${exportText}</button>`;
  html=html.replace(/<button class='btn tinybtn'[^>]*onclick='exportSessionReport\("markdown"\)'[^>]*>[^<]*<\/button>/,button);
  return html;
};

function pd135InstallStyle(){
  if(document.getElementById('pd135-style'))return;
  let st=document.createElement('style');st.id='pd135-style';
  st.textContent=`.pdsession-actions{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}`;
  document.head.appendChild(st);
}
const render_before_v135=render;
render=function(){render_before_v135();pd135InstallStyle()};
try{pd135InstallStyle()}catch(_e){}

/* ---- v1.4.0 reliability and desktop keyboard interaction ----
   - Backup History/Diff always provide visible loading, empty, and error states.
   - Session refresh keeps the drawer mounted and uses transient status feedback.
   - Core file-manager keyboard shortcuts work when focus is not in an editor/input.
*/
function pd136RefreshTabPane(tabId){
  try{
    let sp=window.__pdStablePreview;
    let t=state.tabs.find(x=>x.id===tabId);
    if(!sp||!t)return render();
    let old=sp.panes&&sp.panes[tabId];
    let fresh=pdBuildPaneFor(t);
    if(old&&old.parentNode)old.replaceWith(fresh);
    sp.panes[tabId]=fresh;
    pdSyncStablePreview();
  }catch(_e){render()}
}
function pd136OpenStatusTab(kind,path,name,title,message){
  openTab({kind,path,name:title,typeKind:kind==='backupHistory'?'Backups':'Diff',lang:'text',backups:[],diff:'',message,loading:true,sourceName:name,dirty:false});
  let t=activeTab();if(t)pd136RefreshTabPane(t.id);
  return t;
}
showBackupHistory=async function(it){
  if(!it||!it.path){state.msg='Choose a file before opening History';renderStatusOnly();return}
  let tab=pd136OpenStatusTab('backupHistory',it.path,it.name,'History: '+it.name,'Loading backup history…');
  state.msg='Loading backup history…';renderStatusOnly();
  try{
    let j=await api(ACTIONS.BACKUPS,{path:it.path});
    if(tab){tab.backups=j.entries||[];tab.loading=false;tab.message=tab.backups.length?'':'No backups exist yet. Edit and save this file to create one.';pd136RefreshTabPane(tab.id)}
    state.msg=tab&&tab.backups.length?`Found ${tab.backups.length} backup(s)`:'No backups found';renderStatusOnly();
  }catch(e){
    if(tab){tab.loading=false;tab.error=workdeckErrorMessage(e);pd136RefreshTabPane(tab.id)}
    state.msg='Backup history failed: '+workdeckErrorMessage(e);renderStatusOnly();
  }
};
showBackupDiffForPath=async function(path,name,backupId=null){
  if(!path){state.msg='Choose a file before opening Diff backup';renderStatusOnly();return}
  let tab=pd136OpenStatusTab('backupDiff',path,name,'Diff: '+name,'Loading latest backup diff…');
  state.msg='Loading backup diff…';renderStatusOnly();
  try{
    let j=await api(ACTIONS.DIFF_BACKUP,{path,backup_id:backupId});
    if(tab){tab.diff=j.diff||'';tab.backup=j.backup||null;tab.message=j.message||(j.backup?'':'No backup exists for this file yet.');tab.loading=false;pd136RefreshTabPane(tab.id)}
    state.msg=j.backup?'Backup diff opened':'No backup found';renderStatusOnly();
  }catch(e){
    if(tab){tab.loading=false;tab.error=workdeckErrorMessage(e);pd136RefreshTabPane(tab.id)}
    state.msg='Diff failed: '+workdeckErrorMessage(e);renderStatusOnly();
  }
};
const renderTabContent_before_v136=renderTabContent;
renderTabContent=function(){
  let t=activeTab();
  if(t&&t.kind==='backupHistory'){
    let body='';
    if(t.loading)body="<div class='empty'>Loading backup history…</div>";
    else if(t.error)body=`<div class='empty danger'>Backup history failed: ${esc(t.error)}</div>`;
    else body=(t.backups||[]).map(b=>`<div class='historyitem'><b>${esc(b.id)}</b><br>${esc(b.created_at||'')} · ${fmtBytes(b.size||0)}<br><span class='hint'>${esc(b.backup_path||'')}</span><div class='actions'><button class='btn tinybtn' data-history-path="${esc(t.path)}" data-history-name="${esc(t.sourceName||t.name.replace(/^History: /,''))}" data-backup-id="${esc(b.id)}" onclick='showBackupDiffForPath(this.dataset.historyPath,this.dataset.historyName,this.dataset.backupId)'>Diff</button><button class='btn tinybtn' data-history-path="${esc(t.path)}" data-history-name="${esc(t.sourceName||t.name.replace(/^History: /,''))}" data-backup-id="${esc(b.id)}" onclick='restoreBackupForPath(this.dataset.historyPath,this.dataset.historyName,this.dataset.backupId)'>Restore</button><button class='btn tinybtn' data-history-path="${esc(t.path)}" data-history-name="${esc(t.sourceName||t.name.replace(/^History: /,''))}" data-backup-id="${esc(b.id)}" onclick='restoreBackupAsPrompt(this.dataset.historyPath,this.dataset.historyName,this.dataset.backupId)'>Restore as…</button></div></div>`).join('')||`<div class='empty'>${esc(t.message||'No backups found yet. Edit and save this file to create one.')}</div>`;
    return `<div class='previewbar'><b>🕘 ${esc(t.name)}</b><span class='typebadge'>Backup history</span><button class='btn' onclick='showBackupHistory({path:activeTab().path,name:activeTab().sourceName||activeTab().name.replace(/^History: /,"")})'>Refresh</button><button class='btn' onclick='closeTab(state.active)'>Close</button></div><div class='previewcontent historybox'>${body}</div>`;
  }
  if(t&&t.kind==='backupDiff'){
    let body=t.loading?"<div class='empty'>Loading backup diff…</div>":t.error?`<div class='empty danger'>Diff failed: ${esc(t.error)}</div>`:t.backup?renderDiffText(t.diff):`<div class='empty'>${esc(t.message||'No backup exists for this file yet.')}</div>`;
    let actions=t.backup?`<button class='btn' onclick='restoreBackupForPath(activeTab().path,activeTab().sourceName||activeTab().name.replace(/^Diff: /,""),activeTab().backup.id)'>Restore</button><button class='btn' onclick='restoreBackupAsPrompt(activeTab().path,activeTab().sourceName||activeTab().name.replace(/^Diff: /,""),activeTab().backup.id)'>Restore as…</button>`:'';
    return `<div class='previewbar'><b>🛡️ ${esc(t.name)}</b><span class='typebadge'>Diff</span>${actions}<button class='btn' onclick='closeTab(state.active)'>Close</button></div><div class='previewcontent'>${body}</div>`;
  }
  return renderTabContent_before_v136();
};
function pd136SessionButtonState(busy){
  let drawer=document.querySelector('.sessiondrawer');if(!drawer)return;
  let btn=Array.from(drawer.querySelectorAll('button')).find(x=>/^Refresh/.test(x.textContent||''));
  if(btn){btn.disabled=!!busy;btn.textContent=busy?'Refreshing…':'Refresh'}
}
function pd136TransientNotice(text,ms=1800){
  state.sessionNotice=text||'';pdRenderSessionOnly();
  clearTimeout(window.__pd136NoticeTimer);
  window.__pd136NoticeTimer=setTimeout(()=>{if(state.sessionNotice===text){state.sessionNotice='';pdRenderSessionOnly()}},ms);
}
loadSessionLens=async function(manual=false){
  if(!P.sessionLens||state.sessionBusy)return;
  state.sessionBusy=true;state.sessionErr=null;
  if(manual){pd136SessionButtonState(true);state.msg='Refreshing Session Lens…';renderStatusOnly()}
  try{
    state.sessionData=await api(ACTIONS.SESSION,{path:state.path});
    state.sessionUpdatedAt=Date.now();
    pdRenderSessionOnly();
    if(manual){state.msg='Session Lens refreshed';renderStatusOnly();pd136TransientNotice('Session updated')}
  }catch(e){
    state.sessionErr=workdeckErrorMessage(e);state.msg='Session refresh failed: '+state.sessionErr;renderStatusOnly();pdRenderSessionOnly();
  }finally{state.sessionBusy=false;pd136SessionButtonState(false)}
};
function pd136EditingTarget(e){
  if(e.target.closest?.('dialog,.wd-file-menu'))return true;
  let el=e.target;let tag=el&&el.tagName?el.tagName.toLowerCase():'';
  return tag==='input'||tag==='textarea'||tag==='select'||(el&&el.isContentEditable);
}
function pd136Rows(){return Array.from(document.querySelectorAll('.row[data-path]')).filter(x=>x.offsetParent!==null)}
function pd136SelectRow(index){
  let rows=pd136Rows();if(!rows.length)return;
  index=Math.max(0,Math.min(rows.length-1,index));let row=rows[index];let it=itemByPath(row.dataset.path);if(it){state.selected=it;rows.forEach(x=>x.classList.toggle('sel',x===row));row.focus();row.scrollIntoView({block:'nearest'})}
}
window.addEventListener('keydown',function(e){
  if(pd136EditingTarget(e)||state.dialog||state.menu)return;
  let key=String(e.key||'');let rows=pd136Rows();let current=rows.findIndex(r=>state.selected&&r.dataset.path===state.selected.path);
  if(key==='ArrowDown'){e.preventDefault();pd136SelectRow(current<0?0:current+1)}
  else if(key==='ArrowUp'){e.preventDefault();pd136SelectRow(current<0?rows.length-1:current-1)}
  else if(key==='Enter'&&state.selected){e.preventDefault();openItem(state.selected)}
  else if(key==='Delete'&&state.selected&&P.actions){e.preventDefault();deleteItem(state.selected)}
  else if(key==='F2'&&state.selected&&P.actions){e.preventDefault();showRenameDialog(state.selected)}
  else if((e.ctrlKey||e.metaKey)&&key.toLowerCase()==='w'&&state.active){e.preventDefault();closeTab(state.active)}
  else if((e.ctrlKey||e.metaKey)&&key.toLowerCase()==='f'){
    let t=activeTab();e.preventDefault();
    if(t&&(t.kind==='editor'||(t.preview&&['text','json'].includes(t.preview.kind))))toggleFind();
    else{let s=document.querySelector('.search');if(s){s.focus();s.select()}}
  }
},true);
const renderSessionDrawer_before_v136=renderSessionDrawer;
renderSessionDrawer=function(){
  let html=renderSessionDrawer_before_v136();
  if(!state.sessionNotice){
    html=html.replace(/<div class='pdsession-notice'>Updated [^<]*<\/div>/,'');
  }
  return html;
};

/* ---- v1.4.0 richer previews and drag-to-open ----
   - Render Markdown safely from escaped source with a Source/Rendered toggle.
   - Strengthen read-only syntax highlighting for code and formatted JSON.
   - Offer explicit, bounded read-only previews for large text files.
   - Allow SVG source editing when editor=True.
   - Drag file rows onto the right pane to open them.
*/
function pd140InlineMarkdown(text){
  let s=esc(String(text||''));
  s=s.replace(/`([^`\n]+)`/g,'<code>$1</code>');
  s=s.replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>');
  s=s.replace(/__([^_\n]+)__/g,'<strong>$1</strong>');
  s=s.replace(/(^|[^*])\*([^*\n]+)\*/g,'$1<em>$2</em>');
  s=s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,"<a href='$2' target='_blank' rel='noopener noreferrer'>$1</a>");
  return s;
}
function pd140Markdown(text){
  let lines=String(text||'').replace(/\r\n?/g,'\n').split('\n');
  let out=[], paragraph=[], listType='', inCode=false, codeLang='', code=[];
  function flushParagraph(){if(paragraph.length){out.push('<p>'+pd140InlineMarkdown(paragraph.join(' '))+'</p>');paragraph=[]}}
  function closeList(){if(listType){out.push(`</${listType}>`);listType=''}}
  function flushCode(){if(inCode){out.push(`<pre class='code pd140-code'><code class='mode-${esc(codeLang||'text')}'>${highlight(code.join('\n'),codeLang||'text')}</code></pre>`);inCode=false;code=[];codeLang=''}}
  for(let raw of lines){
    let fence=raw.match(/^```\s*([\w+-]*)\s*$/);
    if(fence){
      if(inCode){flushCode()}else{flushParagraph();closeList();inCode=true;codeLang=fence[1]||'text'}
      continue;
    }
    if(inCode){code.push(raw);continue}
    let h=raw.match(/^(#{1,6})\s+(.+)$/);
    if(h){flushParagraph();closeList();let n=h[1].length;out.push(`<h${n}>${pd140InlineMarkdown(h[2])}</h${n}>`);continue}
    let quote=raw.match(/^>\s?(.*)$/);
    if(quote){flushParagraph();closeList();out.push(`<blockquote>${pd140InlineMarkdown(quote[1])}</blockquote>`);continue}
    let ul=raw.match(/^\s*[-*+]\s+(.+)$/), ol=raw.match(/^\s*\d+[.)]\s+(.+)$/);
    if(ul||ol){flushParagraph();let wanted=ul?'ul':'ol';if(listType!==wanted){closeList();listType=wanted;out.push(`<${wanted}>`)}out.push(`<li>${pd140InlineMarkdown((ul||ol)[1])}</li>`);continue}
    if(/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(raw)){flushParagraph();closeList();out.push('<hr>');continue}
    if(!raw.trim()){flushParagraph();closeList();continue}
    paragraph.push(raw.trim());
  }
  flushParagraph();closeList();flushCode();
  return out.join('');
}
function pd140ToggleMarkdownSource(){let t=activeTab();if(!t)return;t.markdownSource=!t.markdownSource;pd136RefreshTabPane(t.id)}
async function pd140PreviewLarge(path){
  let t=activeTab();if(t){t.largeLoading=true;pd136RefreshTabPane(t.id)}
  try{
    let j=await api(ACTIONS.PREVIEW,{path,allow_large:true,max_bytes:10000000});
    if(t){t.preview=j;t.largeLoading=false;t.readOnly=true;pd136RefreshTabPane(t.id)}
    state.msg='Opened bounded read-only large-file preview';renderStatusOnly();
  }catch(e){if(t){t.largeLoading=false;t.preview={kind:'error',message:workdeckErrorMessage(e)};pd136RefreshTabPane(t.id)}state.msg='Large preview failed: '+workdeckErrorMessage(e);renderStatusOnly()}
}
function pd140SvgSource(){let t=activeTab();if(!t||!t.path)return;let it=itemByPath(t.path)||{path:t.path,name:t.name,type:'file'};editFile(it)}
function pd140PreviewBar(t,label,extra=''){
  let warn=t.preview&&t.preview.warning?`<span class='warn'>${esc(t.preview.warning)}</span>`:'';
  return `<div class='previewbar pd140-previewbar'><b>${tabIcon(t)} ${esc(t.name)}</b><span class='typebadge'>${esc(label||tabKind(t))}</span>${warn}${extra}<button class='btn' onclick='closeTab(state.active)'>Close</button></div>`;
}
const renderTabContent_before_v140=renderTabContent;
renderTabContent=function(){
  let t=activeTab(), p=t&&t.preview||{};
  if(t&&t.kind==='preview'&&p.viewer?.table&&p.kind==='metadata'){
    const extra=pdCanEditFile({type:'file',name:t.name})&&!p.viewer.binary&&p.size<=1000000?"<button class='btn' onclick='editFile({type:&quot;file&quot;,name:activeTab().name,path:activeTab().path})'>Edit text</button>":'';
    return pd140PreviewBar(t,p.viewer.table.label,extra);
  }
  if(t&&t.kind==='preview'&&p.kind==='science'){
    const extra=pdCanEditFile({type:'file',name:t.name})?"<button class='btn' onclick='editFile({type:&quot;file&quot;,name:activeTab().name,path:activeTab().path})'>Edit text</button>":'';
    return `${pd140PreviewBar(t,p.label,extra)}<div class="sci" data-science="${esc(t.id)}"></div>`;
  }
  if(t&&t.kind==='preview'&&p.kind==='text'&&tabLang(t)==='markdown'){
    let source=!!t.markdownSource;
    let toggle=`<button class='btn' onclick='pd140ToggleMarkdownSource()'>${source?'Rendered':'Source'}</button>`;
    let body=source?`<pre class='code pd140-code'>${highlight(p.text||'','markdown')}</pre>`:`<article class='pd140-markdown'>${pd140Markdown(p.text||'')}</article>`;
    return `${pd140PreviewBar(t,'Markdown',toggle)}<div class='previewcontent pd140-scroll'>${body}</div>`;
  }
  if(t&&t.kind==='preview'&&p.kind==='json'){
    return `${pd140PreviewBar(t,'JSON')}<div class='previewcontent pd140-scroll'><pre class='code pd140-code'>${highlight(p.text||'','json')}</pre></div>`;
  }
  if(t&&t.kind==='preview'&&p.kind==='text'&&['python','shell','javascript','typescript','css','html','yaml','toml'].includes(tabLang(t))){
    return `${pd140PreviewBar(t,tabKind(t))}<div class='previewcontent pd140-scroll'><pre class='code pd140-code'>${highlight(p.text||'',tabLang(t))}</pre></div>`;
  }
  if(t&&t.kind==='preview'&&p.kind==='metadata'&&p.large_text){
    let action=t.largeLoading?`<button class='btn' disabled>Opening…</button>`:`<button class='btn' data-preview-path="${esc(t.path)}" onclick='pd140PreviewLarge(this.dataset.previewPath)'>Open bounded preview</button>`;
    let detail=`${esc(p.message||'Large file')}<br><br><b>Size:</b> ${fmtBytes(p.size||0)}<br><b>Normal limit:</b> ${fmtBytes(p.preview_limit||0)}<br><b>Override ceiling:</b> ${fmtBytes(p.override_limit||0)}<br><br><span class='hint'>The override is read-only and loads at most 10 MB to protect the notebook tab.</span>`;
    return `${pd140PreviewBar(t,'Large file',action)}<div class='previewcontent pd140-scroll'><div class='pd140-large-warning'>${detail}</div></div>`;
  }
  if(t&&t.kind==='preview'&&p.kind==='image'&&/\.svg$/i.test(t.name||'')){
    let source=P.editor?`<button class='btn' onclick='pd140SvgSource()'>View/Edit source</button>`:'';
    let z=tabZoom(t),style=t.fit?`max-width:100%;width:auto;height:auto;transform:none`:`width:${Math.round(100*z)}%;max-width:none;max-height:none`;
    return `${pd140PreviewBar(t,'SVG image',source)}<div class='previewcontent imagebox panviewer' title='Drag to scroll when zoomed' onmousedown='startPan(event)' onwheel='wheelPan(event)'><img class='previewimg zoomed' style='${style}' src='data:${p.mime};base64,${p.data}'></div>`;
  }
  return renderTabContent_before_v140();
};
function pd140InstallDragOpen(){
  document.querySelectorAll('.row[data-path]').forEach(row=>{
    if(row.dataset.pd140Drag)return;row.dataset.pd140Drag='1';row.draggable=true;
    row.addEventListener('dragstart',e=>{let it=itemByPath(row.dataset.path);if(!it||it.type!=='file'){e.preventDefault();return}e.dataTransfer.effectAllowed='copy';e.dataTransfer.setData('application/x-workdeck-path',it.path);e.dataTransfer.setData('text/plain',it.path)});
  });
  let pane=document.querySelector('.preview');if(!pane||pane.dataset.pd140Drop)return;pane.dataset.pd140Drop='1';
  pane.addEventListener('dragover',e=>{if(e.dataTransfer&&Array.from(e.dataTransfer.types||[]).includes('application/x-workdeck-path')){e.preventDefault();pane.classList.add('pd140-drop')}});
  pane.addEventListener('dragleave',()=>pane.classList.remove('pd140-drop'));
  pane.addEventListener('drop',e=>{pane.classList.remove('pd140-drop');let path=e.dataTransfer&&e.dataTransfer.getData('application/x-workdeck-path');if(!path)return;e.preventDefault();let it=itemByPath(path);if(it)openItem(it)});
}
function pd140InstallStyle(){
  if(document.getElementById('pd140-style'))return;let st=document.createElement('style');st.id='pd140-style';st.textContent=`
  .pd140-markdown{max-width:920px;margin:0 auto;padding:22px 28px;line-height:1.65;color:var(--text)}
  .pd140-markdown h1,.pd140-markdown h2,.pd140-markdown h3,.pd140-markdown h4{margin:1.15em 0 .45em;line-height:1.25}
  .pd140-markdown h1,.pd140-markdown h2{border-bottom:1px solid var(--line);padding-bottom:.25em}
  .pd140-markdown p{margin:.75em 0}.pd140-markdown ul,.pd140-markdown ol{padding-left:2em}.pd140-markdown blockquote{border-left:4px solid var(--accent);margin:1em 0;padding:.25em 1em;color:var(--muted)}
  .pd140-markdown code{background:var(--panel2);border:1px solid var(--line);border-radius:4px;padding:.1em .35em}.pd140-markdown pre code{border:0;padding:0;background:transparent}
  .pd140-markdown a{color:var(--accent)}.pd140-scroll{overflow:auto;min-height:0}.pd140-code{tab-size:4;line-height:1.55}
  .pd140-code .kw{font-weight:700;color:#7c3aed}.pd140-code .str{color:#15803d}.pd140-code .com{color:#64748b;font-style:italic}.pd140-code .num{color:#b45309}.pd140-code .key{color:#0369a1;font-weight:600}.pd140-code .heading{font-weight:700;color:#7c3aed}
  .pd140-large-warning{max-width:720px;margin:30px auto;padding:20px;border:1px solid var(--line);border-radius:10px;background:var(--panel2);line-height:1.55}
  .preview.pd140-drop{outline:3px dashed var(--accent);outline-offset:-7px}.preview.pd140-drop:after{content:'Drop to open';position:absolute;inset:45% 25%;display:grid;place-items:center;background:var(--panel);border:1px solid var(--accent);border-radius:10px;z-index:50;font-weight:700}
  `;document.head.appendChild(st)
}
const render_before_v140=render;
render=function(){render_before_v140();pd140InstallStyle();requestAnimationFrame(pd140InstallDragOpen)};
try{pd140InstallStyle();pd140InstallDragOpen()}catch(_e){}



/* ---- unified Jupyter Workdeck design shell ---- */
function workdeckDesignLabel(kind,value){
  return WorkdeckUIShell ? WorkdeckUIShell.label(kind,value) : String(value||'');
}
function applyWorkdeckDesign(){
  const win=document.querySelector('#app .window');
  if(!win)return;
  if(WorkdeckUIShell){
    state.style=WorkdeckUIShell.normalizeStyle(state.style);
    state.appearance=WorkdeckUIShell.normalizeAppearance(state.appearance);
    state.density=WorkdeckUIShell.normalizeDensity(state.density);
    WorkdeckUIShell.apply(win,state.style,state.appearance,state.density);
  }
  win.dataset.workdeckShell='desktop';
  win.dataset.workdeckStyle=state.style;
  win.dataset.workdeckAppearance=state.appearance;
  win.dataset.workdeckDensity=state.density;
  win.classList.remove('density-compact','density-comfortable');
  win.classList.add('density-'+state.density);
}
function setStyle(value){
  state.style=WorkdeckUIShell?WorkdeckUIShell.setStyle(value):String(value);
  state.designMenu=false;state.msg='Style changed: '+workdeckDesignLabel('style',state.style);
  if(typeof pdHasMountedPdfPreview==='function'&&pdHasMountedPdfPreview()){pdUpdateDesignOnly();renderStatusOnly();return}
  render();
}
function setAppearance(value){
  state.appearance=WorkdeckUIShell?WorkdeckUIShell.setAppearance(value):String(value);
  state.designMenu=false;state.msg='Appearance changed: '+workdeckDesignLabel('appearance',state.appearance);
  if(typeof pdHasMountedPdfPreview==='function'&&pdHasMountedPdfPreview()){pdUpdateDesignOnly();renderStatusOnly();return}
  render();
}
function setDensity(value){
  state.density=WorkdeckUIShell?WorkdeckUIShell.setDensity(value):String(value);
  state.designMenu=false;state.msg='Density changed: '+workdeckDesignLabel('density',state.density);
  if(typeof pdHasMountedPdfPreview==='function'&&pdHasMountedPdfPreview()){pdUpdateDesignOnly();renderStatusOnly();return}
  render();
}
function toggleDesignMenu(ev){
  if(ev){ev.preventDefault();ev.stopPropagation()}
  state.designMenu=!state.designMenu;
  if(typeof pdHasMountedPdfPreview==='function'&&pdHasMountedPdfPreview()){pdUpdateDesignOnly();return}
  render();
}
function renderDesignPicker(){
  const styles=WorkdeckUIShell?WorkdeckUIShell.STYLES:['horizon','platinum','relay','blockline','canvas','phosphor'];
  const appearances=WorkdeckUIShell?WorkdeckUIShell.APPEARANCES:['system','light','dark'];
  const densities=WorkdeckUIShell?WorkdeckUIShell.DENSITIES:['compact','comfortable'];
  const menu=state.designMenu?`<div class='designmenu' onclick='event.stopPropagation()'>
    <label>Style<select onchange='setStyle(this.value)'>${styles.map(v=>`<option value='${esc(v)}' ${state.style===v?'selected':''}>${esc(workdeckDesignLabel('style',v))}</option>`).join('')}</select></label>
    <label>Appearance<select onchange='setAppearance(this.value)'>${appearances.map(v=>`<option value='${esc(v)}' ${state.appearance===v?'selected':''}>${esc(workdeckDesignLabel('appearance',v))}</option>`).join('')}</select></label>
    <label>Density<select onchange='setDensity(this.value)'>${densities.map(v=>`<option value='${esc(v)}' ${state.density===v?'selected':''}>${esc(workdeckDesignLabel('density',v))}</option>`).join('')}</select></label>
  </div>`:'';
  return `<div class='designbox'><button class='btn' onclick='toggleDesignMenu(event)' title='Interface design'>${esc(workdeckDesignLabel('style',state.style))} · ${esc(workdeckDesignLabel('appearance',state.appearance))} ▾</button>${menu}</div>`;
}
function installWorkdeckDesignStyles(){
  if(document.getElementById('workdeck-desktop-design-style'))return;
  const st=document.createElement('style');st.id='workdeck-desktop-design-style';st.textContent=`
    .designbox{position:relative}.designmenu{position:absolute;right:0;top:calc(100% + 5px);z-index:160;min-width:250px;padding:9px;display:grid;gap:8px;background:var(--panel2);border:1px solid var(--line);border-radius:var(--workdeck-radius,8px);box-shadow:var(--shadow)}
    .designmenu label{display:grid;grid-template-columns:88px 1fr;align-items:center;gap:8px;color:var(--muted);font-size:11px;font-weight:700}.designmenu select{min-width:130px;padding:5px 7px;background:var(--pane);color:var(--text);border:1px solid var(--line);border-radius:4px}
  `;document.head.appendChild(st);
}
function pdUpdateDesignOnly(){
  try{
    applyWorkdeckDesign();
    const box=document.querySelector('.designbox');if(box)box.outerHTML=renderDesignPicker();
  }catch(e){state.msg='Design update failed: '+e.message;renderStatusOnly()}
}
const workdeckRenderBefore=render;
render=function(){workdeckRenderBefore();installWorkdeckDesignStyles();applyWorkdeckDesign();};
if(WorkdeckUIShell){
  WorkdeckUIShell.subscribe(change=>{
    if(change.name==='style'){const next=WorkdeckUIShell.normalizeStyle(change.value);if(next!==state.style){state.style=next;render()}}
    else if(change.name==='appearance'){const next=WorkdeckUIShell.normalizeAppearance(change.value);if(next!==state.appearance){state.appearance=next;render()}}
    else if(change.name==='density'){const next=WorkdeckUIShell.normalizeDensity(change.value);if(next!==state.density){state.density=next;render()}}
    else if(change.name==='system-appearance'&&state.appearance==='system'){applyWorkdeckDesign()}
  });
}
state.style=WorkdeckUIShell?WorkdeckUIShell.resolveStyle(P.style):String(P.style||'horizon');
state.appearance=WorkdeckUIShell?WorkdeckUIShell.resolveAppearance(P.appearance):String(P.appearance||'system');
state.density=WorkdeckUIShell?WorkdeckUIShell.resolveDensity(P.density):String(P.density||'comfortable');
try{render()}catch(_workdeckDesignError){try{installWorkdeckDesignStyles();applyWorkdeckDesign()}catch(_e){}}


/* ---- Workdeck preview-pane and contrast reliability ---- */
function wd014NormalizePreviewPanes(){
  const preview=document.querySelector('.preview');
  if(!preview)return;
  preview.querySelectorAll(':scope > .tabbody').forEach(node=>node.remove());
  const containers=Array.from(preview.querySelectorAll(':scope > .tabpanes'));
  let panes=containers.shift();
  if(!panes){panes=document.createElement('div');panes.className='tabpanes';preview.appendChild(panes)}
  containers.forEach(extra=>{
    Array.from(extra.children).forEach(child=>panes.appendChild(child));
    extra.remove();
  });
  const seen=new Set();
  Array.from(panes.querySelectorAll(':scope > .tabpane')).forEach(pane=>{
    const id=String(pane.dataset.tabId||'');
    if(!id || seen.has(id)){pane.remove();return}
    seen.add(id);
  });
  const sp=window.__pdStablePreview;
  if(sp){
    sp.preview=preview;sp.panes={};
    Array.from(panes.querySelectorAll(':scope > .tabpane[data-tab-id]')).forEach(pane=>{sp.panes[pane.dataset.tabId]=pane});
  }
  Array.from(panes.children).forEach(pane=>{
    const active=pane.dataset.tabId===state.active || (!state.tabs.length&&pane.dataset.tabId==='__empty');
    pane.classList.toggle('activepane',active);pane.style.display=active?'flex':'none';
  });
}
function wd014InstallContrastPatch(){
  if(document.getElementById('wd014-contrast'))return;
  const st=document.createElement('style');st.id='wd014-contrast';st.textContent=`
    .window[data-workdeck-shell]{--wd-input-bg:var(--panel2);--wd-input-text:var(--text);--wd-code-bg:var(--panel2);--wd-code-text:var(--text)}
    .window[data-workdeck-shell] :is(input,textarea,select){color:var(--wd-input-text)!important;background-color:var(--wd-input-bg)!important;border-color:var(--line2)!important}
    .window[data-workdeck-shell] :is(.editor,.code,.pd140-code,.previewcontent,.tabpane,.props,.pd140-markdown){color:var(--wd-code-text)!important}
    .window[data-workdeck-shell] :is(.editor,.code,.pd140-code){background:var(--wd-code-bg)!important}
    .window[data-workdeck-shell] :is(.gutter,.pathbar,.search,.field,.select,.menu,.dialog,.wspanel,.qtpanel,.pdsidetabs,.pdsidepanel,.pdsidehint,.wsinput,.qtbtn,.pdtabbtn,.sessiondrawer,.pdsession-head,.pdsession-tabs,.pdsession-body,.pdsession-card,.pdsession-tab,.pdsession-pill){background:var(--panel2)!important;color:var(--text)!important;border-color:var(--line2)!important}
    .window[data-workdeck-shell] :is(.hint,.muted,.kind,.wfhint,.wspath,.qthint,.pdsession-hint,.activityexplain){color:var(--muted)!important}
    .window[data-workdeck-shell] .filelist,.window[data-workdeck-shell] .preview,.window[data-workdeck-shell] .tab.active{background:var(--panel)!important;color:var(--text)!important}
    .window[data-workdeck-shell] .row{border-color:var(--line2)!important}.window[data-workdeck-shell] .row:hover{background:var(--sel2)!important;color:var(--text)!important}
    .window[data-workdeck-shell] .row.selected{background:var(--sel)!important;color:var(--text)!important}.window[data-workdeck-shell] .row.selected :is(.name,.muted,.kind){color:var(--text)!important}
    .window[data-workdeck-shell] :is(.titlebar,.toolbar,.filehead,.previewbar,.tabbar,.status){color:var(--text)!important;background:var(--panel2)!important;border-color:var(--line2)!important}
    .window[data-workdeck-shell] :is(.btn,.tab,.railbtn,.place){color:var(--text)!important;background:var(--panel2)!important;border-color:var(--line2)!important;box-shadow:none!important}
    .window[data-workdeck-shell] .tab.active{background:var(--panel)!important}.window[data-workdeck-shell] :is(.sidebar,.browser,.body){background:var(--pane)!important;color:var(--text)!important}
    .window[data-workdeck-shell] .pd140-code .kw{color:color-mix(in srgb,var(--blue) 76%,var(--text))}.window[data-workdeck-shell] .pd140-code .str{color:var(--green)}.window[data-workdeck-shell] .pd140-code .com{color:var(--muted)}.window[data-workdeck-shell] .pd140-code .num{color:var(--orange)}.window[data-workdeck-shell] .pd140-code .key{color:var(--blue2)}
  `;document.head.appendChild(st);
}
const wd014RenderBefore=render;
render=function(){wd014RenderBefore();wd014InstallContrastPatch();wd014NormalizePreviewPanes()};
if(typeof pdSyncStablePreview==='function'){
  const wd014SyncBefore=pdSyncStablePreview;
  pdSyncStablePreview=function(){wd014SyncBefore();wd014NormalizePreviewPanes()};
}
try{wd014InstallContrastPatch();wd014NormalizePreviewPanes()}catch(_e){}

async function restoreItem(id){
  try{
    await api(ACTIONS.RESTORE,{trash_id:id});
    document.getElementById('wd-trash')?.remove();
    document.getElementById('wd-undo')?.remove();
    await refresh(state.path,false);
    state.msg='Restored from trash';renderStatusOnly();
  }catch(error){window.alert(error.message)}
}
function trashNotice(id){
  document.getElementById('wd-undo')?.remove();
  const b=document.createElement('button');b.id='wd-undo';b.className='btn';b.textContent='Undo delete';
  b.onclick=()=>restoreItem(id);document.body.appendChild(b);setTimeout(()=>b.remove(),11000);
}
async function showTrash(){
  try{
    const data=await api(ACTIONS.TRASH);
    const dialog=document.createElement('dialog');dialog.id='wd-trash';
    const close=document.createElement('button');close.className='btn';close.textContent='Close';close.onclick=()=>dialog.close();
    dialog.append(close);
    const h=document.createElement('h3');h.textContent=data.entries.length?'Trash':'Trash is empty';dialog.append(h);
    for(const entry of data.entries.reverse()){
      const row=document.createElement('p');const b=document.createElement('button');
      b.className='btn';b.textContent='Restore';b.onclick=()=>restoreItem(entry.id);
      row.append(b,' '+entry.original_path+' · '+entry.deleted_at);dialog.append(row);
    }
    dialog.onclose=()=>dialog.remove();document.body.appendChild(dialog);dialog.showModal();
  }catch(e){state.msg=e.message;renderStatusOnly()}
}

if(globalThis.WorkdeckFileBrowser && typeof document!=='undefined'){
  globalThis.workdeckFiles=globalThis.WorkdeckFileBrowser.install({
    search:()=>{pdExitFocusView();pdSetSidebarTab('search');document.querySelector('.wsinput')?.focus();},
    newFile:()=>showNewFileDialog(),newFolder:()=>createFolder(),
    appearance:()=>{if(!state.designMenu)toggleDesignMenu();document.querySelector('.designmenu select')?.focus();},
    config:P,state,api,actions:ACTIONS,endpoint:apiBase,headers:reqHeaders,activeTab,
    canGoUp,sync:publishCurrentPath,paint:updateFileListOnly,renderStatus:renderStatusOnly,
    render:()=>render(),sidebar:()=>pdUpdateSidebarOnly(),list:filteredItems,
    stats:()=>loadSessionLens(),live:()=>installLiveWorkspace(),
    resetBase:()=>{state.baseline=itemMap(state.items);state.changes=diffMaps(state.baseline,state.baseline)},
    changed:()=>{state.changes=diffMaps(state.baseline||{},itemMap(state.items))},
    bookmark:wfTogglePin,pinned:wfIsPinnedPath,pins:()=>wfVisible('pins'),open:wfOpen,
    git:wdGit,compare:sources=>openTab({kind:'comparison',name:'Compare',sources,path:'compare://'+newId()}),
    moved:pdMoved,redraw:tab=>pd136RefreshTabPane(tab.id),menu:()=>closeMenuOnly(),drag:pd140InstallDragOpen,preview:it=>preview(it),
    read:it=>editFile(it),review:()=>reviewActive(),notice:msg=>pd136TransientNotice(msg)
  });
}

/* Persist only editor data and the active folder. Viewer DOM, capabilities and
   source previews are deliberately absent from the checkpoint. */
if(P.managed && window.parent.WorkdeckHost){
  const host=window.parent.WorkdeckHost;
  let ready=false, last='';
  function exportFiles(){
    const items=state.tabs.filter(t=>['editor','preview'].includes(t.kind)&&!t.generatedReport&&t.path);
    const tabs=items.map(t=>{
      const item={kind:t.untitled?'untitled':t.kind,name:t.name,path:t.untitled?'':t.path};
      if(t.kind==='editor'&&t.dirty){item.draft=t.content;item.revision=t.revision||null;}
      return item;
    });
    let active=items.indexOf(activeTab());
    if(active<0)active=items.findIndex(t=>t.id===activeTab()?.sourceTabId);
    return {cwd:state.path,tabs,active:Math.max(0,active)};
  }
  window.workdeckCheckpoint=()=>{
    if(!ready)return;
    const value=exportFiles();
    const key=JSON.stringify(value);
    if(key!==last){last=key;host.storeFiles(value);}
  };
  async function restoreFiles(){
    const saved=host.files()||{};
    const warnings=[];
    if(saved.cwd&&saved.cwd!==state.path)await refresh(saved.cwd,false);
    else await refresh(state.path,false);
    for(const entry of saved.tabs||[]){
      const it={name:entry.name,path:entry.path,type:'file'};
      if(entry.kind==='preview'){await preview(it);continue;}
      if(entry.kind==='untitled'){
        openTab({kind:'editor',untitled:true,path:'untitled://'+newId(),name:entry.name,content:entry.draft||'',dirty:true});
        continue;
      }
      try{
        const file=await api(ACTIONS.READ,{path:entry.path});
        const dirty=typeof entry.draft==='string';
        const stale=dirty&&entry.revision!==file.revision;
        if(stale)warnings.push(entry.name+' changed on disk. The restored draft is protected.');
        openTab({kind:'editor',path:file.path,name:entry.name,content:dirty?entry.draft:file.content,
          dirty,mtime:file.mtime,stamp:file.stamp,restoreConflict:stale,external:stale?'Changed on disk':'',revision:dirty?entry.revision:file.revision});
      }catch(error){
        warnings.push(entry.name+' could not be opened.');
        if(typeof entry.draft==='string'){
          openTab({kind:'editor',path:'untitled://'+newId(),untitled:true,name:entry.name,content:entry.draft,dirty:true});
        }
      }
    }
    const selected=state.tabs[saved.active||0];
    if(selected)state.active=selected.id;
    state.msg=warnings.join(' ')||(selected?'Restored workspace files':'Ready');
    render();renderStatusOnly();
    last=JSON.stringify(exportFiles());ready=true;
  }
  const view=document.getElementById('app');
  view.inert=true;
  view.setAttribute('aria-busy','true');
  restoreFiles().catch(error=>{
    state.msg='Workspace restore failed. Rerun this cell to retry. '+error.message;
    renderStatusOnly();
  }).finally(()=>{view.inert=false;view.removeAttribute('aria-busy');});
  document.addEventListener('click',()=>setTimeout(window.workdeckCheckpoint,100),true);
  setInterval(()=>{if(!document.hidden&&!window.frameElement?.hidden)window.workdeckCheckpoint();},1700);
}


if(globalThis.WorkdeckScience && typeof MutationObserver!=='undefined'){
  const mounts=new Set();
  const attach=()=>{
    for(const node of mounts)if(!node.isConnected){node.dispose?.();mounts.delete(node);}
    for(const node of document.querySelectorAll('[data-science]:not([data-ready])')){
      const tab=state.tabs.find(t=>t.id===node.dataset.science);
      if(tab?.preview){globalThis.WorkdeckScience.mount(node,tab.mode==='Atoms'&&tab.preview.viewer?.positions?{...tab.preview.viewer.positions,name:tab.name}:tab.preview,tab);mounts.add(node);}
    }
  };
  new MutationObserver(attach).observe(document.body,{subtree:true,childList:true});
  attach();
}
