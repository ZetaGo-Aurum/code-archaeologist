/* Code Archaeologist dashboard — dependency-free vanilla JS (canvas graph, SVG/CSS charts). */
(() => {
  'use strict';

  // ------------------------------------------------------------------ utils //
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
  const fmtInt = (n) => Number(n || 0).toLocaleString('en-US');
  const fmtNum = (n, digits = 2) => (n === null || n === undefined || Number.isNaN(Number(n)) ? '—' : Number(n).toFixed(digits));
  const fmtPct = (x) => `${(Number(x || 0) * 100).toFixed(1)}%`;
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const debounce = (fn, ms) => { let t = null; return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); }; };
  const fmtDate = (value) => { if (!value) return '—'; const d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString(); };

  let toastTimer = null;
  function toast(message, isError = false) {
    const el = $('#toast');
    el.textContent = message;
    el.classList.toggle('error', !!isError);
    el.classList.remove('hidden');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add('hidden'), isError ? 6500 : 3200);
  }

  async function api(method, path, body) {
    const options = { method, headers: {} };
    if (body !== undefined) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(path, options);
    } catch (err) {
      throw new Error(`Cannot reach the local server (${err.message})`);
    }
    const type = response.headers.get('content-type') || '';
    const data = type.includes('application/json') ? await response.json().catch(() => null) : await response.text();
    if (!response.ok) {
      let detail = data && data.detail ? data.detail : (typeof data === 'string' && data ? data : `HTTP ${response.status}`);
      if (typeof detail !== 'string') detail = JSON.stringify(detail);
      throw new Error(detail);
    }
    return data;
  }

  // ------------------------------------------------------------------ state //
  const state = {
    health: null,
    projects: [],
    projectId: null,
    analysis: null,
    tab: 'overview',
    job: null,
    jobTimer: null,
    settings: null,
    graph: { level: 'file', maxNodes: 300, onlyCycles: false, cluster: false, data: null, search: '', selectedId: null },
    explorer: { selected: null, openDirs: new Set() },
    dead: { tier: '', kind: '', aboveOnly: false },
    complexity: { filter: '', sort: 'max' },
    impact: { selected: [], result: null },
    docs: { kind: 'analysis', cache: {} },
  };
  let graphView = null;
  let archView = null;
  let impactView = null;
  let lastArchData = null;

  // ------------------------------------------------------------- navigation //
  function updateHash() {
    if (!state.projectId) return;
    try { history.replaceState(null, '', `#project=${state.projectId}&tab=${state.tab}`); } catch (err) { /* ignore */ }
  }

  function showTab(name, persist = true) {
    state.tab = name;
    $$('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
    $$('.tab').forEach((t) => t.classList.toggle('active', t.id === `tab-${name}`));
    if (persist) { localStorage.setItem('ca_tab', name); updateHash(); }
    if (!state.analysis) return;
    if (name === 'graph') loadGraph();
    if (name === 'architecture') requestAnimationFrame(() => { if (archView) { archView._resize(); archView.fit(); } });
    if (name === 'impact' && state.impact.result) requestAnimationFrame(() => { if (impactView) { impactView._resize(); impactView.fit(); } });
    if (name === 'docs') loadDoc();
    if (name === 'git') drawGitChart();
  }

  function bindNav() {
    $$('.nav-btn').forEach((btn) => btn.addEventListener('click', () => showTab(btn.dataset.tab)));
  }

  // ---------------------------------------------------------------- projects //
  function showEmpty(message) {
    const box = $('#emptyState');
    if (message) {
      box.innerHTML = `<h2>Nothing to show yet</h2><p>${esc(message)}</p>`;
    }
    box.classList.remove('hidden');
    $('#overviewBody').classList.add('hidden');
    $('#healthChip').classList.add('hidden');
    $('#navDeadBadge').classList.add('hidden');
  }

  async function refreshProjects() {
    const data = await api('GET', '/api/projects');
    state.projects = data.projects || [];
    const select = $('#projectSelect');
    if (!state.projects.length) {
      select.innerHTML = '<option value="">No projects yet</option>';
      return;
    }
    select.innerHTML = state.projects.map((p) => {
      const latest = p.latest_analysis;
      const label = `${p.name}${latest ? ` — health ${fmtNum(latest.summary.health_overall, 0)} (${latest.summary.health_grade})` : ' — not analyzed'}`;
      return `<option value="${p.id}">${esc(label)}</option>`;
    }).join('');
    if (state.projectId) select.value = String(state.projectId);
  }

  function resetProjectViews() {
    state.docs.cache = {};
    state.docs.kind = 'analysis';
    $$('#docSegment button').forEach((b) => b.classList.toggle('active', b.dataset.doc === 'analysis'));
    state.impact = { selected: [], result: null };
    state.graph.data = null;
    state.graph.selectedId = null;
    state.explorer.selected = null;
    state.explorer.openDirs = new Set();
    $('#graphDetail').classList.add('hidden');
    $('#impactResult').classList.add('hidden');
    $('#explorerResults').classList.add('hidden');
    $('#explorerSearch').value = '';
    $('#deadTier').value = '';
    $('#deadKind').value = '';
    $('#deadAboveThreshold').checked = false;
    state.dead = { tier: '', kind: '', aboveOnly: false };
    $('#complexityFilter').value = '';
    state.complexity = { filter: '', sort: 'max' };
  }

  async function selectProject(id) {
    const project = state.projects.find((p) => p.id === id);
    if (!project) { state.projectId = null; state.analysis = null; showEmpty(); return; }
    state.projectId = id;
    localStorage.setItem('ca_project', String(id));
    $('#projectSelect').value = String(id);
    if (!project.latest_analysis) {
      state.analysis = null;
      showEmpty(`"${project.name}" has no stored analysis yet. Press "Re-analyze" to analyze it.`);
      updateHash();
      return;
    }
    try {
      state.analysis = await api('GET', `/api/projects/${id}/analysis`);
    } catch (err) {
      toast(err.message, true);
      state.analysis = null;
      showEmpty(`Could not load the analysis: ${err.message}`);
      return;
    }
    resetProjectViews();
    renderAll();
    updateHash();
  }

  function bindTopbar() {
    $('#addProjectForm').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const input = $('#projectPathInput');
      const path = input.value.trim();
      if (!path) { toast('Enter the path of a project folder first.', true); return; }
      const button = $('#analyzeBtn');
      button.disabled = true;
      button.textContent = 'Adding…';
      try {
        const project = await api('POST', '/api/projects', { path });
        input.value = '';
        state.projectId = project.id;
        await refreshProjects();
        await startAnalysis(project.id);
      } catch (err) {
        toast(err.message, true);
      } finally {
        button.disabled = false;
        button.textContent = 'Analyze project';
      }
    });
    $('#projectSelect').addEventListener('change', (ev) => { const id = Number(ev.target.value); if (id) selectProject(id); });
    $('#deleteProjectBtn').addEventListener('click', async () => {
      if (!state.projectId) { toast('No project selected.', true); return; }
      const project = state.projects.find((p) => p.id === state.projectId);
      if (!project) return;
      if (!window.confirm(`Remove "${project.name}" from Code Archaeologist?\n\nOnly the stored database record and analyses are removed. Project files are never touched.`)) return;
      try {
        await api('DELETE', `/api/projects/${state.projectId}`);
        state.projectId = null;
        state.analysis = null;
        localStorage.removeItem('ca_project');
        await refreshProjects();
        const next = state.projects.find((p) => p.latest_analysis) || state.projects[0];
        if (next) await selectProject(next.id); else showEmpty();
      } catch (err) { toast(err.message, true); }
    });
    $('#reanalyzeBtn').addEventListener('click', () => {
      if (!state.projectId) { toast('Select or add a project first.', true); return; }
      startAnalysis(state.projectId);
    });
    $('#cancelJobBtn').addEventListener('click', async () => {
      if (!state.job) return;
      try { await api('POST', `/api/jobs/${state.job.id}/cancel`); toast('Cancellation requested…'); } catch (err) { toast(err.message, true); }
    });
  }

  // -------------------------------------------------------------------- jobs //
  function showJobBar(job) {
    $('#jobBar').classList.remove('hidden');
    $('#cancelJobBtn').classList.remove('hidden');
    $('#jobStage').textContent = `${job.status} · ${job.stage || ''}`;
    $('#jobMessage').textContent = job.message || '';
    $('#jobProgress').style.width = `${clamp(job.percent || 0, 0, 100)}%`;
  }
  function hideJobBar() { $('#jobBar').classList.add('hidden'); $('#cancelJobBtn').classList.remove('hidden'); }

  async function startAnalysis(projectId, overrides) {
    try {
      const data = await api('POST', `/api/projects/${projectId}/analyze`, overrides || {});
      trackJob(data.job);
    } catch (err) { toast(err.message, true); }
  }

  function trackJob(job) {
    state.job = job;
    showJobBar(job);
    clearInterval(state.jobTimer);
    state.jobTimer = setInterval(async () => {
      if (!state.job) return;
      let current;
      try { current = await api('GET', `/api/jobs/${state.job.id}`); }
      catch (err) { clearInterval(state.jobTimer); state.jobTimer = null; state.job = null; hideJobBar(); toast(err.message, true); return; }
      state.job = current;
      showJobBar(current);
      if (current.status === 'done') {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null;
        setTimeout(hideJobBar, 500);
        const pid = current.project_id;
        try { await refreshProjects(); await selectProject(pid); toast('Analysis complete.'); } catch (err) { toast(err.message, true); }
      } else if (current.status === 'error') {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null;
        $('#jobStage').textContent = 'error';
        $('#jobMessage').textContent = current.error || 'Analysis failed';
        $('#cancelJobBtn').classList.add('hidden');
        toast(current.error || 'Analysis failed', true);
        setTimeout(hideJobBar, 7000);
      } else if (current.status === 'cancelled') {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null;
        toast('Analysis cancelled.');
        setTimeout(hideJobBar, 900);
      }
    }, 450);
  }

  // ------------------------------------------------------------------ render //
  function renderAll() {
    const a = state.analysis;
    if (!a) return;
    $('#emptyState').classList.add('hidden');
    $('#overviewBody').classList.remove('hidden');
    const chip = $('#healthChip');
    chip.classList.remove('hidden');
    chip.textContent = `Health ${fmtNum(a.summary.health_overall, 1)} · ${a.summary.health_grade} · ${a.dna.fingerprint}`;
    const badge = $('#navDeadBadge');
    badge.classList.remove('hidden');
    badge.textContent = String(a.summary.dead_code_candidates);
    renderOverview();
    renderArchitecture();
    initExplorer();
    renderDeadCode();
    renderComplexity();
    renderImpactControls();
    renderGit();
    loadDoc(true);
    if (state.tab === 'graph') loadGraph();
  }

  function barsHtml(items, opts = {}) {
    const max = opts.max || Math.max(1, ...items.map((i) => Number(i.value) || 0));
    if (!items.length) return `<div class="muted small">${esc(opts.empty || 'No data.')}</div>`;
    return `<div class="bars">${items.map((item) => {
      const value = Number(item.value) || 0;
      const width = clamp((value / max) * 100, 0, 100);
      const display = item.display !== undefined ? item.display : fmtInt(value);
      return `<div class="bar-row ${item.cls || ''}"><span class="bar-label" title="${esc(item.title || item.label)}">${esc(item.label)}</span><div class="bar-track"><div class="bar-fill" style="width:${width}%"></div></div><span class="bar-value">${esc(display)}</span></div>`;
    }).join('')}</div>`;
  }

  function prepCanvas(canvas, cssHeight) {
    const rect = canvas.getBoundingClientRect();
    const width = Math.max(200, Math.round(rect.width || canvas.clientWidth || 600));
    const height = Math.max(120, Math.round(cssHeight || rect.height || canvas.clientHeight || 260));
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    return { ctx, w: width, h: height };
  }

  // ----------------------------------------------------------------- overview //
  function renderOverview() {
    const a = state.analysis;
    const s = a.summary;
    const healthClass = s.health_overall >= 70 ? 'ok' : s.health_overall >= 55 ? 'warn' : 'danger';
    const cycleClass = s.circular_dependencies > 0 ? 'danger' : 'ok';
    const deadClass = s.dead_code_candidates > 0 ? 'warn' : 'ok';
    const cards = [
      ['Source files', fmtInt(s.source_files), `${fmtInt(s.total_files)} files total · ${fmtInt(s.total_loc)} LOC`, 'accent'],
      ['Modules', fmtInt(s.modules), 'top-level modules', ''],
      ['Classes', fmtInt(s.classes), `${fmtInt(s.variables)} module-level variables`, ''],
      ['Functions', fmtInt(s.functions), `${fmtInt(s.methods)} methods`, ''],
      ['Dependencies', fmtInt(s.dependency_edges), `${fmtInt(s.symbol_edges)} symbol edges`, 'violet'],
      ['Circular deps', fmtInt(s.circular_dependencies), `${fmtInt(s.circular_files)} files involved`, cycleClass],
      ['Dead code candidates', fmtInt(s.dead_code_candidates), `${s.dead_code_by_tier.likely || 0} likely · ${s.dead_code_by_tier.possible || 0} possible`, deadClass],
      ['Avg complexity', fmtNum(s.avg_complexity, 2), `max ${fmtInt(s.max_complexity)} · ${fmtInt(s.high_complexity_functions)} above 10`, ''],
      ['Architecture health', fmtNum(s.health_overall, 1), `grade ${s.health_grade} · heuristic`, healthClass],
      ['Architecture', s.primary_architecture, `confidence ${fmtNum(s.architecture_confidence, 2)}`, 'violet'],
    ];
    $('#statCards').innerHTML = cards.map(([label, value, sub, cls]) => `<div class="card ${cls}"><div class="card-label">${esc(label)}</div><div class="card-value ${String(value).length > 12 ? 'small-text' : ''}">${esc(value)}</div><div class="card-sub">${esc(sub)}</div></div>`).join('');
    renderGauge(a.health);
    $('#archMiniSummary').textContent = a.architecture.summary;
    $('#archBars').innerHTML = barsHtml(a.architecture.patterns.map((p) => ({ label: p.pattern, value: p.confidence, display: fmtNum(p.confidence, 2), title: p.evidence.join(' | ') })), { max: 1, empty: 'No pattern was scored.' });
    $('#complexityBars').innerHTML = barsHtml(a.complexity.distribution.map((b) => ({ label: b.label, value: b.count, display: fmtInt(b.count) })));
    const m = a.complexity.metrics || {};
    $('#complexityNote').textContent = `${fmtInt(m.total_callables)} functions/methods measured · mean ${fmtNum(m.mean_complexity, 2)} · p90 ${fmtNum(m.p90_complexity, 2)} · max ${fmtNum(m.max_complexity, 0)}`;
    $('#langBars').innerHTML = barsHtml(Object.entries(a.summary.languages).map(([k, v]) => ({ label: k, value: v })), { empty: 'No parsed source languages.' });
    $('#categoryBars').innerHTML = barsHtml(Object.entries(a.summary.categories).map(([k, v]) => ({ label: k, value: v })), { empty: 'No files.' });
    const f = a.dna.features || {};
    const kv = [
      ['DNA fingerprint', a.dna.fingerprint],
      ['Dependency density', fmtNum(f.dep_density, 4)],
      ['Avg fan-out / fan-in', `${fmtNum(f.avg_fan_out, 2)} / ${fmtNum(f.avg_fan_in, 2)}`],
      ['Cycle file share', fmtPct(f.cycle_share)],
      ['Mean complexity', fmtNum(f.mean_complexity, 2)],
      ['Documentation coverage', fmtPct(f.doc_coverage)],
    ];
    $('#dnaKv').innerHTML = kv.map(([k, v]) => `<div class="kv-item"><div class="k">${esc(k)}</div><div class="v mono" style="font-size:${String(v).length > 14 ? '12px' : '15px'}">${esc(v)}</div></div>`).join('');
    const tech = Object.entries(a.dna.tech_stack || {});
    $('#dnaTech').innerHTML = tech.length ? `<span class="muted small">Technology stack: </span>${tech.map(([k, v]) => `<span class="tag">${esc(k)} · ${v}</span>`).join('')}` : '<span class="muted small">No technology stack markers detected.</span>';
    drawDnaRadar($('#dnaRadar'), a.dna, a.health);
    $('#warningsList').innerHTML = (a.warnings && a.warnings.length) ? `<ul class="notes">${a.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul>` : '<div class="muted small">No warnings — all scanned source files parsed successfully within the configured limits.</div>';
  }

  function renderGauge(health) {
    const overall = clamp(Number(health.overall || 0), 0, 100);
    const r = 62;
    const c = 2 * Math.PI * r;
    const off = c * (1 - overall / 100);
    const color = overall >= 85 ? '#5ee6b0' : overall >= 70 ? '#6ea8ff' : overall >= 55 ? '#fbbf5a' : '#ff7a90';
    const rows = health.metrics.map((m) => {
      const metricClass = !m.measured ? 'low' : m.score < 55 ? 'low' : m.score < 75 ? 'mid' : '';
      const tip = `${m.detail || ''}${m.formula ? ' | Formula: ' + m.formula : ''}`;
      return `<div class="metric-row ${metricClass}"><span class="name" title="${esc(tip)}">${esc(m.label)}${m.measured ? '' : ' (n/a)'}</span><div class="track"><div class="fill" style="width:${m.measured ? clamp(m.score, 0, 100) : 0}%"></div></div><span class="val">${m.measured ? fmtNum(m.score, 0) : '—'}</span></div>`;
    }).join('');
    $('#healthGauge').innerHTML = `<div class="gauge-wrap"><div class="gauge"><svg width="150" height="150" viewBox="0 0 150 150"><circle cx="75" cy="75" r="${r}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="11"/><circle cx="75" cy="75" r="${r}" fill="none" stroke="${color}" stroke-width="11" stroke-linecap="round" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"></circle></svg><div class="gauge-center"><div class="gauge-value" style="color:${color}">${fmtNum(overall, 1)}</div><div class="gauge-grade">GRADE ${esc(health.grade)}</div></div></div><div class="metric-list">${rows}</div></div><div class="muted small" style="margin-top:10px">${esc(health.disclaimer)}</div>`;
    $('#healthIssues').innerHTML = (health.top_issues || []).slice(0, 5).map((i) => `<li>${esc(i)}</li>`).join('');
  }

  function drawDnaRadar(canvas, dna, health) {
    const f = dna.features || {};
    const axes = [
      ['Layered', clamp(f.pat_layered || 0, 0, 1)],
      ['MVC', clamp(f.pat_mvc || 0, 0, 1)],
      ['Clean', clamp(f.pat_clean || 0, 0, 1)],
      ['Hexagonal', clamp(f.pat_hexagonal || 0, 0, 1)],
      ['Plugin', clamp(f.pat_plugin || 0, 0, 1)],
      ['Health', clamp((health.overall || 0) / 100, 0, 1)],
      ['Docs', clamp(f.doc_coverage || 0, 0, 1)],
      ['Acyclic', clamp(1 - (f.cycle_share || 0), 0, 1)],
    ];
    const { ctx, w, h } = prepCanvas(canvas, 260);
    const cx = w / 2, cy = h / 2 + 4;
    const radius = Math.min(w, h) / 2 - 34;
    const n = axes.length;
    const point = (i, value) => {
      const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
      return [cx + Math.cos(angle) * radius * value, cy + Math.sin(angle) * radius * value];
    };
    ctx.strokeStyle = 'rgba(140,160,255,0.16)';
    ctx.fillStyle = 'rgba(140,160,255,0.12)';
    for (let ring = 1; ring <= 4; ring++) {
      ctx.beginPath();
      for (let i = 0; i < n; i++) { const [x, y] = point(i, ring / 4); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); }
      ctx.closePath(); ctx.stroke();
    }
    for (let i = 0; i < n; i++) {
      const [x, y] = point(i, 1);
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x, y); ctx.stroke();
      const [lx, ly] = point(i, 1.15);
      ctx.fillStyle = 'rgba(203,213,245,0.85)';
      ctx.font = '11px "Segoe UI", system-ui, sans-serif';
      ctx.textAlign = Math.abs(lx - cx) < 6 ? 'center' : (lx > cx ? 'left' : 'right');
      ctx.textBaseline = 'middle';
      ctx.fillText(axes[i][0], lx, ly);
    }
    ctx.beginPath();
    for (let i = 0; i < n; i++) { const [x, y] = point(i, axes[i][1]); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); }
    ctx.closePath();
    const gradient = ctx.createLinearGradient(0, 0, w, h);
    gradient.addColorStop(0, 'rgba(110,168,255,0.32)');
    gradient.addColorStop(1, 'rgba(167,139,250,0.32)');
    ctx.fillStyle = gradient; ctx.fill();
    ctx.strokeStyle = '#8fb4ff'; ctx.lineWidth = 1.6; ctx.stroke();
    for (let i = 0; i < n; i++) {
      const [x, y] = point(i, axes[i][1]);
      ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fillStyle = '#cfe0ff'; ctx.fill();
    }
  }

  // --------------------------------------------------------------- explorer //
  function buildTree(files) {
    const root = { dirs: new Map(), files: [] };
    for (const f of files) {
      const parts = f.path.split('/');
      let node = root;
      for (let i = 0; i < parts.length - 1; i++) {
        const name = parts[i];
        if (!node.dirs.has(name)) node.dirs.set(name, { dirs: new Map(), files: [] });
        node = node.dirs.get(name);
      }
      node.files.push(f);
    }
    return root;
  }

  function fileDotClass(file) {
    if (file.category === 'test') return 'lang-test';
    if (file.category === 'docs') return 'lang-docs';
    if (file.category === 'manifest' || file.category === 'config' || file.category === 'build') return 'lang-manifest';
    return `lang-${file.language}`;
  }

  function treeHtml(node, prefix) {
    const dirs = Array.from(node.dirs.entries()).sort((a, b) => a[0].localeCompare(b[0]));
    const files = node.files.slice().sort((a, b) => a.path.localeCompare(b.path));
    let out = '';
    for (const [name, child] of dirs) {
      const path = prefix ? `${prefix}/${name}` : name;
      const open = state.explorer.openDirs.has(path);
      out += `<details class="tree-dir" data-dir="${esc(path)}" ${open ? 'open' : ''}><summary title="${esc(path)}">${esc(name)}</summary><div class="tree-children">${treeHtml(child, path)}</div></details>`;
    }
    for (const file of files) {
      const active = state.explorer.selected === file.path ? 'active' : '';
      out += `<button class="tree-file ${active}" data-path="${esc(file.path)}" title="${esc(file.path)}"><span class="dot ${fileDotClass(file)}"></span><span class="name">${esc(file.path.split('/').pop())}</span><span class="loc">${fmtInt(file.metrics.loc || '')}</span></button>`;
    }
    return out;
  }

  function initExplorer() {
    const a = state.analysis;
    const dirs = new Set();
    for (const f of a.files) {
      const parts = f.path.split('/');
      for (let i = 0; i < parts.length - 1; i++) dirs.add(parts.slice(0, i + 1).join('/'));
    }
    // open shallow directories by default (depth <= 1)
    state.explorer.openDirs = new Set(Array.from(dirs).filter((d) => d.split('/').length <= 1));
    renderExplorerTree('');
    const detail = $('#fileDetail');
    detail.innerHTML = '<div class="file-body"><div class="muted">Select a file from the tree to inspect its symbols, dependencies and source.</div></div>';
  }

  function renderExplorerTree(filter) {
    const container = $('#fileTree');
    const files = state.analysis ? state.analysis.files : [];
    const needle = (filter || '').trim().toLowerCase();
    if (needle) {
      const matches = files.filter((f) => f.path.toLowerCase().includes(needle)).slice(0, 400);
      container.innerHTML = matches.length ? matches.map((file) => `<button class="tree-file ${state.explorer.selected === file.path ? 'active' : ''}" data-path="${esc(file.path)}" title="${esc(file.path)}"><span class="dot ${fileDotClass(file)}"></span><span class="name">${esc(file.path)}</span></button>`).join('') : '<div class="muted small" style="padding:8px">No files match this filter.</div>';
      return;
    }
    const tree = buildTree(files);
    container.innerHTML = treeHtml(tree, '');
  }

  function symbolCard(s) {
    const params = (s.params || []).map((p) => `${p.name}${p.annotation ? ': ' + p.annotation : ''}${p.default ? ' = ' + p.default : ''}`).join(', ');
    const sig = s.kind === 'class'
      ? `class ${s.name}${s.bases && s.bases.length ? '(' + s.bases.join(', ') + ')' : ''}`
      : `${s.is_async ? 'async ' : ''}${s.name}(${params})${s.returns ? ' -> ' + s.returns : ''}`;
    const tags = [];
    if (s.is_private) tags.push('private');
    if (s.is_exported) tags.push('exported');
    if (s.is_abstract) tags.push('abstract');
    if (s.decorators && s.decorators.length) tags.push('decorators: ' + s.decorators.join(', '));
    const meta = `lines ${s.start_line}–${s.end_line} · ${s.loc} LOC${s.complexity !== null && s.complexity !== undefined ? ' · complexity ' + s.complexity : ''}${s.maintainability_index !== null && s.maintainability_index !== undefined ? ' · MI ' + s.maintainability_index : ''}${tags.length ? ' · ' + tags.join(' · ') : ''}`;
    return `<div class="symbol-card" data-symbol="${esc(s.id)}"><div class="symbol-head"><span class="tag">${esc(s.kind)}</span><span class="symbol-name">${esc(sig)}</span></div><div class="symbol-meta">${esc(meta)}</div>${s.docstring ? `<div class="symbol-doc">${esc(s.docstring)}</div>` : ''}</div>`;
  }

  async function openFile(path, opts = {}) {
    if (!state.projectId) return;
    state.explorer.selected = path;
    $$('.tree-file').forEach((b) => b.classList.toggle('active', b.dataset.path === path));
    const detail = $('#fileDetail');
    detail.innerHTML = '<div class="file-body"><div class="muted">Loading file details…</div></div>';
    let data;
    try {
      data = await api('GET', `/api/projects/${state.projectId}/file?path=${encodeURIComponent(path)}`);
    } catch (err) {
      detail.innerHTML = `<div class="file-body"><div class="muted">${esc(err.message)}</div></div>`;
      return;
    }
    const info = data.info;
    const syms = data.symbols || [];
    const kv = [
      ['Language', info ? info.language : '—'], ['Category', info ? info.category : '—'],
      ['LOC', info ? info.metrics.loc : '—'], ['Classes', info ? info.metrics.classes : '—'],
      ['Functions', info ? info.metrics.functions : '—'], ['Methods', info ? info.metrics.methods : '—'],
      ['Max complexity', info && info.metrics.complexity_max ? info.metrics.complexity_max : '—'],
      ['Size', `${fmtInt(Math.round(data.size_bytes / 1024))} KB`],
    ];
    const symbolsHtml = syms.length
      ? syms.map((s) => symbolCard(s)).join('')
      : '<div class="muted small">No symbols were extracted from this file (it may be documentation, configuration, an asset, or an unsupported language).</div>';
    const depRow = (e, dir) => {
      const other = dir === 'out' ? e.target : e.source;
      const ev = e.evidence && e.evidence[0];
      return `<div class="dep-item"><button class="link mono" data-open="${esc(other)}">${esc(other)}</button><span class="tag">${esc(e.kind)}</span><span class="muted small">×${e.weight}${ev ? ' · ' + esc(ev.detail || '') + ' (line ' + ev.line + ')' : ''}</span></div>`;
    };
    const outgoing = (data.dependencies.outgoing || []).map((e) => depRow(e, 'out')).join('') || '<div class="muted small">No resolved outgoing dependencies.</div>';
    const incoming = (data.dependencies.incoming || []).map((e) => depRow(e, 'in')).join('') || '<div class="muted small">No other source file imports this file.</div>';
    let sourceHtml;
    if (data.content !== null && data.content !== undefined) {
      const lines = data.content.split('\n');
      const maxLines = 4000;
      const shown = lines.slice(0, maxLines);
      sourceHtml = `<div class="source-view"><table>${shown.map((line, i) => {
        const ln = i + 1;
        const hot = opts.highlight && Math.abs(ln - opts.highlight) <= 2;
        return `<tr class="${hot ? 'hl' : ''}"><td class="ln">${ln}</td><td>${esc(line)}</td></tr>`;
      }).join('')}</table></div>${lines.length > maxLines ? `<div class="muted small">Showing the first ${fmtInt(maxLines)} of ${fmtInt(lines.length)} lines.</div>` : ''}`;
    } else if (data.truncated) {
      sourceHtml = '<div class="muted small">Source preview is limited to files up to 512 KB.</div>';
    } else {
      sourceHtml = '<div class="muted small">Binary or unreadable file — no text preview.</div>';
    }
    const badges = `${info && info.category === 'test' ? '<span class="tag ok">test</span>' : ''}${info && info.is_cached ? '<span class="tag info" title="Parse result reused from the content-hash cache">cached parse</span>' : ''}${info && info.is_parse_error ? '<span class="tag likely">parse issue</span>' : ''}`;
    detail.innerHTML = `<div class="file-head"><h2>${esc(data.name)}</h2><span class="file-path">${esc(data.path)}</span>${badges}</div>
      <div class="file-body">
        <div class="kv">${kv.map(([k, v]) => `<div class="kv-item"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`).join('')}</div>
        ${info && info.docstring ? `<div class="symbol-doc"><b>Docstring:</b> ${esc(info.docstring)}</div>` : ''}
        ${info && info.parse_error ? `<div class="issue-list"><li>Parse issue: ${esc(info.parse_error)}</li></div>` : ''}
        <div><h3>Symbols (${syms.length})</h3>${symbolsHtml}</div>
        <div class="grid two">
          <div><h3>Depends on (${(data.dependencies.outgoing || []).length})</h3><div class="dep-list">${outgoing}</div></div>
          <div><h3>Used by (${(data.dependencies.incoming || []).length})</h3><div class="dep-list">${incoming}</div></div>
        </div>
        <div><h3>Source</h3>${sourceHtml}</div>
      </div>`;
    $$('[data-open]', detail).forEach((b) => b.addEventListener('click', () => openFile(b.dataset.open)));
  }

  function bindExplorer() {
    $('#fileTree').addEventListener('click', (ev) => {
      const btn = ev.target.closest('.tree-file');
      if (btn) openFile(btn.dataset.path);
    });
    $('#fileTree').addEventListener('toggle', (ev) => {
      const details = ev.target;
      if (!details || !details.dataset || !details.dataset.dir) return;
      if (details.open) state.explorer.openDirs.add(details.dataset.dir); else state.explorer.openDirs.delete(details.dataset.dir);
    }, true);
    const searchInput = $('#explorerSearch');
    const runSearch = debounce(async () => {
      const q = searchInput.value.trim();
      const box = $('#explorerResults');
      if (q.length < 2) { box.classList.add('hidden'); renderExplorerTree(q); return; }
      try {
        const data = await api('GET', `/api/projects/${state.projectId}/search?q=${encodeURIComponent(q)}&limit=40`);
        const fileHits = (data.files || []).map((f) => `<button class="search-hit" data-kind="file" data-file="${esc(f.path)}"><span class="hit-title"><span class="tag">file</span>${esc(f.path.split('/').pop())}</span><span class="hit-sub">${esc(f.path)}</span></button>`);
        const symHits = (data.symbols || []).map((s) => `<button class="search-hit" data-kind="symbol" data-file="${esc(s.file)}" data-line="${s.line}"><span class="hit-title"><span class="tag">${esc(s.kind)}</span>${esc(s.qualname)}</span><span class="hit-sub">${esc(s.file)}:${s.line}</span></button>`);
        box.innerHTML = [...fileHits, ...symHits].join('') || '<div class="muted small" style="padding:6px">No matches.</div>';
        box.classList.remove('hidden');
      } catch (err) { toast(err.message, true); }
    }, 240);
    searchInput.addEventListener('input', () => {
      const q = searchInput.value.trim();
      if (q.length < 2) { clearTimeout(searchInput._t); $('#explorerResults').classList.add('hidden'); renderExplorerTree(q); return; }
      runSearch();
    });
    $('#explorerResults').addEventListener('click', (ev) => {
      const hit = ev.target.closest('.search-hit');
      if (!hit) return;
      openFile(hit.dataset.file, { highlight: Number(hit.dataset.line) || null });
    });
  }

  // ------------------------------------------------------------ graph view //
  function layerColor(layer) {
    return ({ presentation: '#6ea8ff', application: '#a78bfa', domain: '#5ee6b0', data: '#fbbf5a', shared: '#9aa6cf', test: '#4fd1c5', other: '#7c8ab8' })[layer] || '#7c8ab8';
  }
  function kindColor(kind) {
    return ({ class: '#6ea8ff', function: '#5ee6b0', method: '#a78bfa', variable: '#9aa6cf', module: '#8f7bff', file: '#8aa2e8' })[kind] || '#8aa2e8';
  }

  class GraphView {
    constructor(canvas, opts = {}) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.opts = Object.assign({ interactive: true, onSelect: null, onHover: null }, opts);
      this.nodes = [];
      this.edges = [];
      this.idIndex = new Map();
      this.transform = { x: 0, y: 0, k: 1 };
      this.selectedId = null;
      this.hoverId = null;
      this.searchIds = new Set();
      this.alpha = 0;
      this.raf = null;
      this.ticks = 0;
      this.tickBudget = 500;
      this.down = null;
      this.draggingNode = null;
      this.panning = false;
      this.w = 800;
      this.h = 500;
      this.dpr = window.devicePixelRatio || 1;
      this._handlers = {
        mousedown: (ev) => this._onDown(ev),
        mousemove: (ev) => this._onMove(ev),
        mouseup: (ev) => this._onUp(ev),
        mouseleave: () => { this._setHover(null); },
        wheel: (ev) => this._onWheel(ev),
        dblclick: (ev) => this._onDblClick(ev),
      };
      if (this.opts.interactive) {
        canvas.addEventListener('mousedown', this._handlers.mousedown);
        canvas.addEventListener('mousemove', this._handlers.mousemove);
        window.addEventListener('mouseup', this._handlers.mouseup);
        canvas.addEventListener('mouseleave', this._handlers.mouseleave);
        canvas.addEventListener('wheel', this._handlers.wheel, { passive: false });
        canvas.addEventListener('dblclick', this._handlers.dblclick);
      }
      this._resize();
      this._ro = new ResizeObserver(() => { this._resize(); this.draw(); });
      this._ro.observe(canvas);
    }

    _resize() {
      const rect = this.canvas.getBoundingClientRect();
      this.w = Math.max(60, Math.round(rect.width || this.canvas.clientWidth || 600));
      this.h = Math.max(60, Math.round(rect.height || this.canvas.clientHeight || 360));
      this.dpr = window.devicePixelRatio || 1;
      this.canvas.width = Math.round(this.w * this.dpr);
      this.canvas.height = Math.round(this.h * this.dpr);
    }

    _radius(n) {
      if (n.kind === 'file' || n.kind === 'module') {
        const loc = Math.max(1, n.loc || 1);
        return clamp(6 + Math.log2(loc + 1) * 2.1, 6, 20);
      }
      return clamp(5 + Math.log2((n.complexity || 1) + 2) * 1.6 + Math.min(4, (n.fan_in || 0) * 0.4), 5, 16);
    }

    _color(n) {
      if (n.override_color) return n.override_color;
      if (n.in_cycle) return '#ff7a90';
      if (n.kind === 'module') return '#8f7bff';
      if (n.kind === 'file') return layerColor(n.layer);
      return kindColor(n.kind);
    }

    setData(nodes, edges) {
      const previous = new Map(this.nodes.map((n) => [n.id, n]));
      const count = Math.max(1, nodes.length);
      this.nodes = nodes.map((n, i) => {
        const old = previous.get(n.id);
        const angle = (i / count) * Math.PI * 2 + Math.random() * 0.4;
        const radius = 120 + (i % 7) * 40 + Math.random() * 60;
        const node = Object.assign({}, n, {
          x: old ? old.x : Math.cos(angle) * radius,
          y: old ? old.y : Math.sin(angle) * radius,
          vx: 0, vy: 0,
        });
        node.radius = this._radius(node);
        node.color = this._color(node);
        return node;
      });
      this.idIndex = new Map(this.nodes.map((n) => [n.id, n]));
      this.edges = [];
      for (const e of edges) {
        const sourceNode = this.idIndex.get(e.source);
        const targetNode = this.idIndex.get(e.target);
        if (sourceNode && targetNode && sourceNode !== targetNode) this.edges.push(Object.assign({}, e, { sourceNode, targetNode }));
      }
      this.selectedId = null;
      this.hoverId = null;
      this.alpha = 1;
      this.ticks = 0;
      this.tickBudget = this.nodes.length > 160 ? 150 : 520;
      this.fit();
      this._start();
    }

    fit() {
      if (!this.nodes.length) { this.transform = { x: this.w / 2, y: this.h / 2, k: 1 }; this.draw(); return; }
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      for (const n of this.nodes) { minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x); minY = Math.min(minY, n.y); maxY = Math.max(maxY, n.y); }
      const pad = 46;
      const bw = Math.max(10, maxX - minX);
      const bh = Math.max(10, maxY - minY);
      const k = clamp(Math.min((this.w - pad * 2) / bw, (this.h - pad * 2) / bh), 0.08, 2.2);
      this.transform.k = k;
      this.transform.x = this.w / 2 - ((minX + maxX) / 2) * k;
      this.transform.y = this.h / 2 - ((minY + maxY) / 2) * k;
      this.draw();
    }

    _start() {
      if (this.raf) return;
      const step = () => {
        this.raf = null;
        this._tick();
        this.draw();
        if (this.alpha > 0.004 && this.ticks <= this.tickBudget) this.raf = requestAnimationFrame(step);
      };
      this.raf = requestAnimationFrame(step);
    }

    _tick() {
      const nodes = this.nodes;
      const n = nodes.length;
      if (!n) { this.alpha = 0; return; }
      this.ticks += 1;
      if (this.ticks > this.tickBudget) { this.alpha = 0; return; }
      const alpha = this.alpha;
      const repulsion = n > 300 ? 2600 : 5200;
      for (let i = 0; i < n; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < n; j++) {
          const b = nodes[j];
          let dx = b.x - a.x;
          let dy = b.y - a.y;
          let d2 = dx * dx + dy * dy;
          if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1; }
          const d = Math.sqrt(d2);
          const f = (repulsion * alpha) / d2;
          const fx = (dx / d) * f;
          const fy = (dy / d) * f;
          a.vx -= fx; a.vy -= fy; b.vx += fx; b.vy += fy;
        }
      }
      for (const e of this.edges) {
        const a = e.sourceNode;
        const b = e.targetNode;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const d = Math.sqrt(dx * dx + dy * dy) || 1;
        const target = 80 + 26 * Math.min(3, e.weight || 1);
        const f = (d - target) * 0.009 * alpha;
        const fx = (dx / d) * f;
        const fy = (dy / d) * f;
        a.vx += fx; a.vy += fy; b.vx -= fx; b.vy -= fy;
      }
      const gravity = n > 250 ? 0.02 : 0.012;
      for (const a of nodes) {
        a.vx -= a.x * gravity * alpha;
        a.vy -= a.y * gravity * alpha;
        if (a === this.draggingNode) { a.vx = 0; a.vy = 0; continue; }
        a.vx *= 0.82; a.vy *= 0.82;
        a.vx = clamp(a.vx, -14, 14);
        a.vy = clamp(a.vy, -14, 14);
        a.x += a.vx; a.y += a.vy;
      }
      this.alpha *= 0.984;
      if (this.alpha < 0.004) this.alpha = 0;
    }

    draw() {
      const ctx = this.ctx;
      const { w, h, dpr, transform: t } = this;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      if (!this.nodes.length) {
        ctx.fillStyle = 'rgba(149,162,204,0.9)';
        ctx.font = '13px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('No nodes to display for this selection.', w / 2, h / 2);
        return;
      }
      const k = t.k;
      const sx = (x) => x * k + t.x;
      const sy = (y) => y * k + t.y;
      const nodeCount = this.nodes.length;
      const hasSearch = this.searchIds.size > 0;
      const baseEdgeAlpha = nodeCount > 650 ? 0.14 : nodeCount > 250 ? 0.22 : 0.34;

      for (const e of this.edges) {
        const a = e.sourceNode;
        const b = e.targetNode;
        const ax = sx(a.x), ay = sy(a.y), bx = sx(b.x), by = sy(b.y);
        const dx = bx - ax, dy = by - ay;
        const len = Math.hypot(dx, dy) || 1;
        const ux = dx / len, uy = dy / len;
        const ra = a.radius * k + 1;
        const rb = b.radius * k + 4;
        if (len < ra + rb + 2) continue;
        const x1 = ax + ux * ra, y1 = ay + uy * ra, x2 = bx - ux * rb, y2 = by - uy * rb;
        const cycleEdge = a.in_cycle && b.in_cycle && a.cycle_group !== null && a.cycle_group === b.cycle_group;
        const hot = (this.selectedId && (e.source === this.selectedId || e.target === this.selectedId)) || (this.hoverId && (e.source === this.hoverId || e.target === this.hoverId));
        let alpha = baseEdgeAlpha;
        let color = '#8ea2d8';
        let width = 1;
        if (cycleEdge) { color = '#ff7a90'; alpha = Math.max(alpha, 0.7); width = 1.6; }
        if (e.kind === 'inherit') { color = '#5ee6b0'; alpha = Math.max(alpha, 0.55); width = 1.4; }
        else if (e.kind === 'call' || e.kind === 'call_inferred') { color = cycleEdge ? color : '#a78bfa'; alpha = Math.max(alpha, 0.45); width = 1.1; }
        if (hot) { alpha = 1; width = 2; color = cycleEdge ? '#ff9fb0' : '#dbe6ff'; }
        if (hasSearch && !(this.searchIds.has(e.source) || this.searchIds.has(e.target))) alpha *= 0.3;
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
        const ah = clamp(5 + k * 1.5, 5, 10);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.moveTo(x2, y2);
        ctx.lineTo(x2 - ux * ah - uy * ah * 0.5, y2 - uy * ah + ux * ah * 0.5);
        ctx.lineTo(x2 - ux * ah + uy * ah * 0.5, y2 - uy * ah - ux * ah * 0.5);
        ctx.closePath();
        ctx.fill();
      }

      const showLabels = nodeCount <= 70 || k > 1.15;
      for (const n of this.nodes) {
        const x = sx(n.x), y = sy(n.y);
        const r = Math.max(2.5, n.radius * k);
        if (x < -40 || y < -40 || x > w + 40 || y > h + 40) continue;
        const isSelected = this.selectedId === n.id;
        const isHover = this.hoverId === n.id;
        const isSearch = hasSearch && this.searchIds.has(n.id);
        let alpha = 1;
        if (hasSearch && !isSearch) alpha = 0.22;
        ctx.globalAlpha = alpha;
        if (isSelected) { ctx.beginPath(); ctx.arc(x, y, r + 7, 0, Math.PI * 2); ctx.fillStyle = 'rgba(110,168,255,0.22)'; ctx.fill(); }
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = n.color;
        ctx.fill();
        if (n.in_cycle && !n.override_color) {
          ctx.lineWidth = 2;
          ctx.strokeStyle = '#ffd0d8';
          ctx.stroke();
        } else {
          ctx.lineWidth = 1;
          ctx.strokeStyle = 'rgba(6,10,24,0.65)';
          ctx.stroke();
        }
        if (isSelected || isSearch || isHover) {
          ctx.beginPath();
          ctx.arc(x, y, r + 4, 0, Math.PI * 2);
          ctx.lineWidth = isSearch && !isSelected ? 2 : 1.5;
          ctx.strokeStyle = isSelected ? '#ffffff' : isSearch ? '#fbbf5a' : '#cfe0ff';
          ctx.stroke();
        }
        if (showLabels || isSelected || isHover || isSearch) {
          const label = String(n.label || n.id);
          const short = label.length > 26 ? label.slice(0, 24) + '…' : label;
          ctx.font = `${isSelected ? '600 ' : ''}11px "Segoe UI", system-ui, sans-serif`;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'top';
          const tw = ctx.measureText(short).width;
          const ly = y + r + 4;
          ctx.fillStyle = 'rgba(6,10,24,0.72)';
          ctx.fillRect(x - tw / 2 - 3, ly - 1, tw + 6, 14);
          ctx.fillStyle = isSelected ? '#ffffff' : 'rgba(220,229,255,0.9)';
          ctx.fillText(short, x, ly);
        }
      }
      ctx.globalAlpha = 1;
    }

    _pointer(ev) {
      const rect = this.canvas.getBoundingClientRect();
      return { x: ev.clientX - rect.left, y: ev.clientY - rect.top };
    }

    _hit(px, py) {
      const k = this.transform.k;
      const tx = this.transform.x;
      const ty = this.transform.y;
      for (let i = this.nodes.length - 1; i >= 0; i--) {
        const n = this.nodes[i];
        const x = n.x * k + tx;
        const y = n.y * k + ty;
        const r = Math.max(6, n.radius * k + 4);
        if ((px - x) * (px - x) + (py - y) * (py - y) <= r * r) return n;
      }
      return null;
    }

    _setHover(node) {
      const id = node ? node.id : null;
      if (this.hoverId === id) return;
      this.hoverId = id;
      this.canvas.style.cursor = node ? 'pointer' : 'grab';
      this.draw();
      if (this.opts.onHover) this.opts.onHover(node || null);
    }

    select(id, notify = true) {
      this.selectedId = id;
      this.draw();
      if (notify && this.opts.onSelect) this.opts.onSelect(id ? this.idIndex.get(id) : null);
    }

    focusNode(id) {
      const node = this.idIndex.get(id);
      if (!node) return;
      this.transform.x = this.w / 2 - node.x * this.transform.k;
      this.transform.y = this.h / 2 - node.y * this.transform.k;
      this.select(id);
      this.draw();
    }

    setSearch(query) {
      this.searchIds = new Set();
      const q = (query || '').trim().toLowerCase();
      if (q) {
        for (const n of this.nodes) {
          if (String(n.label || '').toLowerCase().includes(q) || String(n.id || '').toLowerCase().includes(q)) this.searchIds.add(n.id);
        }
      }
      this.draw();
      return this.searchIds.size;
    }

    _onDown(ev) {
      if (ev.button !== 0) return;
      const p = this._pointer(ev);
      const hit = this._hit(p.x, p.y);
      this.down = { x: p.x, y: p.y, tx: this.transform.x, ty: this.transform.y, moved: false, node: hit };
      if (hit) this.draggingNode = hit; else this.panning = true;
      this.canvas.style.cursor = 'grabbing';
    }

    _onMove(ev) {
      if (!this.down) {
        if (this.opts.interactive) {
          const p = this._pointer(ev);
          this._setHover(this._hit(p.x, p.y));
          if (this.opts.onHover) this.opts.onHover(this.hoverId ? this.idIndex.get(this.hoverId) : null, ev);
        }
        return;
      }
      const p = this._pointer(ev);
      if (this.draggingNode) {
        const node = this.draggingNode;
        node.x = (p.x - this.transform.x) / this.transform.k;
        node.y = (p.y - this.transform.y) / this.transform.k;
        if (Math.hypot(p.x - this.down.x, p.y - this.down.y) > 4) this.down.moved = true;
        this.alpha = Math.max(this.alpha, 0.4);
        this.ticks = Math.min(this.ticks, Math.max(0, this.tickBudget - 40));
        this._start();
        this.draw();
      } else if (this.panning) {
        this.transform.x = this.down.tx + (p.x - this.down.x);
        this.transform.y = this.down.ty + (p.y - this.down.y);
        if (Math.hypot(p.x - this.down.x, p.y - this.down.y) > 3) this.down.moved = true;
        this.draw();
      }
      if (this.opts.onHover) this.opts.onHover(this.hoverId ? this.idIndex.get(this.hoverId) : null, ev);
    }

    _onUp() {
      if (!this.down) return;
      const down = this.down;
      this.down = null;
      this.draggingNode = null;
      this.panning = false;
      this.canvas.style.cursor = this.hoverId ? 'pointer' : 'grab';
      if (!down.moved) {
        if (down.node) this.select(down.node.id); else this.select(null);
      }
      this._start();
    }

    _onWheel(ev) {
      ev.preventDefault();
      const p = this._pointer(ev);
      const t = this.transform;
      const factor = Math.exp(-ev.deltaY * 0.0012);
      const k2 = clamp(t.k * factor, 0.06, 6);
      t.x = p.x - (p.x - t.x) * (k2 / t.k);
      t.y = p.y - (p.y - t.y) * (k2 / t.k);
      t.k = k2;
      this.draw();
    }

    _onDblClick(ev) {
      const p = this._pointer(ev);
      if (!this._hit(p.x, p.y)) this.fit();
    }
  }

  // ------------------------------------------------------------- graph tab //
  function ensureGraphView() {
    if (graphView) return;
    graphView = new GraphView($('#graphCanvas'), {
      interactive: true,
      onSelect: (node) => {
        state.graph.selectedId = node ? node.id : null;
        if (node) showGraphNodeDetail(node); else $('#graphDetail').classList.add('hidden');
      },
      onHover: (node, ev) => {
        const tip = $('#graphHover');
        if (!node || !ev) { tip.classList.add('hidden'); return; }
        const rect = $('#graphCanvas').getBoundingClientRect();
        tip.textContent = `${node.label} · fan-in ${node.fan_in} / fan-out ${node.fan_out}${node.in_cycle ? ' · in cycle' : ''}`;
        tip.style.left = `${clamp(ev.clientX - rect.left + 14, 8, rect.width - 220)}px`;
        tip.style.top = `${clamp(ev.clientY - rect.top + 14, 8, rect.height - 40)}px`;
        tip.classList.remove('hidden');
      },
    });
  }

  function updateGraphMeta() {
    const data = state.graph.data;
    if (!data) { $('#graphMeta').textContent = ''; return; }
    const meta = data.meta || {};
    const parts = [];
    if (meta.clustered) parts.push(`${fmtInt(meta.returned_nodes)} of ${fmtInt(meta.total_nodes)} files shown as ${meta.returned_nodes} module clusters`);
    else parts.push(`${fmtInt(meta.returned_nodes)} of ${fmtInt(meta.total_nodes)} nodes`);
    parts.push(`${fmtInt(meta.returned_edges)} edges`);
    if (meta.truncated) parts.push('truncated — use "Load more nodes", clustering or filters for large graphs');
    if (state.graph.search) parts.push(`${graphView ? graphView.searchIds.size : 0} match(es) highlighted`);
    $('#graphMeta').textContent = parts.join(' · ');
  }

  function renderGraphLegend(data) {
    const nodes = data.nodes || [];
    const items = [];
    if (state.graph.level === 'symbol') {
      const kinds = Array.from(new Set(nodes.map((n) => n.kind)));
      for (const kind of kinds) items.push([kind, kindColor(kind)]);
    } else if ((data.meta || {}).clustered) {
      items.push(['module cluster', '#8f7bff']);
    } else {
      const layers = Array.from(new Set(nodes.map((n) => n.layer || 'other')));
      for (const layer of layers) items.push([layer, layerColor(layer)]);
    }
    if (nodes.some((n) => n.in_cycle)) items.push(['circular dependency', '#ff7a90']);
    if (state.graph.level === 'symbol') {
      items.push(['inherit', '#5ee6b0'], ['call', '#a78bfa'], ['inferred call', '#a78bfa']);
    }
    $('#graphLegend').innerHTML = items.map(([label, color]) => `<span class="legend-item"><span class="legend-dot" style="background:${color}"></span>${esc(label)}</span>`).join('');
  }

  async function loadGraph() {
    if (!state.projectId || !state.analysis) return;
    const g = state.graph;
    const params = new URLSearchParams({
      level: g.level,
      max_nodes: String(g.maxNodes),
      cluster: g.level === 'file' && g.cluster ? 'module' : 'none',
      only_cycles: String(g.onlyCycles),
    });
    $('#graphMeta').textContent = 'Loading graph…';
    let data;
    try {
      data = await api('GET', `/api/projects/${state.projectId}/graph?${params.toString()}`);
    } catch (err) { $('#graphMeta').textContent = ''; toast(err.message, true); return; }
    g.data = data;
    ensureGraphView();
    $('#graphDetail').classList.add('hidden');
    graphView.setData(data.nodes || [], data.edges || []);
    if (g.search) graphView.setSearch(g.search);
    renderGraphLegend(data);
    updateGraphMeta();
  }

  function showGraphNodeDetail(node) {
    const a = state.analysis;
    const panel = $('#graphDetail');
    const data = state.graph.data || { nodes: [], edges: [] };
    const idIndex = new Map((data.nodes || []).map((n) => [n.id, n]));
    const outgoing = (data.edges || []).filter((e) => e.source === node.id);
    const incoming = (data.edges || []).filter((e) => e.target === node.id);
    const list = (arr, dir) => arr.slice(0, 12).map((e) => {
      const otherId = dir === 'out' ? e.target : e.source;
      const other = idIndex.get(otherId);
      return `<div class="row"><button class="link" data-goto="${esc(otherId)}">${esc(other ? other.label : otherId)}</button><span>${esc(e.kind)}${e.weight > 1 ? ' ×' + e.weight : ''}</span></div>`;
    }).join('') || '<div class="row"><span class="muted">none in the current view</span></div>';
    let body;
    if (node.kind === 'file' || node.kind === 'module') {
      body = `<button class="close-x" data-close title="Close">✕</button><h4>${esc(node.label)}</h4>
        <div class="row"><span>Path</span><span class="mono">${esc(node.file || node.id)}</span></div>
        <div class="row"><span>Kind</span><span>${esc(node.kind)}${node.is_test ? ' · test' : ''}</span></div>
        ${node.language ? `<div class="row"><span>Language</span><span>${esc(node.language)}</span></div>` : ''}
        <div class="row"><span>Layer</span><span>${esc(node.layer || '—')}</span></div>
        <div class="row"><span>LOC</span><span>${fmtInt(node.loc)}</span></div>
        <div class="row"><span>Fan-in / Fan-out</span><span>${node.fan_in} / ${node.fan_out}</span></div>
        <div class="row"><span>Instability</span><span>${fmtNum(node.instability, 3)}</span></div>
        <div class="row"><span>In cycle</span><span>${node.in_cycle ? 'yes' : 'no'}</span></div>
        ${node.kind === 'file'
          ? `<div class="btn-row" style="margin-top:10px"><button class="btn small" data-explore="${esc(node.file)}">Open in explorer</button><button class="btn small" data-impact="${esc(node.file)}">Check impact</button></div>`
          : '<div class="muted small" style="margin-top:8px">Clustered module node — uncheck “Cluster by module” to see individual files.</div>'}
        <h4 style="margin-top:12px">Depends on (${outgoing.length})</h4>${list(outgoing, 'out')}
        <h4 style="margin-top:10px">Used by (${incoming.length})</h4>${list(incoming, 'in')}`;
    } else {
      const sym = (a.symbols || []).find((s) => s.id === node.id);
      body = `<button class="close-x" data-close title="Close">✕</button><h4>${esc(node.label)}</h4>
        <div class="row"><span>Kind</span><span>${esc(node.kind)}</span></div>
        <div class="row"><span>File</span><span class="mono">${esc(node.file)}</span></div>
        ${sym ? `<div class="row"><span>Lines</span><span>${sym.start_line}–${sym.end_line}</span></div>
        <div class="row"><span>Complexity</span><span>${sym.complexity ?? '—'}</span></div>
        <div class="row"><span>Exported</span><span>${sym.is_exported ? 'yes' : 'no'}</span></div>
        <div class="row"><span>Documented</span><span>${sym.docstring ? 'yes' : 'no'}</span></div>` : ''}
        <div class="row"><span>Fan-in / Fan-out</span><span>${node.fan_in} / ${node.fan_out}</span></div>
        <div class="row"><span>In cycle</span><span>${node.in_cycle ? 'yes' : 'no'}</span></div>
        <div class="btn-row" style="margin-top:10px"><button class="btn small" data-explore="${esc(node.file)}" data-line="${sym ? sym.start_line : ''}">Open in explorer</button></div>
        <h4 style="margin-top:12px">Calls / inherits (${outgoing.length})</h4>${list(outgoing, 'out')}
        <h4 style="margin-top:10px">Called / extended by (${incoming.length})</h4>${list(incoming, 'in')}`;
    }
    panel.innerHTML = body;
    panel.classList.remove('hidden');
    const close = $('[data-close]', panel);
    if (close) close.addEventListener('click', () => { panel.classList.add('hidden'); if (graphView) graphView.select(null, false); });
    $$('[data-goto]', panel).forEach((el) => el.addEventListener('click', () => { if (graphView) graphView.focusNode(el.dataset.goto); }));
    $$('[data-explore]', panel).forEach((el) => el.addEventListener('click', () => {
      const file = el.dataset.explore;
      const line = Number(el.dataset.line) || null;
      showTab('explorer');
      openFile(file, { highlight: line });
    }));
    $$('[data-impact]', panel).forEach((el) => el.addEventListener('click', () => {
      state.impact.selected = [el.dataset.impact];
      state.impact.result = null;
      renderImpactControls();
      showTab('impact');
      runImpact();
    }));
  }

  function bindGraphControls() {
    $('#graphLevel').addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-level]');
      if (!btn || state.graph.level === btn.dataset.level) return;
      state.graph.level = btn.dataset.level;
      $$('#graphLevel button').forEach((b) => b.classList.toggle('active', b === btn));
      state.graph.selectedId = null;
      $('#graphDetail').classList.add('hidden');
      if (state.graph.level === 'symbol') { state.graph.cluster = false; $('#graphCluster').checked = false; }
      loadGraph();
    });
    $('#graphCyclesOnly').addEventListener('change', (ev) => { state.graph.onlyCycles = ev.target.checked; loadGraph(); });
    $('#graphCluster').addEventListener('change', (ev) => {
      state.graph.cluster = ev.target.checked;
      if (state.graph.cluster && state.graph.level === 'symbol') {
        state.graph.level = 'file';
        $$('#graphLevel button').forEach((b) => b.classList.toggle('active', b.dataset.level === 'file'));
      }
      loadGraph();
    });
    $('#graphMoreBtn').addEventListener('click', () => {
      if (state.graph.maxNodes >= 3000) { toast('Node budget is already at the maximum (3000). Use search, filters or clustering for even larger graphs.'); return; }
      state.graph.maxNodes = Math.min(3000, Math.round(state.graph.maxNodes * 1.8));
      loadGraph();
    });
    $('#graphFitBtn').addEventListener('click', () => { if (graphView) graphView.fit(); });
    $('#graphSearch').addEventListener('input', debounce((ev) => {
      state.graph.search = ev.target.value.trim().toLowerCase();
      if (graphView && state.graph.data) { graphView.setSearch(state.graph.search); updateGraphMeta(); }
    }, 160));
  }

  // ---------------------------------------------------------- architecture //
  function renderArchitecture() {
    const a = state.analysis.architecture;
    $('#archSummary').textContent = a.summary;
    const primary = a.patterns && a.patterns[0];
    const evidence = primary && primary.evidence && primary.evidence.length
      ? `<ul class="notes" style="margin-top:8px">${primary.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>` : '';
    $('#patternList').innerHTML = a.patterns.map((p, i) => `
      <div class="pattern-row ${i === 0 ? 'primary' : ''}" title="${esc(p.evidence.join(' | '))}">
        <span class="name">${esc(p.pattern)}</span>
        <div class="track"><div class="fill" style="width:${clamp(p.confidence * 100, 0, 100)}%"></div></div>
        <span class="pct">${fmtNum(p.confidence, 2)}</span>
      </div>
      <div class="muted small" style="margin:-3px 0 10px 0">${esc(p.description)}</div>`).join('') + evidence;
    $('#layerList').innerHTML = a.layers.length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th>Layer</th><th class="num">Files</th><th>Modules</th><th>Rationale</th></tr></thead><tbody>${a.layers.map((l) => `<tr><td><span class="tag">${esc(l.label)}</span></td><td class="num">${l.file_count}</td><td>${l.modules.map((m) => `<span class="tag">${esc(m)}</span>`).join('')}</td><td class="muted">${esc(l.rationale)}</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No layers were detected.</div>';
    $('#componentTable').innerHTML = a.components.length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th>Component</th><th>Kind</th><th class="num">Files</th><th class="num">LOC</th><th>Layer</th><th class="num">In</th><th class="num">Out</th></tr></thead><tbody>${a.components.map((c) => `<tr><td class="mono">${esc(c.name)}</td><td>${esc(c.kind)}</td><td class="num">${c.files}</td><td class="num">${fmtInt(c.loc)}</td><td><span class="tag">${esc(c.layer)}</span></td><td class="num">${c.in_edges}</td><td class="num">${c.out_edges}</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No components were detected.</div>';
    $('#archNotes').innerHTML = a.notes.map((n) => `<li>${esc(n)}</li>`).join('');
    const nodes = a.components.map((c) => ({
      id: c.name, label: c.name, kind: 'module', file: '', group: c.name, layer: c.layer, loc: c.loc,
      complexity: null, fan_in: c.in_edges, fan_out: c.out_edges, instability: 0, in_cycle: false, cycle_group: null,
      is_exported: false, is_test: false,
    }));
    const edges = a.module_edges.map((e) => ({ source: e.source, target: e.target, kind: 'import', weight: e.weight, evidence: e.evidence || [] }));
    lastArchData = { nodes, edges };
    if (!archView) {
      archView = new GraphView($('#archCanvas'), {
        interactive: true,
        onSelect: (node) => {
          if (!node) return;
          $('#explorerSearch').value = node.id;
          showTab('explorer');
          runExplorerSearch(node.id);
        },
        onHover: null,
      });
    }
    archView.setData(nodes, edges);
  }

  function runExplorerSearch(q) {
    if (!state.projectId || !state.analysis) return;
    const box = $('#explorerResults');
    api('GET', `/api/projects/${state.projectId}/search?q=${encodeURIComponent(q)}&limit=40`).then((data) => {
      const fileHits = (data.files || []).map((f) => `<button class="search-hit" data-file="${esc(f.path)}"><span class="hit-title"><span class="tag">file</span>${esc(f.path.split('/').pop())}</span><span class="hit-sub">${esc(f.path)}</span></button>`);
      const symHits = (data.symbols || []).map((s) => `<button class="search-hit" data-file="${esc(s.file)}" data-line="${s.line}"><span class="hit-title"><span class="tag">${esc(s.kind)}</span>${esc(s.qualname)}</span><span class="hit-sub">${esc(s.file)}:${s.line}</span></button>`);
      box.innerHTML = [...fileHits, ...symHits].join('') || '<div class="muted small" style="padding:6px">No matches.</div>';
      box.classList.remove('hidden');
    }).catch((err) => toast(err.message, true));
  }

  // -------------------------------------------------------------- dead code //
  function renderDeadCode() {
    const d = state.analysis.dead_code;
    const c = d.counts || {};
    $('#deadSummary').textContent = `${c.total ?? d.findings.length} finding(s): ${c.likely || 0} likely dead, ${c.possible || 0} possibly dead, ${c.review || 0} for review. ${c.candidates || 0} meet the configured threshold (${fmtNum(d.threshold, 2)}). ${fmtInt(d.analyzed_symbols)} symbols were analyzed.`;
    $('#deadSignals').innerHTML = (d.dynamic_signals && d.dynamic_signals.length)
      ? `<span class="muted small">Dynamic signals detected (confidence penalty applied): </span>${d.dynamic_signals.map((s) => `<span class="tag possible">${esc(s)}</span>`).join('')}`
      : '<span class="muted small">No dynamic import / reflection / registry signals were detected in this project.</span>';
    $('#deadLimits').innerHTML = d.limitations.map((x) => `<li>${esc(x)}</li>`).join('');
    renderDeadTable();
  }

  function renderDeadTable() {
    const d = state.analysis.dead_code;
    const f = state.dead;
    const rows = d.findings.filter((x) => (!f.tier || x.tier === f.tier) && (!f.kind || x.kind === f.kind) && (!f.aboveOnly || x.confidence >= d.threshold));
    $('#deadCount').textContent = `${rows.length} shown`;
    $('#deadTable').innerHTML = rows.length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th class="num">Confidence</th><th>Tier</th><th>Kind</th><th>Name</th><th>Location</th><th>Reasons &amp; evidence</th></tr></thead><tbody>${rows.map((x) => `<tr>
          <td class="num">${fmtNum(x.confidence, 2)}</td>
          <td><span class="tag ${esc(x.tier)}">${esc(x.tier)}</span></td>
          <td>${esc(x.kind)}</td>
          <td class="mono">${esc(x.name)}</td>
          <td><button class="link mono" data-open="${esc(x.file)}" data-line="${x.line}">${esc(x.file)}:${x.line}</button></td>
          <td><div>${x.reasons.map((r) => esc(r)).join(' · ')}</div><div class="muted small">${x.evidence.map((e) => esc(e)).join(' · ')}</div><div class="muted small">${esc(x.suggestion)}</div></td>
        </tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No findings match the current filters.</div>';
    $$('#deadTable [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open, { highlight: Number(b.dataset.line) || null }); }));
  }

  function bindDeadControls() {
    $('#deadTier').addEventListener('change', (ev) => { state.dead.tier = ev.target.value; renderDeadTable(); });
    $('#deadKind').addEventListener('change', (ev) => { state.dead.kind = ev.target.value; renderDeadTable(); });
    $('#deadAboveThreshold').addEventListener('change', (ev) => { state.dead.aboveOnly = ev.target.checked; renderDeadTable(); });
  }

  // -------------------------------------------------------------- complexity //
  function renderComplexity() {
    const c = state.analysis.complexity;
    const m = c.metrics || {};
    const cards = [
      ['Functions measured', fmtInt(m.total_callables), 'functions and methods', 'accent'],
      ['Mean complexity', fmtNum(m.mean_complexity, 2), `median ${fmtNum(m.median_complexity, 2)} · p90 ${fmtNum(m.p90_complexity, 2)}`, ''],
      ['Max complexity', fmtNum(m.max_complexity, 0), 'single function', m.max_complexity > (c.thresholds.high || 10) ? 'danger' : ''],
      ['Above threshold', fmtInt(m.high_complexity_count), `> ${c.thresholds.high || 10} complexity · ${fmtPct(m.high_complexity_share)} of callables`, m.high_complexity_count > 0 ? 'warn' : 'ok'],
      ['Mean maintainability', m.mi_measured_functions ? fmtNum(m.mean_mi, 1) : '—', m.mi_measured_functions ? `MI (Python) over ${fmtInt(m.mi_measured_functions)} functions` : 'not measured (Python only)', 'violet'],
      ['Total LOC', fmtInt(m.total_loc), 'parsed files', ''],
    ];
    $('#complexityCards').innerHTML = cards.map(([label, value, sub, cls]) => `<div class="card ${cls}"><div class="card-label">${esc(label)}</div><div class="card-value">${esc(value)}</div><div class="card-sub">${esc(sub)}</div></div>`).join('');
    $('#complexityBarsFull').innerHTML = barsHtml(c.distribution.map((b) => ({ label: b.label, value: b.count, display: fmtInt(b.count) })));
    $('#topComplex').innerHTML = c.top_symbols.length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th>Symbol</th><th>Kind</th><th>Location</th><th class="num">Complexity</th><th class="num">LOC</th><th class="num">MI</th></tr></thead><tbody>${c.top_symbols.slice(0, 15).map((s) => `<tr><td class="mono">${esc(s.qualname)}</td><td>${esc(s.kind)}</td><td><button class="link mono" data-open="${esc(s.file)}" data-line="${s.line}">${esc(s.file)}:${s.line}</button></td><td class="num">${s.complexity}</td><td class="num">${s.loc}</td><td class="num">${s.maintainability_index !== null && s.maintainability_index !== undefined ? fmtNum(s.maintainability_index, 1) : '—'}</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No functions were measured.</div>';
    $$('#topComplex [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open, { highlight: Number(b.dataset.line) || null }); }));
    $('#complexityNotes').innerHTML = c.notes.map((n) => `<li>${esc(n)}</li>`).join('');
    renderComplexityTable();
  }

  function renderComplexityTable() {
    const c = state.analysis.complexity;
    const f = state.complexity;
    const needle = f.filter.toLowerCase();
    let rows = c.files.filter((r) => !needle || r.path.toLowerCase().includes(needle));
    const sorters = {
      max: (a, b) => b.complexity_max - a.complexity_max || b.complexity_sum - a.complexity_sum || a.path.localeCompare(b.path),
      sum: (a, b) => b.complexity_sum - a.complexity_sum || a.path.localeCompare(b.path),
      loc: (a, b) => b.loc - a.loc || a.path.localeCompare(b.path),
      mi: (a, b) => (a.maintainability_index ?? 999) - (b.maintainability_index ?? 999) || b.complexity_max - a.complexity_max,
      path: (a, b) => a.path.localeCompare(b.path),
    };
    rows = rows.slice().sort(sorters[f.sort] || sorters.max);
    $('#complexityTable').innerHTML = rows.length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th>File</th><th>Language</th><th class="num">LOC</th><th class="num">Functions</th><th class="num">Complexity sum</th><th class="num">Complexity avg</th><th class="num">Max</th><th class="num">MI</th><th class="num">Doc coverage</th></tr></thead><tbody>${rows.map((r) => `<tr>
          <td><button class="link mono" data-open="${esc(r.path)}">${esc(r.path)}</button></td>
          <td>${esc(r.language)}</td><td class="num">${fmtInt(r.loc)}</td><td class="num">${r.functions}</td>
          <td class="num">${r.complexity_sum}</td><td class="num">${fmtNum(r.complexity_avg, 2)}</td><td class="num">${r.complexity_max}</td>
          <td class="num">${r.maintainability_index !== null && r.maintainability_index !== undefined ? fmtNum(r.maintainability_index, 1) : '—'}</td>
          <td class="num">${r.doc_coverage !== null && r.doc_coverage !== undefined ? fmtPct(r.doc_coverage) : '—'}</td>
        </tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No files match the filter.</div>';
    $$('#complexityTable [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open); }));
  }

  function bindComplexityControls() {
    $('#complexityFilter').addEventListener('input', debounce((ev) => { state.complexity.filter = ev.target.value.trim(); renderComplexityTable(); }, 140));
    $('#complexitySort').addEventListener('change', (ev) => { state.complexity.sort = ev.target.value; renderComplexityTable(); });
  }

  // ------------------------------------------------------------------ impact //
  function renderImpactControls() {
    const a = state.analysis;
    const select = $('#impactFileSelect');
    const nodes = (a.dependencies.file_graph.nodes || []).filter((n) => !n.is_test).sort((x, y) => x.id.localeCompare(y.id));
    select.innerHTML = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.id)}</option>`).join('') || '<option value="">No source files</option>';
    renderImpactSelected();
    if (!state.impact.result) $('#impactResult').classList.add('hidden');
  }

  function renderImpactSelected() {
    $('#impactSelected').innerHTML = state.impact.selected.map((p) => `<span class="chip-file">${esc(p)}<button data-remove="${esc(p)}" title="Remove">✕</button></span>`).join('');
    $$('#impactSelected [data-remove]').forEach((b) => b.addEventListener('click', () => {
      state.impact.selected = state.impact.selected.filter((x) => x !== b.dataset.remove);
      renderImpactSelected();
    }));
  }

  async function runImpact() {
    if (!state.projectId || !state.analysis) return;
    if (!state.impact.selected.length) { toast('Add at least one changed file first.', true); return; }
    try {
      const result = await api('POST', `/api/projects/${state.projectId}/impact`, { files: state.impact.selected, max_depth: 5 });
      state.impact.result = result;
      renderImpactResult(result);
    } catch (err) { toast(err.message, true); }
  }

  function renderImpactResult(result) {
    const box = $('#impactResult');
    box.classList.remove('hidden');
    const s = result.summary || {};
    const riskClass = s.risk === 'high' ? 'danger' : s.risk === 'medium' ? 'warn' : s.risk === 'low' ? 'ok' : '';
    const cards = [
      ['Changed files', fmtInt(s.changed_count), 'matched in dependency graph', 'accent'],
      ['Impacted components', fmtInt(s.impacted_count), 'files likely affected', 'violet'],
      ['Direct importers', fmtInt(s.direct_count), 'depth 1', ''],
      ['Transitive importers', fmtInt(s.transitive_count), 'depth 2–5', ''],
      ['Subclasses / callers', `${fmtInt(s.subclass_affected)} / ${fmtInt(s.caller_affected)}`, 'inheritance / direct calls', ''],
      ['Risk estimate', String(s.risk || 'none').toUpperCase(), `${(s.affected_modules || []).length} module(s) affected`, riskClass],
    ];
    $('#impactCards').innerHTML = cards.map(([label, value, sub, cls]) => `<div class="card ${cls}"><div class="card-label">${esc(label)}</div><div class="card-value">${esc(value)}</div><div class="card-sub">${esc(sub)}</div></div>`).join('');
    $('#impactTable').innerHTML = result.impacted.length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th>Component</th><th class="num">Depth</th><th>Signals</th><th class="num">Confidence</th><th>Explanation</th></tr></thead><tbody>${result.impacted.map((i) => `<tr>
          <td><button class="link mono" data-open="${esc(i.path)}">${esc(i.path)}</button></td>
          <td class="num">${i.depth}</td>
          <td>${i.kinds.map((k) => `<span class="tag">${esc(k)}</span>`).join('')}</td>
          <td class="num">${fmtNum(i.confidence, 2)}</td>
          <td><div>${esc(i.explanation)}</div>${i.symbols && i.symbols.length ? `<div class="muted small">${i.symbols.map((x) => esc(x)).join(' · ')}</div>` : ''}</td>
        </tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No other components appear to depend on the selected file(s).</div>';
    $$('#impactTable [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open); }));
    $('#impactNotes').innerHTML = result.notes.map((n) => `<li>${esc(n)}</li>`).join('') + (result.unknown_changed && result.unknown_changed.length ? `<li>Unmatched paths: ${result.unknown_changed.map((x) => esc(x)).join(', ')}</li>` : '');
    const changed = new Set(result.changed || []);
    const nodes = (result.nodes || []).map((n) => Object.assign({}, n, { override_color: changed.has(n.id) ? '#ff7a90' : undefined }));
    if (!impactView) impactView = new GraphView($('#impactCanvas'), { interactive: true, onSelect: (node) => { if (node) { showTab('explorer'); openFile(node.file || node.id); } }, onHover: null });
    impactView.setData(nodes, result.edges || []);
    requestAnimationFrame(() => { impactView._resize(); impactView.fit(); });
  }

  function bindImpactControls() {
    $('#impactAddBtn').addEventListener('click', () => {
      const value = $('#impactFileSelect').value;
      if (!value) return;
      if (!state.impact.selected.includes(value)) { state.impact.selected.push(value); renderImpactSelected(); }
    });
    $('#impactRunBtn').addEventListener('click', runImpact);
  }

  // --------------------------------------------------------------------- git //
  function renderGit() {
    const git = state.analysis.git_info;
    const unavailable = $('#gitUnavailable');
    const body = $('#gitBody');
    if (!git || !git.available) {
      unavailable.classList.remove('hidden');
      body.classList.add('hidden');
      unavailable.innerHTML = `<h3>Git archaeology unavailable</h3><div class="muted">${esc((git && git.reason) || 'Git history was not analyzed.')}</div><div class="muted small" style="margin-top:6px">Git analysis reads the local repository only (GitPython, read-only). Enable it in Settings and re-analyze.</div>`;
      return;
    }
    unavailable.classList.add('hidden');
    body.classList.remove('hidden');
    body.style.display = 'flex';
    const series = git.series || [];
    const latest = series[series.length - 1] || { source_files: 0, loc: 0, edges: 0, cycles: 0, modules: 0 };
    const suspicious = (git.flags || []).filter((f) => f.severity === 'suspicious').length;
    const warnings = (git.flags || []).filter((f) => f.severity === 'warning').length;
    const cards = [
      ['Branch / HEAD', `${git.branch || '—'} @ ${(git.head || '').slice(0, 7)}`, 'current checkout', 'accent'],
      ['Commits inspected', fmtInt(git.analyzed_commits), 'most recent history', ''],
      ['Structural snapshots', fmtInt(series.length), 'rebuilt from Git trees', 'violet'],
      ['Source files (HEAD snapshot)', fmtInt(latest.source_files), `${fmtInt(latest.loc)} LOC · ${latest.modules} modules`, ''],
      ['Dependency edges', fmtInt(latest.edges), 'file-level imports at HEAD snapshot', ''],
      ['Circular groups', fmtInt(latest.cycles), 'at HEAD snapshot', latest.cycles > 0 ? 'danger' : 'ok'],
      ['Structural flags', `${fmtInt(suspicious)} / ${fmtInt(warnings)}`, 'suspicious / warning', suspicious > 0 ? 'danger' : warnings > 0 ? 'warn' : 'ok'],
    ];
    $('#gitCards').innerHTML = cards.map(([label, value, sub, cls]) => `<div class="card ${cls}"><div class="card-label">${esc(label)}</div><div class="card-value ${String(value).length > 14 ? 'small-text' : ''}">${esc(value)}</div><div class="card-sub">${esc(sub)}</div></div>`).join('');
    $('#gitFlags').innerHTML = (git.flags || []).length
      ? `<div class="table-wrap"><table class="data"><thead><tr><th>Severity</th><th>Code</th><th>Commit</th><th>Message</th></tr></thead><tbody>${git.flags.map((f) => `<tr><td><span class="tag ${esc(f.severity)}">${esc(f.severity)}</span></td><td class="mono">${esc(f.code)}</td><td class="mono">${esc(f.commit || '')}</td><td>${esc(f.message)}</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="muted small">No structural flags were raised for the inspected commits.</div>';
    $('#gitCommits').innerHTML = `<div class="table-wrap"><table class="data"><thead><tr><th>Commit</th><th>Date</th><th>Author</th><th>Message</th><th class="num">Files</th><th class="num">+ / −</th><th>Source changes</th><th>Snapshot</th></tr></thead><tbody>${git.commits.map((c) => {
      const sourceBits = [];
      if (c.source_files_added.length) sourceBits.push(`<span class="tag ok" title="${esc(c.source_files_added.join('\n'))}">+${c.source_files_added.length} added</span>`);
      if (c.source_files_modified.length) sourceBits.push(`<span class="tag notice" title="${esc(c.source_files_modified.join('\n'))}">~${c.source_files_modified.length} modified</span>`);
      if (c.source_files_deleted.length) sourceBits.push(`<span class="tag likely" title="${esc(c.source_files_deleted.join('\n'))}">−${c.source_files_deleted.length} deleted</span>`);
      if (c.modules_added.length) sourceBits.push(`<span class="tag ok">modules +${esc(c.modules_added.join(', '))}</span>`);
      if (c.modules_deleted.length) sourceBits.push(`<span class="tag likely">modules −${esc(c.modules_deleted.join(', '))}</span>`);
      const snap = c.metrics ? `${c.metrics.source_files} files · ${fmtInt(c.metrics.loc)} LOC · ${c.metrics.edges} edges · ${c.metrics.cycles} cycles${c.metric_deltas && Object.keys(c.metric_deltas).length ? `<div class="muted small">Δ files ${c.metric_deltas.source_files >= 0 ? '+' : ''}${c.metric_deltas.source_files}, LOC ${c.metric_deltas.loc >= 0 ? '+' : ''}${fmtInt(c.metric_deltas.loc)}, edges ${c.metric_deltas.edges >= 0 ? '+' : ''}${c.metric_deltas.edges}, cycles ${c.metric_deltas.cycles >= 0 ? '+' : ''}${c.metric_deltas.cycles}</div>` : ''}` : '<span class="muted small">not profiled</span>';
      const flags = (c.structural_flags || []).map((f) => `<div><span class="tag ${esc(f.severity)}">${esc(f.code)}</span></div>`).join('');
      return `<tr><td class="mono">${esc(c.short_hash)}</td><td class="small">${esc(fmtDate(c.date))}</td><td>${esc(c.author)}</td><td><div>${esc((c.message || '').split('\n')[0].slice(0, 140))}</div>${flags ? `<div style="margin-top:4px">${flags}</div>` : ''}</td><td class="num">${c.files_changed}</td><td class="num">+${c.insertions} / −${c.deletions}</td><td>${sourceBits.join(' ') || '<span class="muted small">—</span>'}</td><td class="small">${snap}</td></tr>`;
    }).join('')}</tbody></table></div>`;
    $('#gitNotes').innerHTML = git.notes.map((n) => `<li>${esc(n)}</li>`).join('');
    drawGitChart();
  }

  function drawGitChart() {
    const git = state.analysis && state.analysis.git_info;
    const canvas = $('#gitChart');
    if (!git || !git.available) return;
    const series = git.series || [];
    if (!series.length) { const { ctx, w, h } = prepCanvas(canvas, 300); ctx.fillStyle = 'rgba(149,162,204,0.9)'; ctx.font = '13px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('No structural snapshots were profiled.', w / 2, h / 2); $('#gitChartLegend').textContent = ''; return; }
    const { ctx, w, h } = prepCanvas(canvas, 300);
    const pad = { left: 46, right: 18, top: 18, bottom: 34 };
    const plotW = w - pad.left - pad.right;
    const plotH = h - pad.top - pad.bottom;
    ctx.strokeStyle = 'rgba(140,160,255,0.14)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) { const y = pad.top + (plotH * i) / 4; ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(pad.left + plotW, y); ctx.stroke(); }
    const seriesDefs = [
      { key: 'loc', label: 'LOC', color: '#6ea8ff' },
      { key: 'edges', label: 'Dependency edges', color: '#a78bfa' },
      { key: 'cycles', label: 'Circular groups', color: '#ff7a90' },
    ];
    const maxBy = {};
    for (const def of seriesDefs) maxBy[def.key] = Math.max(1, ...series.map((p) => Number(p[def.key]) || 0));
    const xAt = (i) => pad.left + (series.length === 1 ? plotW / 2 : (plotW * i) / (series.length - 1));
    const yAt = (value, key) => pad.top + plotH - (clamp(Number(value) || 0, 0, maxBy[key]) / maxBy[key]) * plotH;
    for (const def of seriesDefs) {
      ctx.strokeStyle = def.color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      series.forEach((p, i) => { const x = xAt(i), y = yAt(p[def.key], def.key); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); });
      ctx.stroke();
      series.forEach((p, i) => { ctx.beginPath(); ctx.arc(xAt(i), yAt(p[def.key], def.key), 3.2, 0, Math.PI * 2); ctx.fillStyle = def.color; ctx.fill(); });
    }
    ctx.fillStyle = 'rgba(149,162,204,0.85)';
    ctx.font = '11px "Segoe UI", system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    const step = Math.max(1, Math.ceil(series.length / 8));
    series.forEach((p, i) => { if (i % step === 0 || i === series.length - 1) ctx.fillText(p.short_hash || String(p.commit || '').slice(0, 7), xAt(i), pad.top + plotH + 8); });
    const last = series[series.length - 1];
    $('#gitChartLegend').innerHTML = seriesDefs.map((d) => `<span class="legend-item" style="margin-right:12px"><span class="legend-dot" style="background:${d.color};display:inline-block;width:9px;height:9px;border-radius:50%"></span>${esc(d.label)}: latest ${fmtInt(last[d.key])} (own scale)</span>`).join('') + ' · Each line uses its own vertical scale (no shared axis).';
  }

  // --------------------------------------------------------------------- docs //
  const DOC_FORMATS = {
    analysis: { md: 'markdown', html: 'html' },
    docs: { md: 'docs-markdown', html: 'docs-html' },
    architecture: { md: 'architecture-markdown', html: null },
  };

  async function loadDoc(force = false) {
    if (!state.projectId || !state.analysis) return;
    const kind = state.docs.kind;
    const entry = DOC_FORMATS[kind] || DOC_FORMATS.analysis;
    const key = `${state.projectId}:${state.analysis.analysis_id}:${kind}`;
    const base = `/api/projects/${state.projectId}/export`;
    const mdLink = $('#docMdLink');
    const htmlLink = $('#docHtmlLink');
    mdLink.href = `${base}?format=${entry.md}`;
    mdLink.setAttribute('download', `${entry.md}.md`);
    if (entry.html) { htmlLink.href = `${base}?format=${entry.html}`; htmlLink.classList.remove('hidden'); htmlLink.textContent = 'Open HTML report'; }
    else { htmlLink.classList.add('hidden'); }
    if (!force && state.docs.cache[key]) { $('#docPreview').textContent = state.docs.cache[key]; return; }
    $('#docPreview').textContent = 'Generating document…';
    try {
      const text = await api('GET', `${base}?format=${entry.md}`);
      state.docs.cache[key] = text;
      if (state.docs.kind === kind) $('#docPreview').textContent = text;
    } catch (err) {
      $('#docPreview').textContent = `Could not generate the document: ${err.message}`;
    }
  }

  function bindDocs() {
    $('#docSegment').addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-doc]');
      if (!btn || state.docs.kind === btn.dataset.doc) return;
      state.docs.kind = btn.dataset.doc;
      $$('#docSegment button').forEach((b) => b.classList.toggle('active', b === btn));
      if (state.analysis) loadDoc();
    });
    $('#docCopyBtn').addEventListener('click', async () => {
      const text = $('#docPreview').textContent || '';
      try { await navigator.clipboard.writeText(text); toast('Markdown copied to clipboard.'); }
      catch (err) { toast('Clipboard access was blocked by the browser. Use Download .md instead.', true); }
    });
  }

  // ----------------------------------------------------------------- settings //
  const WEIGHT_LABELS = { coupling: 'Coupling', cohesion: 'Cohesion', circular: 'Circular dependencies', complexity: 'Complexity', modularity: 'Modularity', maintainability: 'Maintainability', documentation: 'Documentation' };

  function setSettingsStatus(message, isError) {
    const el = $('#settingsStatus');
    el.textContent = message;
    el.className = `small ${isError ? 'status-err' : 'status-ok'}`;
  }

  function fillSettings(s) {
    $('#setMaxFileSize').value = s.max_file_size_kb;
    $('#setMaxFiles').value = s.max_files;
    $('#setDeadThreshold').value = s.dead_code_threshold;
    $('#setGitCommits').value = s.git_max_commits;
    $('#setGitSnapshots').value = s.git_snapshot_commits;
    $('#setGraphNodes').value = s.graph_max_nodes;
    $('#setComputeGit').checked = !!s.compute_git;
    $('#setExcludes').value = (s.exclude_patterns || []).join('\n');
    const weights = s.health_weights || {};
    $('#weightGrid').innerHTML = Object.keys(WEIGHT_LABELS).map((k) => `<label class="field">${esc(WEIGHT_LABELS[k])}<input type="number" min="0" max="1" step="0.05" data-weight="${k}" value="${esc(weights[k] ?? 0)}"></label>`).join('');
  }

  async function loadSettings() {
    try {
      state.settings = await api('GET', '/api/settings');
      fillSettings(state.settings);
      const cache = await api('GET', '/api/cache');
      $('#cacheInfo').textContent = `${fmtInt(cache.entries)} cached parse result(s)`;
    } catch (err) { setSettingsStatus(err.message, true); }
  }

  async function refreshCacheInfo() {
    try { const cache = await api('GET', '/api/cache'); $('#cacheInfo').textContent = `${fmtInt(cache.entries)} cached parse result(s)`; } catch (err) { /* ignore */ }
  }

  function bindSettings() {
    $('#settingsForm').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const weights = {};
      $$('#weightGrid [data-weight]').forEach((input) => { weights[input.dataset.weight] = Number(input.value) || 0; });
      const payload = {
        exclude_patterns: $('#setExcludes').value.split('\n').map((x) => x.trim()).filter(Boolean),
        max_file_size_kb: Number($('#setMaxFileSize').value),
        max_files: Number($('#setMaxFiles').value),
        dead_code_threshold: Number($('#setDeadThreshold').value),
        health_weights: weights,
        compute_git: $('#setComputeGit').checked,
        git_max_commits: Number($('#setGitCommits').value),
        git_snapshot_commits: Number($('#setGitSnapshots').value),
        graph_max_nodes: Number($('#setGraphNodes').value),
      };
      try {
        const saved = await api('PUT', '/api/settings', payload);
        state.settings = saved;
        fillSettings(saved);
        setSettingsStatus('Settings saved. They apply to the next analysis.', false);
      } catch (err) { setSettingsStatus(err.message, true); }
    });
    $('#settingsResetBtn').addEventListener('click', async () => {
      try {
        const saved = await api('POST', '/api/settings/reset');
        state.settings = saved;
        fillSettings(saved);
        setSettingsStatus('Defaults restored.', false);
      } catch (err) { setSettingsStatus(err.message, true); }
    });
    $('#clearCacheBtn').addEventListener('click', async () => {
      try {
        const result = await api('POST', '/api/cache/clear');
        toast(`Cleared ${fmtInt(result.cleared)} cached parse result(s).`);
        refreshCacheInfo();
      } catch (err) { toast(err.message, true); }
    });
  }

  // --------------------------------------------------------------------- boot //
  async function init() {
    bindNav();
    bindTopbar();
    bindExplorer();
    bindGraphControls();
    bindDeadControls();
    bindComplexityControls();
    bindImpactControls();
    bindDocs();
    bindSettings();
    window.addEventListener('resize', debounce(() => { if (graphView) { graphView._resize(); graphView.draw(); } }, 120));

    try {
      state.health = await api('GET', '/api/health');
      $('#versionLabel').textContent = `v${state.health.version} · local-first`;
      $('#dataDirLabel').textContent = state.health.data_dir ? `data: ${state.health.data_dir}` : '';
      $('#dataDirLabel').title = state.health.data_dir || '';
    } catch (err) { toast(err.message, true); }

    loadSettings();
    try {
      await refreshProjects();
    } catch (err) { toast(err.message, true); }

    const params = new URLSearchParams(location.hash.replace(/^#/, ''));
    const wanted = Number(params.get('project')) || Number(localStorage.getItem('ca_project')) || null;
    const tab = params.get('tab') || localStorage.getItem('ca_tab') || 'overview';
    showTab(tab, false);

    const target = state.projects.find((p) => p.id === wanted) || state.projects.find((p) => p.latest_analysis) || state.projects[0];
    if (target) await selectProject(target.id); else showEmpty();

    try {
      const jobs = await api('GET', '/api/jobs');
      const active = (jobs.jobs || []).find((j) => j.status === 'running' || j.status === 'queued');
      if (active) trackJob(active);
    } catch (err) { /* ignore */ }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
