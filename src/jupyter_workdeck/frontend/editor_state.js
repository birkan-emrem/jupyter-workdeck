/* One independent local generation per editor. Disk revisions come from the server. */
(() => {
  'use strict';
  function change(tab, content) {
    if (tab.content !== content) tab.generation = (tab.generation || 0) + 1;
    tab.content = content;
    tab.dirty = true;
  }
  function capture(tab) {
    return Object.freeze({
      path: tab.path, revision: tab.revision, mtime: tab.mtime,
      content: tab.content, generation: tab.generation || 0,
    });
  }
  function matches(tab, request) {
    return Boolean(tab && request && tab.path === request.path &&
      tab.revision === request.revision && tab.content === request.content &&
      (tab.generation || 0) === request.generation);
  }
  async function commit(tab, request, write) {
    if (!matches(tab, request)) throw new Error('Review is out of date. Review the current draft again.');
    if (tab.saving) throw new Error('Save already in progress.');
    tab.saving = true;
    try {
      const result = await write(request);
      const clean = matches(tab, request);
      if (tab.path === request.path) {
        tab.mtime = result.mtime;
        tab.revision = result.revision;
        if(result.stamp)tab.stamp=result.stamp;
        delete tab.external;delete tab.restoreConflict;
      }
      tab.dirty = !clean;
      return clean;
    } finally { tab.saving = false; }
  }
  globalThis.WorkdeckEditor = Object.freeze({change, capture, matches, commit});
})();
