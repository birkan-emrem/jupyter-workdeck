(() => {
  'use strict';
  const config = JSON.parse(document.getElementById('payload').textContent);
  const api = globalThis.WorkdeckAPI(config);
  const shell = globalThis.WorkdeckShell;
  const $ = (id) => document.getElementById(id);
  const root = $('app');
  root.setAttribute('data-workdeck-shell', 'jobs');
  const apply = () =>
    shell.apply(
      root,
      shell.resolveStyle(config.style),
      shell.resolveAppearance(config.appearance),
      shell.resolveDensity(config.density),
    );
  apply();
  shell.subscribe(apply);
  root.innerHTML = `<header><div><h1>Jobs &amp; output</h1><p id="host">Checking the Jupyter host…</p></div>
    <button id="refresh">Refresh</button></header>
    <section id="metrics"></section>
    <div id="allocation" hidden></div>
    <div id="filters" hidden><button data-state="All" aria-pressed="true">All</button><button data-state="Running">Running</button><button data-state="Pending">Pending</button><button data-state="History" title="Request the past 24 hours from sacct">History · 24 h</button>
    <input id="query" type="search" aria-label="Filter jobs" placeholder="Job ID, name or partition"></div>
    <p id="context"></p><div id="queue"></div><p role="status" id="notice"></p>
    <div id="actions"><form id="submit" hidden><label for="script">Batch script</label><input id="script" placeholder="run.sbatch" required><button>Review submission</button></form>
    <form id="log"><label for="file">Live output</label><input id="file" placeholder="slurm-123.out" required><button>Follow</button><button type="button" id="pause" hidden>Pause</button></form></div>
    <div id="outtools" hidden><span id="fileStatus"></span><input id="logsearch" type="search" aria-label="Filter output lines" placeholder="Filter lines">
    <label><input id="scroll" type="checkbox" checked> Auto-scroll</label></div><pre id="output" hidden></pre>
    <details><summary>GPU sampling</summary><p>Runs one host query on demand. Sampling can affect the workload. Host readings include other processes.</p>
    <label>Intel device <input id="device" type="number" min="0" max="999" value="0"></label>
    <button id="gpu">Sample GPU</button><pre id="gpuText"></pre></details>
    <dialog id="confirm"><h2 id="question"></h2><pre id="source"></pre><p>Confirm within 60 seconds.</p><div>
    <button id="back">Go back</button><button id="commit">Confirm</button></div></dialog>`;
  $('submit').hidden = !config.controls;
  function notice(msg) {
    $('notice').textContent = msg;
  }
  const report = (err) => notice(err.message);
  const text = (tag, content) => {
    const el = document.createElement(tag);
    el.textContent = content;
    return el;
  };
  let busy = false,
    following = '',
    next = null,
    polling = false;
  let preparing = false;
  async function review(operation, target) {
    if (preparing || $('confirm').open) return;
    preparing = true;
    try {
      const data = await api('jobs_prepare', { operation, target });
      $('question').textContent = data.label;
      $('source').textContent = data.script;
      $('commit').textContent = operation === 'cancel' ? 'Cancel job' : 'Submit job';
      next = { operation, target, ticket: data.ticket };
      $('confirm').showModal();
    } catch (error) {
      report(error);
    } finally {
      preparing = false;
    }
  }
  $('back').onclick = () => $('confirm').close();
  $('commit').onclick = async () => {
    if (!next) return;
    const job = next;
    next = null;
    $('confirm').close();
    $('source').textContent = '';
    try {
      const res = await api('jobs_confirm', job);
      notice(res.message);
      await refresh();
    } catch (error) {
      report(error);
    }
  };
  $('submit').onsubmit = (e) => {
    e.preventDefault();
    review('submit', $('script').value);
  };
  $('gpu').onclick = async () => {
    $('gpu').disabled = true;
    try {
      $('gpuText').textContent = (await api('jobs_gpu', { device: $('device').value })).text;
    } catch (error) {
      $('gpuText').textContent = error.message;
    } finally {
      $('gpu').disabled = false;
    }
  };
  let selected = 'All',
    live = null,
    accounting = null,
    reading = false,
    received = 0;
  const filters = Array.from(document.querySelectorAll('[data-state]'));
  const visible = () => !document.hidden && !window.frameElement?.hidden;
  function clock(seconds) {
    if (!Number.isFinite(seconds) || seconds <= 0) return '00:00:00';
    const n = Math.ceil(seconds),
      two = (k) => String(k).padStart(2, '0');
    return (
      (n >= 86400 ? Math.floor(n / 86400) + 'd ' : '') +
      two(Math.floor(n / 3600) % 24) +
      ':' +
      two(Math.floor(n / 60) % 60) +
      ':' +
      two(n % 60)
    );
  }
  function tick() {
    if (!live || !visible()) return;
    const a = live.allocation,
      now = live.timestamp + (performance.now() - received) / 1000;
    const start = +a.JOB_START_TIME,
      end = +a.JOB_END_TIME;
    const time = $('countdown'),
      track = $('used');
    if (time && end > 0) {
      time.textContent = clock(end - now);
      time.classList.toggle('urgent', end - now < 600);
      time.title =
        'Based on the Jupyter host allocation end time. Extensions appear after the next server update.';
    }
    if (track && end > start && start > 0)
      track.value = Math.max(0, Math.min(1, (now - start) / (end - start)));
  }
  function category(job) {
    return ['RUNNING', 'COMPLETING'].includes(job.state)
      ? 'Running'
      : ['PENDING', 'CONFIGURING'].includes(job.state)
        ? 'Pending'
        : 'Other';
  }
  function renderRows() {
    if (!live) return;
    const historic = selected === 'History',
      d = historic ? accounting : live;
    for (const b of filters) {
      const key = b.dataset.state;
      b.setAttribute('aria-pressed', String(key === selected));
      if (key === 'History') {
        b.hidden = !live.accounting;
        b.disabled = reading;
      } else
        b.textContent =
          key +
          ' (' +
          (key === 'All' ? live.jobs : live.jobs.filter((j) => category(j) === key)).length +
          ')';
    }
    const context = $('context'),
      query = $('query').value.trim().toLowerCase();
    context.textContent = historic ? 'Completed and ended jobs · past 24 hours · refresh manually' : '';
    const empty = (msg) => $('queue').replaceChildren(text('p', msg));
    if (historic && (reading || !d))
      return empty(reading ? 'Reading accounting records…' : 'No accounting records loaded.');
    if (historic && d.error) return empty(d.error);
    if (!historic && live.queue_error) return empty('Unable to read queue · ' + live.queue_error);
    if (!historic && !d.available)
      return empty('Slurm is unavailable on this host. You can follow a local output file below.');
    if (d.truncated) context.textContent += ' Showing only the first ' + d.jobs.length + ' records.';
    if (!d.jobs.length) return empty(historic ? 'No finished jobs reported.' : 'No active or pending jobs.');
    const jobs = d.jobs.filter(
      (j) =>
        (historic || selected === 'All' || category(j) === selected) &&
        (!query || Object.values(j).join(' ').toLowerCase().includes(query)),
    );
    if (!jobs.length) return empty('No matching jobs.');
    const table = document.createElement('table');
    const head = table.createTHead().insertRow();
    const fields = {
      id: 'Job',
      name: 'Name',
      state: 'State',
      partition: 'Partition',
      cpus: 'CPUs',
      nodes: 'Nodes',
      elapsed: 'Elapsed',
      ...(historic
        ? { end: 'Ended', exit: 'Exit code' }
        : { gres: 'GRES', remaining: 'Left', reason: 'Nodes / reason' }),
    };
    for (const name of Object.values(fields)) head.append(text('th', name));
    head.append(text('th', 'Actions'));
    const body = table.createTBody();
    for (const job of jobs) {
      const row = body.insertRow();
      for (const field of Object.keys(fields)) {
        const td = row.insertCell();
        td.textContent = job[field];
        td.title = job[field];
        if (field === 'state') td.className = category(job);
      }
      const cell = row.insertCell();
      if (/^\d+(?:_\d+)?$/.test(job.id)) {
        const log = text('button', 'Output');
        log.onclick = () => {
          $('file').value = 'slurm-' + job.id + '.out';
          $('log').requestSubmit();
        };
        cell.append(log);
        if (config.controls && !historic) {
          const stop = text('button', 'Cancel');
          stop.onclick = () => review('cancel', job.id);
          cell.append(stop);
        }
      }
    }
    $('queue').replaceChildren(table);
  }
  async function loadHistory() {
    if (reading) return;
    reading = true;
    renderRows();
    try {
      accounting = await api('jobs_history');
    } catch (error) {
      accounting = { error: error.message };
    } finally {
      reading = false;
      renderRows();
    }
  }
  for (const button of filters)
    button.onclick = () => {
      selected = button.dataset.state;
      if (selected === 'History') loadHistory();
      else renderRows();
    };
  $('query').oninput = renderRows;
  function render(d) {
    live = d;
    received = performance.now();
    $('host').textContent =
      d.host +
      ' · ' +
      (config.controls ? 'Job controls enabled' : 'Read only') +
      ' · ' +
      new Date(d.timestamp * 1000).toLocaleTimeString();
    const a = d.allocation,
      r = d.resources;
    const metrics = [
      ['Allocation', a.JOB_ID || 'None'],
      ['CPUs / node', a.JOB_CPUS_PER_NODE || '—'],
      ['GPU IDs', a.JOB_GPUS || '—'],
      ['Time left', '—'],
      ['Host CPU', r.host_cpu === undefined ? '—' : r.host_cpu + '%'],
      ['Host RAM', r.host_ram === undefined ? '—' : r.host_ram + '%'],
    ];
    $('metrics').replaceChildren(
      ...metrics.map(([label, value]) => {
        const tile = document.createElement('div'),
          metric = text('strong', value);
        if (label === 'Time left') metric.id = 'countdown';
        tile.append(text('span', label), metric);
        return tile;
      }),
    );
    const alloc = $('allocation');
    alloc.hidden = !a.JOB_ID;
    if (a.JOB_ID) {
      const items = [
        a.JOB_NAME,
        a.JOB_PARTITION,
        a.JOB_NUM_NODES && a.JOB_NUM_NODES + ' nodes',
        a.NTASKS && a.NTASKS + ' tasks',
        a.CPUS_PER_TASK && a.CPUS_PER_TASK + ' CPUs/task',
        a.MEM_PER_NODE && a.MEM_PER_NODE + ' MiB/node',
        a.MEM_PER_CPU && a.MEM_PER_CPU + ' MiB/CPU',
      ].filter(Boolean);
      alloc.replaceChildren(text('span', items.join(' · ')));
      if (+a.JOB_END_TIME > +a.JOB_START_TIME && +a.JOB_START_TIME > 0) {
        const track = text('progress', '');
        track.id = 'used';
        track.max = 1;
        track.setAttribute('aria-label', 'Allocation time used');
        alloc.append(track);
      }
    }
    $('submit').hidden = !config.controls || !d.available;
    $('filters').hidden = !d.available && !d.accounting;
    if (!d.accounting && selected === 'History') selected = 'All';
    tick();
    renderRows();
  }
  async function refresh() {
    if (busy) return;
    busy = true;
    $('refresh').disabled = true;
    try {
      render(await api('jobs_status'));
    } catch (error) {
      report(error);
      $('host').textContent = 'Queue unavailable · data may be stale';
    } finally {
      busy = false;
      $('refresh').disabled = false;
    }
  }
  let snapshot = null,
    version = 0;
  function paintLog() {
    if (!snapshot) return;
    const out = $('output'),
      before = out.scrollTop;
    out.hidden = false;
    const q = $('logsearch').value.toLowerCase(),
      lines = snapshot.text.split('\n');
    const filtered = q ? lines.filter((s) => s.toLowerCase().includes(q)) : lines;
    $('fileStatus').textContent =
      snapshot.file +
      ' · ' +
      snapshot.size.toLocaleString() +
      ' B · ' +
      (q ? filtered.length + ' matches' : snapshot.limited ? 'Partial tail' : 'All lines');
    const value = filtered.join('\n') || (q ? 'No matching lines.' : 'Waiting for output…');
    if (out.textContent !== value) out.textContent = value;
    out.scrollTop = $('scroll').checked ? out.scrollHeight : before;
  }
  async function updateLog() {
    const file = following,
      seq = version;
    if (!file || polling) return;
    polling = true;
    try {
      const data = await api('jobs_tail', { file });
      if (seq !== version) return;
      snapshot = { file, ...data };
      paintLog();
    } catch (error) {
      if (seq === version) {
        $('fileStatus').textContent = file + ' · ' + error.message + ' · Retrying';
        if (!snapshot) {
          $('output').hidden = false;
          $('output').textContent = 'Waiting for readable output…';
        }
      }
    } finally {
      polling = false;
      if (version !== seq && following) updateLog();
    }
  }
  $('logsearch').oninput = paintLog;
  $('scroll').onchange = paintLog;
  $('log').onsubmit = (e) => {
    e.preventDefault();
    version++;
    following = $('file').value;
    snapshot = null;
    $('output').hidden = true;
    $('fileStatus').textContent = 'Checking output…';
    $('outtools').hidden = false;
    $('pause').hidden = false;
    notice('Following ' + following + ' · last 120 lines, up to 64 KiB');
    updateLog();
  };
  $('pause').onclick = () => {
    version++;
    following = '';
    $('pause').hidden = true;
    notice('Output paused.');
  };
  $('refresh').onclick = () => {
    notice('');
    refresh();
    if (selected === 'History') loadHistory();
    updateLog();
  };
  setInterval(() => {
    if (visible()) refresh();
  }, config.refresh * 1000);
  setInterval(() => {
    if (visible()) updateLog();
  }, 4000);
  setInterval(tick, 1000);
  refresh();
})();
