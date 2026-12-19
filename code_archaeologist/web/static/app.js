/* Code Archaeologist dashboard. Built by ZetaGo-Aurum.
   Dependency-free vanilla JS: canvas force graph (GraphView), SVG and HTML charts, EN/ID interface. */
(() => {
  'use strict';

  // ------------------------------------------------------------------ i18n //
  const I18N = window.CA_I18N || { dict: { en: {}, id: {} }, translate: (s) => s };
  let LANG = document.documentElement.getAttribute('lang') === 'id' ? 'id' : 'en';
  function t(key, vars) {
    let s = (I18N.dict[LANG] && I18N.dict[LANG][key]);
    if (s === undefined) s = I18N.dict.en[key];
    if (s === undefined) s = key;
    if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : m));
    return s;
  }
  const tx = (text) => (LANG === 'en' || !text ? text : I18N.translate(String(text)));

  // ----------------------------------------------------------------- utils //
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const NA = '-';
  const locale = () => (LANG === 'id' ? 'id-ID' : 'en-US');
  const fmtInt = (n) => Math.round(Number(n) || 0).toLocaleString(locale());
  const fmtNum = (n, d = 2) => (n === null || n === undefined || Number.isNaN(Number(n)) ? NA : Number(n).toLocaleString(locale(), { minimumFractionDigits: d, maximumFractionDigits: d }));
  const fmtPct = (x, d = 1) => `${fmtNum((Number(x) || 0) * 100, d)}%`;
  const fmtDate = (v) => { if (!v) return NA; const d = new Date(v); return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleString(locale(), { dateStyle: 'medium', timeStyle: 'short' }); };
  const fmtDay = (v) => { if (!v) return ''; const d = new Date(v); return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString(locale(), { dateStyle: 'medium' }); };
  const debounce = (fn, ms) => { let h = null; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; };
  const short = (s, n = 28) => { const v = String(s ?? ''); return v.length > n ? `${v.slice(0, n - 3)}...` : v; };
  const REDUCED = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const FONT = getComputedStyle(document.documentElement).getPropertyValue('--sans') || 'system-ui, sans-serif';

  // ---------------------------------------------------------------- icons //
  const ICONS = {
    overview: '<rect x="3.5" y="3.5" width="7" height="8.5" rx="1.6"/><rect x="13.5" y="3.5" width="7" height="5" rx="1.6"/><rect x="13.5" y="11.5" width="7" height="9" rx="1.6"/><rect x="3.5" y="15" width="7" height="5.5" rx="1.6"/>',
    explorer: '<path d="M3.5 7.2c0-.9.7-1.7 1.7-1.7h4l2 2.2h7.6c.9 0 1.7.8 1.7 1.7v8.4c0 .9-.8 1.7-1.7 1.7H5.2c-1 0-1.7-.8-1.7-1.7z"/>',
    graph: '<circle cx="6" cy="6.5" r="2.4"/><circle cx="18" cy="8.5" r="2.4"/><circle cx="9.5" cy="18" r="2.4"/><path d="M8.3 7.1l7.3 1M7 8.7l1.6 7M16.4 10.4l-5.3 5.8"/>',
    architecture: '<path d="M12 3.5l8.5 4.6L12 12.7 3.5 8.1z"/><path d="M3.5 12.2l8.5 4.6 8.5-4.6"/><path d="M3.5 16.2l8.5 4.6 8.5-4.6"/>',
    deadcode: '<circle cx="12" cy="12" r="8.2" stroke-dasharray="2.6 2.6"/><path d="M8.8 12h6.4"/>',
    complexity: '<path d="M3 12.5h3.6l2.8-6.5 4.6 13 2.8-6.5H21"/>',
    impact: '<circle cx="12" cy="12" r="8.2"/><circle cx="12" cy="12" r="4.4"/><circle cx="12" cy="12" r="0.9" fill="currentColor"/>',
    git: '<circle cx="6.5" cy="6" r="2.2"/><circle cx="6.5" cy="18" r="2.2"/><circle cx="17.5" cy="8.5" r="2.2"/><path d="M6.5 8.2v7.6M17.5 10.7c0 3.4-3.6 4.4-9 5.5"/>',
    docs: '<path d="M6.5 3.5h7.3l4 4v13h-11.3z"/><path d="M13.5 3.5v4.2h4.3M9.3 12.2h5.4M9.3 15.8h5.4"/>',
    settings: '<path d="M4 7.5h9M17.5 7.5H20M4 16.5h3M11.5 16.5H20"/><circle cx="15.3" cy="7.5" r="2.2"/><circle cx="9.3" cy="16.5" r="2.2"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    moon: '<path d="M19.5 14.6A7.8 7.8 0 1 1 9.4 4.5a6.2 6.2 0 0 0 10.1 10.1z"/>',
    sun: '<circle cx="12" cy="12" r="3.8"/><path d="M12 3v1.8M12 19.2V21M3 12h1.8M19.2 12H21M5.6 5.6l1.3 1.3M17.1 17.1l1.3 1.3M5.6 18.4l1.3-1.3M17.1 6.9l1.3-1.3"/>',
    refresh: '<path d="M19.5 11a7.5 7.5 0 0 0-13.6-4.2L4.5 8.3M4.5 4.2v4.1h4.1M4.5 13a7.5 7.5 0 0 0 13.6 4.2l1.4-1.5M19.5 19.8v-4.1h-4.1"/>',
    trash: '<path d="M4.5 7h15M9.5 7V4.6h5V7M6.7 7l.9 12.5h8.8l.9-12.5"/>',
    search: '<circle cx="10.8" cy="10.8" r="6.3"/><path d="M15.6 15.6l4.6 4.6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    minus: '<path d="M5 12h14"/>',
    fit: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    text: '<path d="M5.5 6h13M12 6v12.5"/>',
    pause: '<path d="M9 5.5v13M15 5.5v13"/>',
    play: '<path d="M7.5 5.2l11 6.8-11 6.8z"/>',
    close: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  };
  const svgIcon = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ''}</svg>`;
  function paintIcons(root = document) { $$('i[data-icon]', root).forEach((el) => { if (!el.firstChild) el.innerHTML = svgIcon(el.dataset.icon); }); }
  const iconEl = (name) => `<i data-icon="${name}">${svgIcon(name)}</i>`;

  // --------------------------------------------------------------- palette //
  let PAL = null;
  const PAL_KEYS = ['s1', 's2', 's3', 's4', 's5', 's6', 's7', 's8', 'good', 'warn', 'serious', 'crit', 'ink', 'ink-2', 'ink-3', 'line', 'line-2', 'surface', 'surface-2', 'grid', 'axis', 'gold', 'edge', 'page', 'bar-neutral'];
  function pal() {
    if (!PAL) {
      const cs = getComputedStyle(document.documentElement);
      PAL = {};
      for (const k of PAL_KEYS) PAL[k] = cs.getPropertyValue(`--${k}`).trim();
    }
    return PAL;
  }
  // Colour follows the entity in a fixed order, never its rank.
  const LAYER_SLOT = { presentation: 's1', application: 's2', domain: 's3', data: 's4', shared: 's5', test: 's6', other: 's7' };
  const KIND_SLOT = { class: 's1', function: 's3', method: 's7', variable: 's4', module: 's2', file: 's1' };
  const layerVar = (layer) => `var(--${LAYER_SLOT[layer] || 's7'})`;
  const kindVar = (kind) => `var(--${KIND_SLOT[kind] || 's1'})`;
  function healthStatus(score) {
    if (score >= 75) return { cls: 'good', color: 'var(--good)', label: t('status.good') };
    if (score >= 55) return { cls: 'warn', color: 'var(--warn)', label: t('status.fair') };
    return { cls: 'crit', color: 'var(--crit)', label: t('status.weak') };
  }

  // ---------------------------------------------------------------- toast //
  let toastTimer = null;
  function toast(message, isError = false) {
    const el = $('#toast');
    el.textContent = message;
    el.classList.toggle('error', !!isError);
    el.classList.remove('hidden');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add('hidden'), isError ? 6500 : 3200);
  }

  // -------------------------------------------------------------- tooltip //
  const tipEl = $('#tip');
  function tipAttr(title, lines) {
    const body = (lines || []).filter((x) => x !== null && x !== undefined && x !== '').join('\n');
    return ` data-tip-title="${esc(title || '')}" data-tip="${esc(body).replace(/\n/g, '&#10;')}"`;
  }
  function tipHtml(title, body) {
    const rows = String(body || '').split('\n').filter(Boolean).map((line) => {
      if (line.includes('\t')) { const [k, v] = line.split('\t'); return `<div class="tip-row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`; }
      return `<div class="tip-line">${esc(line)}</div>`;
    }).join('');
    return `${title ? `<div class="tip-title">${esc(title)}</div>` : ''}${rows}`;
  }
  function showTip(html, x, y) {
    tipEl.innerHTML = html;
    tipEl.hidden = false;
    moveTip(x, y);
  }
  function moveTip(x, y) {
    if (tipEl.hidden) return;
    const r = tipEl.getBoundingClientRect();
    let left = x + 14;
    let top = y + 16;
    if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
    if (top + r.height > window.innerHeight - 8) top = y - r.height - 12;
    tipEl.style.left = `${Math.max(8, left)}px`;
    tipEl.style.top = `${Math.max(8, top)}px`;
  }
  function hideTip() { tipEl.hidden = true; }
  function bindTooltips() {
    document.addEventListener('pointerover', (e) => {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (el) showTip(tipHtml(el.getAttribute('data-tip-title'), el.getAttribute('data-tip')), e.clientX, e.clientY);
    });
    document.addEventListener('pointermove', (e) => { if (!tipEl.hidden && e.target && e.target.closest && e.target.closest('[data-tip]')) moveTip(e.clientX, e.clientY); });
    document.addEventListener('pointerout', (e) => {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (el && !(e.relatedTarget && el.contains(e.relatedTarget))) hideTip();
    });
    document.addEventListener('focusin', (e) => {
      const el = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
      if (!el) return;
      const r = el.getBoundingClientRect();
      showTip(tipHtml(el.getAttribute('data-tip-title'), el.getAttribute('data-tip')), r.left + Math.min(r.width, 120), r.top + r.height - 6);
    });
    document.addEventListener('focusout', hideTip);
    window.addEventListener('scroll', hideTip, { passive: true, capture: true });
  }

  // ------------------------------------------------------------------ api //
  async function api(method, path, body) {
    const options = { method, headers: {} };
    if (body !== undefined) { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(body); }
    let response;
    try { response = await fetch(path, options); } catch (err) { throw new Error(t('err.server', { msg: err.message })); }
    const type = response.headers.get('content-type') || '';
    const data = type.includes('application/json') ? await response.json().catch(() => null) : await response.text();
    if (!response.ok) {
      let detail = data && data.detail ? data.detail : (typeof data === 'string' && data ? data : `HTTP ${response.status}`);
      if (typeof detail !== 'string') detail = JSON.stringify(detail);
      throw new Error(tx(detail));
    }
    return data;
  }

  // ---------------------------------------------------------------- state //
  const TABS = ['overview', 'explorer', 'graph', 'architecture', 'deadcode', 'complexity', 'impact', 'git', 'docs', 'settings'];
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
    explorer: { selected: null, openDirs: new Set(), lastPath: null, lastHighlight: null },
    dead: { tier: '', kind: '', aboveOnly: false },
    complexity: { filter: '', sort: 'max' },
    impact: { selected: [], result: null },
    docs: { kind: 'analysis', mode: 'rendered', cache: {} },
  };
  let graphView = null;
  let archView = null;
  let impactView = null;

  // ----------------------------------------------------------- navigation //
  function updateHash() {
    if (!state.projectId) return;
    try { history.replaceState(null, '', `#project=${state.projectId}&tab=${state.tab}`); } catch (err) { /* ignore */ }
  }
  function setPageHead() {
    $('#pageTitle').textContent = t(`tab.${state.tab}.title`);
    $('#pageDesc').textContent = t(`tab.${state.tab}.desc`);
    document.title = `${t(`tab.${state.tab}.title`)} | Code Archaeologist`;
  }
  function closeNav() { document.body.classList.remove('nav-open'); $('#scrim').hidden = true; }
  function showTab(name, persist = true) {
    if (!TABS.includes(name)) name = 'overview';
    state.tab = name;
    $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
    $$('.tab').forEach((s) => s.classList.toggle('active', s.id === `tab-${name}`));
    setPageHead();
    closeNav();
    hideTip();
    if (persist) { try { localStorage.setItem('ca_tab', name); } catch (err) { /* ignore */ } updateHash(); }
    if (!state.analysis) return;
    if (name === 'graph') { if (!state.graph.data) loadGraph(); else requestAnimationFrame(() => { if (graphView) { graphView.resize(); graphView.fit(false); } }); }
    if (name === 'architecture') requestAnimationFrame(() => { if (archView) { archView.resize(); archView.fit(false); } });
    if (name === 'impact' && state.impact.result) requestAnimationFrame(() => { if (impactView) { impactView.resize(); impactView.fit(false); } });
    if (name === 'docs') loadDoc();
    if (name === 'git') requestAnimationFrame(drawGitCharts);
    if (name === 'complexity') requestAnimationFrame(drawScatter);
  }
  function bindNav() {
    $$('.nav-item').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
    $('#menuBtn').addEventListener('click', () => {
      const open = !document.body.classList.contains('nav-open');
      document.body.classList.toggle('nav-open', open);
      $('#scrim').hidden = !open;
    });
    $('#scrim').addEventListener('click', closeNav);
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { closeNav(); hideTip(); }
      if (e.key === '/' && !/^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName || '')) {
        e.preventDefault();
        const target = state.tab === 'graph' ? '#graphSearch' : state.tab === 'explorer' ? '#explorerSearch' : '#projectPathInput';
        $(target).focus();
      }
    });
  }

  // -------------------------------------------------------- theme + lang //
  function setTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem('ca_theme', theme); } catch (err) { /* ignore */ }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'dark' ? '#0e0e0c' : '#f5f4f0');
    $$('#themeSwitch button').forEach((b) => b.classList.toggle('active', b.dataset.themeSet === theme));
    PAL = null;
    redrawVisuals();
  }
  function applyStaticI18n() {
    $$('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
    $$('[data-i18n-ph]').forEach((el) => { el.setAttribute('placeholder', t(el.dataset.i18nPh)); });
    $$('[data-i18n-title]').forEach((el) => { const v = t(el.dataset.i18nTitle); el.setAttribute('title', v); el.setAttribute('aria-label', v); });
    $$('[data-lang]').forEach((b) => b.classList.toggle('active', b.dataset.lang === LANG));
    $$('[data-table-toggle]').forEach((b) => {
      const box = document.getElementById(b.dataset.tableToggle);
      b.textContent = box && box.classList.contains('show-table') ? t('viz.chart') : t('viz.table');
    });
    setPageHead();
  }
  function setLang(lang) {
    LANG = lang === 'id' ? 'id' : 'en';
    document.documentElement.setAttribute('lang', LANG);
    try { localStorage.setItem('ca_lang', LANG); } catch (err) { /* ignore */ }
    applyStaticI18n();
    refreshProjectSelect();
    renderVersion();
    if (state.settings) fillSettings(state.settings);
    refreshCacheInfo();
    if (state.analysis) {
      renderAll(true);
      if (state.graph.data) { renderGraphLegend(state.graph.data); updateGraphMeta(); if (state.graph.selectedId && graphView) { const n = graphView.idIndex.get(state.graph.selectedId); if (n) showGraphNodeDetail(n); } }
      if (state.impact.result) renderImpactResult(state.impact.result);
      if (state.explorer.lastPath) openFile(state.explorer.lastPath, { highlight: state.explorer.lastHighlight });
    } else {
      showEmpty(state.emptyMessage || null);
    }
    if (graphView) graphView.draw();
  }
  function bindPrefs() {
    $$('[data-lang]').forEach((b) => b.addEventListener('click', () => setLang(b.dataset.lang)));
    $('#themeBtn').addEventListener('click', () => setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'));
    $$('#themeSwitch button').forEach((b) => b.addEventListener('click', () => setTheme(b.dataset.themeSet)));
    $$('#themeSwitch button').forEach((b) => b.classList.toggle('active', b.dataset.themeSet === document.documentElement.getAttribute('data-theme')));
    document.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-table-toggle]');
      if (!btn) return;
      const box = document.getElementById(btn.dataset.tableToggle);
      if (!box) return;
      const on = box.classList.toggle('show-table');
      btn.textContent = on ? t('viz.chart') : t('viz.table');
      btn.classList.toggle('on', on);
    });
  }
  function redrawVisuals() {
    if (graphView) graphView.draw();
    if (archView) archView.draw();
    if (impactView) impactView.draw();
    drawGitCharts();
    drawScatter();
  }

  // ---------------------------------------------------------- chart kits //
  function niceScale(maxVal, count = 4) {
    const raw = Math.max(1, maxVal) / count;
    const p = Math.pow(10, Math.floor(Math.log10(raw)));
    let step = p;
    for (const m of [1, 2, 5, 10]) { if (m * p >= raw) { step = m * p; break; } }
    if (step < 1) step = 1;
    return { step, max: Math.ceil(Math.max(1, maxVal) / step) * step };
  }
  function niceMax(v) {
    if (v <= 1) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }
  function table(heads, rows, opts = {}) {
    if (!rows.length) return `<p class="muted small">${esc(opts.empty || t('viz.nodata'))}</p>`;
    return `<div class="table-wrap"${opts.maxHeight ? ` style="max-height:${opts.maxHeight}px"` : ''}><table class="data"><thead><tr>${heads.map((h) => `<th${h.num ? ' class="num"' : ''}>${esc(h.label)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td${heads[i] && heads[i].num ? ' class="num"' : ''}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  }
  function vizBlock(chart, heads, rows) {
    return `<div class="viz">${chart}</div><div class="viz-table">${table(heads, rows)}</div>`;
  }
  function hbars(items, opts = {}) {
    if (!items.length) return `<p class="muted small">${esc(opts.empty || t('viz.nodata'))}</p>`;
    const max = opts.max || Math.max(1, ...items.map((i) => Number(i.value) || 0));
    return `<div class="hbars">${items.map((it, idx) => {
      const v = Number(it.value) || 0;
      const w = clamp((v / max) * 100, 0, 100);
      const emph = opts.emphasis !== undefined;
      const color = it.color || (emph ? (idx === opts.emphasis ? 'var(--gold)' : 'var(--bar-neutral)') : (opts.color || 'var(--s1)'));
      const display = it.display !== undefined ? it.display : fmtInt(v);
      const lines = it.tipLines || [`${opts.valueLabel || t('viz.value')}\t${display}`];
      return `<div class="hbar${emph && idx !== opts.emphasis ? ' dim' : ''}" tabindex="0"${tipAttr(it.tipTitle || it.label, lines)}><span class="hbar-label">${esc(it.label)}</span><span class="hbar-track"><span class="hbar-fill" style="width:${w.toFixed(1)}%;background:${color}"></span></span><span class="hbar-val">${esc(display)}</span></div>`;
    }).join('')}</div>`;
  }
  function columns(items, opts = {}) {
    if (!items.length) return `<p class="muted small">${esc(t('viz.nodata'))}</p>`;
    const values = items.map((i) => Number(i.value) || 0);
    const top = Math.max(...values);
    const max = niceMax(Math.max(1, top));
    const ticks = [0, max / 2, max].filter((v) => Number.isInteger(v));
    const peak = values.indexOf(top);
    const total = values.reduce((a, b) => a + b, 0) || 1;
    const grid = ticks.map((v) => `<div class="cols-grid" style="bottom:${(v / max) * 100}%"></div><span class="cols-tick" style="bottom:${(v / max) * 100}%">${fmtInt(v)}</span>`).join('');
    const bars = items.map((it, i) => {
      const h = (values[i] / max) * 100;
      return `<div class="col" tabindex="0" style="--h:${h.toFixed(2)}%"${tipAttr(it.label, [`${opts.valueLabel || t('viz.count')}\t${fmtInt(values[i])}`, `${t('viz.share')}\t${fmtPct(values[i] / total)}`])}>${i === peak && top > 0 ? `<span class="col-lab">${fmtInt(top)}</span>` : ''}<div class="col-bar" style="height:${h.toFixed(2)}%;background:${opts.color || 'var(--s1)'}"></div></div>`;
    }).join('');
    return `<div class="cols"><div class="cols-plot">${grid}${bars}</div><div class="cols-x">${items.map((it) => `<span title="${esc(it.label)}">${esc(it.label)}</span>`).join('')}</div></div>`;
  }
  function kpis(items) {
    return items.map((it) => `<div class="kpi"${it.tip ? tipAttr(it.label, [it.tip]) : ''}><div class="kpi-label">${esc(it.label)}</div><div class="kpi-value${it.text ? ' text' : ''}">${esc(it.value)}</div>${it.sub ? `<div class="kpi-sub">${esc(it.sub)}</div>` : ''}${it.flag ? `<div class="flag ${it.flag[0]}">${esc(it.flag[1])}</div>` : ''}</div>`).join('');
  }
  const notesHtml = (arr) => (arr || []).map((n) => `<li>${esc(tx(n))}</li>`).join('');
  const tierLabel = (tier) => t(`tier.${tier}`);
  const kindLabel = (kind) => { const v = t(`kind.${kind}`); return v === `kind.${kind}` ? kind : v; };
  const layerLabel = (layer) => { const v = t(`layer.${layer}`); return v === `layer.${layer}` ? layer : v; };
  const tagTier = (tier) => `<span class="tag ${esc(tier)}">${esc(tierLabel(tier))}</span>`;
  function observeResize(el, fn) {
    if (!el || el._ro) return;
    let lastW = 0;
    el._ro = new ResizeObserver((entries) => { const w = Math.round(entries[0].contentRect.width); if (w && w !== lastW) { lastW = w; fn(); } });
    el._ro.observe(el);
  }

  // ------------------------------------------------------------- projects //
  function showEmpty(message, title) {
    state.emptyMessage = message || null;
    const box = $('#emptyState');
    $('#emptyTitle').textContent = title || (message ? t('empty.na.title') : t('empty.title'));
    $('#emptyBody').textContent = message || t('empty.body');
    $('#emptySteps').classList.toggle('hidden', !!message);
    box.classList.remove('hidden');
    $('#overviewBody').classList.add('hidden');
    $('#healthChip').classList.add('hidden');
    $('#navDeadBadge').classList.add('hidden');
  }
  function refreshProjectSelect() {
    const select = $('#projectSelect');
    if (!state.projects.length) { select.innerHTML = `<option value="">${esc(t('proj.none'))}</option>`; return; }
    select.innerHTML = state.projects.map((p) => {
      const latest = p.latest_analysis;
      const label = latest ? `${p.name}  (${t('proj.health', { v: fmtNum(latest.summary.health_overall, 0), g: latest.summary.health_grade })})` : `${p.name}  (${t('proj.notAnalyzed')})`;
      return `<option value="${p.id}">${esc(label)}</option>`;
    }).join('');
    if (state.projectId) select.value = String(state.projectId);
  }
  async function refreshProjects() {
    const data = await api('GET', '/api/projects');
    state.projects = data.projects || [];
    refreshProjectSelect();
  }
  function resetProjectViews() {
    state.docs.cache = {};
    state.impact = { selected: [], result: null };
    state.graph.data = null;
    state.graph.selectedId = null;
    state.explorer = { selected: null, openDirs: new Set(), lastPath: null, lastHighlight: null };
    $('#graphDetail').classList.add('hidden');
    $('#impactResult').classList.add('hidden');
    $('#explorerResults').classList.add('hidden');
    $('#explorerSearch').value = '';
    $('#deadTier').value = '';
    $('#deadKind').value = '';
    $('#deadAboveThreshold').checked = false;
    state.dead = { tier: '', kind: '', aboveOnly: false };
    $('#complexityFilter').value = '';
    state.complexity = { filter: '', sort: $('#complexitySort').value || 'max' };
  }
  async function selectProject(id) {
    const project = state.projects.find((p) => p.id === id);
    if (!project) { state.projectId = null; state.analysis = null; showEmpty(); return; }
    state.projectId = id;
    try { localStorage.setItem('ca_project', String(id)); } catch (err) { /* ignore */ }
    $('#projectSelect').value = String(id);
    if (!project.latest_analysis) {
      state.analysis = null;
      showEmpty(t('empty.na.body', { name: project.name }), t('empty.na.title'));
      updateHash();
      return;
    }
    try { state.analysis = await api('GET', `/api/projects/${id}/analysis`); } catch (err) {
      toast(err.message, true);
      state.analysis = null;
      showEmpty(t('empty.loadFail', { msg: err.message }), t('empty.na.title'));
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
      if (!path) { toast(t('toast.needPath'), true); input.focus(); return; }
      const button = $('#analyzeBtn');
      button.disabled = true;
      button.textContent = t('top.adding');
      try {
        const project = await api('POST', '/api/projects', { path });
        input.value = '';
        state.projectId = project.id;
        await refreshProjects();
        await startAnalysis(project.id);
      } catch (err) { toast(err.message, true); } finally {
        button.disabled = false;
        button.textContent = t('top.analyze');
      }
    });
    $('#projectSelect').addEventListener('change', (ev) => { const id = Number(ev.target.value); if (id) selectProject(id); });
    $('#deleteProjectBtn').addEventListener('click', async () => {
      if (!state.projectId) { toast(t('toast.noProject'), true); return; }
      const project = state.projects.find((p) => p.id === state.projectId);
      if (!project) return;
      if (!window.confirm(t('confirm.remove', { name: project.name }))) return;
      try {
        await api('DELETE', `/api/projects/${state.projectId}`);
        state.projectId = null;
        state.analysis = null;
        try { localStorage.removeItem('ca_project'); } catch (err) { /* ignore */ }
        await refreshProjects();
        const next = state.projects.find((p) => p.latest_analysis) || state.projects[0];
        if (next) await selectProject(next.id); else showEmpty();
      } catch (err) { toast(err.message, true); }
    });
    $('#reanalyzeBtn').addEventListener('click', () => {
      if (!state.projectId) { toast(t('toast.selectFirst'), true); return; }
      startAnalysis(state.projectId);
    });
    $('#cancelJobBtn').addEventListener('click', async () => {
      if (!state.job) return;
      try { await api('POST', `/api/jobs/${state.job.id}/cancel`); toast(t('toast.cancelReq')); } catch (err) { toast(err.message, true); }
    });
    $('#demoBtn').addEventListener('click', () => {
      const demo = demoPath();
      if (!demo) return;
      $('#projectPathInput').value = demo;
      $('#addProjectForm').requestSubmit ? $('#addProjectForm').requestSubmit() : $('#analyzeBtn').click();
    });
  }
  function demoPath() {
    const dir = state.health && state.health.data_dir;
    if (!dir) return null;
    const sep = dir.includes('\\') ? '\\' : '/';
    const parts = dir.split(sep);
    if (parts[parts.length - 1] !== 'data') return null;
    parts[parts.length - 1] = 'samples';
    return parts.concat(['demo_shop']).join(sep);
  }

  // ----------------------------------------------------------------- jobs //
  function showJobBar(job) {
    const bar = $('#jobBar');
    bar.classList.remove('hidden', 'error');
    $('#cancelJobBtn').classList.remove('hidden');
    const stage = job.stage ? t(`stage.${job.stage}`) : '';
    $('#jobStage').textContent = `${t(`job.${job.status}`)}${stage && !stage.startsWith('stage.') ? `: ${stage}` : ''}`;
    $('#jobMessage').textContent = tx(job.message || '');
    const pct = clamp(job.percent || 0, 0, 100);
    $('#jobProgress').style.width = `${pct}%`;
    $('#jobPercent').textContent = `${Math.round(pct)}%`;
  }
  function hideJobBar() { $('#jobBar').classList.add('hidden'); }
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
      try { current = await api('GET', `/api/jobs/${state.job.id}`); } catch (err) {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null; hideJobBar(); toast(err.message, true); return;
      }
      state.job = current;
      showJobBar(current);
      if (current.status === 'done') {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null;
        setTimeout(hideJobBar, 600);
        try { await refreshProjects(); await selectProject(current.project_id); toast(t('toast.done')); } catch (err) { toast(err.message, true); }
      } else if (current.status === 'error') {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null;
        $('#jobBar').classList.add('error');
        $('#jobStage').textContent = t('job.error');
        $('#jobMessage').textContent = tx(current.error || t('toast.failed'));
        $('#cancelJobBtn').classList.add('hidden');
        toast(tx(current.error || t('toast.failed')), true);
        setTimeout(hideJobBar, 7000);
      } else if (current.status === 'cancelled') {
        clearInterval(state.jobTimer); state.jobTimer = null; state.job = null;
        toast(t('toast.cancelled'));
        setTimeout(hideJobBar, 900);
      }
    }, 450);
  }

  // --------------------------------------------------------------- render //
  function renderAll(keepState = false) {
    const a = state.analysis;
    if (!a) return;
    $('#emptyState').classList.add('hidden');
    $('#overviewBody').classList.remove('hidden');
    const s = a.summary;
    const st = healthStatus(s.health_overall);
    const chip = $('#healthChip');
    chip.classList.remove('hidden');
    chip.innerHTML = `<span class="sdot" style="background:${st.color}"></span>${esc(t('chip.health'))} <b>${esc(fmtNum(s.health_overall, 1))}</b> ${esc(s.health_grade)}`;
    chip.setAttribute('title', `${a.dna.fingerprint}`);
    const badge = $('#navDeadBadge');
    badge.classList.toggle('hidden', !s.dead_code_candidates);
    badge.textContent = String(s.dead_code_candidates);
    renderOverview();
    renderArchitecture();
    if (!keepState) initExplorer(); else renderExplorerTree($('#explorerSearch').value.trim().length < 2 ? $('#explorerSearch').value.trim() : '');
    if (!state.explorer.lastPath) $('#fileDetail').innerHTML = `<div class="file-empty">${esc(t('ex.pick'))}</div>`;
    renderDeadCode();
    renderComplexity();
    renderImpactControls();
    renderGit();
    if (!keepState) loadDoc(true); else if (state.tab === 'docs') loadDoc(true);
    if (state.tab === 'graph' && !state.graph.data) loadGraph();
  }

  // ------------------------------------------------------------- overview //
  function renderOverview() {
    const a = state.analysis;
    const s = a.summary;
    const hs = healthStatus(s.health_overall);
    const tiers = s.dead_code_by_tier || {};
    $('#statCards').innerHTML = kpis([
      { label: t('kpi.sourceFiles'), value: fmtInt(s.source_files), sub: t('kpi.sourceFiles.sub', { total: fmtInt(s.total_files), loc: fmtInt(s.total_loc) }) },
      { label: t('kpi.modules'), value: fmtInt(s.modules), sub: t('kpi.modules.sub') },
      { label: t('kpi.classes'), value: fmtInt(s.classes), sub: t('kpi.classes.sub', { n: fmtInt(s.variables) }) },
      { label: t('kpi.functions'), value: fmtInt(s.functions), sub: t('kpi.functions.sub', { n: fmtInt(s.methods) }) },
      { label: t('kpi.deps'), value: fmtInt(s.dependency_edges), sub: t('kpi.deps.sub', { n: fmtInt(s.symbol_edges) }) },
      { label: t('kpi.cycles'), value: fmtInt(s.circular_dependencies), sub: t('kpi.cycles.sub', { n: fmtInt(s.circular_files) }), flag: s.circular_dependencies > 0 ? ['crit', t('flag.attention')] : ['good', t('flag.none')] },
      { label: t('kpi.dead'), value: fmtInt(s.dead_code_candidates), sub: t('kpi.dead.sub', { l: fmtInt(tiers.likely || 0), p: fmtInt(tiers.possible || 0) }) },
      { label: t('kpi.avgcx'), value: fmtNum(s.avg_complexity, 2), sub: t('kpi.avgcx.sub', { max: fmtInt(s.max_complexity), n: fmtInt(s.high_complexity_functions) }) },
      { label: t('kpi.health'), value: fmtNum(s.health_overall, 1), sub: t('kpi.health.sub', { g: s.health_grade }), flag: [hs.cls, hs.label] },
      { label: t('kpi.arch'), value: tx(s.primary_architecture), sub: t('kpi.arch.sub', { c: fmtNum(s.architecture_confidence, 2) }), text: true },
    ]);
    renderHealth(a.health);
    $('#archMiniSummary').textContent = tx(a.architecture.summary);
    $('#archBars').innerHTML = hbars(a.architecture.patterns.map((p) => ({
      label: tx(p.pattern), value: p.confidence, display: fmtNum(p.confidence, 2),
      tipTitle: tx(p.pattern), tipLines: [`${t('arch.score')}\t${fmtNum(p.confidence, 2)}`, tx(p.description), ...(p.evidence || []).slice(0, 3).map((e) => tx(e))],
    })), { max: 1, emphasis: 0, empty: t('arch.none') });
    const dist = a.complexity.distribution || [];
    $('#complexityBars').innerHTML = vizBlock(columns(dist.map((b) => ({ label: tx(b.label), value: b.count })), { valueLabel: t('viz.functions') }),
      [{ label: t('th.range') }, { label: t('viz.functions'), num: true }], dist.map((b) => [esc(tx(b.label)), fmtInt(b.count)]));
    const m = a.complexity.metrics || {};
    $('#complexityNote').textContent = t('cx.note', { n: fmtInt(m.total_callables), mean: fmtNum(m.mean_complexity, 2), p90: fmtNum(m.p90_complexity, 2), max: fmtNum(m.max_complexity, 0) });
    const langs = Object.entries(s.languages || {}).sort((x, y) => y[1] - x[1]);
    const langTotal = langs.reduce((acc, [, v]) => acc + v, 0) || 1;
    $('#langBars').innerHTML = vizBlock(hbars(langs.map(([k, v]) => ({ label: k, value: v, tipLines: [`${t('viz.files')}\t${fmtInt(v)}`, `${t('viz.share')}\t${fmtPct(v / langTotal)}`] })), { empty: t('ov.lang.none') }),
      [{ label: t('th.language') }, { label: t('viz.files'), num: true }, { label: t('viz.share'), num: true }], langs.map(([k, v]) => [esc(k), fmtInt(v), fmtPct(v / langTotal)]));
    const cats = Object.entries(s.categories || {}).sort((x, y) => y[1] - x[1]);
    const catTotal = cats.reduce((acc, [, v]) => acc + v, 0) || 1;
    $('#categoryBars').innerHTML = vizBlock(hbars(cats.map(([k, v]) => ({ label: t(`cat.${k}`) === `cat.${k}` ? k : t(`cat.${k}`), value: v, color: 'var(--s7)', tipLines: [`${t('viz.files')}\t${fmtInt(v)}`, `${t('viz.share')}\t${fmtPct(v / catTotal)}`] })), { empty: t('ov.cat.none') }),
      [{ label: t('th.category') }, { label: t('viz.files'), num: true }, { label: t('viz.share'), num: true }], cats.map(([k, v]) => [esc(k), fmtInt(v), fmtPct(v / catTotal)]));
    renderDna(a.dna, a.health);
    $('#warningsList').innerHTML = (a.warnings && a.warnings.length) ? `<ul class="notes">${notesHtml(a.warnings)}</ul>` : `<p class="muted">${esc(t('warn.none'))}</p>`;
  }

  function renderHealth(health) {
    const overall = clamp(Number(health.overall || 0), 0, 100);
    const st = healthStatus(overall);
    const metrics = (health.metrics || []).map((mt) => {
      const ms = healthStatus(mt.score);
      return {
        label: tx(mt.label) + (mt.measured ? '' : ` (${t('health.na')})`),
        value: mt.measured ? mt.score : 0,
        display: mt.measured ? fmtNum(mt.score, 0) : NA,
        color: mt.measured ? ms.color : 'var(--bar-neutral)',
        tipTitle: tx(mt.label),
        tipLines: [
          mt.measured ? `${t('health.score')}\t${fmtNum(mt.score, 0)} / 100 (${ms.label})` : t('health.na'),
          `${t('health.weight')}\t${fmtNum(mt.weight, 2)}`,
          mt.detail ? tx(mt.detail) : '',
          mt.formula ? `${t('health.formula')}: ${mt.formula}` : '',
        ],
      };
    });
    $('#healthBlock').innerHTML = `<div class="health">
      <div class="health-hero">
        <div class="health-num">${esc(fmtNum(overall, 1))}<small>/100</small></div>
        <div class="grade" style="color:var(--${st.cls}-ink)">${esc(t('health.grade', { g: health.grade }))}, ${esc(st.label)}</div>
        <div class="meter"><span style="width:${overall}%;background:${st.color}"></span></div>
      </div>
      <div>${hbars(metrics, { max: 100 })}</div>
      <p class="health-disclaimer">${esc(tx(health.disclaimer))}</p>
    </div>${(health.top_issues || []).length ? `<ul class="issues">${(health.top_issues || []).slice(0, 4).map((i) => `<li>${esc(tx(i))}</li>`).join('')}</ul>` : ''}`;
  }

  function renderDna(dna, health) {
    const f = dna.features || {};
    const fp = String(dna.fingerprint || '');
    const hex = fp.replace(/^dna-/, '');
    const strip = hex.split('').map((ch) => {
      const v = parseInt(ch, 16);
      const color = Number.isNaN(v) ? 'var(--line)' : `color-mix(in srgb, var(--gold) ${Math.round(18 + (v / 15) * 82)}%, var(--surface))`;
      return `<span style="background:${color}"></span>`;
    }).join('');
    $('#dnaPrint').innerHTML = `<span class="fp-code">${esc(fp)}</span><span class="fp-strip" aria-hidden="true">${strip}</span>`;
    const kv = [
      [t('dna.density'), fmtNum(f.dep_density, 4)],
      [t('dna.fan'), `${fmtNum(f.avg_fan_out, 2)} / ${fmtNum(f.avg_fan_in, 2)}`],
      [t('dna.cycle'), fmtPct(f.cycle_share)],
      [t('dna.meancx'), fmtNum(f.mean_complexity, 2)],
      [t('dna.doc'), fmtPct(f.doc_coverage)],
      [t('dna.features'), fmtInt(Object.keys(f).length)],
    ];
    $('#dnaKv').innerHTML = kv.map(([k, v]) => `<div class="kv-item"><div class="kv-k">${esc(k)}</div><div class="kv-v">${esc(v)}</div></div>`).join('');
    const tech = Object.entries(dna.tech_stack || {});
    $('#dnaTech').innerHTML = tech.length ? `<span>${esc(t('dna.tech'))}</span>${tech.map(([k, v]) => `<span class="tag">${esc(k)} ${esc(v)}</span>`).join('')}` : `<span>${esc(t('dna.notech'))}</span>`;
    const axes = [
      [t('radar.layered'), f.pat_layered || 0],
      [t('radar.mvc'), f.pat_mvc || 0],
      [t('radar.clean'), f.pat_clean || 0],
      [t('radar.hex'), f.pat_hexagonal || 0],
      [t('radar.plugin'), f.pat_plugin || 0],
      [t('radar.health'), (health.overall || 0) / 100],
      [t('radar.docs'), f.doc_coverage || 0],
      [t('radar.acyclic'), 1 - (f.cycle_share || 0)],
    ].map(([label, v]) => ({ label, value: clamp(Number(v) || 0, 0, 1) }));
    $('#dnaRadar').innerHTML = radarSvg(axes);
  }

  function radarSvg(axes) {
    const W = 440, H = 330, cx = W / 2, cy = H / 2 + 2, R = 118;
    const n = axes.length;
    const pt = (i, v) => { const a = (Math.PI * 2 * i) / n - Math.PI / 2; return [cx + Math.cos(a) * R * v, cy + Math.sin(a) * R * v]; };
    let rings = '';
    for (let ring = 1; ring <= 4; ring++) {
      const pts = axes.map((_, i) => pt(i, ring / 4).map((x) => x.toFixed(1)).join(',')).join(' ');
      rings += `<polygon points="${pts}" style="fill:none;stroke:var(--${ring === 4 ? 'axis' : 'grid'});stroke-width:1"/>`;
    }
    const spokes = axes.map((_, i) => { const [x, y] = pt(i, 1); return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" style="stroke:var(--grid);stroke-width:1"/>`; }).join('');
    const poly = axes.map((ax, i) => pt(i, ax.value).map((x) => x.toFixed(1)).join(',')).join(' ');
    const labels = axes.map((ax, i) => {
      const [x, y] = pt(i, 1.17);
      const anchor = Math.abs(x - cx) < 8 ? 'middle' : x > cx ? 'start' : 'end';
      return `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" dominant-baseline="middle" class="viz-axis-title">${esc(ax.label)}</text>`;
    }).join('');
    const dots = axes.map((ax, i) => {
      const [x, y] = pt(i, ax.value);
      return `<g tabindex="0"${tipAttr(ax.label, [`${t('viz.value')}\t${fmtPct(ax.value, 0)}`])}><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="14" style="fill:transparent"/><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="4" style="fill:var(--surface);stroke:var(--gold);stroke-width:2"/></g>`;
    }).join('');
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('ov.dna'))}">${rings}${spokes}<polygon points="${poly}" style="fill:var(--gold);fill-opacity:0.16;stroke:var(--gold);stroke-width:2;stroke-linejoin:round"/>${labels}${dots}</svg>`;
  }

  // ------------------------------------------------------------- explorer //
  function buildTree(files) {
    const root = { dirs: new Map(), files: [] };
    for (const f of files) {
      const parts = f.path.split('/');
      let node = root;
      for (let i = 0; i < parts.length - 1; i++) {
        if (!node.dirs.has(parts[i])) node.dirs.set(parts[i], { dirs: new Map(), files: [] });
        node = node.dirs.get(parts[i]);
      }
      node.files.push(f);
    }
    return root;
  }
  function fileDot(file) {
    if (file.category === 'test') return 'var(--s6)';
    if (file.category === 'docs') return 'var(--ink-3)';
    if (['manifest', 'config', 'build'].includes(file.category)) return 'var(--s5)';
    const map = { python: 'var(--s1)', javascript: 'var(--s4)', typescript: 'var(--s7)', go: 'var(--s3)', rust: 'var(--s2)', java: 'var(--s8)' };
    return map[file.language] || 'var(--line-2)';
  }
  function treeHtml(node, prefix) {
    const dirs = Array.from(node.dirs.entries()).sort((a, b) => a[0].localeCompare(b[0]));
    const files = node.files.slice().sort((a, b) => a.path.localeCompare(b.path));
    let out = '';
    for (const [name, child] of dirs) {
      const path = prefix ? `${prefix}/${name}` : name;
      out += `<details class="tree-dir" data-dir="${esc(path)}" ${state.explorer.openDirs.has(path) ? 'open' : ''}><summary title="${esc(path)}">${esc(name)}</summary><div class="tree-kids">${treeHtml(child, path)}</div></details>`;
    }
    for (const file of files) {
      out += `<button class="tree-file ${state.explorer.selected === file.path ? 'active' : ''}" data-path="${esc(file.path)}" title="${esc(file.path)}"><span class="ldot" style="background:${fileDot(file)}"></span><span class="name">${esc(file.path.split('/').pop())}</span><span class="loc">${file.metrics.loc ? fmtInt(file.metrics.loc) : ''}</span></button>`;
    }
    return out;
  }
  function initExplorer() {
    const dirs = new Set();
    for (const f of state.analysis.files) {
      const parts = f.path.split('/');
      for (let i = 0; i < parts.length - 1; i++) dirs.add(parts.slice(0, i + 1).join('/'));
    }
    state.explorer.openDirs = new Set(Array.from(dirs).filter((d) => d.split('/').length <= 1));
    renderExplorerTree('');
    $('#fileDetail').innerHTML = `<div class="file-empty">${esc(t('ex.pick'))}</div>`;
  }
  function renderExplorerTree(filter) {
    const box = $('#fileTree');
    const files = state.analysis ? state.analysis.files : [];
    const needle = (filter || '').trim().toLowerCase();
    if (needle) {
      const matches = files.filter((f) => f.path.toLowerCase().includes(needle)).slice(0, 400);
      box.innerHTML = matches.length ? matches.map((file) => `<button class="tree-file ${state.explorer.selected === file.path ? 'active' : ''}" data-path="${esc(file.path)}" title="${esc(file.path)}"><span class="ldot" style="background:${fileDot(file)}"></span><span class="name">${esc(file.path)}</span></button>`).join('') : `<p class="muted small">${esc(t('ex.nomatch'))}</p>`;
      return;
    }
    box.innerHTML = treeHtml(buildTree(files), '');
  }
  function symbolHtml(s) {
    const params = (s.params || []).map((p) => `${p.name}${p.annotation ? `: ${p.annotation}` : ''}${p.default ? ` = ${p.default}` : ''}`).join(', ');
    const sig = s.kind === 'class'
      ? `class ${s.name}${s.bases && s.bases.length ? `(${s.bases.join(', ')})` : ''}`
      : `${s.is_async ? 'async ' : ''}${s.name}(${params})${s.returns ? ` -> ${s.returns}` : ''}`;
    const meta = [t('sym.lines', { a: s.start_line, b: s.end_line }), t('sym.loc', { n: s.loc })];
    if (s.complexity !== null && s.complexity !== undefined) meta.push(t('sym.cx', { n: s.complexity }));
    if (s.maintainability_index !== null && s.maintainability_index !== undefined) meta.push(t('sym.mi', { n: fmtNum(s.maintainability_index, 1) }));
    if (s.is_private) meta.push(t('sym.private'));
    if (s.is_exported) meta.push(t('sym.exported'));
    if (s.is_abstract) meta.push(t('sym.abstract'));
    if (s.decorators && s.decorators.length) meta.push(t('sym.decorators', { d: s.decorators.join(', ') }));
    return `<div class="sym"><div class="sym-head"><span class="tag">${esc(kindLabel(s.kind))}</span><span class="sym-sig">${esc(sig)}</span></div><div class="sym-meta">${esc(meta.join(', '))}</div>${s.docstring ? `<div class="sym-doc">${esc(s.docstring)}</div>` : ''}</div>`;
  }
  async function openFile(path, opts = {}) {
    if (!state.projectId) return;
    state.explorer.selected = path;
    state.explorer.lastPath = path;
    state.explorer.lastHighlight = opts.highlight || null;
    $$('.tree-file').forEach((b) => b.classList.toggle('active', b.dataset.path === path));
    const detail = $('#fileDetail');
    detail.innerHTML = `<div class="file-empty">${esc(t('ex.loading'))}</div>`;
    let data;
    try { data = await api('GET', `/api/projects/${state.projectId}/file?path=${encodeURIComponent(path)}`); } catch (err) {
      detail.innerHTML = `<div class="file-empty">${esc(err.message)}</div>`;
      return;
    }
    const info = data.info;
    const syms = data.symbols || [];
    const kv = [
      [t('ex.lang'), info ? info.language : NA], [t('ex.cat'), info ? (t(`cat.${info.category}`) === `cat.${info.category}` ? info.category : t(`cat.${info.category}`)) : NA],
      [t('ex.loc'), info ? fmtInt(info.metrics.loc) : NA], [t('ex.classes'), info ? fmtInt(info.metrics.classes) : NA],
      [t('ex.functions'), info ? fmtInt(info.metrics.functions) : NA], [t('ex.methods'), info ? fmtInt(info.metrics.methods) : NA],
      [t('ex.maxcx'), info && info.metrics.complexity_max ? info.metrics.complexity_max : NA],
      [t('ex.size'), `${fmtInt(Math.max(1, Math.round(data.size_bytes / 1024)))} KB`],
    ];
    const depRow = (e, dir) => {
      const other = dir === 'out' ? e.target : e.source;
      const ev = e.evidence && e.evidence[0];
      return `<div class="dep"><button class="link mono" data-open="${esc(other)}">${esc(other)}</button><span class="tag">${esc(e.kind)}</span><span class="muted">x${e.weight}${ev ? `, ${esc(ev.detail || '')} (${esc(t('ex.line', { n: ev.line }))})` : ''}</span></div>`;
    };
    const out = data.dependencies.outgoing || [];
    const inc = data.dependencies.incoming || [];
    let source;
    if (data.content !== null && data.content !== undefined) {
      const lines = data.content.split('\n');
      const maxLines = 4000;
      source = `<div class="source" id="sourceView"><table>${lines.slice(0, maxLines).map((line, i) => {
        const ln = i + 1;
        const hot = opts.highlight && Math.abs(ln - opts.highlight) <= 2;
        return `<tr class="${hot ? 'hl' : ''}" ${ln === opts.highlight ? 'id="hlLine"' : ''}><td class="ln">${ln}</td><td>${esc(line)}</td></tr>`;
      }).join('')}</table></div>${lines.length > maxLines ? `<p class="muted small">${esc(t('ex.firstLines', { n: fmtInt(maxLines), total: fmtInt(lines.length) }))}</p>` : ''}`;
    } else if (data.truncated) source = `<p class="muted small">${esc(t('ex.tooBig'))}</p>`;
    else source = `<p class="muted small">${esc(t('ex.binary'))}</p>`;
    const badges = `${info && info.category === 'test' ? `<span class="tag ok">${esc(t('ex.test'))}</span>` : ''}${info && info.is_cached ? `<span class="tag" title="${esc(t('ex.cachedTip'))}">${esc(t('ex.cached'))}</span>` : ''}${info && info.is_parse_error ? `<span class="tag likely">${esc(t('ex.parseBadge'))}</span>` : ''}`;
    detail.innerHTML = `<div class="file-head"><h2>${esc(data.name)}</h2><span class="file-path">${esc(data.path)}</span>${badges}</div>
      <div class="file-body">
        <div class="kv">${kv.map(([k, v]) => `<div class="kv-item"><div class="kv-k">${esc(k)}</div><div class="kv-v">${esc(v)}</div></div>`).join('')}</div>
        ${info && info.docstring ? `<div class="sym-doc"><b>${esc(t('ex.docstring'))}:</b> ${esc(info.docstring)}</div>` : ''}
        ${info && info.parse_error ? `<ul class="issues"><li>${esc(t('ex.parseIssue'))}: ${esc(info.parse_error)}</li></ul>` : ''}
        <div><h3>${esc(t('ex.symbols', { n: syms.length }))}</h3>${syms.length ? syms.map(symbolHtml).join('') : `<p class="muted small">${esc(t('ex.nosym'))}</p>`}</div>
        <div class="grid g-2">
          <div><h3>${esc(t('ex.dependsOn', { n: out.length }))}</h3><div class="deps">${out.map((e) => depRow(e, 'out')).join('') || `<p class="muted small">${esc(t('ex.noOut'))}</p>`}</div></div>
          <div><h3>${esc(t('ex.usedBy', { n: inc.length }))}</h3><div class="deps">${inc.map((e) => depRow(e, 'in')).join('') || `<p class="muted small">${esc(t('ex.noIn'))}</p>`}</div></div>
        </div>
        <div><h3>${esc(t('ex.source'))}</h3>${source}</div>
      </div>`;
    $$('[data-open]', detail).forEach((b) => b.addEventListener('click', () => openFile(b.dataset.open)));
    const hl = $('#hlLine', detail);
    const view = $('#sourceView', detail);
    if (hl && view) view.scrollTop = Math.max(0, hl.offsetTop - 80);
  }
  function searchHits(data) {
    const files = (data.files || []).map((f) => `<button class="hit" data-file="${esc(f.path)}"><span class="hit-title"><span class="tag">${esc(t('kind.file'))}</span>${esc(f.path.split('/').pop())}</span><span class="hit-sub">${esc(f.path)}</span></button>`);
    const syms = (data.symbols || []).map((s) => `<button class="hit" data-file="${esc(s.file)}" data-line="${s.line}"><span class="hit-title"><span class="tag">${esc(kindLabel(s.kind))}</span>${esc(s.qualname)}</span><span class="hit-sub">${esc(s.file)}:${s.line}</span></button>`);
    return [...files, ...syms].join('') || `<p class="muted small">${esc(t('ex.nohits'))}</p>`;
  }
  function runExplorerSearch(q) {
    if (!state.projectId || !state.analysis) return;
    const box = $('#explorerResults');
    api('GET', `/api/projects/${state.projectId}/search?q=${encodeURIComponent(q)}&limit=40`).then((data) => {
      box.innerHTML = searchHits(data);
      box.classList.remove('hidden');
    }).catch((err) => toast(err.message, true));
  }
  function bindExplorer() {
    $('#fileTree').addEventListener('click', (ev) => { const b = ev.target.closest('.tree-file'); if (b) openFile(b.dataset.path); });
    $('#fileTree').addEventListener('toggle', (ev) => {
      const d = ev.target;
      if (!d || !d.dataset || !d.dataset.dir) return;
      if (d.open) state.explorer.openDirs.add(d.dataset.dir); else state.explorer.openDirs.delete(d.dataset.dir);
    }, true);
    const input = $('#explorerSearch');
    const run = debounce(() => { const q = input.value.trim(); if (q.length >= 2) runExplorerSearch(q); }, 220);
    input.addEventListener('input', () => {
      const q = input.value.trim();
      if (q.length < 2) { $('#explorerResults').classList.add('hidden'); renderExplorerTree(q); return; }
      run();
    });
    $('#explorerResults').addEventListener('click', (ev) => { const hit = ev.target.closest('.hit'); if (hit) openFile(hit.dataset.file, { highlight: Number(hit.dataset.line) || null }); });
  }

  // ----------------------------------------------------------- GraphView //
  // Barnes-Hut quadtree keeps repulsion near O(n log n) for large graphs.
  function quadBuild(nodes) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const n of nodes) { if (n.x < x0) x0 = n.x; if (n.x > x1) x1 = n.x; if (n.y < y0) y0 = n.y; if (n.y > y1) y1 = n.y; }
    const size = Math.max(x1 - x0, y1 - y0) + 1;
    const root = { x0, y0, size, mass: 0, cx: 0, cy: 0, node: null, kids: null, extra: null };
    for (const n of nodes) quadInsert(root, n, 0);
    return root;
  }
  function quadInsert(q, n, depth) {
    q.cx = (q.cx * q.mass + n.x) / (q.mass + 1);
    q.cy = (q.cy * q.mass + n.y) / (q.mass + 1);
    q.mass += 1;
    if (!q.kids) {
      if (!q.node) { q.node = n; return; }
      if (depth > 22) { (q.extra || (q.extra = [])).push(n); return; }
      const old = q.node;
      q.node = null;
      q.kids = [null, null, null, null];
      quadPush(q, old, depth);
      quadPush(q, n, depth);
      return;
    }
    quadPush(q, n, depth);
  }
  function quadPush(q, n, depth) {
    const h = q.size / 2;
    const i = (n.x >= q.x0 + h ? 1 : 0) + (n.y >= q.y0 + h ? 2 : 0);
    if (!q.kids[i]) q.kids[i] = { x0: q.x0 + (i & 1 ? h : 0), y0: q.y0 + (i & 2 ? h : 0), size: h, mass: 0, cx: 0, cy: 0, node: null, kids: null, extra: null };
    quadInsert(q.kids[i], n, depth + 1);
  }
  function quadForce(q, n, strength, theta2) {
    if (!q || !q.mass) return;
    const dx = q.cx - n.x;
    const dy = q.cy - n.y;
    let d2 = dx * dx + dy * dy;
    if (!q.kids) {
      const apply = (o) => {
        if (o === n) return;
        let ox = o.x - n.x, oy = o.y - n.y, od2 = ox * ox + oy * oy;
        if (od2 < 1) { ox = Math.random() - 0.5; oy = Math.random() - 0.5; od2 = 1; }
        const d = Math.sqrt(od2), f = strength / od2;
        n.vx -= (ox / d) * f; n.vy -= (oy / d) * f;
      };
      if (q.node) apply(q.node);
      if (q.extra) q.extra.forEach(apply);
      return;
    }
    if ((q.size * q.size) / Math.max(d2, 1) < theta2) {
      if (d2 < 1) d2 = 1;
      const d = Math.sqrt(d2), f = (strength * q.mass) / d2;
      n.vx -= (dx / d) * f; n.vy -= (dy / d) * f;
      return;
    }
    for (const k of q.kids) if (k) quadForce(k, n, strength, theta2);
  }

  class GraphView {
    constructor(canvas, opts = {}) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.opts = Object.assign({ onSelect: null, onHover: null, colorFor: null, alphaFor: null, cycleRings: true, emptyKey: 'g.empty' }, opts);
      this.nodes = [];
      this.edges = [];
      this.idIndex = new Map();
      this.nbrs = new Map();
      this.tf = { x: 0, y: 0, k: 1 };
      this.selectedId = null;
      this.hoverId = null;
      this.searchIds = new Set();
      this.alpha = 0;
      this.raf = null;
      this.ticks = 0;
      this.tickBudget = 400;
      this.paused = false;
      this.labelMode = 'auto';
      this.pointers = new Map();
      this.gesture = null;
      this.dragNode = null;
      this.anim = null;
      this.needsFit = false;
      this.w = 0; this.h = 0; this.dpr = 1;
      const c = canvas;
      c.addEventListener('pointerdown', (e) => this._down(e));
      c.addEventListener('pointermove', (e) => this._move(e));
      c.addEventListener('pointerup', (e) => this._up(e, false));
      c.addEventListener('pointercancel', (e) => this._up(e, true));
      c.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse' && !this.pointers.size) this._hover(null, e); });
      c.addEventListener('wheel', (e) => this._wheel(e), { passive: false });
      c.addEventListener('dblclick', (e) => this._dbl(e));
      this.resize();
      this._ro = new ResizeObserver(() => { const had = this.w; this.resize(); if ((this.needsFit || !had) && this.w) { this.needsFit = false; this.fit(false); } else this.draw(); });
      this._ro.observe(c);
    }

    resize() {
      const r = this.canvas.getBoundingClientRect();
      if (!r.width || !r.height) return;
      this.w = Math.round(r.width);
      this.h = Math.round(r.height);
      this.dpr = Math.min(2.5, window.devicePixelRatio || 1);
      this.canvas.width = Math.round(this.w * this.dpr);
      this.canvas.height = Math.round(this.h * this.dpr);
    }

    _radius(n) {
      if (n.kind === 'file' || n.kind === 'module') return clamp(4.5 + Math.log2((n.loc || 1) + 1) * 1.45, 5, 17);
      return clamp(4 + Math.log2((n.complexity || 1) + 1) * 1.3 + Math.min(4, (n.fan_in || 0) * 0.35), 4.5, 14);
    }

    setData(nodes, edges) {
      const prev = new Map(this.nodes.map((n) => [n.id, n]));
      this.nodes = nodes.map((n, i) => {
        const o = prev.get(n.id);
        const rr = 22 * Math.sqrt(i + 0.5);
        const ang = i * 2.39996;
        const node = Object.assign({}, n, { x: o ? o.x : Math.cos(ang) * rr, y: o ? o.y : Math.sin(ang) * rr, vx: 0, vy: 0 });
        node.r = this._radius(node);
        return node;
      });
      this.idIndex = new Map(this.nodes.map((n) => [n.id, n]));
      this.nbrs = new Map(this.nodes.map((n) => [n.id, new Set()]));
      const keys = new Set();
      this.edges = [];
      for (const e of edges) {
        const s = this.idIndex.get(e.source);
        const tn = this.idIndex.get(e.target);
        if (!s || !tn || s === tn) continue;
        keys.add(`${e.source}\u0000${e.target}`);
        this.edges.push(Object.assign({}, e, { s, t: tn }));
        this.nbrs.get(s.id).add(tn.id);
        this.nbrs.get(tn.id).add(s.id);
      }
      for (const e of this.edges) e.bi = keys.has(`${e.target}\u0000${e.source}`);
      this.selectedId = null;
      this.hoverId = null;
      const N = this.nodes.length;
      this.alpha = 1;
      this.ticks = 0;
      this.tickBudget = N > 1200 ? 170 : N > 400 ? 260 : 420;
      const pre = N > 300 ? 70 : 30;
      for (let i = 0; i < pre && this.alpha > 0; i++) this._tick();
      if (this.w) this.fit(false); else this.needsFit = true;
      if (!this.paused) this._start(); else this.draw();
    }

    _tick() {
      const ns = this.nodes;
      const n = ns.length;
      if (!n) { this.alpha = 0; return; }
      this.ticks += 1;
      const a = this.alpha;
      const strength = (n > 600 ? 1400 : n > 200 ? 2400 : 3800) * a;
      if (n > 180) {
        const q = quadBuild(ns);
        for (const v of ns) quadForce(q, v, strength, 0.81);
      } else {
        for (let i = 0; i < n; i++) {
          const p = ns[i];
          for (let j = i + 1; j < n; j++) {
            const o = ns[j];
            let dx = o.x - p.x, dy = o.y - p.y, d2 = dx * dx + dy * dy;
            if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1; }
            const d = Math.sqrt(d2);
            let f = strength / d2;
            const minD = p.r + o.r + 6;
            if (d < minD) f += (minD - d) * 0.35;
            const fx = (dx / d) * f, fy = (dy / d) * f;
            p.vx -= fx; p.vy -= fy; o.vx += fx; o.vy += fy;
          }
        }
      }
      for (const e of this.edges) {
        const s = e.s, tn = e.t;
        const dx = tn.x - s.x, dy = tn.y - s.y;
        const d = Math.sqrt(dx * dx + dy * dy) || 1;
        const L = 64 + 20 * Math.min(3, e.weight || 1) + s.r + tn.r;
        const f = (d - L) * 0.011 * a;
        const fx = (dx / d) * f, fy = (dy / d) * f;
        s.vx += fx; s.vy += fy; tn.vx -= fx; tn.vy -= fy;
      }
      const g = (n > 300 ? 0.018 : 0.011) * a;
      for (const v of ns) {
        if (v === this.dragNode) { v.vx = 0; v.vy = 0; continue; }
        v.vx -= v.x * g; v.vy -= v.y * g;
        v.vx *= 0.78; v.vy *= 0.78;
        v.vx = clamp(v.vx, -18, 18); v.vy = clamp(v.vy, -18, 18);
        v.x += v.vx; v.y += v.vy;
      }
      this.alpha *= n > 600 ? 0.966 : 0.978;
      if (this.alpha < 0.005 || this.ticks > this.tickBudget) this.alpha = 0;
    }

    _start() {
      if (this.raf) return;
      const step = () => {
        this.raf = null;
        let again = false;
        if (this.anim) again = this._stepAnim() || again;
        if (this.alpha > 0 && !this.paused) { this._tick(); again = again || this.alpha > 0; }
        this.draw();
        if (again) this.raf = requestAnimationFrame(step);
      };
      this.raf = requestAnimationFrame(step);
    }

    _fitTransform() {
      if (!this.nodes.length) return { x: this.w / 2, y: this.h / 2, k: 1 };
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const n of this.nodes) { x0 = Math.min(x0, n.x - n.r); x1 = Math.max(x1, n.x + n.r); y0 = Math.min(y0, n.y - n.r); y1 = Math.max(y1, n.y + n.r); }
      const pad = Math.min(56, Math.max(24, this.w * 0.06));
      const k = clamp(Math.min((this.w - pad * 2) / Math.max(20, x1 - x0), (this.h - pad * 2) / Math.max(20, y1 - y0)), 0.05, 1.6);
      return { k, x: this.w / 2 - ((x0 + x1) / 2) * k, y: this.h / 2 - ((y0 + y1) / 2) * k };
    }

    fit(animate = true) {
      if (!this.w) { this.needsFit = true; return; }
      this.animateTo(this._fitTransform(), animate);
    }

    animateTo(target, animate = true) {
      if (!animate || REDUCED) { this.tf = target; this.anim = null; this.draw(); return; }
      this.anim = { from: Object.assign({}, this.tf), to: target, start: performance.now(), dur: 340 };
      this._start();
    }

    _stepAnim() {
      const an = this.anim;
      const p = clamp((performance.now() - an.start) / an.dur, 0, 1);
      const e = 1 - Math.pow(1 - p, 3);
      this.tf = { x: an.from.x + (an.to.x - an.from.x) * e, y: an.from.y + (an.to.y - an.from.y) * e, k: an.from.k + (an.to.k - an.from.k) * e };
      if (p >= 1) { this.anim = null; return false; }
      return true;
    }

    zoomBy(f) {
      const k2 = clamp(this.tf.k * f, 0.05, 8);
      const cx = this.w / 2, cy = this.h / 2;
      this.animateTo({ k: k2, x: cx - (cx - this.tf.x) * (k2 / this.tf.k), y: cy - (cy - this.tf.y) * (k2 / this.tf.k) });
    }

    setLabels(mode) { this.labelMode = mode; this.draw(); }

    togglePause() {
      this.paused = !this.paused;
      if (!this.paused) { this.alpha = Math.max(this.alpha, 0.5); this.ticks = 0; this._start(); }
      return this.paused;
    }

    color(n, P) {
      if (this.opts.colorFor) return this.opts.colorFor(n, P);
      if (n.kind === 'file' || n.kind === 'module') return P[LAYER_SLOT[n.layer] || 's7'];
      return P[KIND_SLOT[n.kind] || 's1'];
    }

    draw() {
      const ctx = this.ctx;
      const P = pal();
      const { w, h, dpr } = this;
      if (!w || !h) return;
      const tf = this.tf;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      if (!this.nodes.length) {
        ctx.fillStyle = P['ink-3'];
        ctx.font = `13px ${FONT}`;
        ctx.textAlign = 'center';
        ctx.fillText(t(this.opts.emptyKey), w / 2, h / 2);
        return;
      }
      const k = tf.k;
      const focusId = this.hoverId || this.selectedId;
      const focus = focusId ? new Set([focusId, ...(this.nbrs.get(focusId) || [])]) : null;
      const hasSearch = this.searchIds.size > 0;
      const N = this.nodes.length;
      const E = this.edges.length;
      const curved = E <= 1500;
      const baseA = N > 800 ? 0.22 : N > 250 ? 0.36 : 0.55;
      const arrows = E <= 1200 || !!focus;
      const sx = (x) => x * k + tf.x;
      const sy = (y) => y * k + tf.y;

      ctx.lineCap = 'round';
      for (const e of this.edges) {
        const s = e.s, tn = e.t;
        const ax = sx(s.x), ay = sy(s.y), bx = sx(tn.x), by = sy(tn.y);
        if ((ax < -50 && bx < -50) || (ax > w + 50 && bx > w + 50) || (ay < -50 && by < -50) || (ay > h + 50 && by > h + 50)) continue;
        const dx = bx - ax, dy = by - ay;
        const len = Math.hypot(dx, dy) || 1;
        const rs = s.r * k, rt = tn.r * k;
        if (len < rs + rt + 3) continue;
        const cyc = s.in_cycle && tn.in_cycle && s.cycle_group !== null && s.cycle_group !== undefined && s.cycle_group === tn.cycle_group;
        let color = P.edge, alpha = baseA, width = 1;
        if (e.kind === 'inherit') { color = P.s3; alpha = Math.max(alpha, 0.75); width = 1.4; }
        else if (e.kind === 'call' || e.kind === 'call_inferred') { color = P.s7; alpha = Math.max(alpha, 0.6); width = 1.1; }
        if (cyc && this.opts.cycleRings) { color = P.crit; alpha = 0.85; width = 1.5; }
        if (focus) {
          const on = s.id === focusId || tn.id === focusId;
          if (on) { alpha = 1; width += 0.7; if (!cyc && e.kind !== 'inherit' && e.kind !== 'call' && e.kind !== 'call_inferred') color = P.ink; } else alpha *= 0.1;
        }
        if (hasSearch && !(this.searchIds.has(s.id) || this.searchIds.has(tn.id))) alpha *= 0.25;
        const off = curved ? (e.bi ? 0.2 : 0.07) * len : 0;
        const mx = (ax + bx) / 2 - (dy / len) * off;
        const my = (ay + by) / 2 + (dx / len) * off;
        const su = Math.hypot(mx - ax, my - ay) || 1;
        const tu = Math.hypot(bx - mx, by - my) || 1;
        const x1 = ax + ((mx - ax) / su) * rs, y1 = ay + ((my - ay) / su) * rs;
        const ux = (bx - mx) / tu, uy = (by - my) / tu;
        const x2 = bx - ux * (rt + 2.5), y2 = by - uy * (rt + 2.5);
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.setLineDash(e.kind === 'call_inferred' ? [3, 3] : []);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        if (curved) ctx.quadraticCurveTo(mx, my, x2, y2); else ctx.lineTo(x2, y2);
        ctx.stroke();
        if (arrows && len > 22) {
          ctx.setLineDash([]);
          const ah = clamp(4 + k * 1.6, 4.5, 8);
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.moveTo(x2, y2);
          ctx.lineTo(x2 - ux * ah - uy * ah * 0.55, y2 - uy * ah + ux * ah * 0.55);
          ctx.lineTo(x2 - ux * ah + uy * ah * 0.55, y2 - uy * ah - ux * ah * 0.55);
          ctx.closePath();
          ctx.fill();
        }
      }
      ctx.setLineDash([]);

      for (const n of this.nodes) {
        const x = sx(n.x), y = sy(n.y);
        const r = Math.max(2.2, n.r * k);
        if (x < -30 || y < -30 || x > w + 30 || y > h + 30) continue;
        let a = 1;
        if (focus && !focus.has(n.id)) a = 0.16;
        if (hasSearch && !this.searchIds.has(n.id)) a = Math.min(a, 0.18);
        ctx.globalAlpha = a * (this.opts.alphaFor ? this.opts.alphaFor(n) : 1);
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = this.color(n, P);
        ctx.fill();
        ctx.lineWidth = clamp(r * 0.28, 1, 2);
        ctx.strokeStyle = P.surface;
        ctx.stroke();
        ctx.globalAlpha = a;
        if (n.in_cycle && this.opts.cycleRings) { ctx.beginPath(); ctx.arc(x, y, r + 2.6, 0, Math.PI * 2); ctx.lineWidth = 1.8; ctx.strokeStyle = P.crit; ctx.stroke(); }
        if (hasSearch && this.searchIds.has(n.id)) { ctx.beginPath(); ctx.arc(x, y, r + 4.5, 0, Math.PI * 2); ctx.lineWidth = 2; ctx.strokeStyle = P.gold; ctx.stroke(); }
        if (n.id === this.selectedId) { ctx.beginPath(); ctx.arc(x, y, r + 5, 0, Math.PI * 2); ctx.lineWidth = 2; ctx.strokeStyle = P.ink; ctx.stroke(); }
        else if (n.id === this.hoverId) { ctx.beginPath(); ctx.arc(x, y, r + 4, 0, Math.PI * 2); ctx.lineWidth = 1.5; ctx.strokeStyle = P.ink; ctx.stroke(); }
      }

      if (this.labelMode !== 'off') {
        const showAll = this.labelMode === 'on' || N <= 45 || k >= 1.35;
        const placed = [];
        ctx.font = `500 11.5px ${FONT}`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        const order = this.nodes.slice().sort((p, q) => (q.id === focusId) - (p.id === focusId) || q.r - p.r);
        for (const n of order) {
          const forced = n.id === focusId || n.id === this.selectedId || (hasSearch && this.searchIds.has(n.id) && this.searchIds.size <= 60);
          const near = focus && focus.has(n.id) && focus.size <= 40;
          if (!(showAll || forced || near)) continue;
          if (focus && !focus.has(n.id) && !forced) continue;
          const x = sx(n.x), y = sy(n.y);
          if (x < -60 || y < -30 || x > w + 60 || y > h + 30) continue;
          const label = short(n.label || n.id, 30);
          const tw = ctx.measureText(label).width;
          const ly = y + Math.max(2.2, n.r * k) + 5;
          const box = [x - tw / 2 - 4, ly - 2, tw + 8, 17];
          if (!forced && placed.some((b) => box[0] < b[0] + b[2] && box[0] + box[2] > b[0] && box[1] < b[1] + b[3] && box[1] + box[3] > b[1])) continue;
          placed.push(box);
          ctx.globalAlpha = 0.92;
          ctx.fillStyle = P.surface;
          ctx.beginPath();
          if (ctx.roundRect) ctx.roundRect(box[0], box[1], box[2], box[3], 4); else ctx.rect(box[0], box[1], box[2], box[3]);
          ctx.fill();
          ctx.globalAlpha = 1;
          ctx.fillStyle = forced ? P.ink : P['ink-2'];
          ctx.fillText(label, x, ly);
        }
      }
      ctx.globalAlpha = 1;
    }

    _pt(e) { const r = this.canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }

    _hit(px, py, touch) {
      const k = this.tf.k;
      let best = null, bd = Infinity;
      const slop = touch ? 14 : 5;
      for (const n of this.nodes) {
        const x = n.x * k + this.tf.x, y = n.y * k + this.tf.y;
        const r = Math.max(n.r * k, 4) + slop;
        const d = (px - x) * (px - x) + (py - y) * (py - y);
        if (d <= r * r && d < bd) { bd = d; best = n; }
      }
      return best;
    }

    _down(e) {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      try { this.canvas.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      const p = this._pt(e);
      this.pointers.set(e.pointerId, p);
      this.anim = null;
      if (this.opts.onHover) this.opts.onHover(null, e);
      if (this.pointers.size === 2) {
        const [a, b] = [...this.pointers.values()];
        this.gesture = { type: 'pinch', d: Math.hypot(a.x - b.x, a.y - b.y) || 1, k: this.tf.k, cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2, tx: this.tf.x, ty: this.tf.y };
        this.dragNode = null;
        return;
      }
      if (this.pointers.size > 2) return;
      const touch = e.pointerType !== 'mouse';
      const hit = this._hit(p.x, p.y, touch);
      this.gesture = { type: hit ? 'node' : 'pan', node: hit, sx: p.x, sy: p.y, tx: this.tf.x, ty: this.tf.y, moved: false, touch };
      if (hit) this.dragNode = hit;
      this.canvas.style.cursor = 'grabbing';
    }

    _move(e) {
      const p = this._pt(e);
      if (!this.pointers.has(e.pointerId)) {
        if (e.pointerType === 'mouse') this._hover(this._hit(p.x, p.y, false), e);
        return;
      }
      this.pointers.set(e.pointerId, p);
      const g = this.gesture;
      if (!g) return;
      if (g.type === 'pinch') {
        if (this.pointers.size < 2) return;
        const [a, b] = [...this.pointers.values()];
        const d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
        const cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2;
        const k2 = clamp((g.k * d) / g.d, 0.05, 8);
        const wx = (g.cx - g.tx) / g.k, wy = (g.cy - g.ty) / g.k;
        this.tf = { k: k2, x: cx - wx * k2, y: cy - wy * k2 };
        this.draw();
        return;
      }
      if (Math.hypot(p.x - g.sx, p.y - g.sy) > (g.touch ? 8 : 4)) g.moved = true;
      if (!g.moved) return;
      if (g.type === 'node') {
        const n = g.node;
        n.x = (p.x - this.tf.x) / this.tf.k;
        n.y = (p.y - this.tf.y) / this.tf.k;
        n.vx = 0; n.vy = 0;
        if (!this.paused) { this.alpha = Math.max(this.alpha, 0.22); this.ticks = Math.min(this.ticks, Math.max(0, this.tickBudget - 60)); this._start(); }
        this.draw();
      } else {
        this.tf.x = g.tx + (p.x - g.sx);
        this.tf.y = g.ty + (p.y - g.sy);
        this.draw();
      }
    }

    _up(e, cancel) {
      if (!this.pointers.has(e.pointerId)) return;
      this.pointers.delete(e.pointerId);
      const g = this.gesture;
      if (g && g.type === 'pinch') { if (this.pointers.size < 2) this.gesture = null; return; }
      this.gesture = null;
      this.dragNode = null;
      this.canvas.style.cursor = this.hoverId ? 'pointer' : 'grab';
      if (!cancel && g && !g.moved) {
        if (g.node) this.select(g.node.id); else this.select(null);
      }
    }

    _hover(node, e) {
      const id = node ? node.id : null;
      if (id !== this.hoverId) {
        this.hoverId = id;
        this.canvas.style.cursor = node ? 'pointer' : 'grab';
        this.draw();
      }
      if (this.opts.onHover) this.opts.onHover(node, e);
    }

    _wheel(e) {
      e.preventDefault();
      const p = this._pt(e);
      const f = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015));
      const k2 = clamp(this.tf.k * f, 0.05, 8);
      this.anim = null;
      this.tf.x = p.x - (p.x - this.tf.x) * (k2 / this.tf.k);
      this.tf.y = p.y - (p.y - this.tf.y) * (k2 / this.tf.k);
      this.tf.k = k2;
      this.draw();
    }

    _dbl(e) {
      const p = this._pt(e);
      const hit = this._hit(p.x, p.y, false);
      if (hit) this.focusNode(hit.id); else this.fit(true);
    }

    select(id, notify = true) {
      this.selectedId = id;
      this.draw();
      if (notify && this.opts.onSelect) this.opts.onSelect(id ? this.idIndex.get(id) : null);
    }

    focusNode(id) {
      const n = this.idIndex.get(id);
      if (!n) return;
      const k = Math.max(this.tf.k, 1.1);
      this.animateTo({ k, x: this.w / 2 - n.x * k, y: this.h / 2 - n.y * k });
      this.select(id);
    }

    setSearch(query) {
      this.searchIds = new Set();
      const q = (query || '').trim().toLowerCase();
      if (q) for (const n of this.nodes) if (String(n.label || '').toLowerCase().includes(q) || String(n.id || '').toLowerCase().includes(q)) this.searchIds.add(n.id);
      this.draw();
      return this.searchIds.size;
    }
  }

  // ------------------------------------------------------------ graph tab //
  function nodeTip(node) {
    const lines = [
      `${t('d.kind')}\t${kindLabel(node.kind)}`,
      node.layer ? `${t('d.layer')}\t${layerLabel(node.layer)}` : '',
      node.loc ? `${t('d.loc')}\t${fmtInt(node.loc)}` : '',
      `${t('d.fan')}\t${node.fan_in} / ${node.fan_out}`,
      node.in_cycle ? t('g.cycle') : '',
    ];
    return tipHtml(node.label || node.id, lines.filter(Boolean).join('\n'));
  }
  function ensureGraphView() {
    if (graphView) return;
    graphView = new GraphView($('#graphCanvas'), {
      onSelect: (node) => {
        state.graph.selectedId = node ? node.id : null;
        if (node) showGraphNodeDetail(node); else $('#graphDetail').classList.add('hidden');
      },
      onHover: (node, ev) => { if (!node || !ev) { hideTip(); return; } showTip(nodeTip(node), ev.clientX, ev.clientY); },
    });
  }
  function updateGraphMeta() {
    const data = state.graph.data;
    if (!data) { $('#graphMeta').textContent = ''; return; }
    const meta = data.meta || {};
    const parts = [];
    if (meta.clustered) parts.push(t('g.meta.clustered', { shown: fmtInt(meta.returned_nodes), total: fmtInt(meta.total_nodes), edges: fmtInt(meta.returned_edges) }));
    else parts.push(t('g.meta.nodes', { shown: fmtInt(meta.returned_nodes), total: fmtInt(meta.total_nodes), edges: fmtInt(meta.returned_edges) }));
    if (meta.truncated) parts.push(t('g.meta.trunc'));
    if (state.graph.search) parts.push(t('g.meta.match', { n: graphView ? graphView.searchIds.size : 0 }));
    $('#graphMeta').textContent = parts.join('. ');
  }
  function legendHtml(items) {
    return items.map(([label, color, kind]) => `<span class="legend-item"><span class="swatch${kind ? ` ${kind}` : ''}" style="background:${color}"></span>${esc(label)}</span>`).join('');
  }
  function renderGraphLegend(data) {
    const nodes = data.nodes || [];
    const items = [];
    if (state.graph.level === 'symbol') {
      const kinds = Object.keys(KIND_SLOT).filter((k) => nodes.some((n) => n.kind === k));
      kinds.forEach((k) => items.push([kindLabel(k), kindVar(k)]));
      items.push([t('g.edge.inherit'), 'var(--s3)', 'line'], [t('g.edge.call'), 'var(--s7)', 'line']);
    } else {
      const layers = Object.keys(LAYER_SLOT).filter((l) => nodes.some((n) => (n.layer || 'other') === l));
      layers.forEach((l) => items.push([layerLabel(l), layerVar(l)]));
    }
    if (nodes.some((n) => n.in_cycle)) items.push([t('g.cycle'), 'transparent', 'ring']);
    $('#graphLegend').innerHTML = legendHtml(items);
  }
  async function loadGraph() {
    if (!state.projectId || !state.analysis) return;
    const g = state.graph;
    const params = new URLSearchParams({ level: g.level, max_nodes: String(g.maxNodes), cluster: g.level === 'file' && g.cluster ? 'module' : 'none', only_cycles: String(g.onlyCycles) });
    $('#graphMeta').textContent = t('g.loading');
    let data;
    try { data = await api('GET', `/api/projects/${state.projectId}/graph?${params.toString()}`); } catch (err) { $('#graphMeta').textContent = ''; toast(err.message, true); return; }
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
    const out = (data.edges || []).filter((e) => e.source === node.id);
    const inc = (data.edges || []).filter((e) => e.target === node.id);
    const list = (arr, dir) => arr.slice(0, 14).map((e) => {
      const other = dir === 'out' ? e.target : e.source;
      const o = idIndex.get(other);
      return `<div class="rel"><button class="link" data-goto="${esc(other)}">${esc(short(o ? o.label : other, 34))}</button><span>${esc(e.kind)}${e.weight > 1 ? ` x${e.weight}` : ''}</span></div>`;
    }).join('') || `<p class="muted small">${esc(t('d.none'))}</p>`;
    const yes = (v) => (v ? t('common.yes') : t('common.no'));
    let rows;
    let actions;
    let outT;
    let inT;
    if (node.kind === 'file' || node.kind === 'module') {
      rows = [[t('d.kind'), `${kindLabel(node.kind)}${node.is_test ? `, ${t('ex.test')}` : ''}`], node.language ? [t('d.language'), node.language] : null, [t('d.layer'), layerLabel(node.layer || 'other')], [t('d.loc'), fmtInt(node.loc)], [t('d.fan'), `${node.fan_in} / ${node.fan_out}`], [t('d.instability'), fmtNum(node.instability, 3)], [t('d.cycle'), yes(node.in_cycle)]];
      actions = node.kind === 'file'
        ? `<div class="btn-row"><button class="btn sm" data-explore="${esc(node.file)}">${esc(t('d.open'))}</button><button class="btn sm" data-impact="${esc(node.file)}">${esc(t('d.impact'))}</button></div>`
        : `<p class="muted small" style="margin-top:12px">${esc(t('d.clusterNote'))}</p>`;
      outT = t('d.dependsOn', { n: out.length });
      inT = t('d.usedBy', { n: inc.length });
    } else {
      const sym = (a.symbols || []).find((s) => s.id === node.id);
      rows = [[t('d.kind'), kindLabel(node.kind)], [t('d.file'), node.file]];
      if (sym) rows.push([t('d.lines'), `${sym.start_line} - ${sym.end_line}`], [t('d.complexity'), sym.complexity ?? NA], [t('d.exported'), yes(sym.is_exported)], [t('d.documented'), yes(sym.docstring)]);
      rows.push([t('d.fan'), `${node.fan_in} / ${node.fan_out}`], [t('d.cycle'), yes(node.in_cycle)]);
      actions = `<div class="btn-row"><button class="btn sm" data-explore="${esc(node.file)}" data-line="${sym ? sym.start_line : ''}">${esc(t('d.open'))}</button></div>`;
      outT = t('d.calls', { n: out.length });
      inT = t('d.calledBy', { n: inc.length });
    }
    panel.innerHTML = `<button class="icon-btn close" data-close aria-label="${esc(t('common.close'))}">${iconEl('close')}</button>
      <h4>${esc(node.label)}</h4><div class="sub">${esc(node.file || node.id)}</div>
      <div class="rows">${rows.filter(Boolean).map(([k, v]) => `<span>${esc(k)}</span><span>${esc(v)}</span>`).join('')}</div>
      ${actions}
      <h5>${esc(outT)}</h5>${list(out, 'out')}
      <h5>${esc(inT)}</h5>${list(inc, 'in')}`;
    panel.classList.remove('hidden');
    $('[data-close]', panel).addEventListener('click', () => { panel.classList.add('hidden'); if (graphView) graphView.select(null, false); state.graph.selectedId = null; });
    $$('[data-goto]', panel).forEach((el) => el.addEventListener('click', () => { if (graphView) graphView.focusNode(el.dataset.goto); }));
    $$('[data-explore]', panel).forEach((el) => el.addEventListener('click', () => { showTab('explorer'); openFile(el.dataset.explore, { highlight: Number(el.dataset.line) || null }); }));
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
      if (state.graph.level === 'symbol') { state.graph.cluster = false; $('#graphCluster').checked = false; }
      loadGraph();
    });
    $('#graphCyclesOnly').addEventListener('change', (ev) => { state.graph.onlyCycles = ev.target.checked; loadGraph(); });
    $('#graphCluster').addEventListener('change', (ev) => {
      state.graph.cluster = ev.target.checked;
      if (state.graph.cluster && state.graph.level === 'symbol') { state.graph.level = 'file'; $$('#graphLevel button').forEach((b) => b.classList.toggle('active', b.dataset.level === 'file')); }
      loadGraph();
    });
    $('#graphMoreBtn').addEventListener('click', () => {
      if (state.graph.maxNodes >= 3000) { toast(t('toast.maxNodes')); return; }
      state.graph.maxNodes = Math.min(3000, Math.round(state.graph.maxNodes * 1.8));
      loadGraph();
    });
    $('#graphSearch').addEventListener('input', debounce((ev) => {
      state.graph.search = ev.target.value.trim().toLowerCase();
      if (graphView && state.graph.data) { graphView.setSearch(state.graph.search); updateGraphMeta(); }
    }, 150));
    $$('[data-gctl]').forEach((b) => b.addEventListener('click', () => {
      if (!graphView) return;
      const act = b.dataset.gctl;
      if (act === 'in') graphView.zoomBy(1.4);
      if (act === 'out') graphView.zoomBy(1 / 1.4);
      if (act === 'fit') graphView.fit(true);
      if (act === 'labels') {
        const next = { auto: 'on', on: 'off', off: 'auto' }[graphView.labelMode];
        graphView.setLabels(next);
        b.classList.toggle('on', next === 'on');
        toast(t(`g.labels.${next}`));
      }
      if (act === 'pause') {
        const paused = graphView.togglePause();
        b.innerHTML = iconEl(paused ? 'play' : 'pause');
        const label = t(paused ? 'g.resume' : 'g.pause');
        b.setAttribute('title', label);
        b.setAttribute('aria-label', label);
        b.dataset.i18nTitle = paused ? 'g.resume' : 'g.pause';
      }
    }));
  }

  // --------------------------------------------------------- architecture //
  function renderArchitecture() {
    const a = state.analysis.architecture;
    $('#archSummary').textContent = tx(a.summary);
    $('#patternList').innerHTML = hbars(a.patterns.map((p) => ({
      label: tx(p.pattern), value: p.confidence, display: fmtNum(p.confidence, 2), tipTitle: tx(p.pattern),
      tipLines: [`${t('arch.score')}\t${fmtNum(p.confidence, 2)}`, tx(p.description)],
    })), { max: 1, emphasis: 0, empty: t('arch.none') });
    const primary = a.patterns && a.patterns[0];
    $('#patternEvidence').innerHTML = primary && primary.evidence && primary.evidence.length
      ? `<h4 class="sub-title">${esc(t('arch.evidence', { p: tx(primary.pattern) }))}</h4><ul class="notes">${primary.evidence.map((e) => `<li>${esc(tx(e))}</li>`).join('')}</ul>` : '';
    $('#layerList').innerHTML = table([{ label: t('th.layer') }, { label: t('th.files'), num: true }, { label: t('th.modules') }, { label: t('th.rationale') }],
      a.layers.map((l) => [`<span class="legend-item"><span class="swatch" style="background:${layerVar(l.layer)}"></span>${esc(layerLabel(l.layer))}</span>`, fmtInt(l.file_count), l.modules.map((m) => `<span class="tag">${esc(m)}</span>`).join(''), `<span class="muted">${esc(tx(l.rationale))}</span>`]),
      { empty: t('ar.nolayers') });
    $('#componentTable').innerHTML = table([{ label: t('th.component') }, { label: t('th.kind') }, { label: t('th.files'), num: true }, { label: t('th.loc'), num: true }, { label: t('th.layer') }, { label: t('th.in'), num: true }, { label: t('th.out'), num: true }],
      a.components.map((c) => [`<span class="mono">${esc(c.name)}</span>`, esc(c.kind), fmtInt(c.files), fmtInt(c.loc), esc(layerLabel(c.layer)), fmtInt(c.in_edges), fmtInt(c.out_edges)]),
      { empty: t('ar.nocomp') });
    $('#archNotes').innerHTML = notesHtml(a.notes);
    const nodes = a.components.map((c) => ({ id: c.name, label: c.name, kind: 'module', file: '', group: c.name, layer: c.layer, loc: c.loc, complexity: null, fan_in: c.in_edges, fan_out: c.out_edges, instability: 0, in_cycle: false, cycle_group: null, is_exported: false, is_test: false }));
    const edges = a.module_edges.map((e) => ({ source: e.source, target: e.target, kind: 'import', weight: e.weight, evidence: e.evidence || [] }));
    if (!archView) {
      archView = new GraphView($('#archCanvas'), {
        onSelect: (node) => { if (!node) return; $('#explorerSearch').value = node.id; showTab('explorer'); runExplorerSearch(node.id); },
        onHover: (node, ev) => { if (!node || !ev) { hideTip(); return; } showTip(nodeTip(node), ev.clientX, ev.clientY); },
      });
      archView.labelMode = 'on';
    }
    archView.setData(nodes, edges);
    const layers = Object.keys(LAYER_SLOT).filter((l) => nodes.some((n) => (n.layer || 'other') === l));
    $('#archLegend').innerHTML = legendHtml(layers.map((l) => [layerLabel(l), layerVar(l)]));
  }

  // ------------------------------------------------------------ dead code //
  function renderDeadCode() {
    const d = state.analysis.dead_code;
    const c = d.counts || {};
    $('#deadKpis').innerHTML = kpis([
      { label: t('dc.k.total'), value: fmtInt(c.total ?? d.findings.length) },
      { label: t('tier.likely'), value: fmtInt(c.likely || 0), flag: (c.likely || 0) ? ['crit', t('dc.k.likely.flag')] : null },
      { label: t('tier.possible'), value: fmtInt(c.possible || 0) },
      { label: t('tier.review'), value: fmtInt(c.review || 0) },
      { label: t('dc.k.threshold'), value: fmtInt(c.candidates || 0), sub: t('dc.k.threshold.sub', { t: fmtNum(d.threshold, 2) }) },
      { label: t('dc.k.analyzed'), value: fmtInt(d.analyzed_symbols) },
    ]);
    $('#deadSummary').textContent = t('dc.summary', { c: fmtInt(c.candidates || 0), t: fmtNum(d.threshold, 2), n: fmtInt(d.analyzed_symbols) });
    $('#deadSignals').innerHTML = d.dynamic_signals && d.dynamic_signals.length
      ? `<span>${esc(t('dc.signals'))}</span>${d.dynamic_signals.map((s) => `<span class="tag possible">${esc(s)}</span>`).join('')}`
      : `<span>${esc(t('dc.nosignals'))}</span>`;
    $('#deadLimits').innerHTML = notesHtml(d.limitations);
    renderDeadTable();
  }
  function renderDeadTable() {
    const d = state.analysis.dead_code;
    const f = state.dead;
    const rows = d.findings.filter((x) => (!f.tier || x.tier === f.tier) && (!f.kind || x.kind === f.kind) && (!f.aboveOnly || x.confidence >= d.threshold));
    $('#deadCount').textContent = t('dc.shown', { n: fmtInt(rows.length) });
    $('#deadTable').innerHTML = table(
      [{ label: t('th.conf') }, { label: t('th.tier') }, { label: t('th.kind') }, { label: t('th.name') }, { label: t('th.location') }, { label: t('th.reasons') }],
      rows.map((x) => [
        `<span class="conf"><span class="conf-track"><span style="width:${clamp(x.confidence * 100, 0, 100)}%;background:${x.tier === 'likely' ? 'var(--crit)' : x.tier === 'possible' ? 'var(--warn)' : 'var(--gold)'}"></span></span>${esc(fmtNum(x.confidence, 2))}</span>`,
        tagTier(x.tier), esc(kindLabel(x.kind)), `<span class="mono">${esc(x.name)}</span>`,
        `<button class="link mono" data-open="${esc(x.file)}" data-line="${x.line}">${esc(x.file)}:${x.line}</button>`,
        `<div>${x.reasons.map((r) => esc(tx(r))).join('. ')}</div>${x.evidence && x.evidence.length ? `<div class="td-sub">${x.evidence.map((e) => esc(tx(e))).join('. ')}</div>` : ''}<div class="td-sub">${esc(tx(x.suggestion))}</div>`,
      ]),
      { empty: t('dc.none') });
    $$('#deadTable [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open, { highlight: Number(b.dataset.line) || null }); }));
  }
  function bindDeadControls() {
    $('#deadTier').addEventListener('change', (ev) => { state.dead.tier = ev.target.value; renderDeadTable(); });
    $('#deadKind').addEventListener('change', (ev) => { state.dead.kind = ev.target.value; renderDeadTable(); });
    $('#deadAboveThreshold').addEventListener('change', (ev) => { state.dead.aboveOnly = ev.target.checked; renderDeadTable(); });
  }

  // ----------------------------------------------------------- complexity //
  function renderComplexity() {
    const c = state.analysis.complexity;
    const m = c.metrics || {};
    const high = (c.thresholds && c.thresholds.high) || 10;
    $('#complexityCards').innerHTML = kpis([
      { label: t('cx.k.measured'), value: fmtInt(m.total_callables), sub: t('cx.k.measured.sub') },
      { label: t('cx.k.mean'), value: fmtNum(m.mean_complexity, 2), sub: t('cx.k.mean.sub', { m: fmtNum(m.median_complexity, 2), p: fmtNum(m.p90_complexity, 2) }) },
      { label: t('cx.k.max'), value: fmtNum(m.max_complexity, 0), sub: t('cx.k.max.sub'), flag: m.max_complexity > high ? ['crit', t('flag.overThreshold')] : null },
      { label: t('cx.k.above'), value: fmtInt(m.high_complexity_count), sub: t('cx.k.above.sub', { t: high, s: fmtPct(m.high_complexity_share) }), flag: m.high_complexity_count > 0 ? ['warn', t('flag.review')] : ['good', t('flag.none')] },
      { label: t('cx.k.mi'), value: m.mi_measured_functions ? fmtNum(m.mean_mi, 1) : NA, sub: m.mi_measured_functions ? t('cx.k.mi.sub', { n: fmtInt(m.mi_measured_functions) }) : t('cx.k.mi.na') },
      { label: t('cx.k.loc'), value: fmtInt(m.total_loc), sub: t('cx.k.loc.sub') },
    ]);
    const dist = c.distribution || [];
    $('#complexityBarsFull').innerHTML = vizBlock(columns(dist.map((b) => ({ label: tx(b.label), value: b.count })), { valueLabel: t('viz.functions') }),
      [{ label: t('th.range') }, { label: t('viz.functions'), num: true }], dist.map((b) => [esc(tx(b.label)), fmtInt(b.count)]));
    $('#topComplex').innerHTML = table([{ label: t('th.symbol') }, { label: t('th.location') }, { label: t('th.complexity'), num: true }, { label: t('th.loc'), num: true }, { label: t('th.mi'), num: true }],
      c.top_symbols.slice(0, 15).map((s) => [`<span class="mono">${esc(s.qualname)}</span><div class="td-sub">${esc(kindLabel(s.kind))}</div>`, `<button class="link mono" data-open="${esc(s.file)}" data-line="${s.line}">${esc(s.file)}:${s.line}</button>`, fmtInt(s.complexity), fmtInt(s.loc), s.maintainability_index !== null && s.maintainability_index !== undefined ? fmtNum(s.maintainability_index, 1) : NA]),
      { empty: t('cx.nofn') });
    $$('#topComplex [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open, { highlight: Number(b.dataset.line) || null }); }));
    $('#complexityNotes').innerHTML = notesHtml(c.notes);
    $('#cxScatterLegend').innerHTML = legendHtml([[t('cx.normal'), 'var(--s1)'], [t('cx.hot', { t: high }), 'var(--serious)']]);
    renderComplexityTable();
    drawScatter();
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
    $('#complexityTable').innerHTML = table(
      [{ label: t('th.file') }, { label: t('th.language') }, { label: t('th.loc'), num: true }, { label: t('th.functions'), num: true }, { label: t('th.cxsum'), num: true }, { label: t('th.cxavg'), num: true }, { label: t('th.max'), num: true }, { label: t('th.mi'), num: true }, { label: t('th.doc'), num: true }],
      rows.map((r) => [`<button class="link mono" data-open="${esc(r.path)}">${esc(r.path)}</button>`, esc(r.language), fmtInt(r.loc), fmtInt(r.functions), fmtInt(r.complexity_sum), fmtNum(r.complexity_avg, 2), fmtInt(r.complexity_max),
        r.maintainability_index !== null && r.maintainability_index !== undefined ? fmtNum(r.maintainability_index, 1) : NA, r.doc_coverage !== null && r.doc_coverage !== undefined ? fmtPct(r.doc_coverage) : NA]),
      { empty: t('cx.nofiles'), maxHeight: 560 });
    $$('#complexityTable [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open); }));
  }
  function bindComplexityControls() {
    $('#complexityFilter').addEventListener('input', debounce((ev) => { state.complexity.filter = ev.target.value.trim(); renderComplexityTable(); }, 140));
    $('#complexitySort').addEventListener('change', (ev) => { state.complexity.sort = ev.target.value; renderComplexityTable(); });
  }

  // Scatter: lines of code (log x) against peak complexity (linear y).
  function drawScatter() {
    const box = $('#cxScatter');
    if (!box || !state.analysis) return;
    const width = Math.round(box.clientWidth);
    if (!width) return;
    observeResize(box, drawScatter);
    const c = state.analysis.complexity;
    const high = (c.thresholds && c.thresholds.high) || 10;
    const files = (c.files || []).filter((r) => r.loc > 0 && r.functions > 0);
    if (!files.length) { box.innerHTML = `<p class="muted small">${esc(t('cx.nofn'))}</p>`; return; }
    const H = width < 520 ? 250 : 300;
    const pad = { l: 44, r: 16, t: 14, b: 40 };
    const pw = width - pad.l - pad.r, ph = H - pad.t - pad.b;
    const maxLoc = Math.max(2, ...files.map((f) => f.loc));
    const minLoc = Math.max(1, Math.min(...files.map((f) => f.loc)));
    const lx0 = Math.log10(minLoc) - 0.08;
    const lx1 = Math.log10(maxLoc) + 0.08;
    const ys = niceScale(Math.max(high + 1, ...files.map((f) => f.complexity_max)), 4);
    const yMax = ys.max;
    const X = (loc) => pad.l + ((Math.log10(Math.max(1, loc)) - lx0) / (lx1 - lx0)) * pw;
    const Y = (v) => pad.t + ph - (v / yMax) * ph;
    let g = '';
    for (let v = 0; v <= yMax + 1e-9; v += ys.step) g += `<line x1="${pad.l}" x2="${pad.l + pw}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" style="stroke:var(--grid)"/><text x="${pad.l - 8}" y="${Y(v).toFixed(1)}" text-anchor="end" dominant-baseline="middle" class="viz-axis">${fmtInt(v)}</text>`;
    const xt = [];
    for (let e = Math.floor(lx0); e <= Math.ceil(lx1); e++) for (const m of [1, 2, 5]) { const v = m * Math.pow(10, e); if (v >= 1 && Math.log10(v) >= lx0 && Math.log10(v) <= lx1) xt.push(v); }
    let xticks = xt.length > 8 ? xt.filter((v) => /^1/.test(String(v))) : xt;
    if (xticks.length < 3) {
      const extra = [minLoc, maxLoc].concat(xticks).sort((m, n) => m - n);
      xticks = extra.filter((v, i) => i === 0 || X(v) - X(extra[i - 1]) > 34);
    }
    for (const v of xticks) {
      g += `<line x1="${X(v).toFixed(1)}" x2="${X(v).toFixed(1)}" y1="${pad.t}" y2="${pad.t + ph}" style="stroke:var(--grid)"/><text x="${X(v).toFixed(1)}" y="${pad.t + ph + 16}" text-anchor="middle" class="viz-axis">${fmtInt(v)}</text>`;
    }
    g += `<line x1="${pad.l}" x2="${pad.l + pw}" y1="${pad.t + ph}" y2="${pad.t + ph}" style="stroke:var(--axis)"/>`;
    g += `<line x1="${pad.l}" x2="${pad.l + pw}" y1="${Y(high).toFixed(1)}" y2="${Y(high).toFixed(1)}" style="stroke:var(--serious);stroke-opacity:0.65"/><text x="${pad.l + 6}" y="${(Y(high) - 6).toFixed(1)}" text-anchor="start" class="viz-axis">${esc(t('cx.threshold', { t: high }))}</text>`;
    g += `<text x="${pad.l + pw / 2}" y="${H - 4}" text-anchor="middle" class="viz-axis-title">${esc(t('cx.x'))}</text>`;
    g += `<text transform="translate(12 ${pad.t + ph / 2}) rotate(-90)" text-anchor="middle" class="viz-axis-title">${esc(t('cx.y'))}</text>`;
    const pts = files.map((f) => ({ f, x: X(f.loc), y: Y(f.complexity_max), r: clamp(4.5 + Math.sqrt(f.functions) * 1.5, 5, 12), hot: f.complexity_max > high }));
    pts.sort((p, q) => q.r - p.r);
    const focusable = pts.length <= 220;
    let dots = '';
    pts.forEach((p, i) => {
      dots += `<circle data-i="${i}" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${p.r.toFixed(1)}" ${focusable ? 'tabindex="0" ' : ''}style="fill:var(--${p.hot ? 'serious' : 's1'});fill-opacity:0.85;stroke:var(--surface);stroke-width:2;cursor:pointer"/>`;
    });
    const top = pts.slice().sort((p, q) => q.f.complexity_max - p.f.complexity_max)[0];
    let label = '';
    if (top && top.f.complexity_max > 0) {
      const name = esc(short(top.f.path.split('/').pop(), 26));
      const right = top.x + top.r + 8 + name.length * 6.5 < pad.l + pw;
      label = `<text x="${(right ? top.x + top.r + 6 : top.x - top.r - 6).toFixed(1)}" y="${(top.y + 4).toFixed(1)}" text-anchor="${right ? 'start' : 'end'}" class="viz-label">${name}</text>`;
    }
    box.innerHTML = `<svg viewBox="0 0 ${width} ${H}" height="${H}" role="img" aria-label="${esc(t('cx.scatter'))}">${g}<g class="dots">${dots}</g><circle class="sc-ring" r="0" style="fill:none;stroke:var(--ink);stroke-width:2;pointer-events:none"/>${label}<rect class="sc-hit" x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" style="fill:transparent"/></svg>`;
    const svg = $('svg', box);
    const ring = $('.sc-ring', svg);
    const hit = $('.sc-hit', svg);
    let current = null;
    const tipFor = (p) => tipHtml(p.f.path, [`${t('cx.tip.loc')}\t${fmtInt(p.f.loc)}`, `${t('cx.tip.max')}\t${fmtInt(p.f.complexity_max)}`, `${t('cx.tip.fn')}\t${fmtInt(p.f.functions)}`, p.f.maintainability_index !== null && p.f.maintainability_index !== undefined ? `${t('cx.tip.mi')}\t${fmtNum(p.f.maintainability_index, 1)}` : ''].filter(Boolean).join('\n'));
    const nearest = (ev) => {
      const r = svg.getBoundingClientRect();
      const sx = (ev.clientX - r.left) * (width / r.width), sy = (ev.clientY - r.top) * (H / r.height);
      let best = null, bd = 24 * 24;
      for (const p of pts) { const d = (p.x - sx) ** 2 + (p.y - sy) ** 2; if (d < bd) { bd = d; best = p; } }
      return best;
    };
    const mark = (p, ev) => {
      current = p;
      if (!p) { ring.setAttribute('r', '0'); hideTip(); hit.style.cursor = 'default'; return; }
      ring.setAttribute('cx', p.x.toFixed(1)); ring.setAttribute('cy', p.y.toFixed(1)); ring.setAttribute('r', (p.r + 3).toFixed(1));
      hit.style.cursor = 'pointer';
      showTip(tipFor(p), ev.clientX, ev.clientY);
    };
    hit.addEventListener('pointermove', (ev) => mark(nearest(ev), ev));
    hit.addEventListener('pointerleave', () => mark(null));
    hit.addEventListener('click', (ev) => { const p = nearest(ev) || current; if (p) { showTab('explorer'); openFile(p.f.path); } });
    $$('circle[data-i]', svg).forEach((el) => {
      el.addEventListener('focus', () => { const p = pts[Number(el.dataset.i)]; const r = el.getBoundingClientRect(); mark(p, { clientX: r.right, clientY: r.bottom }); });
      el.addEventListener('blur', () => mark(null));
      el.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { showTab('explorer'); openFile(pts[Number(el.dataset.i)].f.path); } });
    });
  }

  // --------------------------------------------------------------- impact //
  function renderImpactControls() {
    const a = state.analysis;
    const select = $('#impactFileSelect');
    const nodes = (a.dependencies.file_graph.nodes || []).filter((n) => !n.is_test).sort((x, y) => x.id.localeCompare(y.id));
    select.innerHTML = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.id)}</option>`).join('') || `<option value="">${esc(t('im.nofiles'))}</option>`;
    renderImpactSelected();
    if (!state.impact.result) $('#impactResult').classList.add('hidden');
  }
  function renderImpactSelected() {
    $('#impactSelected').innerHTML = state.impact.selected.map((p) => `<span class="chip">${esc(p)}<button data-remove="${esc(p)}" aria-label="${esc(t('common.remove'))}">${iconEl('close')}</button></span>`).join('');
    $$('#impactSelected [data-remove]').forEach((b) => b.addEventListener('click', () => {
      state.impact.selected = state.impact.selected.filter((x) => x !== b.dataset.remove);
      renderImpactSelected();
    }));
  }
  async function runImpact() {
    if (!state.projectId || !state.analysis) return;
    if (!state.impact.selected.length) { toast(t('toast.addFile'), true); return; }
    try {
      const result = await api('POST', `/api/projects/${state.projectId}/impact`, { files: state.impact.selected, max_depth: 5 });
      state.impact.result = result;
      renderImpactResult(result);
    } catch (err) { toast(err.message, true); }
  }
  function renderImpactResult(result) {
    $('#impactResult').classList.remove('hidden');
    const s = result.summary || {};
    const risk = String(s.risk || 'none');
    const riskFlag = risk === 'high' ? ['crit', t('risk.high')] : risk === 'medium' ? ['warn', t('risk.medium')] : risk === 'low' ? ['good', t('risk.low')] : ['good', t('risk.none')];
    $('#impactCards').innerHTML = kpis([
      { label: t('im.k.changed'), value: fmtInt(s.changed_count), sub: t('im.k.changed.sub') },
      { label: t('im.k.impacted'), value: fmtInt(s.impacted_count), sub: t('im.k.impacted.sub') },
      { label: t('im.k.direct'), value: fmtInt(s.direct_count), sub: t('im.k.direct.sub') },
      { label: t('im.k.trans'), value: fmtInt(s.transitive_count), sub: t('im.k.trans.sub') },
      { label: t('im.k.sub'), value: `${fmtInt(s.subclass_affected)} / ${fmtInt(s.caller_affected)}`, sub: t('im.k.sub.sub') },
      { label: t('im.k.risk'), value: riskFlag[1], sub: t('im.k.risk.sub', { n: (s.affected_modules || []).length }), flag: riskFlag, text: true },
    ]);
    $('#impactTable').innerHTML = table([{ label: t('th.component') }, { label: t('th.depth'), num: true }, { label: t('th.signals') }, { label: t('th.conf'), num: true }, { label: t('th.explanation') }],
      result.impacted.map((i) => [`<button class="link mono" data-open="${esc(i.path)}">${esc(i.path)}</button>`, fmtInt(i.depth), i.kinds.map((k) => `<span class="tag">${esc(k)}</span>`).join(''), fmtNum(i.confidence, 2), `<div>${esc(tx(i.explanation))}</div>${i.symbols && i.symbols.length ? `<div class="td-sub">${i.symbols.map((x) => esc(x)).join(', ')}</div>` : ''}`]),
      { empty: t('im.none') });
    $$('#impactTable [data-open]').forEach((b) => b.addEventListener('click', () => { showTab('explorer'); openFile(b.dataset.open); }));
    $('#impactNotes').innerHTML = notesHtml(result.notes) + (result.unknown_changed && result.unknown_changed.length ? `<li>${esc(t('im.unmatched', { p: result.unknown_changed.join(', ') }))}</li>` : '');
    const changed = new Set(result.changed || []);
    const depth = new Map((result.impacted || []).map((i) => [i.path, i.depth]));
    const nodes = (result.nodes || []).map((n) => Object.assign({}, n, { in_cycle: false, _changed: changed.has(n.id), _depth: changed.has(n.id) ? 0 : (depth.get(n.id) || 1) }));
    if (!impactView) {
      impactView = new GraphView($('#impactCanvas'), {
        cycleRings: false,
        colorFor: (n, P) => (n._changed ? P.gold : P.s1),
        alphaFor: (n) => (n._changed || n._depth <= 1 ? 1 : 0.5),
        onSelect: (node) => { if (node) { showTab('explorer'); openFile(node.file || node.id); } },
        onHover: (node, ev) => {
          if (!node || !ev) { hideTip(); return; }
          showTip(tipHtml(node.label || node.id, [node._changed ? t('im.changed') : `${t('th.depth')}\t${node._depth}`, `${t('d.fan')}\t${node.fan_in} / ${node.fan_out}`].join('\n')), ev.clientX, ev.clientY);
        },
      });
      impactView.labelMode = 'on';
    }
    impactView.setData(nodes, result.edges || []);
    requestAnimationFrame(() => { impactView.resize(); impactView.fit(false); });
    $('#impactLegend').innerHTML = legendHtml([[t('im.changed'), 'var(--gold)'], [t('im.direct'), 'var(--s1)'], [t('im.transitive'), 'color-mix(in srgb, var(--s1) 50%, var(--surface))']]);
  }
  function bindImpactControls() {
    $('#impactAddBtn').addEventListener('click', () => {
      const value = $('#impactFileSelect').value;
      if (value && !state.impact.selected.includes(value)) { state.impact.selected.push(value); renderImpactSelected(); }
    });
    $('#impactRunBtn').addEventListener('click', () => {
      const value = $('#impactFileSelect').value;
      if (!state.impact.selected.length && value) { state.impact.selected.push(value); renderImpactSelected(); }
      runImpact();
    });
  }

  // ------------------------------------------------------------------ git //
  function renderGit() {
    const git = state.analysis.git_info;
    const na = $('#gitUnavailable');
    const body = $('#gitBody');
    if (!git || !git.available) {
      na.classList.remove('hidden');
      body.classList.add('hidden');
      na.innerHTML = `<header class="card-head"><h3>${esc(t('git.na.title'))}</h3></header><p class="muted">${esc(tx((git && git.reason) || t('git.na.default')))}</p><p class="foot-note">${esc(t('git.na.hint'))}</p>`;
      return;
    }
    na.classList.add('hidden');
    body.classList.remove('hidden');
    const series = git.series || [];
    const latest = series[series.length - 1] || { source_files: 0, loc: 0, edges: 0, cycles: 0, modules: 0 };
    const flags = git.flags || [];
    const suspicious = flags.filter((f) => f.severity === 'suspicious').length;
    const warnings = flags.filter((f) => f.severity === 'warning').length;
    $('#gitCards').innerHTML = kpis([
      { label: t('git.k.branch'), value: `${git.branch || NA} @ ${(git.head || '').slice(0, 7)}`, sub: t('git.k.branch.sub'), text: true },
      { label: t('git.k.commits'), value: fmtInt(git.analyzed_commits), sub: t('git.k.commits.sub') },
      { label: t('git.k.snap'), value: fmtInt(series.length), sub: t('git.k.snap.sub') },
      { label: t('git.k.files'), value: fmtInt(latest.source_files), sub: t('git.k.files.sub', { loc: fmtInt(latest.loc), m: fmtInt(latest.modules) }) },
      { label: t('git.k.edges'), value: fmtInt(latest.edges), sub: t('git.k.edges.sub') },
      { label: t('git.k.cycles'), value: fmtInt(latest.cycles), sub: t('git.k.cycles.sub'), flag: latest.cycles > 0 ? ['crit', t('flag.attention')] : ['good', t('flag.none')] },
      { label: t('git.k.flags'), value: `${fmtInt(suspicious)} / ${fmtInt(warnings)}`, sub: t('git.k.flags.sub'), flag: suspicious ? ['crit', t('flag.attention')] : warnings ? ['warn', t('flag.review')] : ['good', t('flag.none')] },
    ]);
    $('#gitFlags').innerHTML = table([{ label: t('th.severity') }, { label: t('th.code') }, { label: t('th.commit') }, { label: t('th.message') }],
      flags.map((f) => [`<span class="tag ${esc(f.severity)}">${esc(t(`sev.${f.severity}`))}</span>`, `<span class="mono">${esc(f.code)}</span>`, `<span class="mono">${esc(f.commit || '')}</span>`, esc(tx(f.message))]),
      { empty: t('git.noflags') });
    const sign = (v) => `${v >= 0 ? '+' : ''}${fmtInt(v)}`;
    $('#gitCommits').innerHTML = table([{ label: t('th.commit') }, { label: t('th.date') }, { label: t('th.author') }, { label: t('th.message') }, { label: t('th.files'), num: true }, { label: t('th.churn'), num: true }, { label: t('th.srcchanges') }, { label: t('th.snapshot') }],
      git.commits.map((c) => {
        const bits = [];
        if (c.source_files_added.length) bits.push(`<span class="tag ok" title="${esc(c.source_files_added.join('\n'))}">${esc(t('git.added', { n: c.source_files_added.length }))}</span>`);
        if (c.source_files_modified.length) bits.push(`<span class="tag" title="${esc(c.source_files_modified.join('\n'))}">${esc(t('git.modified', { n: c.source_files_modified.length }))}</span>`);
        if (c.source_files_deleted.length) bits.push(`<span class="tag likely" title="${esc(c.source_files_deleted.join('\n'))}">${esc(t('git.deleted', { n: c.source_files_deleted.length }))}</span>`);
        if (c.modules_added.length) bits.push(`<span class="tag ok">${esc(t('git.modsAdded', { m: c.modules_added.join(', ') }))}</span>`);
        if (c.modules_deleted.length) bits.push(`<span class="tag likely">${esc(t('git.modsDeleted', { m: c.modules_deleted.join(', ') }))}</span>`);
        const md = c.metric_deltas || {};
        const snap = c.metrics
          ? `${esc(t('git.snapline', { f: fmtInt(c.metrics.source_files), loc: fmtInt(c.metrics.loc), e: fmtInt(c.metrics.edges), c: fmtInt(c.metrics.cycles) }))}${Object.keys(md).length ? `<div class="td-sub">${esc(t('git.delta', { f: sign(md.source_files || 0), loc: sign(md.loc || 0), e: sign(md.edges || 0), c: sign(md.cycles || 0) }))}</div>` : ''}`
          : `<span class="muted small">${esc(t('git.notProfiled'))}</span>`;
        const fl = (c.structural_flags || []).map((f) => `<span class="tag ${esc(f.severity)}">${esc(f.code)}</span>`).join('');
        return [`<span class="mono">${esc(c.short_hash)}</span>`, `<span class="small">${esc(fmtDate(c.date))}</span>`, esc(c.author), `<div>${esc((c.message || '').split('\n')[0].slice(0, 140))}</div>${fl ? `<div style="margin-top:4px">${fl}</div>` : ''}`, fmtInt(c.files_changed), `+${fmtInt(c.insertions)} / -${fmtInt(c.deletions)}`, bits.join(' ') || `<span class="muted small">${NA}</span>`, `<span class="small">${snap}</span>`];
      }), { maxHeight: 620 });
    $('#gitNotes').innerHTML = notesHtml(git.notes);
    drawGitCharts();
  }

  // Small multiples: one measure per chart, one shared x axis, synced crosshair. Never a dual axis.
  function drawGitCharts() {
    const box = $('#gitCharts');
    const git = state.analysis && state.analysis.git_info;
    if (!box || !git || !git.available) return;
    const width = Math.round(box.clientWidth);
    if (!width) return;
    observeResize(box, drawGitCharts);
    const series = git.series || [];
    if (!series.length) { box.innerHTML = `<p class="muted small">${esc(t('git.nosnap'))}</p>`; return; }
    const defs = [
      { key: 'loc', label: t('git.s.loc'), color: 'var(--s1)' },
      { key: 'edges', label: t('git.s.edges'), color: 'var(--s7)' },
      { key: 'cycles', label: t('git.s.cycles'), color: 'var(--s2)' },
    ];
    const pad = { l: 46, r: 14 };
    const pw = width - pad.l - pad.r;
    const n = series.length;
    const X = (i) => pad.l + (n === 1 ? pw / 2 : (pw * i) / (n - 1));
    const markers = n <= 40;
    const html = defs.map((d, idx) => {
      const last = idx === defs.length - 1;
      const H = last ? 118 : 92;
      const top = 10, ph = 70;
      const vals = series.map((p) => Number(p[d.key]) || 0);
      const max = niceMax(Math.max(1, ...vals));
      const Y = (v) => top + ph - (v / max) * ph;
      const path = vals.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join('');
      const area = `${path}L${X(n - 1).toFixed(1)},${top + ph}L${X(0).toFixed(1)},${top + ph}Z`;
      let axis = `<line x1="${pad.l}" x2="${pad.l + pw}" y1="${top}" y2="${top}" style="stroke:var(--grid)"/><line x1="${pad.l}" x2="${pad.l + pw}" y1="${top + ph}" y2="${top + ph}" style="stroke:var(--axis)"/>`;
      axis += `<text x="${pad.l - 8}" y="${top}" text-anchor="end" dominant-baseline="middle" class="viz-axis">${fmtInt(max)}</text><text x="${pad.l - 8}" y="${top + ph}" text-anchor="end" dominant-baseline="middle" class="viz-axis">0</text>`;
      if (last) {
        const step = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(pw / 90))));
        series.forEach((p, i) => { if (i % step === 0 || i === n - 1) axis += `<text x="${X(i).toFixed(1)}" y="${top + ph + 18}" text-anchor="middle" class="viz-axis">${esc(p.short_hash || String(p.commit || '').slice(0, 7))}</text>`; });
      }
      const dots = markers ? vals.map((v, i) => `<circle cx="${X(i).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="3.2" style="fill:${d.color};stroke:var(--surface);stroke-width:1.5"/>`).join('') : '';
      return `<div class="mult-head"><span>${esc(d.label)}</span><b>${esc(t('git.latest', { v: fmtInt(vals[n - 1]) }))}</b></div>
        <svg viewBox="0 0 ${width} ${H}" height="${H}" data-key="${d.key}" role="img" aria-label="${esc(d.label)}">${axis}
        <path d="${area}" style="fill:${d.color};fill-opacity:0.08;stroke:none"/>
        <path d="${path}" style="fill:none;stroke:${d.color};stroke-width:2;stroke-linejoin:round;stroke-linecap:round"/>${dots}
        <line class="xh" x1="0" x2="0" y1="${top}" y2="${top + ph}" style="stroke:var(--ink-3);stroke-width:1;opacity:0"/>
        <circle class="xh-dot" r="4.5" style="fill:${d.color};stroke:var(--surface);stroke-width:2;opacity:0"/>
        <rect class="xh-hit" x="${pad.l - 6}" y="0" width="${pw + 12}" height="${H}" style="fill:transparent"/></svg>`;
    }).join('');
    box.innerHTML = html;
    const svgs = $$('svg', box);
    const update = (i, ev) => {
      svgs.forEach((svg, k) => {
        const d = defs[k];
        const vals = series.map((p) => Number(p[d.key]) || 0);
        const max = niceMax(Math.max(1, ...vals));
        const y = 10 + 70 - (vals[i] / max) * 70;
        const line = $('.xh', svg), dot = $('.xh-dot', svg);
        line.setAttribute('x1', X(i)); line.setAttribute('x2', X(i)); line.style.opacity = '1';
        dot.setAttribute('cx', X(i)); dot.setAttribute('cy', y); dot.style.opacity = '1';
      });
      const p = series[i];
      showTip(tipHtml(`${p.short_hash || ''} ${fmtDay(p.date)}`.trim(), [...defs.map((d) => `${d.label}\t${fmtInt(p[d.key])}`), `${t('git.s.files')}\t${fmtInt(p.source_files)}`, `${t('git.s.modules')}\t${fmtInt(p.modules)}`].join('\n')), ev.clientX, ev.clientY);
    };
    const clear = () => { svgs.forEach((svg) => { $('.xh', svg).style.opacity = '0'; $('.xh-dot', svg).style.opacity = '0'; }); hideTip(); };
    svgs.forEach((svg) => {
      const hit = $('.xh-hit', svg);
      hit.addEventListener('pointermove', (ev) => {
        const r = svg.getBoundingClientRect();
        const x = (ev.clientX - r.left) * (width / r.width);
        const i = n === 1 ? 0 : clamp(Math.round(((x - pad.l) / pw) * (n - 1)), 0, n - 1);
        update(i, ev);
      });
      hit.addEventListener('pointerleave', clear);
    });
  }

  // ----------------------------------------------------------------- docs //
  const DOC_FORMATS = {
    analysis: { md: 'markdown', html: 'html' },
    docs: { md: 'docs-markdown', html: 'docs-html' },
    architecture: { md: 'architecture-markdown', html: null },
  };
  function mdInline(s) {
    const codes = [];
    let x = String(s).replace(/`([^`]+)`/g, (m, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
    x = esc(x);
    x = x.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    x = x.replace(/(^|[\s(])_([^_]+)_(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>');
    x = x.replace(/(^|[\s(])\*([^*\s][^*]*)\*(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>');
    x = x.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, txt, href) => (/^(#|\/)/.test(href) ? `<a href="${href}">${txt}</a>` : txt));
    return x.replace(/\u0000(\d+)\u0000/g, (m, i) => `<code>${esc(codes[Number(i)])}</code>`);
  }
  function mdToHtml(md) {
    const lines = String(md || '').replace(/\r\n?/g, '\n').split('\n');
    const out = [];
    let i = 0;
    const isTableSep = (l) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
    const cells = (l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
    while (i < lines.length) {
      const line = lines[i];
      if (/^\s*```/.test(line)) {
        const buf = [];
        i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) { buf.push(lines[i]); i++; }
        i++;
        out.push(`<pre><code>${esc(buf.join('\n'))}</code></pre>`);
        continue;
      }
      const hm = /^(#{1,4})\s+(.*)$/.exec(line);
      if (hm) { out.push(`<h${hm[1].length}>${mdInline(hm[2])}</h${hm[1].length}>`); i++; continue; }
      if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { out.push('<hr>'); i++; continue; }
      if (/^\s*\|/.test(line) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        const head = cells(line);
        i += 2;
        const body = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) { body.push(cells(lines[i])); i++; }
        out.push(`<table><thead><tr>${head.map((c) => `<th>${mdInline(c)}</th>`).join('')}</tr></thead><tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${mdInline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`);
        continue;
      }
      if (/^\s*>\s?/.test(line)) {
        const buf = [];
        while (i < lines.length && /^\s*>\s?/.test(lines[i])) { buf.push(lines[i].replace(/^\s*>\s?/, '')); i++; }
        out.push(`<blockquote><p>${mdInline(buf.join(' '))}</p></blockquote>`);
        continue;
      }
      if (/^\s*([-*+]|\d+\.)\s+/.test(line)) {
        const ordered = /^\s*\d+\./.test(line);
        const items = [];
        while (i < lines.length && /^\s*([-*+]|\d+\.)\s+/.test(lines[i])) {
          const indent = /^\s*/.exec(lines[i])[0].length;
          const text = lines[i].replace(/^\s*([-*+]|\d+\.)\s+/, '');
          if (indent >= 2 && items.length) items[items.length - 1].kids.push(text); else items.push({ text, kids: [] });
          i++;
        }
        const tag = ordered ? 'ol' : 'ul';
        out.push(`<${tag}>${items.map((it) => `<li>${mdInline(it.text)}${it.kids.length ? `<ul>${it.kids.map((k) => `<li>${mdInline(k)}</li>`).join('')}</ul>` : ''}</li>`).join('')}</${tag}>`);
        continue;
      }
      if (!line.trim()) { i++; continue; }
      const buf = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\s*```|\s*([-*+]|\d+\.)\s+|\s*\||\s*>)/.test(lines[i])) { buf.push(lines[i].trim()); i++; }
      if (buf.length) out.push(`<p>${mdInline(buf.join(' '))}</p>`); else i++;
    }
    return out.join('\n');
  }
  function showDocText(text) {
    $('#docPreview').textContent = text;
    $('#docRendered').innerHTML = mdToHtml(text);
  }
  async function loadDoc(force = false) {
    if (!state.projectId || !state.analysis) { $('#docPreview').textContent = t('doc.empty'); $('#docRendered').innerHTML = `<p class="muted">${esc(t('doc.empty'))}</p>`; return; }
    const kind = state.docs.kind;
    const entry = DOC_FORMATS[kind] || DOC_FORMATS.analysis;
    const key = `${state.projectId}:${state.analysis.analysis_id}:${kind}`;
    const base = `/api/projects/${state.projectId}/export`;
    const mdLink = $('#docMdLink');
    const htmlLink = $('#docHtmlLink');
    mdLink.href = `${base}?format=${entry.md}`;
    mdLink.setAttribute('download', `${entry.md}.md`);
    if (entry.html) { htmlLink.href = `${base}?format=${entry.html}`; htmlLink.classList.remove('hidden'); } else htmlLink.classList.add('hidden');
    if (!force && state.docs.cache[key]) { showDocText(state.docs.cache[key]); return; }
    $('#docRendered').innerHTML = `<p class="muted">${esc(t('doc.generating'))}</p>`;
    try {
      const text = await api('GET', `${base}?format=${entry.md}`);
      state.docs.cache[key] = text;
      if (state.docs.kind === kind) showDocText(text);
    } catch (err) { showDocText(t('doc.fail', { m: err.message })); }
  }
  function bindDocs() {
    $('#docSegment').addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-doc]');
      if (!btn || state.docs.kind === btn.dataset.doc) return;
      state.docs.kind = btn.dataset.doc;
      $$('#docSegment button').forEach((b) => b.classList.toggle('active', b === btn));
      if (state.analysis) loadDoc();
    });
    $('#docMode').addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-mode]');
      if (!btn) return;
      state.docs.mode = btn.dataset.mode;
      $$('#docMode button').forEach((b) => b.classList.toggle('active', b === btn));
      $('#docRendered').classList.toggle('hidden', state.docs.mode !== 'rendered');
      $('#docPreview').classList.toggle('hidden', state.docs.mode === 'rendered');
    });
    $('#docCopyBtn').addEventListener('click', async () => {
      const text = $('#docPreview').textContent || '';
      try { await navigator.clipboard.writeText(text); toast(t('toast.copied')); } catch (err) { toast(t('toast.clipBlocked'), true); }
    });
  }

  // ------------------------------------------------------------- settings //
  const WEIGHT_KEYS = ['coupling', 'cohesion', 'circular', 'complexity', 'modularity', 'maintainability', 'documentation'];
  function setSettingsStatus(message, isError) {
    const el = $('#settingsStatus');
    el.textContent = message;
    el.className = `status-text ${isError ? 'err' : 'ok'}`;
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
    const w = s.health_weights || {};
    $('#weightGrid').innerHTML = WEIGHT_KEYS.map((k) => `<label class="field"><span>${esc(t(`w.${k}`))}</span><input type="number" min="0" max="1" step="0.05" data-weight="${k}" value="${esc(w[k] ?? 0)}"></label>`).join('');
  }
  async function refreshCacheInfo() {
    try { const cache = await api('GET', '/api/cache'); $('#cacheInfo').textContent = t('set.cache', { n: fmtInt(cache.entries) }); } catch (err) { /* ignore */ }
  }
  async function loadSettings() {
    try {
      state.settings = await api('GET', '/api/settings');
      fillSettings(state.settings);
      refreshCacheInfo();
    } catch (err) { setSettingsStatus(err.message, true); }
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
        setSettingsStatus(t('set.saved'), false);
      } catch (err) { setSettingsStatus(err.message, true); }
    });
    $('#settingsResetBtn').addEventListener('click', async () => {
      try {
        const saved = await api('POST', '/api/settings/reset');
        state.settings = saved;
        fillSettings(saved);
        setSettingsStatus(t('set.restored'), false);
      } catch (err) { setSettingsStatus(err.message, true); }
    });
    $('#clearCacheBtn').addEventListener('click', async () => {
      try {
        const result = await api('POST', '/api/cache/clear');
        toast(t('toast.cacheCleared', { n: fmtInt(result.cleared) }));
        refreshCacheInfo();
      } catch (err) { toast(err.message, true); }
    });
  }
  function renderVersion() {
    const h = state.health;
    if (!h) return;
    $('#versionLabel').textContent = `v${h.version}`;
    $('#aboutVersion').textContent = t('about.version', { v: h.version });
    $('#dataDirLabel').textContent = h.data_dir ? t('about.data', { d: h.data_dir }) : '';
    $('#demoBtn').classList.toggle('hidden', !demoPath());
  }

  // ----------------------------------------------------------------- boot //
  async function init() {
    paintIcons();
    applyStaticI18n();
    bindTooltips();
    bindNav();
    bindPrefs();
    bindTopbar();
    bindExplorer();
    bindGraphControls();
    bindDeadControls();
    bindComplexityControls();
    bindImpactControls();
    bindDocs();
    bindSettings();
    try {
      state.health = await api('GET', '/api/health');
      renderVersion();
    } catch (err) { toast(err.message, true); }
    loadSettings();
    try { await refreshProjects(); } catch (err) { toast(err.message, true); }
    const params = new URLSearchParams(location.hash.replace(/^#/, ''));
    let stored = null;
    let storedTab = null;
    try { stored = Number(localStorage.getItem('ca_project')) || null; storedTab = localStorage.getItem('ca_tab'); } catch (err) { /* ignore */ }
    const wanted = Number(params.get('project')) || stored;
    showTab(params.get('tab') || storedTab || 'overview', false);
    const target = state.projects.find((p) => p.id === wanted) || state.projects.find((p) => p.latest_analysis) || state.projects[0];
    if (target) await selectProject(target.id); else showEmpty();
    if (state.tab !== 'overview') showTab(state.tab, false);
    window.addEventListener('hashchange', async () => {
      const p = new URLSearchParams(location.hash.replace(/^#/, ''));
      const pid = Number(p.get('project'));
      if (pid && pid !== state.projectId && state.projects.some((x) => x.id === pid)) await selectProject(pid);
      const tab = p.get('tab');
      if (tab && tab !== state.tab) showTab(tab, false);
    });
    try {
      const jobs = await api('GET', '/api/jobs');
      const active = (jobs.jobs || []).find((j) => j.status === 'running' || j.status === 'queued');
      if (active) trackJob(active);
    } catch (err) { /* ignore */ }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
