// Cognitive Habitat — application shell. No build step: plain ES modules.
// Everything shown is habitat state read from the owner API or ledger events from /events.

const VIEWS = [
  { id: 'today', label: 'Today', icon: 'today', group: 0 },
  { id: 'conversation', label: 'Conversation', icon: 'chat', group: 0 },
  { id: 'life', label: 'Life', icon: 'life', group: 1 },
  { id: 'memory', label: 'Memory', icon: 'memory', group: 1 },
  { id: 'world', label: 'World', icon: 'world', group: 1 },
  { id: 'connections', label: 'Connections', icon: 'link', group: 2 },
  { id: 'automations', label: 'Automations', icon: 'auto', group: 2 },
  { id: 'activity', label: 'Activity', icon: 'activity', group: 2 },
  { id: 'settings', label: 'Settings', icon: 'settings', group: 2 },
];

const ICONS = {
  today: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
  chat: '<path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v7a2.5 2.5 0 0 1-2.5 2.5H11l-4.5 4v-4A2.5 2.5 0 0 1 4 13.5z"/>',
  life: '<path d="M3 12h4l2.5-6 4 12 2.5-6h5"/>',
  memory: '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11M9 8h6"/>',
  world: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.4 3.8 5.2 3.8 8.5s-1.2 6.1-3.8 8.5c-2.6-2.4-3.8-5.2-3.8-8.5S9.400 5.900 12 3.500z"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.700 0l3-3a4 4 0 0 0-5.700-5.700l-1 1"/><path d="M14 10a4 4 0 0 0-5.700 0l-3 3a4 4 0 0 0 5.700 5.700l1-1"/>',
  auto: '<path d="M4 12a8 8 0 0 1 13.700-5.600L20 8.500"/><path d="M20 4v4.500h-4.500"/><path d="M20 12a8 8 0 0 1-13.700 5.600L4 15.500"/><path d="M4 20v-4.500h4.500"/>',
  activity: '<path d="M5 6h14M5 12h14M5 18h9"/><circle cx="18.500" cy="18" r="1"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  play: '<path d="M8 5.500v13l10-6.500z"/>',
  check: '<path d="M5 12.500l4.500 4.500L19 7.500"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  clock: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>',
  alert: '<path d="M12 4l9 15.500H3z"/><path d="M12 10v4.500M12 17v.200"/>',
  spark: '<path d="M12 3.500l1.800 5.200 5.200 1.800-5.200 1.800L12 17.500l-1.800-5.200L5 10.500l5.200-1.800z"/><path d="M18.500 16.500v3M17 18h3"/>',
  moon: '<path d="M19.500 14.500A8 8 0 0 1 9.500 4.500a8 8 0 1 0 10 10z"/>',
  heart: '<path d="M12 20s-7.500-4.600-7.500-10A4.300 4.300 0 0 1 12 7.500 4.300 4.300 0 0 1 19.500 10c0 5.400-7.500 10-7.500 10z"/>',
  leaf: '<path d="M5 19c0-9 5-14 15-14 0 10-5 15-14 15"/><path d="M5 19c3-5 6-8 10-10"/>',
  footprints: '<path d="M8 4c1.700 0 2.500 2 2.500 4.500S10 13 8.500 13 6 11.500 6 8.500 6.500 4 8 4z"/><path d="M6.500 16h3.500v1.500a1.750 1.750 0 0 1-3.500 0z"/><path d="M16 8c1.700 0 2.500 2 2.500 4.500S18 17 16.500 17 14 15.500 14 12.500 14.500 8 16 8z"/><path d="M14.500 19.500h3.500"/>',
  book: '<path d="M4 5.500C6.500 4.500 9.500 4.500 12 6c2.500-1.500 5.500-1.500 8-.500V18.500c-2.500-1-5.500-1-8 .500-2.500-1.500-5.500-1.500-8-.500z"/><path d="M12 6v13"/>',
  home: '<path d="M4 11l8-6.500 8 6.500"/><path d="M6 10v9.500h12V10"/><path d="M10 19.500v-5h4v5"/>',
  calendar: '<rect x="4" y="5.500" width="16" height="14" rx="2"/><path d="M4 10h16M8.500 3.500v4M15.500 3.500v4"/>',
  task: '<rect x="4.500" y="4.500" width="15" height="15" rx="3"/><path d="M8.500 12.200l2.500 2.500 4.500-5"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="M15.500 15.500L20 20"/>',
  chevron: '<path d="M9 6l6 6-6 6"/>',
  external: '<path d="M13 5h6v6M19 5l-8 8"/><path d="M17 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h4"/>',
  shield: '<path d="M12 3.500l7 2.500v5.500c0 4.500-3 7.500-7 9-4-1.500-7-4.500-7-9V6z"/>',
  cpu: '<rect x="7" y="7" width="10" height="10" rx="1.500"/><path d="M10 3.500V7M14 3.500V7M10 17v3.500M14 17v3.500M3.500 10H7M3.500 14H7M17 10h3.500M17 14h3.500"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  filter: '<path d="M4 6h16l-6 7v5.500l-4 1.500V13z"/>',
};

// ── helpers ──────────────────────────────────────────────────────
const SVGNS = 'http://www.w3.org/2000/svg';
function icon(name) {
  const tpl = document.createElement('template');
  // Static, trusted markup from the ICONS table above (never record text).
  tpl.innerHTML = `<svg xmlns="${SVGNS}" class="icon" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.spark}</svg>`;
  return tpl.content.firstChild;
}

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  if (attrs && (typeof attrs !== 'object' || attrs instanceof Node || Array.isArray(attrs))) { children.unshift(attrs); attrs = null; }
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class' || k === 'className') el.className = v;
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k === 'text') el.textContent = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, String(v));
  }
  const add = (c) => {
    if (c == null || c === false) return;
    if (Array.isArray(c)) c.forEach(add);
    else el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  };
  children.forEach(add);
  return el;
}

const toDate = (ts) => (ts instanceof Date ? ts : new Date(typeof ts === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(ts) ? ts + 'T00:00:00' : ts));
const ok = (d) => d instanceof Date && !isNaN(d);
const fmt = {
  time(ts) { const d = toDate(ts); if (!ok(d)) return ''; let hr = d.getHours(); const m = d.getMinutes(); const ap = hr < 12 ? 'am' : 'pm'; hr = hr % 12 || 12; return `${hr}:${String(m).padStart(2, '0')} ${ap}`; },
  day(ts) { const d = toDate(ts); if (!ok(d)) return ''; return `${d.toLocaleDateString('en-GB', { weekday: 'short' })} ${d.getDate()} ${d.toLocaleDateString('en-GB', { month: 'short' })}`; },
  dayTime(ts) { const d = toDate(ts); if (!ok(d)) return ''; return `${fmt.day(d)}, ${fmt.time(d)}`; },
  rel(ts) {
    const d = toDate(ts); if (!ok(d)) return '';
    const s = Math.round((Date.now() - d.getTime()) / 1000); const a = Math.abs(s); const past = s >= 0;
    const w = (n, u) => (past ? `${n} ${u} ago` : `in ${n} ${u}`);
    if (a < 45) return past ? 'just now' : 'in a moment';
    if (a < 3600) return w(Math.round(a / 60), 'min');
    if (a < 86400) return w(Math.round(a / 3600), 'h');
    if (a < 86400 * 2) return past ? 'yesterday' : 'tomorrow';
    if (a < 86400 * 14) return w(Math.round(a / 86400), 'days');
    return fmt.day(d);
  },
  money(n) { n = Number(n) || 0; return '$' + (n !== 0 && Math.abs(n) < 0.01 ? n.toFixed(4) : n.toFixed(2)); },
  num(n, digits = 0) { return n == null || isNaN(n) ? '–' : Number(n).toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits }); },
  duration(sec) { sec = Math.max(0, Math.round(Number(sec) || 0)); if (sec < 60) return `${sec} s`; const m = Math.floor(sec / 60); if (m < 60) return `${m} min${sec % 60 ? ' ' + (sec % 60) + ' s' : ''}`; const hr = Math.floor(m / 60); return `${hr} h${m % 60 ? ' ' + (m % 60) + ' min' : ''}`; },
};

async function api(path, { method = 'GET', body } = {}) {
  let res;
  try {
    res = await fetch(path, { method, headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined, body: body !== undefined ? JSON.stringify(body) : (method === 'GET' ? undefined : '{}') });
  } catch (e) { const err = new Error('The habitat is not reachable.'); err.status = 0; throw err; }
  const text = await res.text();
  let json = null; try { json = text ? JSON.parse(text) : null; } catch { json = text; }
  if (!res.ok) { const err = new Error((json && (json.detail || json.error || json.message)) || `Request failed (${res.status})`); err.status = res.status; err.body = json; throw err; }
  return json;
}

// ── event stream ─────────────────────────────────────────────────
const listeners = new Map(); // kind -> Set<fn>
let lastSeq = 0, es = null, connected = false, retryT = null, bootDone = false;
function on(kind, fn) { if (!listeners.has(kind)) listeners.set(kind, new Set()); listeners.get(kind).add(fn); return () => listeners.get(kind)?.delete(fn); }
function emit(ev) { for (const k of [ev.kind, '*']) for (const fn of [...(listeners.get(k) || [])]) { try { fn(ev); } catch (e) { console.error(e); } } }
function setConn(up) {
  connected = up; const el = document.getElementById('conn');
  el.hidden = up; el.textContent = up ? '' : 'Disconnected from the habitat, retrying…';
}
async function connect() {
  clearTimeout(retryT);
  if (!bootDone) { // skip the replay of history: start from the newest event
    try { const st = await api('/api/state'); if (st && typeof st.last_seq === 'number') lastSeq = st.last_seq; } catch { /* ignore */ }
  }
  es = new EventSource(`/events?after=${lastSeq}`);
  const startedAt = Date.now(); let replaying = !bootDone && lastSeq === 0;
  es.onopen = () => { setConn(true); if (bootDone) refreshState(); bootDone = true; };
  es.onmessage = (m) => {
    let ev; try { ev = JSON.parse(m.data); } catch { return; }
    if (typeof ev.seq === 'number') lastSeq = Math.max(lastSeq, ev.seq);
    // On first load the stream replays the whole ledger; only deliver events that are actually recent.
    if (replaying) { if (ev.ts && new Date(ev.ts).getTime() < startedAt - 5000) return; replaying = false; }
    emit(ev); shellOnEvent(ev);
  };
  es.onerror = () => { es.close(); setConn(false); retryT = setTimeout(connect, 2000); };
}

// ── state ────────────────────────────────────────────────────────
let state = null; const stateSubs = new Set(); let stateT = null, stateSoon = null;
async function refreshState() {
  try { state = await api('/api/state'); if (!connected && es && es.readyState === 1) setConn(true); renderCluster(); renderHonesty(); renderKill(); stateSubs.forEach((fn) => { try { fn(state); } catch (e) { console.error(e); } }); }
  catch { /* the stream indicator reports disconnection */ }
}
function refreshSoon() { clearTimeout(stateSoon); stateSoon = setTimeout(refreshState, 250); }

// ── attention (rail dots) ────────────────────────────────────────
const attention = { today: false, conversation: false };
let lastNoticeSeen = localStorage.getItem('habitat.noticeSeen') || '';
async function refreshAttention() {
  try { const ap = await api('/api/approvals?state=pending'); attention.today = Array.isArray(ap) && ap.length > 0; } catch { /* keep */ }
  try {
    const th = await api('/api/threads'); const n = (th || []).find((t) => t.kind === 'notices');
    const latest = n && n.last ? n.last.id : '';
    if (current.id === 'conversation' && latest) { lastNoticeSeen = latest; localStorage.setItem('habitat.noticeSeen', latest); }
    attention.conversation = !!latest && latest !== lastNoticeSeen;
  } catch { /* keep */ }
  for (const id of Object.keys(attention)) {
    const a = document.querySelector(`.rail a.nav[data-id="${id}"]`); if (!a) continue;
    let dot = a.querySelector('.dot');
    if (attention[id] && !dot) a.append(h('span', { class: 'dot', title: id === 'today' ? 'A decision is waiting for you' : 'Something was said unprompted' }));
    if (!attention[id] && dot) dot.remove();
  }
}

// ── who is inhabiting ────────────────────────────────────────────
const sessions = new Map(); // session_id -> {runtime, mission_id, since}
function shellOnEvent(ev) {
  const k = ev.kind || '';
  if (k.startsWith('session.')) {
    if (/start|open|issued|summon|spawn/.test(k) && ev.session_id) sessions.set(ev.session_id, { runtime: ev.data?.runtime || ev.data?.adapter || '', mission_id: ev.mission_id, since: ev.ts });
    if (/end|close|revok|exit|finish|expire/.test(k) && ev.session_id) sessions.delete(ev.session_id);
    renderCluster(); refreshSoon();
  }
  if (k.startsWith('kill') || k.startsWith('mission.') || k === 'spend.recorded' || k.startsWith('inference.')) refreshSoon();
  if (k.startsWith('approval.') || k.startsWith('conversation.')) { refreshAttention(); }
}
function renderCluster() {
  const el = document.getElementById('cluster'); if (!el) return;
  const fl = (state && state.in_flight) || [];
  const live = new Map(sessions);
  for (const c of fl) if (c.session_id && !live.has(c.session_id)) live.set(c.session_id, { runtime: '', mission_id: c.mission_id });
  const n = live.size; const killed = killState() !== 'running';
  let text;
  if (killed) text = 'Everything is stopped';
  else if (!n) text = 'No one is inhabiting; the habitat holds everything';
  else { const rts = [...new Set([...live.values()].map((s) => s.runtime).filter(Boolean))]; text = n === 1 ? `One inhabitant is here${rts.length ? ` (${rts[0]})` : ''}` : `${n} inhabitants are here${rts.length ? ` (${rts.join(', ')})` : ''}`; if (fl.length) { const c = fl[fl.length - 1]; text += c.kind === 'inference' ? ', thinking' : `, using ${String(c.name || '').replace(/_/g, ' ')}`; } }
  const who = h('button', { class: 'who' + (n && !killed ? ' live' : ''), type: 'button', title: 'Who is inhabiting now', onclick: () => navigate('activity') }, h('span', { class: 'pulse' }), h('span', { class: 't', text }));
  who.style.cursor = 'pointer';
  const sp = state && state.spend; let spend = null;
  if (sp && sp.ceiling_usd != null) {
    const pct = Math.max(0, Math.min(100, (Number(sp.spent_usd) / Number(sp.ceiling_usd || 1)) * 100));
    spend = h('span', { class: 'spend num' + (Number(sp.spent_usd) >= Number(sp.ceiling_usd) ? ' over' : ''), title: `${Number(sp.spent_usd) >= Number(sp.ceiling_usd) ? 'The spend ceiling is reached; the gateway refuses further paid model calls. ' : ''}Model spend recorded against the owner's ceiling${sp.this_habitat_usd != null ? `; ${fmt.money(sp.this_habitat_usd)} by this habitat` : ''}` },
      `${fmt.money(sp.spent_usd)} of ${fmt.money(sp.ceiling_usd)}`, h('i', null, h('b', { style: { width: pct + '%' } })));
  }
  const ks = killState();
  const stopBtn = ks === 'stopped'
    ? h('button', { class: 'btn small', type: 'button', onclick: resume }, icon('play'), 'Resume')
    : h('button', { class: 'btn danger small', type: 'button', disabled: ks === 'stopping', onclick: stopEverything, title: 'Revoke every session, cancel calls in flight, end inhabitant processes' }, icon('stop'), ks === 'stopping' ? 'Stopping…' : 'Stop everything');
  el.replaceChildren(who, ...(spend ? [h('span', { class: 'sep' }), spend] : []), h('span', { class: 'sep' }), stopBtn);
}

// ── kill switch ──────────────────────────────────────────────────
let killLocal = null; // 'stopping' while the request is in flight
let killReport = null, resumedT = null, resumedShown = false;
function killState() {
  if (killLocal) return killLocal;
  const k = state && state.kill; if (!k) return 'running';
  if (k.state === 'stopping' || k.state === 'stopped' || k.state === 'running') return k.state;
  return k.engaged ? 'stopped' : 'running';
}
async function stopEverything() {
  killLocal = 'stopping'; renderCluster(); renderKill();
  try { killReport = await api('/api/kill', { method: 'POST', body: { reason: 'Owner pressed Stop everything' } }); sessions.clear(); }
  catch (e) { toast(`Stop did not go through: ${e.message}`, 'error'); }
  killLocal = null; await refreshState(); renderCluster(); renderKill();
}
async function resume() {
  try { await api('/api/kill/reset', { method: 'POST' }); killReport = null; resumedShown = true; clearTimeout(resumedT); resumedT = setTimeout(() => { resumedShown = false; renderKill(); }, 4000); }
  catch (e) { toast(`Resume did not go through: ${e.message}`, 'error'); }
  await refreshState();
}
function renderKill() {
  const el = document.getElementById('killbanner'); const ks = killState();
  document.documentElement.dataset.kill = ks;
  if (ks === 'stopping') { el.hidden = false; el.className = 'killbanner'; el.replaceChildren(h('div', null, h('h2', { text: 'Stopping everything…' }), h('p', { text: 'Revoking sessions, cancelling calls in flight and ending inhabitant processes.' }))); return; }
  if (ks === 'stopped') {
    const r = killReport || (state && state.kill && (state.kill.report || state.kill)) || {};
    const cnt = (v) => (Array.isArray(v) ? v.length : (typeof v === 'number' ? v : null));
    const parts = [];
    const add = (v, one, many) => { const n = cnt(v); if (n) parts.push(`${n} ${n === 1 ? one : many}`); };
    add(r.sessions_revoked, 'session revoked', 'sessions revoked'); add(r.calls_cancelled, 'call cancelled', 'calls cancelled');
    add(r.processes_terminated, 'inhabitant process ended', 'inhabitant processes ended'); add(r.missions_released, 'mission released', 'missions released');
    const detail = parts.length ? parts.join(' · ') + '.' : 'Nothing was in flight. Every session is revoked and nothing new can start.';
    const when = r.triggered_at ? ` Stopped ${fmt.rel(r.triggered_at)}.` : '';
    el.hidden = false; el.className = 'killbanner';
    el.replaceChildren(h('div', null, h('h2', { text: 'Everything is stopped' }), h('p', { text: `${detail}${when} No inhabitant can act or think until you resume. Effects that already landed are not undone.` })),
      h('button', { class: 'btn', type: 'button', onclick: resume }, icon('play'), 'Resume'));
    return;
  }
  if (resumedShown) { el.hidden = false; el.className = 'killbanner resumed'; el.replaceChildren(h('div', null, h('h2', { text: 'Resumed. The habitat can summon inhabitants again.' }))); return; }
  el.hidden = true;
}

// ── honesty labels ───────────────────────────────────────────────
function renderHonesty() {
  const el = document.getElementById('honesty'); if (!el || !state) return;
  const owner = state.owner || {};
  const items = [h('span', { class: 'lab strong', text: `${owner.name || 'The owner'} is fictional; all data here is synthetic` })];
  for (const l of state.labels || []) {
    const [head, ...rest] = String(l).split(/\s[—–-]\s/);
    const nice = head.charAt(0) + head.slice(1).toLowerCase();
    items.push(h('span', { class: 'lab', title: rest.join(' — ') || l, text: nice }));
  }
  el.replaceChildren(...items);
}

// ── inspector, toasts ────────────────────────────────────────────
let inspectorReturn = null;
function inspect(title, node) {
  const el = document.getElementById('inspector'); inspectorReturn = document.activeElement;
  const close = h('button', { class: 'btn quiet small', type: 'button', 'aria-label': 'Close inspector', onclick: closeInspector }, icon('x'));
  el.replaceChildren(h('header', null, h('h2', { text: title || 'Details' }), close), h('div', { class: 'body' }, node));
  el.hidden = false; close.focus();
}
function closeInspector() { const el = document.getElementById('inspector'); if (el.hidden) return; el.hidden = true; el.replaceChildren(); if (inspectorReturn && inspectorReturn.focus) inspectorReturn.focus(); }
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeInspector(); });
document.addEventListener('mousedown', (e) => { const el = document.getElementById('inspector'); if (!el.hidden && !el.contains(e.target) && !e.target.closest('[data-inspect]')) { /* keep open on in-view clicks that re-inspect */ if (e.target.closest('.rail')) closeInspector(); } });

function toast(text, kind = 'info') {
  const t = h('div', { class: `toast ${kind}`, text }); document.getElementById('toasts').append(t);
  setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 220); }, kind === 'error' ? 6000 : 3200);
}

// ── router ───────────────────────────────────────────────────────
const current = { id: null, params: {}, cleanup: null, token: 0 };
function parseHash() {
  const raw = location.hash.replace(/^#\/?/, ''); const [id, q = ''] = raw.split('?');
  const params = {}; for (const [k, v] of new URLSearchParams(q)) params[k] = v;
  return { id: VIEWS.some((v) => v.id === id) ? id : 'today', params };
}
function navigate(id, params) {
  const q = params && Object.keys(params).length ? '?' + new URLSearchParams(params).toString() : '';
  const target = `#/${id}${q}`;
  if (location.hash === target) route(); else location.hash = target;
}
const ctx = {
  api, on, h, fmt, icon, navigate, inspect, closeInspector, toast,
  state: () => state,
  onState(fn) { stateSubs.add(fn); return () => stateSubs.delete(fn); },
  get params() { return current.params; },
};

async function route() {
  const { id, params } = parseHash();
  const main = document.getElementById('main');
  if (current.id === id && current.onParams && JSON.stringify(params) !== JSON.stringify(current.params)) { current.params = params; }
  if (typeof current.cleanup === 'function') { try { current.cleanup(); } catch (e) { console.error(e); } }
  current.cleanup = null; current.id = id; current.params = params; const token = ++current.token;
  closeInspector();
  document.querySelectorAll('.rail a.nav').forEach((a) => { if (a.dataset.id === id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  const meta = VIEWS.find((v) => v.id === id);
  document.title = `${meta.label} · Cognitive Habitat`;
  const root = h('section', { class: `view v-${id}` });
  main.replaceChildren(root); main.scrollTop = 0;
  if (id === 'conversation') refreshAttention();
  let mod;
  try { mod = (await import(`/app/view-${id}.js`)).default; }
  catch (e) {
    if (token !== current.token) return;
    console.warn(`view-${id}.js`, e);
    root.append(h('p', { class: 'eyebrow', text: meta.label }), h('div', { class: 'empty' }, h('strong', { text: 'This workspace is not part of this build' }),
      'The rest of the habitat keeps working. ', h('a', { href: '/classic', text: 'The earlier interface' }), ' still shows everything.'));
    return;
  }
  if (token !== current.token) return;
  try { const c = mod.mount(root, ctx); current.cleanup = typeof c === 'function' ? c : null; }
  catch (e) { console.error(e); root.replaceChildren(h('div', { class: 'empty' }, h('strong', { text: 'This workspace could not be shown' }), String(e.message || e))); }
}

// ── boot ─────────────────────────────────────────────────────────
function renderRail() {
  const rail = document.getElementById('rail');
  const groups = [0, 1, 2].map((g) => h('div', { class: 'group' }, VIEWS.filter((v) => v.group === g).map((v) => h('a', { class: 'nav', href: `#/${v.id}`, dataset: { id: v.id } }, icon(v.icon), h('span', { class: 'lbl', text: v.label })))));
  const themeBtn = h('button', { type: 'button', onclick: () => { const d = document.documentElement; const next = d.dataset.theme === 'dark' ? 'light' : 'dark'; d.dataset.theme = next; localStorage.setItem('habitat.theme', next); themeBtn.textContent = next === 'dark' ? 'Light paper' : 'Dark paper'; } }, document.documentElement.dataset.theme === 'dark' ? 'Light paper' : 'Dark paper');
  rail.replaceChildren(h('div', { class: 'brand' }, h('b', { text: 'Cognitive Habitat' }), h('span', { text: 'a place that persists' })), ...groups,
    h('div', { class: 'foot' }, themeBtn, h('a', { href: '/classic', text: 'Earlier interface' })));
}

const savedTheme = localStorage.getItem('habitat.theme'); if (savedTheme) document.documentElement.dataset.theme = savedTheme;
renderRail(); renderCluster();
window.addEventListener('hashchange', route);
(async () => {
  await refreshState();
  route();
  connect();
  refreshAttention();
  stateT = setInterval(refreshState, 4000);
  setInterval(refreshAttention, 8000);
  void stateT;
})();
