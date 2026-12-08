/* Alam Fernandez Stock Screener — client app. Fundamentals from SEC EDGAR filings; no market prices. */
import { store } from './store.js';

const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const main = $('#main');
const S = { meta: null, cols: null, rows: [], N: 0, col: {}, num: {}, byCik: new Map(), tickers: null, shard: new Map(),
  view: null, sort: { k: 'rev', d: -1 }, filters: [], sectors: [], text: '', vis: null, preset: '', density: 'comfortable', kb: null, cameFromScreen: false };
const DEFAULT_COLS = ['rev', 'g', 'gm', 'om', 'nm', 'fcf', 'roe', 'de', 'pf'];
const PRESETS = [
  { id: 'quality', n: 'Quality compounders', f: [['roe', 15, null], ['om', 15, null], ['cagr3', 8, null], ['de', null, 1]] },
  { id: 'growth', n: 'High growth', f: [['g', 20, null], ['cagr3', 15, null]] },
  { id: 'cash', n: 'Cash machines', f: [['fm', 20, null], ['fcfconv', 0.9, null]] },
  { id: 'fortress', n: 'Fortress balance sheet', f: [['cr', 1.5, null], ['de', null, 0.5]] },
  { id: 'piotroski', n: 'Piotroski 8–9', f: [['pf', 8, null]] },
  { id: 'large', n: 'Revenue over $10B', f: [['rev', 10e9, null]] },
  { id: 'turn', n: 'Turnarounds', f: [['nig', 50, null], ['ni', 0, null], ['pf', 6, null]] },
];
const fmt = {
  usd(v) { if (v == null || isNaN(v)) return '—'; const a = Math.abs(v), s = v < 0 ? '−' : '';
    return a >= 1e12 ? `${s}$${(a / 1e12).toFixed(2)}T` : a >= 1e9 ? `${s}$${(a / 1e9).toFixed(a >= 1e11 ? 0 : 1)}B` : a >= 1e6 ? `${s}$${(a / 1e6).toFixed(0)}M` : a >= 1e3 ? `${s}$${(a / 1e3).toFixed(0)}K` : `${s}$${a.toFixed(0)}`; },
  pct: v => v == null || isNaN(v) ? '—' : `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(Math.abs(v) >= 100 ? 0 : 1)}%`,
  x: v => v == null || isNaN(v) ? '—' : `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(2)}×`,
  ps: v => v == null || isNaN(v) ? '—' : `${v < 0 ? '−' : ''}$${Math.abs(v).toFixed(2)}`,
  n: v => v == null || isNaN(v) ? '—' : String(Math.round(v)),
  b: v => v == null || isNaN(v) ? '—' : `$${Math.round(v)}B`,
  yrs: v => v == null || isNaN(v) ? '—' : `${v} yrs`,
};
const fv = (k, v) => fmt[S.meta.metrics[k]?.unit || 'n'](v);
const ZONE_NOTE = 'Altman Z-score zone, a statistical model from filed financials, not a prediction, rating or recommendation.';
const NOTICE = 'For informational purposes only. Not investment advice and not a recommendation to buy, sell or hold any security. Figures are taken from company filings on SEC EDGAR and may be delayed, incomplete or inaccurate. Alam Fernandez is not affiliated with or endorsed by the U.S. SEC. Do your own research and consult a licensed financial advisor before making investment decisions.';
const NOTICE_HEAD = NOTICE.slice(0, NOTICE.indexOf(' Figures'));
const signed = new Set(['g', 'nig', 'epsg', 'fcfg', 'cagr3', 'cagr5', 'epscagr3', 'nm', 'om', 'fm', 'em', 'roe', 'roa', 'roic']);
const tone = v => v == null || isNaN(v) || Math.abs(v) < 0.05 ? '' : v > 0 ? 'up' : 'down';
const lbl = k => S.meta.metrics[k]?.label || k;
const date = d => d ? new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : '—';
const secUrl = (cik, accn) => accn ? `https://www.sec.gov/Archives/edgar/data/${+cik}/${accn.replace(/-/g, '')}/${accn}-index.htm` : `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}`;
const logoCls = () => 'logo';
const initials = (t, n) => esc((t || n || '?').slice(0, 2).toUpperCase());
const num = s => s === '' || s == null ? null : (isFinite(+s) ? +s : null);

function toast(msg, act) {
  const el = document.createElement('div'); el.className = 'toast'; el.innerHTML = `<span>${esc(msg)}</span>`;
  if (act) { const b = document.createElement('button'); b.type = 'button'; b.textContent = act.label; b.onclick = () => { act.fn(); el.remove(); }; el.append(b); }
  $('#toasts').append(el); setTimeout(() => el.remove(), 4200);
}
const I = (d, w = 18, sw = 1.8) => `<svg viewBox="0 0 24 24" width="${w}" height="${w}" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON = {
  star: I('<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>'),
  cmp: I('<path d="M7 4v16M17 4v16M3 8h8M13 16h8"/>'),
  dl: I('<path d="M12 4v11m0 0l-4-4m4 4l4-4M5 20h14"/>', 16, 2),
  link: I('<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/>', 16, 2),
  ext: I('<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 01-1 1H5a1 1 0 01-1-1V7a1 1 0 011-1h5"/>', 14, 2),
  x: I('<path d="M6 6l12 12M18 6L6 18"/>', 14, 2.4),
  ok: I('<path d="M5 12.5l4.5 4.5L19 7.5"/>', 16, 2.6),
  cols: I('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>', 16, 2),
};

/* ---------------- data ---------------- */
async function getJSON(u) { const r = await fetch(u); if (!r.ok) throw new Error(`${u} → HTTP ${r.status}`); return r.json(); }
async function loadData() {
  const [meta, idx] = await Promise.all([getJSON('/u/meta.json'), getJSON('/u/index.json')]);
  S.meta = meta; S.cols = idx.cols; S.rows = idx.rows; S.N = idx.rows.length;
  idx.cols.forEach((c, i) => { S.col[c] = i; });
  for (const k of Object.keys(meta.metrics)) {
    const i = S.col[k], a = new Float64Array(S.N);
    for (let r = 0; r < S.N; r++) { const v = S.rows[r][i]; a[r] = v == null ? NaN : v; }
    S.num[k] = a;
  }
  S.rows.forEach((r, i) => S.byCik.set(r[0], i));
  const saved = store.get('cols'); S.vis = Array.isArray(saved) && saved.every(k => meta.metrics[k]) ? saved : DEFAULT_COLS;
}
function loadTickers() { if (!S.tickers) S.tickers = getJSON('/u/tickers.json').catch(e => { S.tickers = null; throw e; }); return S.tickers; }
function shard(cik) { if (!S.shard.has(cik)) S.shard.set(cik, getJSON(`/u/c/${cik}.json`).catch(e => { S.shard.delete(cik); throw e; })); return S.shard.get(cik); }
const R = i => ({ cik: S.rows[i][0], t: S.rows[i][1], n: S.rows[i][2], sec: S.rows[i][3], ex: S.rows[i][4], fy: S.rows[i][5], filed: S.rows[i][6] });
const val = (i, k) => { const v = S.num[k][i]; return isNaN(v) ? null : v; };

/* ---------------- filtering: typed arrays, all filers in a few ms ---------------- */
function applyFilters() {
  const t0 = performance.now(), out = [], f = S.filters.filter(x => x.min != null || x.max != null), sec = new Set(S.sectors), q = S.text.trim().toLowerCase();
  const si = S.col.sector, ti = S.col.t, ni = S.col.n;
  for (let i = 0; i < S.N; i++) {
    let ok = true;
    for (const x of f) { const v = S.num[x.k][i]; if (isNaN(v) || (x.min != null && v < x.min) || (x.max != null && v > x.max)) { ok = false; break; } }
    if (ok && sec.size && !sec.has(S.rows[i][si])) ok = false;
    if (ok && q && !(S.rows[i][ti] || '').toLowerCase().startsWith(q) && !S.rows[i][ni].toLowerCase().includes(q)) ok = false;
    if (ok) out.push(i);
  }
  const { k, d } = S.sort;
  if (k === 'name') out.sort((a, b) => d * S.rows[a][ni].localeCompare(S.rows[b][ni]));
  else { const a = S.num[k]; out.sort((x, y) => { const p = a[x], q2 = a[y]; if (isNaN(p)) return isNaN(q2) ? 0 : 1; if (isNaN(q2)) return -1; return d * (p - q2); }); }
  S.view = Uint32Array.from(out); S.ms = performance.now() - t0;
  store.setLastFilters(S.filters);
}
function rangeText(x) { return x.min != null && x.max != null ? `${fv(x.k, x.min)} – ${fv(x.k, x.max)}` : x.min != null ? `≥ ${fv(x.k, x.min)}` : `≤ ${fv(x.k, x.max)}`; }
function passReasons(i, filters) {
  return (filters || []).filter(x => S.meta.metrics[x.k] && (x.min != null || x.max != null)).map(x => {
    const v = val(i, x.k), ok = v != null && (x.min == null || v >= x.min) && (x.max == null || v <= x.max);
    return { k: x.k, ok, why: v == null ? `${lbl(x.k)} is not reported in SEC filings (screen needs ${rangeText(x)})` : `${lbl(x.k)} ${fv(x.k, v)} ${ok ? 'meets' : 'misses'} ${rangeText(x)}` };
  });
}

/* ---------------- URL state ---------------- */
function parseHash() { const h = location.hash.slice(1) || '/'; const [path, qs] = h.split('?'); return { path: path || '/', p: new URLSearchParams(qs || '') }; }
function readScreenState(p) {
  S.filters = (p.get('f') || '').split(',').filter(Boolean).map(s => { const [k, a, b] = s.split(':'); return { k, min: num(a), max: num(b) }; }).filter(x => S.meta.metrics[x.k]);
  S.sectors = (p.get('sec') || '').split(',').filter(Boolean);
  const [sk, sd] = (p.get('s') || 'rev:-1').split(':'); S.sort = { k: S.meta.metrics[sk] || sk === 'name' ? sk : 'rev', d: sd === '1' ? 1 : -1 };
  S.text = p.get('q') || ''; S.preset = PRESETS.some(x => x.id === p.get('p')) ? p.get('p') : '';
}
function screenQS() {
  const p = new URLSearchParams();
  const f = S.filters.filter(x => x.min != null || x.max != null).map(x => `${x.k}:${x.min ?? ''}:${x.max ?? ''}`).join(',');
  if (f) p.set('f', f); if (S.sectors.length) p.set('sec', S.sectors.join(','));
  if (S.sort.k !== 'rev' || S.sort.d !== -1) p.set('s', `${S.sort.k}:${S.sort.d}`);
  if (S.text) p.set('q', S.text); if (S.preset) p.set('p', S.preset);
  return p.toString();
}
function syncURL() { const qs = screenQS(); history.replaceState(null, '', '#/' + (qs ? '?' + qs : '')); }

/* ---------------- screener view ---------------- */
function med(k) { const a = []; for (const i of S.view) { const v = S.num[k][i]; if (!isNaN(v)) a.push(v); } a.sort((x, y) => x - y); const n = a.length; return n ? (n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2) : null; }
function groups() {
  const g = {}; for (const [k, v] of Object.entries(S.meta.metrics)) (g[v.group] ||= []).push(`<option value="${k}">${esc(v.label)}</option>`);
  return Object.entries(g).map(([n, o]) => `<optgroup label="${esc(n)}">${o.join('')}</optgroup>`).join('');
}
function renderScreen(p) {
  readScreenState(p);
  const m = S.meta, gen = new Date(m.generated_at), stale = Date.now() - gen > 36 * 3600e3;
  main.innerHTML = `<div class="view">
  <section class="hero" aria-labelledby="h1">
   ${(() => { const gd = gen.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }), full = `SEC data as of ${gd} · newest 10-K filed ${date(m.latest_filing)}`; return `<span class="eyebrow" title="${esc(full)}"><span class="pulse${stale ? ' stale' : ''}"></span><span class="chip-d">${esc(full)}</span><span class="chip-m">SEC data · ${esc(gd)}</span></span>`; })()}
   <h1 id="h1">Screen every US public company<span class="h1-x"> on what it actually reports.</span></h1>
   <p class="sub notice-d">${m.screenable.toLocaleString()} SEC filers with a current annual report, ${Object.keys(m.metrics).length} fundamental metrics and up to 15 years of history. Each figure links to the filing it came from. Fundamentals only; no market prices. Not investment advice.</p>
   <details class="notice-m"><summary>${m.screenable.toLocaleString()} SEC filers with a current annual report. Not investment advice.</summary><p>${Object.keys(m.metrics).length} fundamental metrics and up to 15 years of history. Each figure links to the filing it came from. Fundamentals only; no market prices.</p></details>
   <div class="kpis" id="kpis"></div>
   <p class="legal-n notice-d" id="legal-n">${esc(NOTICE)}</p>
   <details class="legal-n notice-m" id="legal-m"><summary>${esc(NOTICE_HEAD)}</summary><p>${esc(NOTICE.slice(NOTICE_HEAD.length + 1))}</p></details>
  </section>
  <div class="grid">
   <aside class="panel side" aria-label="Filters"><details class="fdet" id="fdet" open><summary class="fsum">Screens &amp; filters <span class="badge" id="fcount" hidden></span></summary>
    <h2>Screens</h2><div class="presets" id="presets"></div>
    <h2>Sector</h2><div class="presets" id="sectors"></div>
    <h2>Filters</h2><div id="flist"></div>
    <div class="f"><label class="vh" for="addf">Add a metric filter</label><select class="in" id="addf"><option value="">+ Add a metric filter…</option>${groups()}</select></div>
    <div class="side-actions"><button class="btn sm" id="save-screen" type="button">Save screen</button><button class="btn sm ghost" id="reset" type="button">Reset</button></div>
    <div id="saved"></div>
   </details></aside>
   <section class="panel res" aria-labelledby="cnt">
    <div class="res-h"><h2 class="cnt" id="cnt" aria-live="polite"></h2><label class="vh" for="tq">Filter these results by name or ticker</label>
     <input class="in tq" id="tq" type="search" placeholder="Filter these results" value="${esc(S.text)}">
     <span class="sp"></span>
     <div class="seg dens" role="group" aria-label="Row density"><button type="button" data-d="comfortable" aria-pressed="${S.density !== 'compact'}">Comfortable</button><button type="button" data-d="compact" aria-pressed="${S.density === 'compact'}">Compact</button></div>
     <button class="btn sm" id="colbtn" type="button" aria-haspopup="dialog" aria-label="Columns">${ICON.cols}<span class="lbl">Columns</span></button>
     <button class="btn sm" id="share" type="button" aria-label="Copy link">${ICON.link}<span class="lbl">Copy link</span></button>
     <button class="btn sm pri" id="csv" type="button">${ICON.dl}<span class="lbl">Export CSV</span></button></div>
    <div class="active-f" id="activef"></div>
    <div class="tw-outer" id="two"><div class="tbl-wrap vt" id="tw" tabindex="0" role="region" aria-label="Results table. Use j and k to move between rows, Enter to open."><table id="tbl"><thead id="th"></thead><tbody id="tb"></tbody></table></div></div>
    <div class="cards" id="cards" role="list" aria-label="Results"></div>
    <div id="empty" hidden></div>
   </section>
  </div>${store.waitlistOn() ? proHTML('home') : ''}</div>`;
  { const ps = $('.pro-slot'); if (ps) import('./waitlist-ui.js').then(w => w.mount(ps, store)); }
  $('#presets').innerHTML = PRESETS.map(x => `<button class="chip" type="button" data-p="${x.id}" aria-pressed="${S.preset === x.id}">${esc(x.n)}</button>`).join('');
  const secs = [...new Set(S.rows.map(r => r[S.col.sector]).filter(Boolean))].sort();
  $('#sectors').innerHTML = secs.map(s => `<button class="chip" type="button" data-s="${esc(s)}" aria-pressed="${S.sectors.includes(s)}">${esc(s)}</button>`).join('');
  $('#presets').onclick = e => { const b = e.target.closest('[data-p]'); if (!b) return; const pr = PRESETS.find(x => x.id === b.dataset.p);
    if (S.preset === pr.id) { S.preset = ''; S.filters = []; } else { S.preset = pr.id; S.filters = pr.f.map(([k, min, max]) => ({ k, min, max })); }
    $$('#presets .chip').forEach(c => c.setAttribute('aria-pressed', c.dataset.p === S.preset)); drawFilters(); refresh(); };
  $('#sectors').onclick = e => { const b = e.target.closest('[data-s]'); if (!b) return; const s = b.dataset.s; S.sectors = S.sectors.includes(s) ? S.sectors.filter(x => x !== s) : [...S.sectors, s]; b.setAttribute('aria-pressed', S.sectors.includes(s)); refresh(); };
  $('#addf').onchange = e => { const k = e.target.value; if (!k) return; if (!S.filters.find(x => x.k === k)) S.filters.push({ k, min: null, max: null }); e.target.value = ''; drawFilters(); $(`#fmin-${k}`)?.focus(); };
  $('#reset').onclick = () => { S.filters = []; S.sectors = []; S.text = ''; S.preset = ''; $('#tq').value = ''; $$('.chip').forEach(c => c.setAttribute('aria-pressed', 'false')); drawFilters(); refresh(); };
  let tqT; $('#tq').oninput = e => { clearTimeout(tqT); tqT = setTimeout(() => { S.text = e.target.value; refresh(); }, 50); };
  $('#csv').onclick = exportCSV;
  $('#share').onclick = async () => { syncURL(); try { await navigator.clipboard.writeText(location.href); toast('Link copied. It opens this exact screen.'); } catch { toast('Copy the address bar to share this screen.'); } };
  $('#colbtn').onclick = colPicker;
  $('.dens').onclick = e => { const b = e.target.closest('[data-d]'); if (!b) return; setDensity(b.dataset.d); $$('.dens button').forEach(x => x.setAttribute('aria-pressed', String(x === b))); vt.v = null; vt.draw(); };
  const tw = $('#tw'), fade = () => $('#two')?.classList.toggle('at-end', tw.scrollLeft + tw.clientWidth >= tw.scrollWidth - 2); tw.addEventListener('scroll', fade); setTimeout(fade, 50);
  $('#save-screen').onclick = saveScreen;
  if (matchMedia('(max-width:720px)').matches) $('#fdet').open = false;
  drawFilters(); drawSaved(); refresh(true);
}
const unitHint = k => ({ usd: 'USD · 5B, 250M', pct: '%', x: '×', ps: '$ / share', n: 'score', yrs: 'years' }[S.meta.metrics[k].unit]);
function parseNum(raw) {
  raw = raw.trim().replace(/[$,%×\s]/g, '').replace(/^−/, '-'); if (raw === '') return { v: null, ok: true };
  const m = /^(-?[0-9]*\.?[0-9]+)([kmbt]?)x?$/i.exec(raw); if (!m) return { ok: false };
  return { ok: true, v: parseFloat(m[1]) * ({ '': 1, k: 1e3, m: 1e6, b: 1e9, t: 1e12 }[m[2].toLowerCase()]) };
}
const showNum = (k, v) => v == null ? '' : S.meta.metrics[k].unit === 'usd' && Math.abs(v) >= 1e6 ? (Math.abs(v) >= 1e9 ? `${v / 1e9}B` : `${v / 1e6}M`) : String(v);
function drawFilters() {
  const el = $('#flist');
  el.innerHTML = S.filters.length ? S.filters.map(x => `<div class="f" data-k="${x.k}"><div class="f-h">${esc(lbl(x.k))}<span>${esc(unitHint(x.k))}<button class="icon-btn xs" type="button" data-rm="${x.k}" aria-label="Remove ${esc(lbl(x.k))} filter">${ICON.x}</button></span></div>
   <div class="rng"><label class="vh" for="fmin-${x.k}">${esc(lbl(x.k))} minimum</label><input class="in" id="fmin-${x.k}" inputmode="decimal" autocomplete="off" placeholder="Min" value="${esc(showNum(x.k, x.min))}" data-b="min">
   <label class="vh" for="fmax-${x.k}">${esc(lbl(x.k))} maximum</label><input class="in" id="fmax-${x.k}" inputmode="decimal" autocomplete="off" placeholder="Max" value="${esc(showNum(x.k, x.max))}" data-b="max"></div></div>`).join('')
    : `<p class="mut note">Pick a screen above or add any of ${Object.keys(S.meta.metrics).length} metrics. Results update as you type.</p>`;
  el.oninput = e => { const i = e.target.closest('input'); if (!i) return; const k = i.closest('[data-k]').dataset.k, r = parseNum(i.value);
    i.classList.toggle('bad', !r.ok); i.setAttribute('aria-invalid', String(!r.ok));
    if (r.ok) { S.filters.find(x => x.k === k)[i.dataset.b] = r.v; S.preset = ''; $$('#presets .chip').forEach(c => c.setAttribute('aria-pressed', 'false')); refresh(); } };
  el.onclick = e => { const b = e.target.closest('[data-rm]'); if (!b) return; S.filters = S.filters.filter(x => x.k !== b.dataset.rm); S.preset = ''; drawFilters(); refresh(); };
}
function drawActive() {
  const f = S.filters.filter(x => x.min != null || x.max != null);
  $('#activef').innerHTML = [...f.map(x => `<span class="tag">${esc(lbl(x.k))} ${esc(rangeText(x))}<button type="button" data-rm="${x.k}" aria-label="Remove ${esc(lbl(x.k))} filter">${ICON.x}</button></span>`),
    ...S.sectors.map(s => `<span class="tag">${esc(s)}<button type="button" data-rs="${esc(s)}" aria-label="Remove ${esc(s)} sector">${ICON.x}</button></span>`)].join('');
  $('#activef').onclick = e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.rm) S.filters = S.filters.filter(x => x.k !== b.dataset.rm); else S.sectors = S.sectors.filter(x => x !== b.dataset.rs);
    $$('#sectors .chip').forEach(c => c.setAttribute('aria-pressed', S.sectors.includes(c.dataset.s))); S.preset = ''; drawFilters(); refresh(); };
}
function refresh(first) {
  applyFilters(); drawActive(); if (!first) syncURL();
  const n = S.view.length;
  $('#cnt').innerHTML = `${n.toLocaleString()} companies <span>of ${S.N.toLocaleString()} · filtered in ${S.ms < 1 ? '<1' : S.ms.toFixed(0)} ms</span>`;
  $('#kpis').innerHTML = [['Matching companies', n.toLocaleString(), `of ${S.N.toLocaleString()} with a current 10-K`], ['Median revenue growth', fmt.pct(med('g')), 'latest fiscal year'], ['Median operating margin', fmt.pct(med('om')), 'latest fiscal year'], ['Median Piotroski F', fmt.n(med('pf')), 'of 9 criteria']]
    .map(([l, v, s]) => `<div class="kpi"><div class="l">${l}</div><div class="v num">${v}</div><div class="s">${s}</div></div>`).join('');
  drawHead(); vt.reset();
  const empty = $('#empty');
  empty.hidden = n > 0; $('#tw').hidden = n === 0; $('#cards').hidden = n === 0;
  if (!n) { empty.innerHTML = `<div class="empty"><div class="ill">${ICON.cols}</div><h3>No companies match every filter</h3><p>Loosen a range or remove a filter. Companies that don't report a metric are left out when you filter on it.</p><button class="btn" type="button" id="e-reset">Clear all filters</button></div>`; $('#e-reset').onclick = () => $('#reset').click(); }
}
function drawHead() {
  const aria = c => S.sort.k === c ? ` aria-sort="${S.sort.d === 1 ? 'ascending' : 'descending'}"` : '';
  const arrow = '<svg class="ar" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
  $('#th').innerHTML = `<tr><th class="l fz" scope="col"${aria('name')}><button type="button" data-sort="name">Company${arrow}</button></th><th scope="col" class="sp-h">Revenue trend</th><th class="l" scope="col">Sector</th>${S.vis.map(c => `<th scope="col"${aria(c)}><button type="button" data-sort="${c}">${esc(lbl(c))}${arrow}</button></th>`).join('')}<th scope="col"><span class="vh">Watchlist and compare</span></th></tr>`;
  $('#th').onclick = e => { const b = e.target.closest('[data-sort]'); if (!b) return; const k = b.dataset.sort; S.sort = { k, d: S.sort.k === k ? -S.sort.d : (k === 'name' ? 1 : -1) }; refresh(); $(`[data-sort="${k}"]`)?.focus(); };
}
function rowHTML(i) {
  const r = R(i), wl = store.inWatch(r.cik), cm = store.inCompare(r.cik);
  const cells = S.vis.map(k => { const v = val(i, k), c = signed.has(k) ? tone(v) : ''; return `<td class="num ${c}">${esc(fv(k, v))}</td>`; }).join('');
  return `<tr data-cik="${r.cik}"${S.kb === i ? ' class="kb" aria-selected="true"' : ''}><td class="l fz"><div class="co"><span class="${logoCls(r.t)}" aria-hidden="true">${initials(r.t, r.n)}</span><div class="co-x"><a class="co-n" href="#/c/${r.cik}">${esc(r.n)}</a><div class="co-t">${esc(r.t || 'CIK ' + +r.cik)}${r.ex ? ' · ' + esc(r.ex) : ''}</div></div></div></td><td class="spk">${spark(i)}</td>
   <td class="l mut">${esc(r.sec || '—')}</td>${cells}
   <td class="acts-c"><button class="icon-btn" type="button" data-wl="${r.cik}" aria-pressed="${wl}" aria-label="Watchlist: ${esc(r.n)}">${ICON.star}</button><button class="icon-btn cmp" type="button" data-cmp="${r.cik}" aria-pressed="${cm}" aria-label="Compare: ${esc(r.n)}">${ICON.cmp}</button></td></tr>`;
}
function spark(i) {
  const p = S.rows[i][S.col.spark]; if (!p || p.length < 2) return '<span class="mut">—</span>';
  const lo = Math.min(0, ...p), hi = Math.max(...p), y = v => (22 - (v - lo) / ((hi - lo) || 1) * 20).toFixed(1), up = p[p.length - 1] >= p[0];
  return `<svg class="spark" width="72" height="24" viewBox="0 0 72 24" role="img" aria-label="Revenue ${up ? 'up' : 'down'} over ${p.length} years"><polyline points="${p.map((v, j) => `${(j * 70 / (p.length - 1) + 1).toFixed(1)},${y(v)}`).join(' ')}" fill="none" stroke="${up ? '#00A804' : '#E04800'}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}
function setDensity(d) { S.density = d === 'compact' ? 'compact' : 'comfortable'; document.body.classList.toggle('compact', S.density === 'compact'); vt.H = S.density === 'compact' ? 42 : 58; store.set('density', S.density); }
function cardHTML(i) {
  const r = R(i), g = val(i, 'g');
  return `<div class="mcard" role="listitem" data-cik="${r.cik}"><span class="${logoCls(r.t)}" aria-hidden="true">${initials(r.t, r.n)}</span><div class="mid"><a class="co-n" href="#/c/${r.cik}">${esc(r.n)}</a><div class="co-t">${esc(r.t || 'CIK ' + +r.cik)} · ${esc(r.sec || '—')}</div></div>
   <div class="rt"><b class="num">${esc(fmt.usd(val(i, 'rev')))}</b><span class="pill num ${tone(g)}">${esc(fmt.pct(g))}</span></div>
   <button class="icon-btn" type="button" data-wl="${r.cik}" aria-pressed="${store.inWatch(r.cik)}" aria-label="Watchlist: ${esc(r.n)}">${ICON.star}</button></div>`;
}
function onListClick(e) {
  const w = e.target.closest('[data-wl]'), c = e.target.closest('[data-cmp]');
  if (w) { const on = store.toggleWatch(w.dataset.wl); w.setAttribute('aria-pressed', on); w.classList.remove('pop'); void w.offsetWidth; w.classList.add('pop'); toast(on ? 'Added to watchlist' : 'Removed from watchlist'); badges(); return; }
  if (c) { const r = store.toggleCompare(c.dataset.cmp); if (r === 'full') { toast('Compare holds up to 4 companies. Remove one first.'); return; } c.setAttribute('aria-pressed', r); badges();
    if (r && store.compare().length >= 2) toast(`${store.compare().length} companies ready to compare`, { label: 'Compare', fn: () => { location.hash = '#/compare'; } }); return; }
  if (e.target.closest('a')) return;
  const row = e.target.closest('[data-cik]'); if (row) { S.cameFromScreen = true; location.hash = `#/c/${row.dataset.cik}`; }
}
/* virtualized table and card list: only rows near the viewport are in the DOM */
const vt = {
  H: 58, CH: 70,
  reset() {
    const tw = $('#tw'); if (!tw) return; tw.scrollTop = 0; this.v = this.cv = null; this.draw(); this.drawCards();
    tw.onscroll = () => requestAnimationFrame(() => this.draw());
    window.onscroll = () => requestAnimationFrame(() => this.drawCards());
    $('#tb').onclick = onListClick; $('#cards').onclick = onListClick;
  },
  draw() {
    const tw = $('#tw'); if (!tw || tw.hidden || tw.offsetParent === null) return; const n = S.view.length, top = tw.scrollTop, h = tw.clientHeight || 640;
    const a = Math.max(0, Math.floor(top / this.H) - 10), b = Math.min(n, Math.ceil((top + h) / this.H) + 10);
    if (this.a === a && this.b === b && this.v === S.view) return; this.a = a; this.b = b; this.v = S.view;
    let html = '<tr class="pad" aria-hidden="true"><td colspan="99"></td></tr>';
    for (let j = a; j < b; j++) html += rowHTML(S.view[j]);
    html += '<tr class="pad" aria-hidden="true"><td colspan="99"></td></tr>';
    const tb = $('#tb'); tb.innerHTML = html; const pads = tb.querySelectorAll('.pad > td');
    pads[0].style.height = `${a * this.H}px`; pads[1].style.height = `${(n - b) * this.H}px`;
  },
  drawCards() {
    const el = $('#cards'); if (!el || el.hidden || el.offsetParent === null) return; const n = S.view.length;
    const off = el.getBoundingClientRect().top + scrollY, top = Math.max(0, scrollY - off), h = innerHeight;
    const a = Math.max(0, Math.floor(top / this.CH) - 6), b = Math.min(n, Math.ceil((top + h) / this.CH) + 6);
    if (this.ca === a && this.cb === b && this.cv === S.view) return; this.ca = a; this.cb = b; this.cv = S.view;
    let html = ''; for (let j = a; j < b; j++) html += cardHTML(S.view[j]);
    el.innerHTML = `<div class="pad"></div>${html}<div class="pad"></div>`; const p = el.querySelectorAll('.pad');
    p[0].style.height = `${a * this.CH}px`; p[1].style.height = `${(n - b) * this.CH}px`;
  },
};
addEventListener('resize', () => { vt.v = vt.cv = null; vt.draw(); vt.drawCards(); });
const csvCell = v => { let s = v == null ? '' : String(v); if (/^[=+\-@\t\r]/.test(s) && isNaN(+s)) s = "'" + s; return /[",\n\r]/.test(s) || s.startsWith("'") ? `"${s.replace(/"/g, '""')}"` : s; };
function exportCSV() {
  const mk = Object.keys(S.meta.metrics), cols = ['t', 'n', 'cik', 'sector', 'ex', 'fy', 'filed', ...mk];
  const lines = [['Ticker', 'Company', 'CIK', 'Sector', 'Exchange', 'Fiscal year end', '10-K filed', ...mk.map(lbl)].map(csvCell).join(',')];
  for (const i of S.view) lines.push(cols.map(c => csvCell(S.rows[i][S.col[c]])).join(','));
  lines.push('', csvCell(`Source: SEC EDGAR XBRL filings, data as of ${S.meta.generated_at}. Fundamentals as reported; not investment advice.`), csvCell(NOTICE));
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' }));
  a.download = `af-screener-${new Date().toISOString().slice(0, 10)}.csv`; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  toast(`Exported ${S.view.length.toLocaleString()} companies × ${cols.length} columns`);
}
function colPicker() {
  const d = $('#auth');
  d.innerHTML = `<form class="m-in" method="dialog"><h2 id="auth-h">Table columns</h2><p>Choose up to 12 metrics. CSV export always includes all ${Object.keys(S.meta.metrics).length}.</p>
   <div class="colgrid">${Object.entries(S.meta.metrics).map(([k, v]) => `<label class="ck"><input type="checkbox" value="${k}" ${S.vis.includes(k) ? 'checked' : ''}> ${esc(v.label)}</label>`).join('')}</div>
   <div class="err" id="aerr" role="alert"></div><div class="m-row"><button class="btn" value="cancel" type="submit">Cancel</button><button class="btn pri" id="col-ok" type="button">Apply</button></div></form>`;
  d.showModal();
  $('#col-ok').onclick = () => { const v = $$('.colgrid input:checked', d).map(x => x.value); if (!v.length || v.length > 12) { $('#aerr').textContent = 'Pick between 1 and 12 columns.'; return; } S.vis = v; store.set('cols', v); d.close(); refresh(); };
}
function saveScreen() {
  const d = $('#auth');
  d.innerHTML = `<form class="m-in" id="ssf"><h2 id="auth-h">Save this screen</h2><p>Saved to ${esc(store.workspaceName())}.</p><label for="ssn">Name</label><input class="in" id="ssn" maxlength="60" required value="${esc(PRESETS.find(x => x.id === S.preset)?.n || '')}">
   <div class="m-row"><button class="btn" type="button" id="ssc">Cancel</button><button class="btn pri" type="submit">Save</button></div></form>`;
  d.showModal(); $('#ssn').focus(); $('#ssc').onclick = () => d.close();
  $('#ssf').onsubmit = async e => { e.preventDefault(); const name = $('#ssn').value.trim(); if (!name) return; await store.saveScreen({ name, qs: screenQS() }); d.close(); drawSaved(); toast(`Saved “${name}”`); };
}
async function drawSaved() {
  const el = $('#saved'); if (!el) return; const list = await store.screens();
  el.innerHTML = list.length ? `<h2 class="saved-h">Saved screens</h2>${list.map(s => `<div class="saved-row"><a href="#/?${esc(s.qs)}">${esc(s.name)}</a><button class="icon-btn xs" type="button" data-del="${esc(s.id)}" aria-label="Delete saved screen ${esc(s.name)}">${ICON.x}</button></div>`).join('')}` : '';
  el.onclick = async e => { const b = e.target.closest('[data-del]'); if (!b) return; await store.deleteScreen(b.dataset.del); drawSaved(); toast('Saved screen deleted'); };
}


/* ---------------- Pro waitlist (feature flag: firebase-config.json waitlist:true; OFF renders nothing) ---------------- */
// Form markup, copy and submit handler live in the lazy waitlist-ui chunk; flag OFF ships and loads none of it.
function proHTML(src) { return `<div class="pro-slot" data-src="${src}"></div>`; }

/* ---------------- charts (SVG; one chart control selects a bar and opens its source filing) ---------------- */
const RC = new Map(); let rcN = 0, rcRO = null;
function rc(fn) { const id = 'rc' + (++rcN); RC.set(id, fn); return `<div class="rchart" data-rc="${id}">${fn(960)}</div>`; }
function xEvery(n, iw, minPx) { return Math.max(1, Math.ceil(n / Math.max(1, Math.floor(iw / minPx)))); }
function mountCharts(root = document) {
  rcRO ||= typeof ResizeObserver === 'function' ? new ResizeObserver(es => es.forEach(e => paintRC(e.target))) : null;
  root.querySelectorAll('.rchart[data-rc]').forEach(el => { paintRC(el); rcRO?.observe(el); });
  for (const k of RC.keys()) if (!document.querySelector(`[data-rc="${k}"]`)) RC.delete(k);
}
function paintRC(el) { const fn = RC.get(el.dataset.rc), w = Math.round(el.clientWidth); if (!fn || !w || +el.dataset.w === w) return; el.dataset.w = w; el.innerHTML = fn(Math.max(240, w)); el.querySelectorAll('.sw,.dotc').forEach(x => { x.style.background = x.dataset.c; }); const c = el.querySelector('.bc-ctl'); if (c) { wireBarCharts(); bcSelect(c, el.dataset.sel ? +el.dataset.sel : +c.dataset.n - 1); } }
function axis(lo, span, y, f, W, pad, nar) { return (nar ? [0, .5, 1] : [0, .25, .5, .75, 1]).map(t => lo + t * span).map(t => `<line class="gl" x1="${pad.l}" x2="${W - pad.r}" y1="${y(t).toFixed(1)}" y2="${y(t).toFixed(1)}"/><text class="ax" x="${pad.l - 8}" y="${(y(t) + 4).toFixed(1)}" text-anchor="end">${esc(f(t))}</text>`).join(''); }
function valueLabels(series, { y, bw, pad, f, n1, showV, lo, span, h, nar }) {
  const tw = t => t.length * 6.6 + 4, hit = (a, b) => a.l < b.r && b.l < a.r && a.t < b.b && b.t < a.b;
  const kept = (nar ? [0, .5, 1] : [0, .25, .5, .75, 1]).map(t => { const by = y(lo + t * span) + 4, w = tw(f(lo + t * span)); return { l: pad.l - 8 - w, r: pad.l - 6, t: by - 12, b: by + 3 }; });
  kept.push({ l: -1e9, r: 1e9, t: h - 20, b: 1e9 });
  const out = [];
  for (let i = n1; i >= 0; i--) { if (!showV(i) && i !== n1) continue;
    const s = series[i], cx = pad.l + i * bw + bw * .5, top = Math.min(y(s[1]), y(0)), bh = Math.max(1, Math.abs(y(s[1]) - y(0))), by = s[1] < 0 ? top + bh + 13 : top - 5, t = f(s[1]), w = tw(t);
    const r = { l: cx - w / 2, r: cx + w / 2, t: by - 12, b: by + 3 };
    if (i !== n1 && kept.some(k => hit(r, k))) continue;
    kept.push(r); out.push(`<text class="vl${i === n1 ? ' last' : ''}" x="${cx.toFixed(1)}" y="${by.toFixed(1)}" text-anchor="middle">${esc(t)}</text>`); }
  return out.join('');
}
function barChart(series, o = {}) { return rc(W => barChartW(series, o, W)); }
function barChartW(series, { cik, unit = 'usd', color = '#00A804', h = 220, label = '' } = {}, W = 960) {
  if (!series?.length) return '<div class="empty sm"><p>Not reported in SEC XBRL filings.</p></div>';
  const nar = W < 560, pad = { l: nar ? 48 : 64, r: 8, t: 22, b: 28 }, iw = W - pad.l - pad.r, ih = h - pad.t - pad.b, f = fmt[unit];
  const vals = series.map(s => s[1]), lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), span = hi - lo || 1;
  const nb = lo < 0 ? 18 : 0, ph = ih - nb, y = v => pad.t + ph - (v - lo) / span * ph, bw = iw / series.length, every = xEvery(series.length, iw, series.length > 10 && label.startsWith('Quarterly') ? 52 : 36);
  const lw = Math.max(...vals.map(v => f(v).length)) * 6.6 + 6, vstep = Math.max(1, Math.ceil(lw / bw)), n1 = series.length - 1, showV = i => series.length <= 16 && (n1 - i) % vstep === 0;
  const lab = i => `${esc(date(series[i][0]))}: ${esc(f(series[i][1]))}`;
  return `<div class="chart bchart"><div class="bc-ctl" tabindex="0" role="slider" aria-label="${esc(label)}. Use arrow keys to choose a period" aria-valuemin="1" aria-valuemax="${series.length}" aria-valuenow="${series.length}" aria-valuetext="Period ending ${lab(n1)}" data-pl="${pad.l}" data-bw="${bw.toFixed(3)}" data-vw="${W}" data-n="${series.length}">
   <svg viewBox="0 0 ${W} ${h}" aria-hidden="true">${axis(lo, span, y, f, W, pad, nar)}
   ${series.map((s, i) => { const x = pad.l + i * bw + bw * .18, top = Math.min(y(s[1]), y(0)), bh = Math.max(1, Math.abs(y(s[1]) - y(0)));
     return `<rect class="bar" data-i="${i}" data-u="${esc(secUrl(cik, s[2]))}" data-l="Period ending ${lab(i)}" data-f="${esc(s[2] ? 'Open ' + (label.startsWith('Quarterly') ? 'quarterly' : 'annual') + ' filing' : 'Open filings')}" x="${x.toFixed(1)}" y="${top.toFixed(1)}" width="${(bw * .64).toFixed(1)}" height="${bh.toFixed(1)}" rx="4" fill="${i === series.length - 1 ? (s[1] < 0 ? '#E04800' : color) : '#D9DCE1'}"/><rect class="hit" x="${(pad.l + i * bw).toFixed(1)}" y="${pad.t}" width="${bw.toFixed(1)}" height="${ih}" data-tip="Period ending ${esc(date(s[0]))}|${esc(f(s[1]))}"/>${(n1 - i) % every === 0 ? `<text class="ax" x="${(x + bw * .32).toFixed(1)}" y="${h - 6}" text-anchor="middle">${esc(series.length > 10 && unit !== 'ps' && label.startsWith('Quarterly') ? s[0].slice(2, 7) : "'" + s[0].slice(2, 4))}</text>` : ''}`; }).join('')}
   <g class="vls">${valueLabels(series, { y, bw, pad, f, n1, showV, lo, span, h, nar })}</g>
  </svg></div><div class="tip" aria-hidden="true"></div>
  <div class="bc-read"><span class="bc-v" aria-live="polite">Period ending ${lab(n1)}</span><a class="btn sm bc-open" href="${esc(secUrl(cik, series[n1][2]))}" target="_blank" rel="noopener">Open filing ${ICON.ext}</a></div></div>`;
}
/* one focusable control per bar chart: tap/drag selects a bar, arrows/Home/End move, readout + one Open filing link */
function bcSelect(ctl, i, focus) {
  const n = +ctl.dataset.n; i = Math.max(0, Math.min(n - 1, i));
  const bars = ctl.querySelectorAll('rect.bar'), b = bars[i]; if (!b) return;
  bars.forEach(x => x.classList.toggle('sel', x === b));
  const rc = ctl.closest('.rchart'); if (rc) rc.dataset.sel = i;
  ctl.setAttribute('aria-valuenow', i + 1); ctl.setAttribute('aria-valuetext', b.dataset.l);
  const rd = ctl.parentNode.querySelector('.bc-read'); rd.querySelector('.bc-v').textContent = b.dataset.l;
  const a = rd.querySelector('.bc-open'); a.href = b.dataset.u; a.firstChild.textContent = b.dataset.f + ' ';
  if (focus) ctl.focus();
}
function bcIndex(ctl, x) { const r = ctl.querySelector('svg').getBoundingClientRect(); return Math.floor(((x - r.left) / r.width * +ctl.dataset.vw - +ctl.dataset.pl) / +ctl.dataset.bw); }
function wireBarCharts() {
  if (document.__bc) return; document.__bc = true;
  document.addEventListener('pointerdown', e => { const c = e.target.closest?.('.bc-ctl'); if (!c) return; bcSelect(c, bcIndex(c, e.clientX), true); c.__drag = e.pointerId; });
  document.addEventListener('pointermove', e => { const c = e.target.closest?.('.bc-ctl'); if (c && c.__drag === e.pointerId && e.buttons) bcSelect(c, bcIndex(c, e.clientX)); });
  document.addEventListener('pointerup', e => { const c = e.target.closest?.('.bc-ctl'); if (c) c.__drag = null; });
  document.addEventListener('keydown', e => { const c = e.target.closest?.('.bc-ctl'); if (!c) return;
    const i = +c.getAttribute('aria-valuenow') - 1, n = +c.dataset.n, k = { ArrowLeft: i - 1, ArrowDown: i - 1, ArrowRight: i + 1, ArrowUp: i + 1, Home: 0, End: n - 1, PageUp: i + 3, PageDown: i - 3 }[e.key];
    if (k !== undefined) { e.preventDefault(); e.stopPropagation(); bcSelect(c, k); }
    else if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); c.parentNode.querySelector('.bc-open').click(); } }, true);
}
function lineChart(lines, o = {}) { return rc(W => lineChartW(lines, o, W)); }
function lineChartW(lines, { h = 220, label = '', unit = 'pct' } = {}, W = 960) {
  const all = lines.flatMap(l => l.pts); if (!all.length) return '<div class="empty sm"><p>Not enough reported data.</p></div>';
  const nar = W < 560, pad = { l: nar ? 48 : 64, r: 12, t: 12, b: 28 }, iw = W - pad.l - pad.r, ih = h - pad.t - pad.b, f = fmt[unit];
  const xs = [...new Set(all.map(p => p[0]))].sort(), vs = all.map(p => p[1]), lo = Math.min(0, ...vs), hi = Math.max(0, ...vs), span = hi - lo || 1;
  const X = d => pad.l + (xs.length < 2 ? iw / 2 : xs.indexOf(d) / (xs.length - 1) * iw), Y = v => pad.t + ih - (v - lo) / span * ih, every = xEvery(xs.length, iw, 36), n1 = xs.length - 1;
  return `<div class="chart"><svg viewBox="0 0 ${W} ${h}" role="img" aria-label="${esc(label)}">${axis(lo, span, Y, f, W, pad, nar)}
   ${lines.map(l => `<path class="ln" d="${l.pts.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('')}" fill="none" stroke="${l.c}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>${l.pts.map(p => `<circle cx="${X(p[0]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="4" fill="#fff" stroke="${l.c}" stroke-width="2" data-tip="${esc(l.n)} · ${esc(p[0].slice(0, 4))}|${esc(f(p[1]))}"/>`).join('')}`).join('')}
   ${xs.map((d, i) => (n1 - i) % every === 0 ? `<text class="ax" x="${X(d).toFixed(1)}" y="${h - 6}" text-anchor="middle">'${d.slice(2, 4)}</text>` : '').join('')}
  </svg><div class="tip" aria-hidden="true"></div></div><div class="legend">${lines.map(l => `<span><i class="sw" data-c="${l.c}"></i>${esc(l.n)}</span>`).join('')}</div>`;
}
function wireTips(root) {
  if (!root.__tips) {
    root.__tips = true;
    root.addEventListener('pointerover', e => { const t = e.target.closest('[data-tip]'); const ch = t?.closest('.chart'); if (!ch) return; const tip = ch.querySelector('.tip');
      const [a, b] = t.dataset.tip.split('|'); tip.innerHTML = `<b>${esc(b)}</b>${esc(a)}`; const r = t.getBoundingClientRect(), c = ch.getBoundingClientRect();
      tip.style.left = `${Math.min(Math.max(r.left - c.left + r.width / 2, 80), c.width - 80)}px`; tip.style.top = `${r.top - c.top}px`; tip.classList.add('on'); });
    root.addEventListener('pointerout', e => { const t = e.target.closest('[data-tip]'); t?.closest('.chart')?.querySelector('.tip').classList.remove('on'); });
  }
  $$('.sw', root).forEach(s => { s.style.background = s.dataset.c; });
}

/* ---------------- company page ---------------- */
const FORM_NAME = { '10-K': 'Annual report', '10-Q': 'Quarterly report', '8-K': 'Current report', 'DEF 14A': 'Proxy statement', 'S-1': 'Registration statement', '10-K/A': 'Amended annual report' };
async function renderCompany(cik) {
  cik = String(cik).padStart(10, '0');
  main.innerHTML = '<div class="view" aria-busy="true"><div class="panel dh"><div class="sk logo"></div><div class="grow"><div class="sk sk-line w40"></div><div class="sk sk-line w20"></div></div></div><div class="d-grid"><div class="panel card span2"><div class="sk sk-chart"></div></div><div class="panel card"><div class="sk sk-chart"></div></div><div class="panel card"><div class="sk sk-chart"></div></div></div></div>';
  let d;
  try { d = await shard(cik); } catch {
    const tk = (await loadTickers().catch(() => [])).find(x => x[2] === cik);
    main.innerHTML = `<div class="view"><div class="panel empty"><div class="ill">${ICON.ext}</div><h1 class="h-sm">${esc(tk ? `${tk[1]} (${tk[0]})` : `SEC filer ${+cik}`)}</h1>
     <p>${navigator.onLine ? 'This filer has no current annual report with standard US-GAAP financial data. That is common for funds, trusts, SPACs and foreign issuers reporting under IFRS. Its filings are on SEC EDGAR.' : 'You are offline and this company has not been opened on this device before. Reconnect to load it.'}</p>
     <div class="row-c"><a class="btn pri" href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}" target="_blank" rel="noopener">Open filings on SEC EDGAR ${ICON.ext}</a><a class="btn" href="#/">Back to screener</a></div></div></div>`;
    return;
  }
  document.title = `${d.n}${d.t ? ` (${d.t})` : ''} · Alam Fernandez Stock Screener`;
  const i = S.byCik.get(cik), m = d.m, wl = store.inWatch(cik), cm = store.inCompare(cik);
  const reasons = i != null ? passReasons(i, store.lastFilters()) : [];
  const pf = d.q?.piotroski || [], az = d.q?.altman || {}, peers = peerList(i, 6);
  const div = Object.fromEntries((d.s.div || []).map(x => [x[0], x])), bb = Object.fromEntries((d.s.buyb || []).map(x => [x[0], x]));
  const ret = [...new Set([...Object.keys(div), ...Object.keys(bb)])].sort().map(e => [e, (div[e]?.[1] || 0) + (bb[e]?.[1] || 0), (div[e] || bb[e])[2]]);
  const kpi = [['rev', 'Revenue'], ['g', 'Growth YoY'], ['om', 'Operating margin'], ['fcf', 'Free cash flow'], ['roe', 'Return on equity'], ['pf', 'Piotroski F']];
  main.innerHTML = `<div class="view">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="#/">Screener</a><span aria-hidden="true">/</span><span aria-current="page">${esc(d.t || 'CIK ' + +cik)}</span></nav>
  <section class="panel"><div class="dh"><span class="${logoCls(d.t)}" aria-hidden="true">${initials(d.t, d.n)}</span>
   <div><h1>${esc(d.n)}</h1><div class="meta"><span>${esc(d.t || '')}${d.ex ? ' · ' + esc(d.ex) : ''}</span><span>${esc(d.sic || d.sector || '')}</span><span>CIK ${+cik}</span><span>FY ends ${esc(date(d.fy))}</span><span>10-K filed ${esc(date(d.filed))}</span></div></div>
   <div class="acts"><button class="btn" type="button" id="d-wl" aria-pressed="${wl}">${ICON.star}<span class="wl-l">${wl ? 'On watchlist' : 'Add to watchlist'}</span><span class="wl-s" aria-hidden="true">${wl ? 'Saved' : 'Watch'}</span></button>
    <button class="btn" type="button" id="d-cmp" aria-pressed="${cm}">${ICON.cmp}<span>${cm ? 'In compare' : 'Compare'}</span></button>
    <a class="btn pri" href="${secUrl(cik, d.src?.[1])}" target="_blank" rel="noopener">Source ${esc(d.src?.[0] || '10-K')} ${ICON.ext}</a></div></div>
   <div class="d-kpis">${kpi.map(([k, l]) => { const v = m[k], c = signed.has(k) ? tone(v) : '';
     return `<div class="kpi"><div class="l">${l}</div><div class="v num ${c}">${esc(fv(k, v))}</div><div class="s">${k === 'pf' ? 'of 9 criteria' : 'FY ' + esc(d.fy.slice(0, 4))}</div></div>`; }).join('')}</div></section>
  ${reasons.length ? `<section class="panel card mt" aria-labelledby="chk-h"><div class="card-h"><h2 class="h3" id="chk-h">Against your current screen</h2><span class="pill ${reasons.every(r => r.ok) ? 'up' : 'down'}">${reasons.filter(r => r.ok).length} of ${reasons.length} pass</span></div><ul class="checks">${reasons.map(r => `<li class="${r.ok ? 'up' : 'down'}">${r.ok ? ICON.ok : ICON.x}<span>${esc(r.why)}</span></li>`).join('')}</ul></section>` : ''}
  <div class="d-grid">
   <section class="panel card span2" aria-labelledby="ch-h"><div class="card-h"><h2 class="h3" id="ch-h">Revenue</h2><div class="seg-sc"><div class="seg" role="group" aria-label="Chart metric" id="seg">${[['rev', 'Revenue'], ['ni', 'Net income'], ['oi', 'Operating income'], ['fcf', 'Free cash flow'], ['eps', 'EPS'], ['q_rev', 'Quarterly']].map(([k, l], j) => `<button type="button" data-k="${k}" aria-pressed="${j === 0}">${l}</button>`).join('')}</div></div></div>
    <div id="mainchart"></div><p class="note">Tap or use arrow keys to choose a year, then open the SEC filing it was reported in. ${(d.s.rev || []).length} fiscal years on record.</p></section>
   <section class="panel card span2" aria-labelledby="mg-h"><div class="card-h"><h2 class="h3" id="mg-h">Margins</h2></div>${lineChart(marginLines(d), { h: 240, label: 'Gross, operating and net margin by fiscal year' })}${d.gp_src && !['GrossProfit', 'derived'].includes(d.gp_src) ? '<p class="note">Gross margin is not shown: it is not meaningful for banks, insurers and other financial companies.</p>' : ''}</section>
   <section class="panel card span2" aria-labelledby="rt-h"><div class="card-h"><h2 class="h3" id="rt-h">Cash returned to shareholders</h2><span class="mut">Dividends + buybacks</span></div>${barChart(ret, { cik, color: '#2F6BFF', h: 240, label: 'Dividends plus buybacks by fiscal year' })}</section>
   <section class="panel card" aria-labelledby="kr-h"><div class="card-h"><h2 class="h3" id="kr-h">Key ratios</h2><span class="mut">FY ${esc(d.fy.slice(0, 4))}</span></div><div class="ratios">${['gm', 'om', 'nm', 'em', 'fm', 'roe', 'roa', 'roic', 'cagr3', 'cagr5', 'epscagr3', 'de', 'nde', 'icov', 'cr', 'qr', 'at', 'rdp', 'sgap', 'sbcp', 'capexp', 'fcfconv', 'etr', 'payout', 'dil', 'bvps', 'fcfps', 'gwa'].map(k => `<div class="ratio"><span>${esc(lbl(k))}</span><b class="num">${esc(fv(k, m[k]))}</b></div>`).join('')}</div></section>
   <section class="panel card" aria-labelledby="q-h"><div class="card-h"><h2 class="h3" id="q-h">Quality scores</h2><span class="pill score">F-score ${esc(fmt.n(m.pf))} / 9</span></div>
    <ul class="checks">${pf.map(([n, v]) => `<li class="${v == null ? 'mut' : 'neu'}">${v == null ? '<span class="dash" aria-hidden="true">–</span>' : v ? ICON.ok : ICON.x}<span>${esc(n)}${v == null ? ' — not reported' : v ? ' — pass' : ' — fail'}</span></li>`).join('')}</ul>
    <div class="ratio"><span>Altman Z″ (book-value variant)</span><b class="num">${esc(fmt.x(az.z))}${az.zone ? ` · <span class="zone-w"><button type="button" class="zone" aria-expanded="false" aria-controls="zone-tip" aria-describedby="zone-fn">${esc(az.zone)}<sup aria-hidden="true">*</sup></button><span class="zone-tip" id="zone-tip" role="tooltip" hidden>${esc(ZONE_NOTE)}</span></span>` : ''}</b></div>
    <div class="ratio"><span>Accruals ratio</span><b class="num">${esc(fmt.pct(m.accr))}</b></div>
    ${az.zone ? `<p class="note zone-fn" id="zone-fn">* ${esc(ZONE_NOTE)}</p>` : ''}<p class="note">Altman Z″: above 2.6 safe, 1.1 to 2.6 grey, below 1.1 distress. Accruals = (net income − operating cash flow) ÷ assets; negative means earnings are backed by cash.</p></section>
   <section class="panel card" aria-labelledby="pe-h"><div class="card-h"><h2 class="h3" id="pe-h">Peers</h2><span class="mut">${esc(d.sector || 'Same sector')}, closest by revenue</span></div>${peers.length > 1 ? `<div class="tbl-wrap s"><table class="peers"><thead><tr><th class="l" scope="col">Company</th><th scope="col">Revenue</th><th scope="col">Growth</th><th scope="col">Op. margin</th><th scope="col">ROE</th><th scope="col">F</th></tr></thead><tbody>${peers.map(j => { const r = R(j); return `<tr data-cik="${r.cik}" class="${r.cik === cik ? 'self' : ''}"><td class="l"><a href="#/c/${r.cik}">${esc(r.t || r.n)}</a></td><td class="num">${esc(fmt.usd(val(j, 'rev')))}</td><td class="num">${esc(fmt.pct(val(j, 'g')))}</td><td class="num">${esc(fmt.pct(val(j, 'om')))}</td><td class="num">${esc(fmt.pct(val(j, 'roe')))}</td><td class="num">${esc(fmt.n(val(j, 'pf')))}</td></tr>`; }).join('')}</tbody></table></div>
     <button class="btn sm mt" type="button" id="peer-cmp">${ICON.cmp} Compare with closest peers</button>` : '<p class="mut">No sector peers with current filings.</p>'}</section>
   <section class="panel card mfold" aria-labelledby="fl-h"><details class="fold" open><summary class="card-h"><h2 class="h3" id="fl-h">Recent filings</h2></summary><ul class="fil">${(d.fl || []).map(([f, dt, acc, doc]) => `<li><a href="https://www.sec.gov/Archives/edgar/data/${+cik}/${esc(acc.replace(/-/g, ''))}/${esc(doc)}" target="_blank" rel="noopener"><span class="form ${f.startsWith('10-K') ? 'k' : f.startsWith('10-Q') ? 'q' : ''}">${esc(f)}</span><span>${esc(FORM_NAME[f] || f)}</span><span class="dt">${esc(date(dt))}</span></a></li>`).join('') || '<li class="mut">No recent filings listed.</li>'}</ul></details></section>
   <section class="panel card mfold" aria-labelledby="ow-h"><details class="fold" open><summary class="card-h"><h2 class="h3" id="ow-h">Insiders, holders &amp; filing search</h2></summary><ul class="fil">
     <li><a href="https://www.sec.gov/cgi-bin/own-disp?action=getissuer&CIK=${cik}" target="_blank" rel="noopener"><span class="form">Form 4</span><span>Insider transactions</span><span class="dt">${ICON.ext}</span></a></li>
     <li><a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}&type=SC+13&dateb=&owner=include&count=40" target="_blank" rel="noopener"><span class="form">13D/G</span><span>5%+ holder filings</span><span class="dt">${ICON.ext}</span></a></li>
     <li><a href="https://efts.sec.gov/LATEST/search-index?q=%22${encodeURIComponent(d.legal || d.n)}%22&forms=13F-HR" target="_blank" rel="noopener" data-fts13f><span class="form">13F</span><span>Fund holdings mentioning this company</span><span class="dt">${ICON.ext}</span></a></li>
    </ul><form class="fts" id="fts"><label for="fts-q">Search inside ${esc(d.t || 'this company')}'s filings</label><div class="rowf"><input class="in" id="fts-q" placeholder="e.g. tariffs, buyback, guidance" autocomplete="off"><button class="btn" type="submit">Search EDGAR</button></div></form></details></section>
  </div>
  <p class="note">Figures from ${esc(d.legal)}'s SEC XBRL filings (revenue concept: ${esc(d.rev_tag)}). Fundamentals as reported; no market prices; not investment advice.</p><p class="legal-n" id="legal-c">${esc(NOTICE)}</p></div>`;
  $('[data-fts13f]').href = `https://www.sec.gov/edgar/search/#/q=%22${encodeURIComponent(d.legal || d.n)}%22&forms=13F-HR`;
  const titles = { rev: 'Revenue', ni: 'Net income', oi: 'Operating income', fcf: 'Free cash flow', eps: 'Diluted EPS', q_rev: 'Quarterly revenue' };
  const draw = k => { $('#mainchart').innerHTML = barChart(d.s[k], { cik, unit: k === 'eps' ? 'ps' : 'usd', label: titles[k], h: 260 }); mountCharts($('#mainchart')); $('#ch-h').textContent = titles[k]; wireTips(main); };
  $('#seg').onclick = e => { const b = e.target.closest('button'); if (!b) return; $$('#seg button').forEach(x => x.setAttribute('aria-pressed', String(x === b))); draw(b.dataset.k); };
  draw('rev'); mountCharts(main);
  if (matchMedia('(max-width:720px)').matches) $$('.fold', main).forEach(x => { x.open = false; });
  { const sc = $('.seg-sc'), sg = sc?.querySelector('.seg'); if (sg) { const f = () => sc.classList.toggle('end', sg.scrollLeft + sg.clientWidth >= sg.scrollWidth - 2); sg.addEventListener('scroll', f, { passive: true }); f(); } }
  $('#d-wl').onclick = e => { const b = e.currentTarget, on = store.toggleWatch(cik); b.setAttribute('aria-pressed', on); b.querySelector('.wl-l').textContent = on ? 'On watchlist' : 'Add to watchlist'; b.querySelector('.wl-s').textContent = on ? 'Saved' : 'Watch'; toast(on ? 'Added to watchlist' : 'Removed from watchlist'); badges(); };
  $('#d-cmp').onclick = e => { const b = e.currentTarget, r = store.toggleCompare(cik); if (r === 'full') { toast('Compare holds up to 4 companies.'); return; } b.setAttribute('aria-pressed', r); b.querySelector('span').textContent = r ? 'In compare' : 'Compare'; badges(); };
  const pc = $('#peer-cmp'); if (pc) pc.onclick = () => { location.hash = `#/compare?c=${[cik, ...peers.map(j => S.rows[j][0]).filter(c => c !== cik)].slice(0, 4).join(',')}`; };
  $('#fts').onsubmit = e => { e.preventDefault(); const q = $('#fts-q').value.trim(); if (q) window.open(`https://www.sec.gov/edgar/search/#/q=${encodeURIComponent(q)}&ciks=${cik}`, '_blank', 'noopener'); };
  $$('tr[data-cik]', main).forEach(tr => { tr.onclick = e => { if (!e.target.closest('a')) location.hash = `#/c/${tr.dataset.cik}`; }; });
  main.focus({ preventScroll: true }); scrollTo(0, 0);
}
function marginLines(d) {
  const rev = Object.fromEntries((d.s.rev || []).map(x => [x[0], x[1]]));
  const L = (k, n, c) => ({ n, c, pts: (d.s[k] || []).filter(x => rev[x[0]] > 0).map(x => [x[0], x[1] / rev[x[0]] * 100]).filter(p => Math.abs(p[1]) < 400) });
  return [L('gp', 'Gross', '#0F172A'), L('oi', 'Operating', '#2563EB'), L('ni', 'Net', '#9CA3AF')].filter(l => l.pts.length);
}
function peerList(i, n) {
  if (i == null) return []; const sec = S.rows[i][S.col.sector], rv = val(i, 'rev'); if (!sec || !(rv > 0)) return [];
  const c = []; for (let j = 0; j < S.N; j++) if (S.rows[j][S.col.sector] === sec && val(j, 'rev') > 0) c.push([Math.abs(Math.log(val(j, 'rev') / rv)), j]);
  return c.sort((a, b) => a[0] - b[0]).slice(0, n).map(x => x[1]);
}

/* ---------------- compare ---------------- */
const CMP_COLORS = ['#00A804', '#2F6BFF', '#9B51E0', '#F2994A'];
const BETTER_LOW = new Set(['de', 'da', 'nde', 'dil', 'accr', 'sgap', 'capexp', 'sbcp', 'gwa', 'etr', 'debt', 'netdebt', 'capex']);
async function renderCompare(p) {
  const fromURL = (p.get('c') || '').split(',').filter(c => /^\d{1,10}$/.test(c)).map(c => c.padStart(10, '0'));
  if (fromURL.length) store.setCompare(fromURL.slice(0, 4));
  const ids = store.compare(); badges();
  const name = c => { const i = S.byCik.get(c); return i != null ? (R(i).t || R(i).n) : `CIK ${+c}`; };
  main.innerHTML = `<div class="view"><div class="page-h"><h1>Compare</h1><p class="sub">Up to four companies side by side on all ${Object.keys(S.meta.metrics).length} metrics. The strongest value in each row is highlighted.</p></div>
   <section class="panel"><div class="cmp-pick" id="pick">${ids.map((c, j) => `<span class="cmp-chip"><i class="dotc" data-c="${CMP_COLORS[j]}"></i><a href="#/c/${c}">${esc(name(c))}</a><button class="icon-btn xs" type="button" data-rm="${c}" aria-label="Remove ${esc(name(c))} from compare">${ICON.x}</button></span>`).join('')}
    ${ids.length < 4 ? `<div class="omni sm" role="combobox" aria-expanded="false" aria-haspopup="listbox" aria-owns="cmp-list"><input class="in" id="cmp-q" placeholder="Add a company…" aria-label="Add a company to compare" aria-autocomplete="list" aria-controls="cmp-list" autocomplete="off"><ul class="omni-list" id="cmp-list" role="listbox" aria-label="Matching companies" hidden></ul></div>` : ''}
    <span class="sp"></span>${ids.length >= 2 ? `<button class="btn sm" type="button" id="cmp-share">${ICON.link} Copy link</button>` : ''}</div>
    <div id="cmp-body"></div></section></div>`;
  $$('.dotc').forEach(x => { x.style.background = x.dataset.c; });
  $('#pick').onclick = e => { const b = e.target.closest('[data-rm]'); if (b) { store.toggleCompare(b.dataset.rm); history.replaceState(null, '', '#/compare'); renderCompare(new URLSearchParams()); } };
  const sh = $('#cmp-share'); if (sh) sh.onclick = async () => { const u = `${location.origin}/#/compare?c=${ids.join(',')}`; history.replaceState(null, '', `#/compare?c=${ids.join(',')}`); try { await navigator.clipboard.writeText(u); toast('Comparison link copied'); } catch { toast('Copy the address bar to share this comparison.'); } };
  if ($('#cmp-q')) typeahead($('#cmp-q'), $('#cmp-list'), c => { if (!S.byCik.has(c)) { toast('That company has no current annual data to compare.'); return; } store.toggleCompare(c); renderCompare(new URLSearchParams()); $('#cmp-q')?.focus(); }, true);
  const body = $('#cmp-body');
  if (ids.length < 2) { body.innerHTML = `<div class="empty"><div class="ill">${ICON.cmp}</div><h3>Add at least two companies</h3><p>Search above, or use the compare button on any screener row or company page.</p></div>`; return; }
  body.innerHTML = '<div class="card"><div class="sk sk-chart"></div></div>';
  const ok = (await Promise.all(ids.map(c => shard(c).catch(() => null)))).filter(Boolean);
  const grp = {}; Object.keys(S.meta.metrics).forEach(k => (grp[S.meta.metrics[k].group] ||= []).push(k));
  const rows = Object.entries(grp).map(([g, ks]) => `<tr class="grp"><th class="l" colspan="${ok.length + 1}" scope="colgroup">${esc(g)}</th></tr>` + ks.map(k => {
    const vs = ok.map(d => d.m[k]), nums = vs.filter(v => v != null), best = nums.length > 1 && k !== 'yrs' ? (BETTER_LOW.has(k) ? Math.min(...nums) : Math.max(...nums)) : null;
    return `<tr><th class="l" scope="row">${esc(lbl(k))}</th>${vs.map(v => `<td class="num ${v != null && v === best ? 'best' : ''}">${esc(fv(k, v))}</td>`).join('')}</tr>`; }).join('')).join('');
  const lines = ok.map(d => ({ n: d.t || d.n, c: CMP_COLORS[ids.indexOf(d.cik)], pts: (d.s.rev || []).slice(-10).map(x => [x[0].slice(0, 4), x[1] / 1e9]) }));
  body.innerHTML = `<div class="card"><div class="card-h"><h2 class="h3">Revenue by fiscal year</h2></div>${lineChart(lines, { label: 'Revenue by fiscal year in billions of dollars', unit: 'b' })}</div>
   <div class="tbl-wrap"><table class="cmp-tbl"><thead><tr><th class="l" scope="col">Metric</th>${ok.map(d => `<th scope="col"><a href="#/c/${d.cik}">${esc(d.t || d.n)}</a><div class="co-t">FY ${esc(d.fy.slice(0, 4))}</div></th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
  mountCharts(body); wireTips(body);
}

/* ---------------- watchlist ---------------- */
function renderWatch() {
  const ids = store.watch();
  main.innerHTML = `<div class="view"><div class="page-h"><h1>Watchlist</h1><p class="sub">${store.cloud() ? `Shared with everyone in ${esc(store.workspaceName())}.` : 'Kept privately on this device. Sign in to sync it to your workspace.'}</p></div><section class="panel res" id="wl"></section></div>`;
  const el = $('#wl');
  if (!ids.length) { el.innerHTML = `<div class="empty"><div class="ill">${ICON.star}</div><h3>Your watchlist is empty</h3><p>Star companies in the screener or on a company page to track them here.</p><a class="btn pri" href="#/">Browse the screener</a></div>`; return; }
  const idx = ids.map(c => S.byCik.get(c)).filter(i => i != null);
  el.innerHTML = `<div class="res-h"><h2 class="cnt">${idx.length} companies</h2><span class="sp"></span><button class="btn sm" id="wl-cmp" type="button" ${idx.length < 2 ? 'disabled' : ''}>${ICON.cmp} Compare first four</button></div>
   <div class="tbl-wrap s"><table><thead><tr><th class="l" scope="col">Company</th>${DEFAULT_COLS.map(k => `<th scope="col">${esc(lbl(k))}</th>`).join('')}<th scope="col">10-K filed</th><th scope="col"><span class="vh">Remove</span></th></tr></thead><tbody>${idx.map(i => { const r = R(i);
     return `<tr data-cik="${r.cik}"><td class="l"><div class="co"><span class="${logoCls(r.t)}" aria-hidden="true">${initials(r.t, r.n)}</span><div class="co-x"><a class="co-n" href="#/c/${r.cik}">${esc(r.n)}</a><div class="co-t">${esc(r.t)}</div></div></div></td>${DEFAULT_COLS.map(k => `<td class="num">${esc(fv(k, val(i, k)))}</td>`).join('')}<td class="num">${esc(date(r.filed))}</td><td><button class="icon-btn" type="button" data-wl="${r.cik}" aria-pressed="true" aria-label="Remove ${esc(r.n)} from watchlist">${ICON.star}</button></td></tr>`; }).join('')}</tbody></table></div>`;
  el.onclick = e => { const w = e.target.closest('[data-wl]'); if (w) { const c = w.dataset.wl; store.toggleWatch(c); badges(); renderWatch(); toast('Removed from watchlist', { label: 'Undo', fn: () => { store.toggleWatch(c); badges(); renderWatch(); } }); return; }
    if (e.target.closest('#wl-cmp')) { location.hash = `#/compare?c=${idx.slice(0, 4).map(i => S.rows[i][0]).join(',')}`; return; }
    const tr = e.target.closest('tr[data-cik]'); if (tr && !e.target.closest('a')) location.hash = `#/c/${tr.dataset.cik}`; };
}

/* ---------------- legal (copy for counsel review before launch) ---------------- */
const LEGAL = {
  terms: ['Terms of Use', `<p>These terms govern your use of Alam Fernandez Stock Screener (the “Service”), provided by Alam Fernandez. By using the Service or creating an account you agree to them.</p>
   <h2>The Service</h2><p>The Service presents financial-statement data that companies file with the U.S. Securities and Exchange Commission, retrieved from SEC EDGAR. Alam Fernandez does not create, audit or verify that data. Filings can contain errors and can be amended or restated.</p>
   <h2>No investment advice</h2><p>Nothing in the Service is investment, legal, tax or accounting advice, or a recommendation to buy, sell or hold any security. You are solely responsible for your decisions.</p>
   <h2>Accounts and workspaces</h2><p>Workspace owners decide who can access their workspace and are responsible for their members' use of it. Keep your sign-in credentials confidential and tell us promptly about any unauthorized use.</p>
   <h2>Acceptable use</h2><p>Do not disrupt the Service, attempt to access another workspace's data, scrape the Service at scale, or resell it without written permission.</p>
   <h2>Disclaimer and limitation of liability</h2><p>The Service is provided “as is” without warranties of any kind. To the extent permitted by law, Alam Fernandez is not liable for losses arising from use of, or inability to use, the Service or its data.</p>
   <h2>Changes and contact</h2><p>We may update these terms and will post the revised date on this page. Questions: afstrategic@gmail.com.</p>`],
  privacy: ['Privacy Notice', `<p>This notice explains what Alam Fernandez Stock Screener collects, why, and the choices you have.</p>
   <h2>Without an account</h2><p>Your watchlist, saved screens and settings stay in your browser's local storage on your device. We do not use advertising or third-party analytics trackers.</p>
   <h2>With an account</h2><p>We store your email address, display name, workspace membership and role, and your workspace's watchlists, saved screens and settings in Google Firebase so they sync across devices. Each workspace's data is isolated and readable only by its members.</p>
   <h2>Service providers</h2><p>Hosting and accounts are provided by Google Firebase. Company data comes from SEC EDGAR. Your searches stay in your browser unless you open a link to SEC EDGAR.</p>
   <h2>Retention and your choices</h2><p>You can delete saved items at any time. To delete your account and its data, write to afstrategic@gmail.com and we will confirm once it is done.</p>`],
  disclosures: ['Data &amp; Disclosures', `<h2>Important notice</h2><p id="legal-d">${esc(NOTICE)}</p><h2>Source and freshness</h2><p>All figures come from companies' XBRL financial data filed with the SEC, retrieved from the SEC EDGAR bulk archives (companyfacts and submissions) and refreshed daily. The data date is shown at the top of the screener and in the footer. Each figure on a company page links to the filing it was reported in.</p>
   <h2>What is not included</h2><p>The Service shows no market prices, market capitalization or price-based ratios such as P/E. Quality scores use price-free variants; Altman Z″ uses book equity.</p>
   <h2>Methodology</h2><p>Annual figures are the most recently filed 10-K values for each fiscal year, so restatements replace earlier values. Free cash flow is operating cash flow minus capital expenditure. Companies whose latest 10-K is more than 18 months old remain searchable but are not screened.</p>
   <h2>Limitations</h2><p>Companies tag figures differently. Where a metric is not reported under standard US-GAAP concepts it is shown as “—” and excluded from filters on that metric. Foreign issuers reporting under IFRS are searchable with links to their filings.</p>`],
};
function renderLegal(k) {
  const L = LEGAL[k] || LEGAL.terms;
  main.innerHTML = `<div class="view"><article class="panel card legal"><p class="eyebrow">Last updated November 1, 2026</p><h1>${L[0]}</h1>${L[1]}
   <nav class="legal-nav" aria-label="Legal"><a href="#/legal/terms">Terms of Use</a><a href="#/legal/privacy">Privacy Notice</a><a href="#/legal/disclosures">Data &amp; Disclosures</a></nav></article></div>`;
  scrollTo(0, 0);
}

/* ---------------- typeahead over every SEC ticker ---------------- */
function rank(list, q) {
  q = q.trim().toUpperCase(); if (!q) return []; const lq = q.toLowerCase(), out = [];
  for (const r of list) { const t = r[0], n = r[1].toLowerCase(); let s = -1;
    if (t === q) s = 0; else if (t.startsWith(q)) s = 1 + t.length / 10; else if (n.startsWith(lq)) s = 3; else if (n.includes(' ' + lq)) s = 4; else if (q.length > 2 && n.includes(lq)) s = 5;
    if (s >= 0) out.push([s - r[3] * .6, r]); }
  return out.sort((a, b) => a[0] - b[0]).slice(0, 10).map(x => x[1]);
}
function typeahead(input, list, onPick, coveredOnly) {
  let sel = -1, items = [], T; const box = input.closest('[role=combobox]');
  const close = () => { list.hidden = true; box?.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); sel = -1; };
  const draw = () => {
    list.innerHTML = items.length ? `<li class="hd" role="presentation">${coveredOnly ? 'Companies with full data' : 'All SEC registrants'}</li>` + items.map((r, j) => `<li role="option" id="${list.id}-${j}" aria-selected="${j === sel}" data-c="${r[2]}"><span class="tk">${esc(r[0])}</span><span class="nm">${esc(r[1])}</span><span class="cov${r[3] ? '' : ' f'}">${r[3] ? 'Full data' : 'EDGAR filings'}</span></li>`).join('')
      : `<li class="none" role="option" aria-disabled="true" aria-selected="false">No SEC registrant matches “${esc(input.value)}”</li>`;
    list.hidden = false; box?.setAttribute('aria-expanded', 'true');
    if (sel >= 0) { input.setAttribute('aria-activedescendant', `${list.id}-${sel}`); $(`#${list.id}-${sel}`)?.scrollIntoView({ block: 'nearest' }); }
  };
  input.addEventListener('focus', () => { loadTickers().catch(() => toast('Company search needs a connection the first time.')); });
  input.addEventListener('input', () => { clearTimeout(T); T = setTimeout(async () => { if (!input.value.trim()) { close(); return; } let L = await loadTickers().catch(() => []);
    if (coveredOnly) L = L.filter(r => r[3]); items = rank(L, input.value); sel = items.length ? 0 : -1; draw(); }, 30); });
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' && items.length) { e.preventDefault(); sel = (sel + 1) % items.length; draw(); }
    else if (e.key === 'ArrowUp' && items.length) { e.preventDefault(); sel = (sel - 1 + items.length) % items.length; draw(); }
    else if (e.key === 'Enter' && sel >= 0 && !list.hidden) { e.preventDefault(); const c = items[sel][2]; input.value = ''; close(); onPick(c); }
    else if (e.key === 'Escape') { close(); input.blur(); }
  });
  list.addEventListener('mousedown', e => { const li = e.target.closest('[data-c]'); if (!li) return; e.preventDefault(); input.value = ''; close(); onPick(li.dataset.c); });
  input.addEventListener('blur', () => setTimeout(close, 150));
}

/* ---------------- account & workspace ---------------- */
function badges() {
  const w = store.watch().length, c = store.compare().length, a = $('#wl-count'), b = $('#cmp-count');
  a.hidden = !w; a.textContent = w; b.hidden = !c; b.textContent = c;
}
function paintAccount() {
  const u = store.user(); $('#acct-t').textContent = u ? store.workspaceName() : (store.cloudAvailable() ? 'Sign in' : 'Workspace');
  const av = $('#acct-av'); av.textContent = u ? (u.displayName || u.email || '?').slice(0, 1).toUpperCase() : ''; av.hidden = !u;
  const b = store.brand(), root = document.documentElement.style;
  if (b?.color && /^#[0-9a-f]{6}$/i.test(b.color)) root.setProperty('--accent', b.color); else root.removeProperty('--accent');
  $('.brand-t').innerHTML = b?.name ? `${esc(b.name)} <b>Screener</b>` : 'Alam Fernandez <b>Screener</b>';
}
function accountDialog() {
  const d = $('#auth'), u = store.user();
  if (!store.cloudAvailable()) {
    d.innerHTML = `<form class="m-in" method="dialog"><h2 id="auth-h">Your workspace</h2><p>Team accounts are not switched on for this site yet. Your watchlist, saved screens and settings are kept privately in this browser.</p>
      <div class="ws"><span class="av">✓</span><div><b>This device</b><div class="mut">${store.watch().length} watched · ${store.screenCount()} saved screens</div></div></div>
      <div class="m-row"><button class="btn pri" type="submit">Done</button></div></form>`; d.showModal(); return;
  }
  if (!u) {
    d.innerHTML = `<form class="m-in" id="af"><h2 id="auth-h">Sign in to your workspace</h2><p>Sync watchlists and saved screens across devices and share them with your team.</p>
     <button class="btn full" type="button" id="g-in"><svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path fill="#4285F4" d="M23 12.3c0-.8-.1-1.6-.2-2.3H12v4.4h6.2a5.3 5.3 0 01-2.3 3.5v2.9h3.7c2.2-2 3.4-5 3.4-8.5z"/><path fill="#34A853" d="M12 23.5c3.1 0 5.7-1 7.6-2.8l-3.7-2.9c-1 .7-2.3 1.1-3.9 1.1-3 0-5.5-2-6.4-4.7H1.8v3A11.5 11.5 0 0012 23.5z"/><path fill="#FBBC05" d="M5.6 14.2a6.9 6.9 0 010-4.4v-3H1.8a11.5 11.5 0 000 10.4z"/><path fill="#EA4335" d="M12 5.1c1.7 0 3.2.6 4.4 1.7l3.3-3.3A11.5 11.5 0 001.8 6.8l3.8 3C6.5 7.1 9 5.1 12 5.1z"/></svg>Continue with Google</button>
     <div class="or">or</div><label for="em">Email</label><input class="in" id="em" type="email" autocomplete="email" required><label for="pw">Password</label><input class="in" id="pw" type="password" autocomplete="current-password" minlength="8" required>
     <div class="err" id="aerr" role="alert"></div><div class="m-row"><button class="btn" type="button" id="su">Create account</button><button class="btn pri" type="submit">Sign in</button></div></form>`;
    d.showModal();
    const run = async fn => { $('#aerr').textContent = ''; try { await fn(); d.close(); paintAccount(); badges(); toast(`Signed in to ${store.workspaceName()}`); route(); } catch (e) { $('#aerr').textContent = store.authError(e); } };
    $('#g-in').onclick = () => run(() => store.signInGoogle());
    $('#af').onsubmit = e => { e.preventDefault(); run(() => store.signInEmail($('#em').value, $('#pw').value)); };
    $('#su').onclick = () => { if ($('#af').reportValidity()) run(() => store.signUpEmail($('#em').value, $('#pw').value)); };
    return;
  }
  const ws = store.workspaces(), role = store.role(), admin = ['owner', 'admin'].includes(role);
  d.innerHTML = `<form class="m-in" method="dialog"><h2 id="auth-h">${esc(store.workspaceName())}</h2><p>Signed in as ${esc(u.email || '')} · ${esc(role)}</p>
   ${ws.length > 1 ? `<label for="wsel">Workspace</label><select class="in" id="wsel">${ws.map(w => `<option value="${esc(w.id)}" ${w.id === store.tenantId() ? 'selected' : ''}>${esc(w.name)}</option>`).join('')}</select>` : ''}
   ${admin ? `<label for="inv">Invite a teammate</label><div class="rowf"><input class="in" id="inv" type="email" placeholder="name@company.com"><select class="in sm" id="inv-r" aria-label="Role"><option value="analyst">Analyst</option><option value="viewer">Viewer</option><option value="admin">Admin</option></select><button class="btn" type="button" id="inv-b">Invite</button></div>
    <label for="bn">Workspace branding</label><div class="rowf"><input class="in" id="bn" placeholder="Brand name" value="${esc(store.brand()?.name || '')}" maxlength="40"><input class="in sm" id="bc" type="color" value="${esc(store.brand()?.color || '#00C805')}" aria-label="Accent color"><button class="btn" type="button" id="bb">Save</button></div>` : ''}
   <div class="err" id="aerr" role="alert"></div><div class="m-row"><button class="btn" type="button" id="so">Sign out</button><button class="btn pri" type="submit">Done</button></div></form>`;
  d.showModal();
  $('#so').onclick = async () => { await store.signOut(); d.close(); paintAccount(); badges(); route(); toast('Signed out. Showing this device’s workspace.'); };
  const wsel = $('#wsel'); if (wsel) wsel.onchange = async e => { await store.switchTenant(e.target.value); paintAccount(); badges(); route(); };
  if (admin) {
    $('#inv-b').onclick = async () => { try { await store.invite($('#inv').value, $('#inv-r').value); toast('Invitation saved. They join when they sign in with that email.'); $('#inv').value = ''; } catch (e) { $('#aerr').textContent = store.authError(e); } };
    $('#bb').onclick = async () => { try { await store.setBrand({ name: $('#bn').value.trim(), color: $('#bc').value }); paintAccount(); toast('Branding saved for everyone in this workspace'); } catch (e) { $('#aerr').textContent = store.authError(e); } };
  }
}

/* ---------------- router & boot ---------------- */
function route() {
  const { path, p } = parseHash();
  $$('.nav a').forEach(a => a.removeAttribute('aria-current'));
  const nav = k => $(`[data-nav=${k}]`)?.setAttribute('aria-current', 'page');
  document.title = 'Alam Fernandez Stock Screener'; window.onscroll = null;
  let m;
  if ((m = path.match(/^\/c\/(\d{1,10})$/))) renderCompany(m[1]);
  else if (path === '/compare') { nav('compare'); renderCompare(p); }
  else if (path === '/watchlist') { nav('watchlist'); renderWatch(); }
  else if ((m = path.match(/^\/legal\/(\w+)$/))) renderLegal(m[1]);
  else { nav('screen'); renderScreen(p); }
}
async function boot() {
  try { await Promise.all([loadData(), store.init()]); } catch {
    main.innerHTML = `<div class="panel empty"><div class="ill">!</div><h1 class="h-sm">${navigator.onLine ? 'We couldn’t load the SEC dataset' : 'You’re offline'}</h1><p>${navigator.onLine ? 'Please try again in a moment.' : 'Connect to the internet and reload. Pages you have opened before work offline.'}</p><button class="btn pri" type="button" id="retry">Try again</button></div>`;
    $('#retry').onclick = () => location.reload(); return;
  }
  $('#foot-gen').innerHTML = `Data as of ${esc(new Date(S.meta.generated_at).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/New_York' }))} ET · <a href="#/legal/terms">Terms</a> · <a href="#/legal/privacy">Privacy</a> · <a href="#/legal/disclosures">Data &amp; disclosures</a>`;
  store.onChange(() => { paintAccount(); badges(); });
  paintAccount(); badges();
  typeahead($('#q'), $('#omni-list'), c => { location.hash = `#/c/${c}`; });
  addEventListener('keydown', e => {
    if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) || e.metaKey || e.ctrlKey || e.altKey || $('#auth').open) return;
    const { path } = parseHash();
    if (e.key === 'Escape' && path.startsWith('/c/')) { e.preventDefault(); if (history.length > 1 && S.cameFromScreen) history.back(); else location.hash = '#/'; return; }
    if (path !== '/' || !S.view?.length) return;
    if (e.key === 'j' || e.key === 'k') {
      e.preventDefault(); let pos = S.kb == null ? -1 : S.view.indexOf(S.kb);
      pos = Math.max(0, Math.min(S.view.length - 1, pos + (e.key === 'j' ? 1 : -1))); S.kb = S.view[pos];
      const tw = $('#tw'); if (tw && tw.offsetParent) { const top = pos * vt.H; if (top < tw.scrollTop + 40 || top > tw.scrollTop + tw.clientHeight - vt.H * 2) tw.scrollTop = Math.max(0, top - tw.clientHeight / 2); vt.v = null; vt.draw(); }
      $('#kb-live').textContent = `${R(S.kb).n}, row ${pos + 1} of ${S.view.length}`;
    } else if (e.key === 'Enter' && S.kb != null) { e.preventDefault(); S.cameFromScreen = true; location.hash = `#/c/${S.rows[S.kb][0]}`; }
  });
  addEventListener('keydown', e => { if ((e.key === '/' || (e.key === 'k' && (e.metaKey || e.ctrlKey))) && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); $('#q').focus(); } });
  $('#acct').onclick = accountDialog;
  setDensity(store.get('density'));
  const kl = document.createElement('div'); kl.id = 'kb-live'; kl.className = 'vh'; kl.setAttribute('aria-live', 'polite'); document.body.append(kl);
  addEventListener('hashchange', route); const net = () => { const el = $('#netst'); if (!el) return; el.hidden = navigator.onLine; document.body.classList.toggle('offline', !navigator.onLine); }; net();
  addEventListener('online', () => { net(); toast('Back online'); }); addEventListener('offline', () => { net(); toast('You’re offline. Showing saved data.'); });
  route();
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
}
window.__screener = S;
boot();

/* Altman zone note: focusable button toggles the note on tap, click or keyboard; Escape or blur closes it */
document.addEventListener('click', e => { const b = e.target.closest('button.zone'); const open = $('.zone[aria-expanded="true"]');
  if (open && open !== b) { open.setAttribute('aria-expanded', 'false'); $('#zone-tip').hidden = true; }
  if (!b) return; const t = $('#zone-tip'), on = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', String(on)); t.hidden = !on; });
document.addEventListener('keydown', e => { if (e.key !== 'Escape') return; const b = $('.zone[aria-expanded="true"]'); if (!b) return; e.stopImmediatePropagation(); b.setAttribute('aria-expanded', 'false'); $('#zone-tip').hidden = true; b.focus(); }, true);
document.addEventListener('focusout', e => { if (e.target.matches?.('button.zone')) { e.target.setAttribute('aria-expanded', 'false'); const t = $('#zone-tip'); if (t) t.hidden = true; } });
