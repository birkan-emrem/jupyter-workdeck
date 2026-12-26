(() => {
  'use strict';
  globalThis.WorkdeckAPI = config => async (action, data={}) => {
    const token = document.cookie.match(/(?:^|; )_xsrf=([^;]+)/);
    const headers={'Content-Type':'application/json','X-Workdeck-Token':config.capability};
    if (token) headers['X-XSRFToken']=decodeURIComponent(token[1]);
    const response=await fetch(globalThis.WorkdeckShell.apiUrl(action),{
      method:'POST',credentials:'same-origin',cache:'no-store',headers,
      body:JSON.stringify({...data,session_id:config.sessionId}),
    });
    let result;
    try { result=await response.json(); }
    catch (_) { throw new Error('Workdeck server unavailable. Check the login and extension, then open a fresh Jupyter or OOD session and rerun the cell.'); }
    if (!response.ok || result.ok === false) throw new Error(result.error||result.message||'Request failed');
    return result;
  };
})();
