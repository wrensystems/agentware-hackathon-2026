// Activity: the operational centre. Everything here is derived from the ledger stream and the owner API.

const CSS = `
.v-activity{display:flex;flex-direction:column;gap:var(--s7)}
.v-activity .a-head{display:flex;flex-direction:column;gap:var(--s3)}
.v-activity .a-figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:var(--s5) var(--s6);border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:var(--s4) 0}
.v-activity .a-fig{display:flex;flex-direction:column;gap:2px;min-width:110px}
.v-activity .a-fig b{font:400 28px/1.1 var(--font-display);font-variant-numeric:tabular-nums}
.v-activity .a-fig span{font-size:12px;color:var(--ink-3)}
.v-activity .a-cols,.v-activity .a-left{display:flex;flex-direction:column;gap:var(--s7);min-width:0}
.v-activity .a-right{min-width:0}
@media (min-width:1500px){
.v-activity .a-cols{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:var(--s7) var(--s8);align-items:start}
.v-activity .a-right{position:sticky;top:var(--s4);max-height:calc(100vh - 120px);overflow:auto;padding-right:var(--s2)}
}
@media (min-width:2200px){.v-activity .a-cols{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:var(--s7) calc(var(--s8) + var(--s6))}}
.v-activity .a-sec{display:flex;flex-direction:column;gap:var(--s4)}
.v-activity .a-sechead{display:flex;justify-content:space-between;align-items:baseline;gap:var(--s4);flex-wrap:wrap}
.v-activity .a-now{border-left:2px solid var(--accent);padding:var(--s2) 0 var(--s2) var(--s4);display:flex;flex-direction:column;gap:var(--s1)}
.v-activity .a-now.idle{border-left-color:var(--line-strong)}
.v-activity .a-now .who{font:400 20px/1.3 var(--font-display)}
.v-activity .a-pulse{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--accent);margin-right:var(--s2);animation:v-activity-pulse 1.8s var(--ease) infinite}
@keyframes v-activity-pulse{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.v-activity .a-pulse{animation:none}}
.v-activity .a-meta{font-size:13px;color:var(--ink-3)}
.v-activity .a-meta b{font-weight:500;color:var(--ink-2)}
.v-activity .a-need{display:flex;justify-content:space-between;gap:var(--s4);align-items:flex-start;padding:var(--s3) 0;border-top:1px solid var(--line)}
.v-activity .a-need:first-child{border-top:0}
.v-activity .a-story{border-top:1px solid var(--line)}
.v-activity .a-story:last-child{border-bottom:1px solid var(--line)}
.v-activity .a-story>summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:1fr auto;gap:var(--s2) var(--s4);padding:var(--s4) 0;align-items:baseline}
.v-activity .a-story>summary::-webkit-details-marker{display:none}
.v-activity .a-story>summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.v-activity .a-story .hl{font:400 18px/1.35 var(--font-display);color:var(--ink)}
.v-activity .a-out{font-size:13px;white-space:nowrap}
.v-activity .a-out.ok{color:var(--ok)}.v-activity .a-out.bad{color:var(--danger)}.v-activity .a-out.wait{color:var(--attention)}
.v-activity .a-steps{display:grid;grid-template-columns:132px 1fr;gap:var(--s2) var(--s4);padding:0 0 var(--s5) 0;font-size:14px}
.v-activity .a-steps dt{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3);padding-top:3px}
.v-activity .a-steps dd{margin:0;color:var(--ink-2);max-width:68ch;overflow-wrap:anywhere}
.v-activity .a-steps dd.refused{color:var(--danger)}
.v-activity .a-steps dd .why{display:block;color:var(--ink-3);font-size:13px}
.v-activity .seg{flex-wrap:wrap}
.v-activity .a-tools{display:flex;gap:var(--s3);flex-wrap:wrap;align-items:center}
.v-activity .a-tools select{font:inherit;font-size:13px;padding:4px 8px;border:1px solid var(--line-strong);border-radius:var(--r1);background:var(--surface);color:var(--ink);max-width:260px}
.v-activity .a-trail{display:flex;flex-direction:column}
.v-activity .a-ev{display:grid;grid-template-columns:76px 96px 1fr;gap:var(--s3);padding:7px 0;border:0;border-top:1px solid var(--line);background:none;font:inherit;font-size:14px;text-align:left;color:var(--ink-2);cursor:pointer;align-items:baseline;transition:background var(--dur) var(--ease)}
.v-activity .a-ev:hover{background:var(--surface-2)}
.v-activity .a-ev:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.v-activity .a-ev .t{font-size:12px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.v-activity .a-ev .w{font-size:12px;color:var(--ink-3)}
.v-activity .a-ev .s{overflow-wrap:anywhere}
.v-activity .a-ev.bad .s{color:var(--danger)}.v-activity .a-ev.warn .s{color:var(--attention)}.v-activity .a-ev.strong .s{color:var(--ink)}
.v-activity .a-day{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3);padding:var(--s4) 0 var(--s2)}
.v-activity .a-kill{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--s5);border-top:1px solid var(--line);padding-top:var(--s4)}
.v-activity .a-kill div b{display:block;font:400 24px/1.1 var(--font-display)}
.v-activity .a-kill div span{font-size:13px;color:var(--ink-3)}
.v-activity .a-usage{width:100%;border-collapse:collapse;font-size:14px}
.v-activity .a-usage th{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3);font-weight:500;text-align:right;padding:var(--s2) 0;border-bottom:1px solid var(--line)}
.v-activity .a-usage td{padding:var(--s2) 0;border-bottom:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums}
.v-activity .a-usage th:first-child,.v-activity .a-usage td:first-child{text-align:left}
.v-activity .a-bar{height:4px;background:var(--surface-2);border-radius:2px;overflow:hidden;max-width:420px}
.v-activity .a-bar i{display:block;height:100%;background:var(--accent)}
.v-activity .a-bar.over i{background:var(--danger)}
.v-activity-ins{display:flex;flex-direction:column;gap:var(--s4);font-size:14px}
.v-activity-ins dl{display:grid;grid-template-columns:120px 1fr;gap:var(--s2) var(--s3);margin:0}
.v-activity-ins dt{font-size:12px;color:var(--ink-3)}
.v-activity-ins dd{margin:0;overflow-wrap:anywhere}
.v-activity-ins pre{font:12px/1.5 var(--font-mono);background:var(--surface-2);padding:var(--s3);border-radius:var(--r1);white-space:pre-wrap;overflow-wrap:anywhere;margin:0;max-height:340px;overflow:auto}
.v-activity-ins .mono{font:12px var(--font-mono)}
.v-activity-ins .trail button{display:block;width:100%;text-align:left;border:0;border-top:1px solid var(--line);background:none;font:inherit;font-size:13px;padding:6px 0;color:var(--ink-2);cursor:pointer}
`;

const TOOL = {
  orient: 'took its bearings', source_read: 'read the source', vault_search: 'searched the vault', vault_read: 'read a vault note',
  vault_write_note: 'wrote a note to the vault', web_search: 'searched the web', web_fetch: 'fetched a web page', say: 'spoke to you',
  remember: 'proposed something to remember', flag: 'raised a flag', checkpoint: 'saved its progress', report: 'reported back',
  memory_search: 'searched what the habitat knows about you', memory_get: 'read a record about you', life_timeline: 'looked at your records over time',
  calendar_list: 'looked at your calendar', calendar_add: 'added a calendar event', calendar_move: 'moved a calendar event',
  calendar_cancel: 'cancelled a calendar event', task_list: 'looked at your tasks', task_add: 'added a task', task_update: 'changed a task',
  task_raise: 'raised a task', home_state: 'looked at the simulated home', home_set: 'changed a device in the simulated home',
  conversation_history: 'reread the conversation',
};
const tool = (n) => TOOL[n] || `used ${String(n || 'a tool').replace(/_/g, ' ')}`;
const cap1 = (s) => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const clip = (s, n = 140) => { s = String(s ?? ''); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
const nice = (s) => String(s || '').replace(/[_.]/g, ' ');

const DECISIONS = new Set(['capability.denied', 'policy.denied', 'policy.error', 'inference.refused', 'approval.requested', 'approval.granted',
  'approval.denied', 'approval.used', 'mission.verified', 'flag.raised', 'kill.triggered', 'kill.completed', 'kill.reset']);

const NOISE = new Set(['capability.requested', 'capability.started', 'inference.reserved', 'habitat.note', 'mission.claimed', 'memory.served', 'mission.checkpointed']);

function category(e) {
  const k = e.kind;
  const cats = [];
  if (DECISIONS.has(k)) cats.push('decisions');
  if (k.startsWith('capability.')) cats.push('tools');
  if (k.startsWith('inference.')) cats.push('model');
  if (k === 'world.changed' || k === 'memory.added' || k === 'memory.proposed') cats.push('world');
  if (e.actor === 'owner') cats.push('owner');
  return cats;
}

function describe(e) {
  const d = e.data || {};
  switch (e.kind) {
    case 'trigger.fired': return [`Something set ${nice(d.responsibility)} going: ${clip(d.objective, 110)}`];
    case 'mission.created': return ['A mission was created', 'strong'];
    case 'mission.claimed': return [`The mission was taken up (attempt ${d.attempt ?? 1})`];
    case 'mission.checkpointed': return [`Progress saved; next: ${clip(d.next_intent || 'not stated', 90)}`];
    case 'mission.reported': return [`Reported ${nice(d.outcome || 'back')}: ${clip(d.summary, 120)}`];
    case 'mission.verified': return d.passed ? [`The habitat verified the result (${(d.checks || []).length} checks passed)`, 'strong']
      : [`Verification failed: ${(d.checks || []).filter((c) => !c.passed).map((c) => nice(c.name)).join(', ') || 'see checks'}`, 'bad'];
    case 'mission.completed': return ['Mission completed', 'strong'];
    case 'mission.failed': return [`Mission failed${d.reason ? ': ' + clip(d.reason, 110) : ''}`, 'bad'];
    case 'mission.blocked': return [`Mission blocked${d.reason ? ': ' + clip(d.reason, 110) : ''}`, 'warn'];
    case 'session.issued': return [`An inhabitant was summoned (${d.runtime || 'runtime not recorded'}${d.model && d.model !== 'none' ? ', ' + d.model : ''})`];
    case 'session.exited': return [`The inhabitant left (exit ${d.exit_code ?? 'not recorded'})`];
    case 'session.revoked': return ['The inhabitant’s session was revoked', 'warn'];
    case 'capability.requested': return [`Asked to: ${tool(d.capability)}`];
    case 'capability.started': return [`Began: ${tool(d.capability)}`];
    case 'capability.completed': return [`${cap1(tool(d.capability))}`, 'strong'];
    case 'capability.failed': return [`Could not: ${tool(d.capability)} (${clip(d.error, 90)})`, 'warn'];
    case 'capability.cancelled': return [`Cancelled while ${nice(d.phase || 'running')}: ${tool(d.capability)}`, 'warn'];
    case 'capability.denied': return [`Refused: ${tool(d.capability)}. ${clip(d.reason, 110)}`, 'bad'];
    case 'policy.denied': return [`Refused by policy${d.capability ? ' (' + nice(d.capability) + ')' : ''}: ${clip(d.reason, 110)}`, 'bad'];
    case 'policy.error': return [`Policy error: ${clip(d.reason || d.error, 110)}`, 'bad'];
    case 'inference.reserved': return [`Model call reserved on ${d.model || 'the model'}`];
    case 'inference.settled': return [`Model call finished on ${d.model || 'the model'}${d.cost_usd != null ? ', $' + Number(d.cost_usd).toFixed(4) : ''}`];
    case 'inference.refused': return [`Model call refused: ${clip(d.reason, 110)}`, 'bad'];
    case 'inference.aborted': return [`Model call aborted (${clip(d.reason, 80)})`, 'warn'];
    case 'memory.served': return [`${(d.record_ids || []).length} records about you were given as context`];
    case 'memory.proposed': return [`Proposed to remember: ${clip(d.statement, 110)}`];
    case 'memory.added': return [`A ${nice(d.kind || 'record')} was added to ${d.domain || 'memory'}`];
    case 'flag.raised': return [`Flag raised (${nice(d.kind)}): ${clip(d.description, 110)}`, 'warn'];
    case 'kill.triggered': return [`Stop pressed${d.reason ? ': ' + clip(d.reason, 90) : ''}`, 'bad'];
    case 'kill.completed': return [`Stop finished: ${(d.sessions_revoked || []).length} sessions revoked, ${(d.calls_cancelled || []).length} calls cancelled`, 'bad'];
    case 'kill.reset': return ['The habitat was re-armed'];
    case 'conversation.owner_said': return [`You wrote: “${clip(d.text, 110)}”`, 'strong'];
    case 'conversation.inhabitant_said': return [`Said to you: “${clip(d.text, 110)}”`, 'strong'];
    case 'conversation.habitat_said': return [`Habitat notice: ${clip(d.text, 110)}`];
    case 'world.changed': return [`${cap1(nice(d.organ))}${d.simulated ? ' (simulated)' : ''}: ${nice(d.change)}${d.detail && d.detail.title ? ' “' + clip(d.detail.title, 70) + '”' : ''}`, 'strong'];
    case 'approval.requested': return [`Needs your decision: ${tool(d.capability)}. ${clip(d.reason, 90)}`, 'warn'];
    case 'approval.granted': return ['You approved a request', 'strong'];
    case 'approval.denied': return ['You denied a request', 'strong'];
    case 'approval.used': return ['An approved request was carried out, once'];
    case 'perception.observed': return [`A file arrived: ${clip(d.source_name, 80)}${(d.quarantined || []).length ? ` (${d.quarantined.length} passages quarantined)` : ''}`];
    case 'habitat.note': return [cap1(clip(d.message, 130))];
    default: return [cap1(nice(e.kind))];
  }
}

export default {
  id: 'activity',
  title: 'Activity',
  mount(root, ctx) {
    const { h, fmt } = ctx;
    if (!document.querySelector('style[data-view="activity"]')) {
      const st = document.createElement('style'); st.dataset.view = 'activity'; st.textContent = CSS; document.head.append(st);
    }
    let events = []; const seen = new Set();
    let missions = []; let approvals = []; let caps = {}; let loaded = false;
    let filter = 'key'; let missionFilter = (ctx.params && ctx.params.mission) || ''; let shown = 60; let storiesShown = 8;
    const openStories = new Set(); let firstOpenSet = false;
    let alive = true; let raf = 0; let refetchTimer = 0;

    const elHead = h('div', { class: 'a-head' });
    const elFigs = h('div', { class: 'a-figs' });
    const elNow = h('section', { class: 'a-sec' });
    const elNeed = h('section', { class: 'a-sec' });
    const elStories = h('section', { class: 'a-sec' });
    const elTrail = h('section', { class: 'a-sec' });
    const elUsage = h('section', { class: 'a-sec' });
    const elKill = h('section', { class: 'a-sec' });
    elHead.append(
      h('div', { class: 'eyebrow' }, 'Activity'),
      h('h1', { class: 'display' }, 'What is happening here'),
      h('p', { class: 'lede' }, 'Who is inhabiting the habitat, what they were asked to do, what they did, what was refused, and what it cost. Every line comes from the habitat’s own ledger.'),
    );
    root.append(elHead, elFigs, h('div', { class: 'a-cols' }, h('div', { class: 'a-left' }, elNow, elNeed, elStories, elUsage, elKill), h('div', { class: 'a-right' }, elTrail)));

    const add = (e) => { if (!e || seen.has(e.seq)) return false; seen.add(e.seq); events.push(e); return true; };
    const schedule = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; if (alive) render(); }); };
    const who = (e) => e.actor === 'owner' ? 'You' : e.actor === 'habitat' ? 'Habitat' : String(e.actor || '').startsWith('inhabitant') ? 'Inhabitant' : cap1(e.actor || '');
    const missionOf = (id) => missions.find((m) => m.id === id);

    function sessions() {
      const map = new Map();
      for (const e of events) {
        if (!e.session_id) continue;
        let s = map.get(e.session_id);
        if (!s) { s = { id: e.session_id, mission_id: e.mission_id, started: e.ts, ended: null, cost: 0, calls: 0, current: null, last: null }; map.set(e.session_id, s); }
        const d = e.data || {};
        if (e.kind === 'session.issued') { s.runtime = d.runtime; s.model = d.model; s.started = e.ts; }
        if (e.kind === 'session.exited' || e.kind === 'session.revoked') s.ended = e.ts;
        if (e.kind === 'inference.settled') { s.cost += Number(d.cost_usd || 0); s.calls += 1; }
        if (e.kind === 'capability.started') s.current = d.capability;
        if (['capability.completed', 'capability.failed', 'capability.cancelled', 'capability.denied'].includes(e.kind)) { s.current = null; s.last = d.capability; }
        if (e.mission_id) s.mission_id = e.mission_id;
      }
      return [...map.values()];
    }

    function headline(m, evs) {
      const c = m.context || {};
      if (c.trigger === 'conversation') return c.query_text ? `You wrote: “${clip(c.query_text, 120)}”` : 'You wrote a message';
      if (c.trigger === 'inbox') return `A file arrived in the inbox: ${c.source_name || 'unnamed file'}`;
      return cap1(clip(m.objective || nice(m.responsibility), 140));
    }
    function triggerLine(m) {
      const c = m.context || {};
      if (c.trigger === 'conversation') return 'You said something in conversation.';
      if (c.trigger === 'inbox') return `A file was dropped in the inbox${c.source_name ? ' (' + c.source_name + ')' : ''}.`;
      if (c.trigger === 'schedule') return 'The habitat’s own schedule came due.';
      if (c.trigger === 'detect') return 'The habitat noticed something in your records.';
      if (c.trigger === 'manual' || c.trigger === 'owner') return 'You asked for it to run now.';
      return c.trigger ? `Trigger: ${nice(c.trigger)}.` : 'Not recorded.';
    }
    function counted(names) {
      const m = new Map(); for (const n of names) m.set(n, (m.get(n) || 0) + 1);
      return [...m.entries()].map(([n, c]) => tool(n) + (c > 1 ? ` ×${c}` : '')).join(', ');
    }
    function outcome(m) {
      const s = m.state;
      if (s === 'completed') return ['Completed', 'ok'];
      if (s === 'failed') return ['Failed', 'bad'];
      if (s === 'blocked') return ['Blocked', 'wait'];
      if (s === 'cancelled') return ['Cancelled', 'bad'];
      if (s === 'claimed') return ['In progress', 'wait'];
      if (s === 'reported') return ['Awaiting verification', 'wait'];
      return [cap1(nice(s || 'pending')), 'wait'];
    }

    function story(m) {
      const evs = events.filter((e) => e.mission_id === m.id);
      const looked = []; const did = []; const refused = []; const failed = [];
      let verified = null; let cost = 0; let modelCalls = 0; let runtime = null; let model = null; let said = 0;
      for (const e of evs) {
        const d = e.data || {};
        if (e.kind === 'capability.completed') { if (d.capability === 'say') said += 1; else if (d.capability === 'checkpoint' || d.capability === 'report') { /* mission bookkeeping, shown elsewhere */ } else (caps[d.capability] && caps[d.capability].effectful ? did : looked).push(d.capability); }
        else if (e.kind === 'capability.denied' || e.kind === 'policy.denied' || e.kind === 'inference.refused') refused.push(e);
        else if (e.kind === 'capability.failed') failed.push(e);
        else if (e.kind === 'mission.verified') verified = d;
        else if (e.kind === 'inference.settled') { cost += Number(d.cost_usd || 0); modelCalls += 1; }
        else if (e.kind === 'session.issued') { runtime = d.runtime; model = d.model; }
      }
      const [oText, oTone] = outcome(m);
      const first = evs[0]; const last = evs[evs.length - 1];
      const secs = first && last ? (new Date(last.ts) - new Date(first.ts)) / 1000 : null;
      const dl = h('dl', { class: 'a-steps' });
      const row = (label, node, cls) => dl.append(h('dt', {}, label), h('dd', { class: cls || '' }, node));
      row('Started by', triggerLine(m));
      row('Asked to', m.objective || 'Not recorded.');
      row('Looked at', looked.length ? cap1(counted(looked)) + '.' : 'Nothing recorded.');
      const didParts = [];
      if (did.length) didParts.push(cap1(counted(did)));
      if (said) didParts.push(`${did.length ? 'spoke' : 'Spoke'} to you${said > 1 ? ' ×' + said : ''}`);
      row('Did', didParts.length ? didParts.join('; ') + '.' : 'Changed nothing.');
      if (refused.length) {
        const dd = h('dd', { class: 'refused' });
        for (const e of refused) dd.append(h('div', {}, cap1(e.data.capability ? tool(e.data.capability) : 'a model call') + ' was refused.', h('span', { class: 'why' }, `${e.data.reason || 'No reason recorded.'}${e.data.rule ? ' Rule: ' + e.data.rule : ''}`)));
        dl.append(h('dt', {}, 'Refused'), dd);
      } else row('Refused', 'Nothing was refused.');
      if (failed.length) row('Did not work', failed.map((e) => `${cap1(tool(e.data.capability))}: ${clip(e.data.error, 100)}`).join(' · '));
      if (verified) {
        const checks = verified.checks || []; const bad = checks.filter((c) => !c.passed);
        row('Verified', verified.passed ? `Passed ${checks.length} of ${checks.length} habitat checks: ${checks.map((c) => nice(c.name)).join(', ')}.`
          : `Failed ${bad.length} of ${checks.length} checks: ${bad.map((c) => `${nice(c.name)} (${c.detail})`).join('; ')}.`);
      } else row('Verified', ['completed', 'failed'].includes(m.state) ? 'No verification was recorded.' : 'Not yet.');
      if (m.summary) row('Its report', clip(m.summary, 260));
      row('Cost', `${modelCalls ? fmt.money(cost) + ' across ' + modelCalls + ' model call' + (modelCalls > 1 ? 's' : '') : 'No model calls, no cost'}${secs != null ? ' · ' + fmt.duration(Math.max(1, secs)) : ''}${runtime ? ' · ' + runtime + ' runtime' : ''}${model && model !== 'none' ? ' · ' + model : ''}.`);
      dl.append(h('dt', {}, ''), h('dd', {}, h('div', { class: 'row' },
        h('button', { class: 'btn quiet', onclick: () => inspectMission(m, evs) }, 'Evidence'),
        h('button', { class: 'btn quiet', onclick: () => { missionFilter = m.id; filter = 'key'; shown = 60; render(); elTrail.scrollIntoView({ behavior: 'smooth', block: 'start' }); } }, 'Show in audit trail'))));
      const det = h('details', { class: 'a-story', open: openStories.has(m.id) },
        h('summary', {},
          h('span', { class: 'hl' }, headline(m, evs)),
          h('span', { class: `a-out ${oTone}` }, oText),
          h('span', { class: 'a-meta' }, `${fmt.rel(m.created_at)} · ${cap1(nice(m.responsibility))}${refused.length ? ` · ${refused.length} refused` : ''}`)),
        dl);
      det.addEventListener('toggle', () => { if (det.open) openStories.add(m.id); else openStories.delete(m.id); });
      return det;
    }

    function pre(obj) { return h('pre', {}, JSON.stringify(obj, null, 2)); }
    function inspectEvent(e) {
      const d = e.data || {}; const r = d.receipt || null;
      const dl = h('dl', {});
      const row = (k, v, mono) => { if (v == null || v === '') return; dl.append(h('dt', {}, k), h('dd', { class: mono ? 'mono' : '' }, String(v))); };
      row('When', `${fmt.dayTime(e.ts)} (${e.ts})`);
      row('Who', e.actor); row('Kind', e.kind, true); row('Ledger entry', '#' + e.seq, true);
      row('Mission', e.mission_id, true); row('Session', e.session_id, true);
      row('Capability', d.capability); row('Call', d.call_id, true);
      row('Policy rule', d.rule, true); row('Reason', d.reason);
      if (r) { row('Receipt', r.id, true); row('Finished', r.finished_at); row('Arguments digest', r.args_digest, true); row('Result digest', r.result_digest, true); row('Idempotency key', r.idempotency_key, true); row('External reference', r.external_ref, true); }
      if (d.latency_ms != null) row('Latency', d.latency_ms + ' ms');
      if (d.cost_usd != null) row('Cost', '$' + Number(d.cost_usd).toFixed(6));
      const node = h('div', { class: 'v-activity-ins' }, h('p', {}, describe(e)[0]), dl);
      if (d.args_shape) node.append(h('div', { class: 'eyebrow' }, 'Arguments (shape only)'), pre(d.args_shape));
      if (d.args_preview && Object.keys(d.args_preview).length) node.append(h('div', { class: 'eyebrow' }, 'Arguments preview'), pre(d.args_preview));
      if (d.usage) node.append(h('div', { class: 'eyebrow' }, 'Token usage'), pre(d.usage));
      if (d.checks) node.append(h('div', { class: 'eyebrow' }, 'Verification checks'), pre(d.checks));
      node.append(h('div', { class: 'eyebrow' }, 'Full ledger record'), pre(e));
      ctx.inspect('Ledger entry', node);
    }
    function inspectMission(m, evs) {
      const dl = h('dl', {});
      const row = (k, v, mono) => { if (v == null || v === '') return; dl.append(h('dt', {}, k), h('dd', { class: mono ? 'mono' : '' }, String(v))); };
      row('Mission', m.id, true); row('Automation', nice(m.responsibility)); row('State', m.state); row('Outcome', m.outcome);
      row('Attempt', m.attempt); row('Created', m.created_at); row('Updated', m.updated_at); row('Observation', m.observation_id, true);
      const trail = h('div', { class: 'trail' });
      for (const e of evs) trail.append(h('button', { onclick: () => inspectEvent(e) }, `${fmt.time(e.ts)}  ${who(e)}: ${describe(e)[0]}`));
      ctx.inspect('Mission evidence', h('div', { class: 'v-activity-ins' }, h('p', {}, m.objective || ''), dl,
        h('div', { class: 'eyebrow' }, 'What it was permitted (grant)'), pre(m.grant || {}),
        h('div', { class: 'eyebrow' }, `Ledger entries (${evs.length})`), trail));
    }

    function renderNow() {
      const st = ctx.state() || {};
      const live = sessions().filter((s) => !s.ended);
      const inflight = st.in_flight || [];
      elNow.replaceChildren(h('div', { class: 'a-sechead' }, h('h2', { class: 'title' }, 'Inhabiting now')));
      if (!loaded) { elNow.append(h('div', { class: 'skeleton', style: 'height:48px' })); return; }
      if (!live.length) {
        const all = sessions(); const lastS = all[all.length - 1];
        elNow.append(h('div', { class: 'a-now idle' },
          h('div', { class: 'who' }, 'Nobody is inhabiting right now.'),
          h('div', { class: 'a-meta' }, lastS ? `The last inhabitant (${lastS.runtime || 'runtime not recorded'}) left ${fmt.rel(lastS.ended || lastS.started)}. Inhabitants are summoned for one mission and then leave.` : 'No inhabitant has been summoned yet.')));
        return;
      }
      for (const s of live) {
        const m = missionOf(s.mission_id);
        const fl = inflight.filter((c) => c.session_id === s.id);
        const doing = fl.length ? fl.map((c) => c.kind === 'inference' ? 'thinking (model call in flight)' : tool(c.name)).join(', ') : s.current ? tool(s.current) : s.last ? `between steps (last: ${tool(s.last)})` : 'starting up';
        elNow.append(h('div', { class: 'a-now' },
          h('div', { class: 'who' }, h('span', { class: 'a-pulse' }), m ? headline(m, []) : 'An inhabitant is at work'),
          h('div', { class: 'a-meta' }, h('b', {}, 'Now: '), doing),
          h('div', { class: 'a-meta' }, `${s.runtime || 'runtime not recorded'}${s.model && s.model !== 'none' ? ' · ' + s.model : ''} · here for ${fmt.duration(Math.max(0, (Date.now() - new Date(s.started)) / 1000))} · ${s.calls ? fmt.money(s.cost) + ' so far' : 'no model cost so far'}`)));
      }
    }

    function renderFigs() {
      const st = ctx.state() || {}; const sp = st.spend || {};
      const dayAgo = Date.now() - 864e5;
      const recent = events.filter((e) => new Date(e.ts) >= dayAgo);
      const n = (f) => recent.filter(f).length;
      const fig = (v, l) => h('div', { class: 'a-fig' }, h('b', {}, String(v)), h('span', {}, l));
      elFigs.replaceChildren(
        fig(n((e) => e.kind === 'mission.created'), 'missions, last 24 h'),
        fig(n((e) => e.kind === 'capability.completed'), 'tool calls completed'),
        fig(n((e) => ['capability.denied', 'policy.denied', 'inference.refused'].includes(e.kind)), 'requests refused'),
        fig(n((e) => e.kind === 'world.changed' && String(e.actor).startsWith('inhabitant')), 'changes by inhabitants'),
        fig(fmt.money(sp.this_habitat_usd || 0), 'spent by this habitat'));
    }

    function renderNeed() {
      const blocked = missions.filter((m) => m.state === 'blocked' || m.state === 'pending');
      const pend = approvals.filter((a) => a.state === 'pending');
      elNeed.replaceChildren(h('div', { class: 'a-sechead' }, h('h2', { class: 'title' }, 'Waiting')));
      if (!pend.length && !blocked.length) { elNeed.append(h('p', { class: 'muted' }, 'Nothing is waiting on you, and no mission is blocked or queued.')); return; }
      const list = h('div', {});
      for (const a of pend) {
        const act = async (verb) => { try { await ctx.api(`/api/approvals/${encodeURIComponent(a.id)}/${verb}`, { method: 'POST' }); ctx.toast(verb === 'approve' ? 'Approved. The habitat will carry out that exact request once.' : 'Denied.', 'ok'); refetch(); } catch (err) { ctx.toast(`Could not ${verb}: ${err.message}`, 'danger'); } };
        list.append(h('div', { class: 'a-need' },
          h('div', {}, h('div', {}, a.summary || `An inhabitant asked to: ${tool(a.capability)}.`),
            h('div', { class: 'a-meta' }, `${a.reason || ''} · asked ${fmt.rel(a.requested_at)}${a.expires_at ? ' · expires ' + fmt.dayTime(a.expires_at) : ''}`)),
          h('div', { class: 'row' },
            h('button', { class: 'btn quiet', onclick: () => ctx.inspect('Approval request', h('div', { class: 'v-activity-ins' }, pre(a))) }, 'Details'),
            h('button', { class: 'btn', onclick: () => act('deny') }, 'Deny'),
            h('button', { class: 'btn primary', onclick: () => act('approve') }, 'Approve once'))));
      }
      for (const m of blocked) list.append(h('div', { class: 'a-need' },
        h('div', {}, h('div', {}, headline(m, [])), h('div', { class: 'a-meta' }, `${m.state === 'blocked' ? 'Blocked' : 'Queued, waiting for an inhabitant'} · ${fmt.rel(m.updated_at || m.created_at)}${m.summary ? ' · ' + clip(m.summary, 120) : ''}`)),
        h('button', { class: 'btn quiet', onclick: () => inspectMission(m, events.filter((e) => e.mission_id === m.id)) }, 'Evidence')));
      elNeed.append(list);
    }

    function renderStories() {
      elStories.replaceChildren(h('div', { class: 'a-sechead' }, h('h2', { class: 'title' }, 'Missions, as they happened'),
        h('span', { class: 'a-meta' }, missions.length ? `${missions.length} most recent` : '')));
      if (!loaded) { elStories.append(h('div', { class: 'skeleton', style: 'height:120px' })); return; }
      if (!missions.length) { elStories.append(h('p', { class: 'empty' }, 'No missions yet. Drop a file in the inbox or write to the habitat, and the story of what happened will appear here.')); return; }
      if (!firstOpenSet) { firstOpenSet = true; openStories.add(missions[0].id); }
      const box = h('div', {});
      for (const m of missions.slice(0, storiesShown)) box.append(story(m));
      elStories.append(box);
      if (missions.length > storiesShown) elStories.append(h('div', {}, h('button', { class: 'btn quiet', onclick: () => { storiesShown += 12; renderStories(); } }, `Show earlier missions (${missions.length - storiesShown} more)`)));
    }

    const FILTERS = [['key', 'Highlights'], ['all', 'Every entry'], ['decisions', 'Decisions and refusals'], ['tools', 'Tool calls'], ['model', 'Model calls'], ['world', 'Changes to your world'], ['owner', 'Your actions']];
    function renderTrail() {
      const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Filter the audit trail' });
      for (const [id, label] of FILTERS) seg.append(h('button', { 'aria-pressed': String(filter === id), onclick: () => { filter = id; shown = 60; renderTrail(); } }, label));
      const sel = h('select', { 'aria-label': 'Filter by mission', onchange: (ev) => { missionFilter = ev.target.value; shown = 60; renderTrail(); } }, h('option', { value: '' }, 'All missions'));
      for (const m of missions) { const o = h('option', { value: m.id }, `${fmt.dayTime(m.created_at)} · ${clip(headline(m, []), 46)}`); if (m.id === missionFilter) o.selected = true; sel.append(o); }
      const list = events.filter((e) => (!missionFilter || e.mission_id === missionFilter) && (filter === 'all' || (filter === 'key' ? !(NOISE.has(e.kind) || (e.kind === 'world.changed' && (e.data || {}).change === 'drift')) : category(e).includes(filter)))).slice().reverse();
      const trail = h('div', { class: 'a-trail' });
      let lastDay = '';
      for (const e of list.slice(0, shown)) {
        const day = fmt.day(e.ts);
        if (day !== lastDay) { lastDay = day; trail.append(h('div', { class: 'a-day' }, day)); }
        const [text, tone] = describe(e);
        trail.append(h('button', { class: `a-ev ${tone || ''}`, onclick: () => inspectEvent(e), title: 'Open the receipt' },
          h('span', { class: 't' }, fmt.time(e.ts)), h('span', { class: 'w' }, who(e)), h('span', { class: 's' }, text)));
      }
      elTrail.replaceChildren(
        h('div', { class: 'a-sechead' }, h('h2', { class: 'title' }, 'Audit trail'),
          h('a', { class: 'a-meta', href: '/activity', target: '_blank', rel: 'noopener' }, 'Open the full raw ledger monitor')),
        h('div', { class: 'a-tools' }, seg, sel),
        list.length ? trail : h('p', { class: 'empty' }, loaded ? 'Nothing in the ledger matches this filter.' : 'Reading the ledger…'));
      if (list.length) elTrail.append(h('div', { class: 'row' },
        h('span', { class: 'a-meta' }, `Showing ${Math.min(shown, list.length)} of ${list.length} entries. Select any line for its receipt.`),
        list.length > shown ? h('button', { class: 'btn quiet', onclick: () => { shown += 120; renderTrail(); } }, 'Show more') : null));
    }

    function renderUsage() {
      const st = ctx.state() || {}; const sp = st.spend || {};
      const by = new Map(); let refusedN = 0; let abortedN = 0;
      for (const e of events) {
        const d = e.data || {};
        if (e.kind === 'inference.refused') refusedN += 1;
        if (e.kind === 'inference.aborted') abortedN += 1;
        if (e.kind !== 'inference.settled') continue;
        const k = d.model || 'unknown model'; const r = by.get(k) || { calls: 0, inTok: 0, outTok: 0, cost: 0, ms: 0 };
        const u = d.usage || {};
        r.calls += 1; r.cost += Number(d.cost_usd || 0); r.ms += Number(d.latency_ms || 0);
        r.inTok += Number(u.input_tokens ?? u.prompt_tokens ?? 0); r.outTok += Number(u.output_tokens ?? u.completion_tokens ?? 0);
        by.set(k, r);
      }
      elUsage.replaceChildren(h('div', { class: 'a-sechead' }, h('h2', { class: 'title' }, 'Inference and cost')));
      const ceil = Number(sp.ceiling_usd || 0); const spent = Number(sp.spent_usd || 0);
      if (ceil) elUsage.append(
        h('p', {}, `${fmt.money(spent)} of a ${fmt.money(ceil)} ceiling has been spent across every habitat sharing this spend ledger; ${fmt.money(sp.this_habitat_usd || 0)} of it by this habitat.${spent >= ceil ? ' The ceiling is reached: the gateway refuses further model calls.' : ''}`),
        h('div', { class: `a-bar ${spent >= ceil ? 'over' : ''}` }, h('i', { style: `width:${Math.min(100, (spent / ceil) * 100).toFixed(1)}%` })));
      if (!by.size) {
        elUsage.append(h('p', { class: 'muted' }, st.provider === 'none' ? 'No model is connected in this mode, so no model calls have been made. The inhabitant here is a labelled scripted stand-in.' : 'No model calls are recorded in the ledger yet.'));
      } else {
        const tb = h('tbody', {});
        for (const [k, r] of by) tb.append(h('tr', {}, h('td', {}, k), h('td', {}, String(r.calls)), h('td', {}, fmt.num(r.inTok)), h('td', {}, fmt.num(r.outTok)), h('td', {}, r.calls ? Math.round(r.ms / r.calls) + ' ms' : ''), h('td', {}, '$' + r.cost.toFixed(4))));
        elUsage.append(h('table', { class: 'a-usage' }, h('thead', {}, h('tr', {}, ...['Model', 'Calls', 'Tokens in', 'Tokens out', 'Mean latency', 'Cost'].map((t) => h('th', {}, t)))), tb));
      }
      if (refusedN || abortedN) elUsage.append(h('p', { class: 'a-meta' }, `${refusedN} model call${refusedN === 1 ? '' : 's'} refused by the gateway before being sent; ${abortedN} aborted in flight.`));
      if (st.prices_source) elUsage.append(h('p', { class: 'a-meta' }, `Prices: ${st.prices_source}.`));
    }

    function renderKill() {
      const st = ctx.state() || {}; const k = st.kill || {};
      let trig = null; let done = null; let reset = null;
      for (const e of events) { if (e.kind === 'kill.triggered') { trig = e; done = null; reset = null; } else if (e.kind === 'kill.completed') done = e; else if (e.kind === 'kill.reset') reset = e; }
      elKill.replaceChildren(h('div', { class: 'a-sechead' }, h('h2', { class: 'title' }, 'The stop control')));
      const status = k.state ? cap1(k.state) : k.engaged ? 'Stopped' : 'Armed and running';
      elKill.append(h('p', {}, `${status}. `, k.engaged ? 'No inhabitant can act or think until you re-arm the habitat.' : 'Pressing Stop revokes every session, cancels calls in flight and terminates inhabitant processes.'));
      if (!done) { elKill.append(h('p', { class: 'muted' }, trig ? 'Stop was pressed; its report has not been recorded yet.' : 'Stop has not been used in this habitat’s history.')); return; }
      const d = done.data || {}; const cancelled = d.calls_cancelled || [];
      const until = reset ? reset.seq : Infinity;
      const notSent = events.filter((e) => e.seq > (trig ? trig.seq : done.seq) && e.seq < until && ['capability.denied', 'inference.refused', 'policy.denied'].includes(e.kind)).length;
      const revoked = new Set(d.sessions_revoked || []);
      const completed = events.filter((e) => e.seq < (trig ? trig.seq : done.seq) && revoked.has(e.session_id) && e.kind === 'capability.completed').length;
      const cell = (n, l) => h('div', {}, h('b', {}, String(n)), h('span', {}, l));
      elKill.append(
        h('p', { class: 'a-meta' }, `Last used ${fmt.dayTime(done.ts)}${trig && trig.data && trig.data.reason ? ', reason given: “' + clip(trig.data.reason, 100) + '”' : ''}. ${(d.sessions_revoked || []).length} session(s) revoked, ${(d.processes_terminated || []).length} process(es) terminated, ${(d.missions_released || []).length} mission(s) released${d.duration_ms != null ? ', in ' + d.duration_ms + ' ms' : ''}.${reset ? ' Re-armed ' + fmt.rel(reset.ts) + '.' : ''}`),
        h('div', { class: 'a-kill' },
          cell(notSent, 'calls refused before being sent while stopped: no effect'),
          cell(cancelled.length, 'calls cancelled in flight: their effect is uncertain'),
          cell(completed, 'calls those sessions had already completed: their effects stand')));
      if (cancelled.length) elKill.append(h('p', { class: 'a-meta' }, 'Cancelled in flight: ' + cancelled.map((c) => typeof c === 'string' ? c : `${c.kind === 'inference' ? 'model call' : tool(c.name)}`).join(', ') + '. The habitat cannot prove whether these took effect before cancellation.'));
      elKill.append(h('div', {}, h('button', { class: 'btn quiet', onclick: () => inspectEvent(done) }, 'Open the stop report')));
    }

    function render() { renderFigs(); renderNow(); renderNeed(); renderStories(); renderTrail(); renderUsage(); renderKill(); }

    async function refetch() {
      try {
        const [ms, ap] = await Promise.all([ctx.api('/api/missions?limit=60'), ctx.api('/api/approvals').catch(() => [])]);
        if (!alive) return; missions = Array.isArray(ms) ? ms : []; approvals = Array.isArray(ap) ? ap : []; schedule();
      } catch (_) { /* keep what we have */ }
    }
    async function load() {
      try {
        const [evs, cs] = await Promise.all([ctx.api('/api/events?limit=5000'), ctx.api('/api/capabilities').catch(() => [])]);
        for (const e of evs || []) add(e);
        events.sort((a, b) => a.seq - b.seq);
        for (const c of cs || []) caps[c.name] = c;
      } catch (err) { ctx.toast('Could not read the ledger: ' + err.message, 'danger'); }
      await refetch(); loaded = true; if (alive) render();
    }

    const offs = [];
    offs.push(ctx.on('*', (e) => {
      if (!add(e)) return;
      if (events.length > 1 && events[events.length - 2].seq > e.seq) events.sort((a, b) => a.seq - b.seq);
      if (/^(mission|approval|trigger)\./.test(e.kind)) { clearTimeout(refetchTimer); refetchTimer = setTimeout(refetch, 250); }
      schedule();
    }));
    if (ctx.onState) { const off = ctx.onState(() => schedule()); if (typeof off === 'function') offs.push(off); }
    const tick = setInterval(() => { if (sessions().some((s) => !s.ended)) renderNow(); }, 1000);
    render(); load();

    return () => { alive = false; clearInterval(tick); clearTimeout(refetchTimer); if (raf) cancelAnimationFrame(raf); offs.forEach((f) => { try { f(); } catch (_) { /* ignore */ } }); };
  },
};
