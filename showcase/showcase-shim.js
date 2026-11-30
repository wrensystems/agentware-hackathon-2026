// Cognitive Habitat — public showcase shim.
// The application frontend is served unchanged. This file stands in for the habitat process:
// it answers /api/* and /events from a snapshot recorded from a real local habitat (data/*.json).
// Reads are the recording. Writes are simulated in this browser tab only, and say so.
(function () {
  'use strict';
  const REPO = 'https://github.com/wrensystems/agentware-hackathon-2026';
  const LABEL = 'PUBLIC SHOWCASE — a recorded habitat; no model is connected; changes are simulated in your browser';
  const SIM = 'Showcase: simulated locally, nothing was executed.';
  const FILES = ['state', 'threads', 'thread_details', 'memory', 'memory_domains', 'graph', 'world', 'capabilities',
    'responsibilities', 'missions', 'approvals', 'events', 'connections', 'settings', 'meta'];
  const realFetch = window.fetch.bind(window);
  const RealEventSource = window.EventSource;
  const S = {};
  const streams = new Set();
  let localN = 0;
  let replay = null; // { mission, events, i, speed, timer, inflight: Map, phase }
  let killReportEvent = null;

  const ready = Promise.all(FILES.map((n) => realFetch('/data/' + n + '.json').then((r) => r.json()).then((j) => { S[n] = j; }))).then(init);

  function init() {
    S.state = S.state || {};
    S.state.labels = [LABEL].concat((S.state.labels || []).filter((l) => l !== LABEL));
    S.state.in_flight = [];
    S.events = (S.events || []).slice().sort((a, b) => a.seq - b.seq);
    S.state.last_seq = S.events.length ? S.events[S.events.length - 1].seq : 0;
    for (const e of S.events) if (e.kind === 'kill.completed') killReportEvent = e;
    // A recording that ended while stopped is shown running; Stop/Resume below are simulated.
    S.recordedKill = S.state.kill;
    S.state.kill = { engaged: false, state: 'running', since: null, reason: null, last: (S.state.kill && S.state.kill.last) || null };
    S.replayMission = pickReplayMission();
    // The recording's approvals are already decided. So that the approval control can be tried, one
    // pending request is added here, modelled on a recorded one and labelled as illustrative.
    S.approvals = S.approvals || [];
    const model = S.approvals.find((a) => a.capability);
    if (model && !S.approvals.some((a) => a.state === 'pending')) {
      const now = Date.now();
      S.approvals.unshift(Object.assign({}, model, {
        id: 'apr_showcase_illustrative', state: 'pending', illustrative: true,
        summary: `Illustrative request (not part of the recording), modelled on a recorded one: an inhabitant asks to use ${String(model.capability).replace(/_/g, ' ')}.`,
        reason: 'Illustrative, not a recording. The recorded request it is modelled on said: ' + (model.reason || ''),
        requested_at: new Date(now - 120000).toISOString(), expires_at: new Date(now + 86400000).toISOString(),
        decided_at: null, decided_by: null, used_at: null, outcome: null,
      }));
    }
  }

  // ── small helpers ────────────────────────────────────────────────
  const nowIso = () => new Date().toISOString();
  const clone = (v) => (v === undefined ? null : JSON.parse(JSON.stringify(v)));
  const json = (body, status) => new Response(JSON.stringify(body === undefined ? null : body), { status: status || 200, headers: { 'Content-Type': 'application/json' } });
  const refuse = (detail) => json({ detail, showcase_only: true }, 403);
  const csv = (v) => String(v || '').split(',').map((s) => s.trim()).filter(Boolean);
  const limitOf = (q, d) => { const n = parseInt(q.get('limit'), 10); return Number.isFinite(n) && n > 0 ? n : d; };

  function toast(text, kind) {
    const host = document.getElementById('toasts'); if (!host) return;
    const t = document.createElement('div'); t.className = 'toast sc-toast ' + (kind || 'info'); t.textContent = text; host.append(t);
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 220); }, 5200);
  }
  const simulated = (extra) => toast(extra ? SIM + ' ' + extra : SIM);

  function push(ev) { for (const s of streams) s._deliver(ev); }
  function localEvent(kind, data, extra) {
    S.state.last_seq += 1;
    const ev = Object.assign({ seq: S.state.last_seq, ts: nowIso(), kind, mission_id: null, session_id: null, actor: 'owner', data: Object.assign({ showcase_simulated: true }, data || {}) }, extra || {});
    S.events.push(ev); setTimeout(() => push(ev), 30); return ev;
  }

  // ── GET handlers ─────────────────────────────────────────────────
  function memoryList(q) {
    const st = csv(q.get('status')); const status = st.length ? st : ['active'];
    const domain = csv(q.get('domain')), kind = csv(q.get('kind'));
    const text = (q.get('q') || '').trim().toLowerCase();
    const since = q.get('since') ? Date.parse(q.get('since')) : null, until = q.get('until') ? Date.parse(q.get('until')) : null;
    const when = (r) => Date.parse(r.occurred_at || r.created_at || '');
    const terms = text.split(/\s+/).filter(Boolean);
    const out = [];
    for (const r of S.memory) {
      if (!status.includes(r.status)) continue;
      if (domain.length && !domain.includes(r.domain)) continue;
      if (kind.length && !kind.includes(r.kind)) continue;
      if (terms.length) { const hay = [r.subject, r.statement, r.source, (r.tags || []).join(' ')].join(' ').toLowerCase(); if (!terms.every((t) => hay.includes(t))) continue; }
      if (since != null && !(when(r) >= since)) continue;
      if (until != null && !(when(r) <= until)) continue;
      out.push(r);
    }
    return out.slice(0, limitOf(q, 100));
  }
  function memoryDomains() {
    const m = new Map();
    for (const r of S.memory) {
      if (r.status !== 'active' && r.status !== 'proposed') continue;
      const d = m.get(r.domain) || { domain: r.domain, count: 0, proposed: 0, latest: null };
      d.count += 1; if (r.status === 'proposed') d.proposed += 1;
      const w = r.occurred_at || r.created_at; if (w && (!d.latest || Date.parse(w) > Date.parse(d.latest))) d.latest = w;
      m.set(r.domain, d);
    }
    return [...m.values()].sort((a, b) => a.domain.localeCompare(b.domain));
  }
  function graph(q) {
    const g = S.graph; if (!g) return null;
    const st = csv(q.get('status')); const okSt = (x) => !st.length || !x.status || st.includes(x.status);
    const statusOf = new Map(S.memory.map((r) => [r.id, r.status]));
    const live = (n) => { const s = statusOf.get(n.id) || n.status; return okSt({ status: s }) ? Object.assign({}, n, { status: s }) : null; };
    let nodes = (g.nodes || []).map(live).filter(Boolean);
    let rels = (g.relationships || []).map(live).filter(Boolean);
    const focus = q.get('focus');
    let edges = g.edges || [];
    if (focus) {
      const keep = new Set([focus]);
      for (const e of edges) { if (e.from === focus) keep.add(e.to); if (e.to === focus) keep.add(e.from); }
      for (const e of edges) { if (keep.has(e.from) && (g.relationships || []).some((r) => r.id === e.from)) keep.add(e.to); }
      nodes = nodes.filter((n) => keep.has(n.id)); rels = rels.filter((r) => keep.has(r.id));
    }
    const ids = new Set(nodes.map((n) => n.id));
    edges = edges.filter((e) => ids.has(e.from) && ids.has(e.to));
    return Object.assign({}, g, { nodes, edges, relationships: rels });
  }
  function hiddenByReplay(e) { return replay && e.mission_id === replay.mission.id && e.seq > replay.cursor; }
  function eventsList(q) {
    const mid = q.get('mission_id'); const after = parseInt(q.get('after'), 10) || 0; const limit = limitOf(q, 200);
    const all = S.events.filter((e) => (!mid || e.mission_id === mid) && e.seq > after && !hiddenByReplay(e));
    // The habitat returns the oldest `limit` events. Where the recording is longer than the frontend's
    // page, the showcase returns the newest page instead, so the recorded missions stay visible.
    return (!q.get('after') && all.length > limit) ? all.slice(all.length - limit) : all.slice(0, limit);
  }
  function missionsList(q) {
    const st = csv(q.get('state'));
    let ms = S.missions;
    if (replay) {
      ms = ms.map((m) => {
        if (m.id !== replay.mission.id) return m;
        if (!replay.phase) return null;
        if (replay.phase === 'completed') return m;
        return Object.assign({}, m, { state: replay.phase, outcome: null, summary: null });
      }).filter(Boolean);
    }
    if (st.length) ms = ms.filter((m) => st.includes(m.state));
    return ms.slice(0, limitOf(q, 50));
  }
  function threadsList() {
    return S.threads.map((t) => { const d = S.thread_details[t.id]; const msgs = (d && d.messages) || []; return Object.assign({}, t, msgs.length ? { last: msgs[msgs.length - 1] } : {}); });
  }
  function stateNow() {
    const s = Object.assign({}, S.state);
    s.in_flight = replay ? [...replay.inflight.values()] : [];
    return s;
  }

  function handleGet(path, q) {
    let m;
    if (path === '/api/state') return json(stateNow());
    if (path === '/api/threads') return json(threadsList());
    if ((m = path.match(/^\/api\/threads\/([^/]+)$/))) { const d = S.thread_details[decodeURIComponent(m[1])]; return d ? json(d) : json({ detail: 'No such conversation in this recording.' }, 404); }
    if (path === '/api/memory') return json(memoryList(q));
    if (path === '/api/memory/domains') return json(memoryDomains());
    if ((m = path.match(/^\/api\/memory\/([^/]+)$/))) { const r = S.memory.find((x) => x.id === decodeURIComponent(m[1])); return r ? json(r) : json({ detail: 'No such record in this recording.' }, 404); }
    if (path === '/api/graph') { const g = graph(q); return g ? json(g) : json({ detail: 'The graph was not recorded.' }, 404); }
    if (path === '/api/world') return json(S.world);
    if (path === '/api/capabilities') return json(S.capabilities);
    if (path === '/api/responsibilities') return json(S.responsibilities);
    if (path === '/api/missions') return json(missionsList(q));
    if ((m = path.match(/^\/api\/missions\/([^/]+)$/))) { const r = S.missions.find((x) => x.id === decodeURIComponent(m[1])); return r ? json(r) : json({ detail: 'No such mission in this recording.' }, 404); }
    if (path === '/api/approvals') { const st = csv(q.get('state')); return json(S.approvals.filter((a) => !st.length || st.includes(a.state || a.status))); }
    if (path === '/api/events') return json(eventsList(q));
    if (path === '/api/connections') return json(S.connections);
    if (path === '/api/settings') return json(S.settings);
    return json({ detail: 'Showcase only: this part of the habitat was not recorded.' }, 404);
  }

  // ── POST handlers: simulated in memory for this visit ────────────
  function setMemoryStatus(id, verb) {
    const r = S.memory.find((x) => x.id === id); if (!r) return json({ detail: 'No such record in this recording.' }, 404);
    r.status = { accept: 'active', reject: 'retracted', retract: 'retracted' }[verb];
    if (verb !== 'accept') r.valid_to = nowIso();
    localEvent({ accept: 'memory.accepted', reject: 'memory.rejected', retract: 'memory.retracted' }[verb], { record_id: id });
    simulated('The recorded habitat is unchanged.');
    return json(r);
  }
  function decideApproval(id, verb) {
    const a = S.approvals.find((x) => x.id === id); if (!a) return json({ detail: 'No such approval in this recording.' }, 404);
    const key = 'state' in a ? 'state' : ('status' in a ? 'status' : 'state');
    a[key] = verb === 'approve' ? 'approved' : 'denied'; a.decided_at = nowIso(); a.decided_by = 'owner';
    localEvent(verb === 'approve' ? 'approval.granted' : 'approval.denied', { approval_id: id, capability: a.capability }, { mission_id: a.mission_id || null });
    simulated(verb === 'approve'
      ? 'In the real habitat this exact request would now be re-checked by policy and carried out once.'
      : 'In the real habitat the inhabitant would be told no, and nothing would be done.');
    return json(a);
  }
  function kill(body) {
    const rec = killReportEvent ? clone(killReportEvent.data) : null;
    const report = Object.assign({ sessions_revoked: [], calls_cancelled: [], processes_terminated: [], missions_released: [] }, rec || {});
    if (!rec) report.triggered_at = nowIso();
    stopReplay(true);
    S.state.kill = { engaged: true, state: 'stopped', since: nowIso(), reason: (body && body.reason) || 'Owner pressed Stop everything', last: report, report };
    toast(rec
      ? 'Showcase: nothing was running here to stop. The figures shown are the genuine stop report recorded when the kill switch was pressed during the recorded run.'
      : SIM + ' No stop was recorded in this snapshot, so the report is empty.');
    return json(report);
  }
  function resetKill() {
    S.state.kill = { engaged: false, state: 'running', since: null, reason: null, last: S.state.kill.last || null };
    simulated();
    return json({ state: 'running', engaged: false });
  }
  function sendMessage(tid, body) {
    const d = S.thread_details[tid]; if (!d) return json({ detail: 'No such conversation in this recording.' }, 404);
    d.messages = d.messages || [];
    const ts = nowIso(); const mid = 'mis_showcase_' + (++localN);
    const mine = { id: 'msg_showcase_' + (++localN), thread_id: tid, role: 'owner', text: String((body && body.text) || ''), mission_id: null, session_id: null, runtime: null, ts };
    d.messages.push(mine);
    const t = S.threads.find((x) => x.id === tid); if (t) { t.updated_at = ts; if (!t.title || /^New conversation/.test(t.title)) t.title = mine.text.slice(0, 60); }
    setTimeout(() => {
      d.messages.push({ id: 'msg_showcase_' + (++localN), thread_id: tid, role: 'habitat', mission_id: mid, session_id: null, runtime: null, ts: nowIso(),
        text: 'Showcase: no model is connected here, so no inhabitant was summoned and nothing will answer. Your message stays in this browser tab only. To see real turns, open the recorded conversations in the list: every reply there was written by a model-backed inhabitant during the recorded run.' });
      push({ seq: ++S.state.last_seq, ts: nowIso(), kind: 'conversation.habitat_said', mission_id: mid, session_id: null, actor: 'habitat', data: { thread_id: tid, showcase_simulated: true } });
    }, 700);
    return json({ message: mine, mission_id: mid, thread_id: tid });
  }
  function newThread() {
    const ts = nowIso(); const t = { id: 'thr_showcase_' + (++localN), title: 'New conversation (showcase, not recorded)', kind: 'conversation', created_at: ts, updated_at: ts, last: null };
    S.threads.unshift(t); S.thread_details[t.id] = Object.assign({}, t, { messages: [] });
    simulated('This conversation exists only in this tab; no model will answer.');
    return json(t);
  }
  function addMemory(body) {
    const ts = nowIso(); body = body || {};
    const r = { id: 'mem_showcase_' + (++localN), kind: body.kind || 'self_report', domain: body.domain || 'general', occurred_at: ts, subject: body.subject || '', statement: body.statement || '',
      source: 'owner (showcase visitor, illustrative)', evidence_refs: [], confidence: null, status: 'active', tags: ['showcase:illustrative'], valid_from: ts, valid_to: null, superseded_by: null, created_at: ts };
    S.memory.unshift(r); localEvent('memory.added', { record_id: r.id, domain: r.domain, kind: r.kind, source: 'owner' });
    simulated('The note is kept in this tab only and is marked illustrative.');
    return json(r);
  }

  function handlePost(path, body) {
    let m;
    if (path === '/api/kill') return kill(body);
    if (path === '/api/kill/reset') return resetKill();
    if ((m = path.match(/^\/api\/memory\/([^/]+)\/(accept|reject|retract)$/))) return setMemoryStatus(decodeURIComponent(m[1]), m[2]);
    if ((m = path.match(/^\/api\/approvals\/([^/]+)\/(approve|deny)$/))) return decideApproval(decodeURIComponent(m[1]), m[2]);
    if ((m = path.match(/^\/api\/responsibilities\/([^/]+)\/enabled$/))) {
      const r = S.responsibilities.find((x) => x.name === decodeURIComponent(m[1])); if (!r) return json({ detail: 'No such automation.' }, 404);
      r.enabled = !!(body && body.enabled); simulated('The automation is switched only in this tab.'); return json(r);
    }
    if (/^\/api\/responsibilities\/[^/]+\/run$/.test(path)) return refuse('Showcase only: no model is connected, so no mission can start here. Use "Replay the recorded mission" to watch a genuine one.');
    if (path === '/api/settings/proactivity') {
      S.settings = S.settings || {}; const p = S.settings.proactivity = Object.assign({}, S.settings.proactivity || {}, body || {});
      if (body && body.quiet_hours) p.quiet_hours = Object.assign({}, body.quiet_hours);
      simulated('The setting is held in this tab only.'); return json({ proactivity: p });
    }
    if (path === '/api/conversation/runtime') { S.state.conversation_runtime = (body && body.runtime) || 'rotate'; simulated('No runtime will be summoned in the showcase.'); return json({ conversation_runtime: S.state.conversation_runtime }); }
    if (path === '/api/threads') return newThread();
    if ((m = path.match(/^\/api\/threads\/([^/]+)\/messages$/))) return sendMessage(decodeURIComponent(m[1]), body);
    if (path === '/api/memory') return addMemory(body);
    if (path === '/api/ingest') return refuse('Showcase only: files are not uploaded or read here. In the real habitat this file would be parsed into dated, attributed records.');
    if (path === '/api/relationships') return refuse('Showcase only: recording a new connection needs the habitat process. The connections shown were recorded in the real run.');
    if (/^\/api\/world\//.test(path)) return refuse('Showcase only: this is a recording of the owner\'s world, so it cannot be changed here. In the real habitat this would be recorded as the owner\'s change.');
    if (/^\/api\/connections\//.test(path)) return refuse('Showcase only: connections are shown as recorded and cannot be exercised without the habitat process.');
    return refuse('Showcase only: this action needs the habitat process, which is not running here.');
  }

  // ── fetch / EventSource replacement ──────────────────────────────
  window.fetch = async function (input, init) {
    const raw = typeof input === 'string' ? input : (input && input.url) || String(input);
    let url; try { url = new URL(raw, location.href); } catch (_) { return realFetch(input, init); }
    if (url.origin !== location.origin || !url.pathname.startsWith('/api/')) return realFetch(input, init);
    await ready;
    const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    try {
      if (method === 'GET') return handleGet(url.pathname, url.searchParams);
      let body = null; try { body = init && init.body ? JSON.parse(init.body) : null; } catch (_) { body = null; }
      return handlePost(url.pathname, body);
    } catch (e) {
      return json({ detail: 'Showcase only: this could not be answered from the recording.' }, 404);
    }
  };

  function FakeEventSource(url) {
    this.url = String(url); this.readyState = 0; this.onopen = null; this.onmessage = null; this.onerror = null; this.withCredentials = false;
    streams.add(this);
    ready.then(() => setTimeout(() => { if (this.readyState === 2) return; this.readyState = 1; if (typeof this.onopen === 'function') this.onopen({ type: 'open' }); }, 0));
  }
  FakeEventSource.prototype._deliver = function (ev) { if (this.readyState === 1 && typeof this.onmessage === 'function') this.onmessage({ type: 'message', data: JSON.stringify(ev), lastEventId: String(ev.seq) }); };
  FakeEventSource.prototype.close = function () { this.readyState = 2; streams.delete(this); };
  FakeEventSource.prototype.addEventListener = function (type, fn) { if (type === 'message') this.onmessage = fn; else if (type === 'open') this.onopen = fn; else if (type === 'error') this.onerror = fn; };
  FakeEventSource.prototype.removeEventListener = function () {};
  FakeEventSource.CONNECTING = 0; FakeEventSource.OPEN = 1; FakeEventSource.CLOSED = 2;
  window.EventSource = function (url, cfg) {
    let u; try { u = new URL(url, location.href); } catch (_) { u = null; }
    if (u && u.origin === location.origin && u.pathname === '/events') return new FakeEventSource(url);
    return new RealEventSource(url, cfg);
  };

  // ── replay of the recorded mission ───────────────────────────────
  function pickReplayMission() {
    const byMission = new Map();
    for (const e of S.events) if (e.mission_id) { if (!byMission.has(e.mission_id)) byMission.set(e.mission_id, []); byMission.get(e.mission_id).push(e); }
    const released = new Set(); // missions interrupted by the recorded stop make a less clear replay
    for (const e of S.events) if (e.kind === 'kill.completed') for (const id of (e.data && e.data.missions_released) || []) released.add(id);
    const score = (m) => { const ev = byMission.get(m.id) || []; if (ev.length < 4) return -1; return (ev.some((e) => /^session\.(revoked|killed)$/.test(e.kind)) || released.has(m.id) ? -300 : 0) + (m.responsibility === 'vault_steward' ? 1000 : 0) + (ev.some((e) => e.kind === 'mission.verified') ? 500 : 0) + (m.state === 'completed' ? 250 : 0) + Math.min(ev.length, 200); };
    let best = null, bs = 0;
    for (const m of S.missions) { const sc = score(m); if (sc > bs) { best = m; bs = sc; } }
    return best ? { mission: best, events: byMission.get(best.id) } : null;
  }
  function startReplay() {
    if (!S.replayMission) { toast('Showcase: no complete mission was recorded in this snapshot to replay.'); return; }
    if (S.state.kill.engaged) { toast('Everything is stopped. Press Resume, then replay.'); return; }
    stopReplay(true);
    const { mission, events } = S.replayMission;
    const t0 = Date.parse(events[0].ts), t1 = Date.parse(events[events.length - 1].ts);
    const real = Math.max(1, (t1 - t0) / 1000); const speed = Math.max(1, Math.round(real / 30));
    replay = { mission, events, i: 0, speed, cursor: events[0].seq - 1, phase: null, inflight: new Map(), timer: null, real };
    location.hash = '#/activity?mission=' + encodeURIComponent(mission.id);
    renderBar();
    const step = () => {
      if (!replay) return;
      const ev = replay.events[replay.i]; replay.cursor = ev.seq; track(ev); push(ev); replay.i += 1; renderBar();
      if (replay.i >= replay.events.length) { replay.timer = setTimeout(() => stopReplay(false), 900); return; }
      const gap = (Date.parse(replay.events[replay.i].ts) - Date.parse(ev.ts)) / replay.speed;
      replay.timer = setTimeout(step, Math.max(90, Math.min(1600, gap || 0)));
    };
    replay.timer = setTimeout(step, 900); // let Activity mount and read the ledger without the mission first
  }
  function track(ev) {
    const d = ev.data || {}; const k = ev.kind;
    const mp = k.match(/^mission\.(created|claimed|reported|completed|failed|blocked|released)$/);
    if (mp) replay.phase = { created: 'pending', released: 'pending' }[mp[1]] || mp[1];
    else if (!replay.phase) replay.phase = 'pending';
    const id = d.call_id || d.request_id || d.reservation_id || (d.capability || d.model || '') + ':' + (ev.session_id || '');
    if (k === 'capability.started') replay.inflight.set('c' + id, { call_id: d.call_id || id, session_id: ev.session_id, mission_id: ev.mission_id, kind: 'capability', name: d.capability || d.name || '', phase: 'in_flight', started_at: ev.ts });
    else if (/^capability\.(completed|failed|denied|cancelled)$/.test(k)) replay.inflight.delete('c' + id);
    else if (k === 'inference.reserved') replay.inflight.set('i' + (ev.session_id || ''), { call_id: d.call_id || id, session_id: ev.session_id, mission_id: ev.mission_id, kind: 'inference', name: d.model || S.state.model || '', phase: 'in_flight', started_at: ev.ts });
    else if (/^inference\.(settled|released|failed|cancelled)$/.test(k)) replay.inflight.delete('i' + (ev.session_id || ''));
    else if (/^session\.(exited|revoked|expired)$/.test(k)) replay.inflight.clear();
  }
  function stopReplay(silent) {
    if (!replay) return;
    clearTimeout(replay.timer);
    const unfinished = replay.i < replay.events.length; const r = replay; replay = null;
    if (unfinished) { // close the open session in the UI, then let views reread the full recording
      const last = r.events.slice(0, r.i).reverse().find((e) => e.session_id);
      if (last) push({ seq: last.seq, ts: nowIso(), kind: 'session.exited', mission_id: r.mission.id, session_id: last.session_id, actor: 'habitat', data: { showcase_simulated: true, note: 'Replay stopped by the visitor' } });
      for (const e of r.events.slice(r.i)) push(e);
    }
    renderBar();
    if (!silent) toast('Replay finished. Everything shown is the recorded run again.');
  }

  // ── showcase bar and About panel ─────────────────────────────────
  let bar = null, about = null;
  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) { if (k === 'text') n.textContent = v; else if (k.startsWith('on')) n.addEventListener(k.slice(2), v); else n.setAttribute(k, v); }
    for (const c of kids) if (c != null) n.append(c);
    return n;
  }
  function renderBar() {
    if (!bar) return;
    const msg = bar.querySelector('.sc-msg'), act = bar.querySelector('.sc-actions');
    if (replay) {
      const title = (replay.mission.responsibility || 'mission').replace(/_/g, ' ');
      msg.textContent = `Replay of a recorded run, ${replay.speed}× speed · ${title} · event ${Math.min(replay.i, replay.events.length)} of ${replay.events.length}`;
      act.replaceChildren(el('button', { type: 'button', class: 'sc-btn', text: 'Stop replay', onclick: () => stopReplay(false) }), aboutBtn());
      bar.classList.add('playing');
    } else {
      msg.textContent = 'You are exploring a recorded habitat. Odile Pemberthy is fictional.';
      act.replaceChildren(el('button', { type: 'button', class: 'sc-btn primary', text: 'Replay the recorded mission', onclick: () => ready.then(startReplay) }), aboutBtn());
      bar.classList.remove('playing');
    }
  }
  const aboutBtn = () => el('button', { type: 'button', class: 'sc-btn', text: 'About this showcase', onclick: openAbout });
  function mountBar() {
    if (sessionStorage.getItem('showcase.bar') === 'closed') { mountChip(); return; }
    bar = el('div', { class: 'sc-bar', role: 'region', 'aria-label': 'Showcase' },
      el('span', { class: 'sc-dot', 'aria-hidden': 'true' }), el('span', { class: 'sc-msg' }), el('span', { class: 'sc-actions' }),
      el('button', { type: 'button', class: 'sc-x', 'aria-label': 'Dismiss the showcase bar', title: 'Dismiss (it stays available from the corner)', text: '×', onclick: () => { sessionStorage.setItem('showcase.bar', 'closed'); bar.remove(); bar = null; document.documentElement.classList.remove('sc-has-bar'); mountChip(); } }));
    document.body.prepend(bar); document.documentElement.classList.add('sc-has-bar'); renderBar();
  }
  function mountChip() {
    const chip = el('button', { type: 'button', class: 'sc-chip', title: 'Show the showcase bar', text: 'Showcase', onclick: () => { sessionStorage.removeItem('showcase.bar'); chip.remove(); mountBar(); } });
    document.body.append(chip);
  }
  function openAbout() {
    if (about) { about.remove(); about = null; }
    const meta = S.meta || {}; const c = meta.counts || {};
    const sec = (title, items) => el('section', null, el('h3', { text: title }), el('ul', null, ...items.map((t) => el('li', { text: t }))));
    const close = () => { if (about) { about.remove(); about = null; } };
    const link = el('a', { href: REPO, target: '_blank', rel: 'noopener noreferrer', text: REPO.replace('https://', '') });
    about = el('div', { class: 'sc-scrim', onclick: (e) => { if (e.target === about) close(); } },
      el('div', { class: 'sc-panel', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'About this showcase' },
        el('header', null, el('h2', { text: 'About this showcase' }), el('button', { type: 'button', class: 'sc-x', 'aria-label': 'Close', text: '×', onclick: close })),
        el('p', { class: 'sc-lede', text: 'This is the actual Cognitive Habitat interface, served as static files with no habitat process behind it. Every screen is answered from a snapshot taken from a real local habitat after it had been running.' }),
        sec('Genuine recording', [
          `Conversations, missions, approvals and all ${c.events || ''} ledger events were produced by a real, model-backed local run and are shown unaltered, apart from local file paths being replaced with /habitat/…`,
          'Inhabitant replies, tool calls, policy decisions, verification results, spend figures and the stop report are the recorded ones.',
          'The replay sends the recorded mission\'s ledger events through the interface again, in order, at compressed speed.']),
        sec('Synthetic', [
          'Odile Pemberthy is a fictional person. Her sleep, activity, journal, calendar, tasks and notes are synthetic sample data generated for the habitat.',
          'The home is a labelled, stateful simulation. No real devices, accounts or services are involved.']),
        sec('Simulated in your browser', [
          'Accepting or rejecting a memory record, allowing or refusing an approval, switching an automation, proactivity settings, keeping a note, Stop everything and Resume change only this tab, and say so when you use them.',
          'Sending a message shows your message and a note from the habitat; no model answers.',
          'Reload the page to return to the recording.']),
        sec('Not available here', [
          'No model is connected, so no inhabitant can be summoned and no new mission can run.',
          'Uploading files, changing the calendar, tasks or home, exercising connections, and the earlier interface need the habitat process.']),
        el('p', { class: 'sc-foot' }, 'Source, safety notes and how to run the real habitat: ', link),
        el('p', { class: 'sc-foot sc-dim', text: `Snapshot built ${meta.built_at || ''}${meta.instance ? ' from ' + meta.instance : ''}.` })));
    document.body.append(about); about.querySelector('.sc-x').focus();
  }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && about) { about.remove(); about = null; } });

  // Links that lead to server-rendered pages of the real habitat: explain instead of leaving.
  document.addEventListener('click', (e) => {
    const a = e.target && e.target.closest && e.target.closest('a[href]'); if (!a) return;
    const href = a.getAttribute('href');
    if (href === '/classic' || href === '/activity' || /^\/(classic|activity|events|api)\b/.test(href)) {
      e.preventDefault(); e.stopPropagation();
      toast(href.startsWith('/classic') ? 'Showcase only: the earlier interface is rendered by the habitat process and is not part of this recording.' : 'Showcase only: the raw ledger monitor is served by the habitat process. The Activity workspace here shows the same recorded ledger.');
    }
  }, true);

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mountBar); else mountBar();
  window.__showcase = { ready, startReplay, stopReplay: () => stopReplay(false), openAbout, isReplaying: () => !!replay };
})();
