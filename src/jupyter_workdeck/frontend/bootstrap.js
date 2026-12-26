(async () => {
  'use strict';
  const notice = document.getElementById('wd-loading');
  const spec = JSON.parse(document.getElementById('wd-assets').textContent);
  let failedURL;
  try {
    let host = window;
    for (let i=0; i<6 && host.parent !== host && host.location.protocol === 'about:'; i++) host = host.parent;
    const href = host.location.href;
    const config = host.document.getElementById('jupyter-config-data');
    const base = config && JSON.parse(config.textContent).baseUrl;
    const prefix = base && /^\/(?!\/)/.test(base) ? base.replace(/\/$/, '') :
      host.location.pathname.split(/\/(?:lab|tree|notebooks|doc|voila|workspaces|nbclassic|workdeck)(?=\/|$)/)[0].replace(/\/$/, '');
    globalThis.__workdeckBase = prefix;
    globalThis.__workdeckPage = href;
    const path = prefix + '/workdeck/static/' + spec.version + '/';
    const load = name => new Promise((resolve,reject) => {
      const css = name.endsWith('.css');
      const el = document.createElement(css ? 'link' : 'script');
      const url = new URL(path + name, href);
      if (spec.revision) url.searchParams.set('build',spec.revision);
      if (url.origin !== host.location.origin) throw new Error('Unexpected asset origin');
      if (css) { el.rel='stylesheet'; el.href=url.href; }
      else { el.async=false; el.src=url.href; }
      el.onload=resolve; el.onerror=()=>{failedURL=url.href;reject(new Error(name));};
      document.head.appendChild(el);
    });
    await Promise.all(spec.names.filter(n=>n.endsWith('.css')).map(load));
    notice.hidden=true;
    await Promise.all(spec.names.filter(n=>n.endsWith('.js')).map(load));
    document.documentElement.dataset.workdeckReady = spec.version;
  } catch (error) {
    notice.hidden=false;
    let reason='Cannot load Workdeck '+spec.version+' ('+error.message+'). ';
    notice.textContent=reason+'Checking the server extension…';
    if(failedURL){
      const abort=new AbortController();
      const timer=setTimeout(()=>abort.abort(),4000);
      try{
        const response=await fetch(failedURL,{signal:abort.signal,credentials:'same-origin',cache:'no-store',redirect:'manual'});
        if(response.status===404)reason+='HTTP 404. This server has no matching asset. ';
        else if([401,403].includes(response.status)||response.type==='opaqueredirect')reason+='Check the Jupyter login and proxy. ';
        else if(!response.ok)reason+='HTTP '+response.status+'. ';
        else reason+='The file is reachable. Check the browser console for blocked assets. ';
      }catch{reason+='Could not verify the connection. ';}finally{clearTimeout(timer);}
    }
    notice.textContent=reason+'Run jupyter server extension list in the server environment. After installing or upgrading, open a fresh Jupyter server or a second Open OnDemand session and rerun the cell. Existing sessions can stay open.';
  }
})();
