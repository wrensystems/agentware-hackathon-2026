// Conversation — persistent threads the owner holds with whoever is inhabiting.
// The runtime may change between turns; the conversation and the habitat do not.

const CSS = `
.v-conversation { display: grid; grid-template-columns: clamp(248px, 19vw, 360px) minmax(0, 1fr); gap: clamp(32px, 3vw, 64px); height: 100%; padding-top: var(--s3); padding-bottom: 0; }
.v-conversation .threads { display: flex; flex-direction: column; min-height: 0; padding-top: var(--s4); }
.v-conversation .threads .list { overflow-y: auto; margin-top: var(--s4); display: flex; flex-direction: column; gap: 2px; padding-bottom: var(--s5); }
.v-conversation .threads .eyebrow { margin: var(--s4) var(--s3) var(--s2); }
.v-conversation .th { text-align: left; border: 0; background: transparent; border-radius: var(--r1); padding: 9px var(--s3); cursor: pointer; display: grid; gap: 1px; transition: background var(--dur) var(--ease); }
.v-conversation .th:hover { background: var(--surface-2); }
.v-conversation .th[aria-current=true] { background: var(--surface); box-shadow: var(--shadow-1); }
.v-conversation .th b { font-weight: 550; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.v-conversation .th span { font-size: 12.5px; color: var(--ink-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.v-conversation .pane { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
.v-conversation .pane > header { display: flex; align-items: baseline; justify-content: space-between; gap: var(--s4); padding: var(--s4) 0 var(--s3); border-bottom: 1px solid var(--line); max-width: var(--measure); width: 100%; margin-inline: auto; }
.v-conversation .pane > header > div { min-width: 0; } .v-conversation .pane > header .title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.v-conversation .pane > header .sub { font-size: 12.5px; color: var(--ink-3); margin-top: 2px; }
.v-conversation .who-next { display: inline-flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--ink-3); white-space: nowrap; }
.v-conversation .who-next select { font: inherit; font-size: 12.5px; color: var(--ink-2); background: transparent; border: 1px solid var(--line-strong); border-radius: 999px; padding: 3px 8px; cursor: pointer; }
.v-conversation .scroll { flex: 1; min-height: 0; overflow-y: auto; scrollbar-gutter: stable both-edges; padding: var(--s5) 0 var(--s5); }
.v-conversation .msgs { max-width: var(--measure); width: 100%; margin-inline: auto; display: flex; flex-direction: column; gap: var(--s5); }
.v-conversation .m { animation: rise 220ms var(--ease); }
.v-conversation .m.owner { align-self: flex-end; max-width: 78%; background: var(--surface-2); border-radius: var(--r2) var(--r2) 4px var(--r2); padding: 10px 16px; white-space: pre-wrap; overflow-wrap: anywhere; }
.v-conversation .m.inhabitant .text { font-size: 16px; line-height: 1.62; white-space: pre-wrap; overflow-wrap: anywhere; max-width: 66ch; }
.v-conversation .m .attr { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; margin-top: 8px; font-size: 12.5px; color: var(--ink-3); }
.v-conversation .m .attr .rt { color: var(--ink-2); font-weight: 500; }
.v-conversation .m .attr svg { width: 14px; height: 14px; }
.v-conversation .m.habitat { display: grid; grid-template-columns: 18px minmax(0, 1fr); gap: var(--s3); padding: 10px var(--s4); border: 1px dashed var(--line-strong); border-radius: var(--r1); font-size: 13.5px; color: var(--ink-2); max-width: 66ch; }
.v-conversation .m.habitat svg { width: 16px; height: 16px; margin-top: 2px; color: var(--ink-3); }
.v-conversation .m.habitat b { display: block; font-size: 11px; letter-spacing: .09em; text-transform: uppercase; color: var(--ink-3); font-weight: 600; }
.v-conversation .shift { display: flex; align-items: center; gap: var(--s3); font-size: 12.5px; color: var(--ink-3); font-style: italic; font-family: var(--font-display); }
.v-conversation .shift::before, .v-conversation .shift::after { content: ""; flex: 1; border-top: 1px solid var(--line); }
.v-conversation .daymark { font-size: 11px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; color: var(--ink-3); }
.v-conversation .doing { display: flex; align-items: center; gap: var(--s3); color: var(--ink-2); font-size: 14px; font-family: var(--font-display); font-style: italic; }
.v-conversation .doing i { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); animation: pulse 1.4s ease-in-out infinite; flex: none; }
.v-conversation .doing small { font-family: var(--font-text); font-style: normal; color: var(--ink-3); font-size: 12.5px; }
.v-conversation .ask { background: var(--attention-soft); border-radius: var(--r2); padding: var(--s4) var(--s5); display: grid; gap: var(--s3); max-width: 66ch; }
.v-conversation .ask p { font-family: var(--font-display); font-size: 17px; line-height: 1.4; }
.v-conversation .ask small { color: var(--ink-2); font-size: 13px; }
.v-conversation .composer { max-width: var(--measure); width: 100%; margin-inline: auto; padding: var(--s3) 0 var(--s4); }
.v-conversation .composer .box { display: flex; align-items: flex-end; gap: var(--s2); background: var(--surface); border: 1px solid var(--line-strong); border-radius: var(--r3); padding: 8px 8px 8px 18px; transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease); }
.v-conversation .composer .box:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.v-conversation .composer textarea { flex: 1; border: 0; outline: 0; resize: none; background: transparent; font: inherit; font-size: 15.5px; line-height: 1.5; color: var(--ink); padding: 6px 0; max-height: 180px; }
.v-conversation .composer .hint { font-size: 11.5px; color: var(--ink-3); margin: 6px 18px 0; }
.v-conversation .readonly { max-width: var(--measure); width: 100%; margin-inline: auto; padding: var(--s4) 0 var(--s5); border-top: 1px solid var(--line); font-size: 13px; color: var(--ink-3); }
.v-conversation .starters { display: flex; flex-wrap: wrap; gap: var(--s2); margin-top: var(--s4); }
.v-insp-step { display: grid; grid-template-columns: 18px minmax(0, 1fr) auto; gap: 10px; padding: 8px 0; border-top: 1px solid var(--line); align-items: start; }
.v-insp-step svg { width: 15px; height: 15px; margin-top: 3px; color: var(--ink-3); }
.v-insp-step.no svg { color: var(--danger); }
.v-insp-step small { display: block; color: var(--ink-3); font-size: 12px; overflow-wrap: anywhere; }
.v-insp-step time { font-size: 12px; color: var(--ink-3); white-space: nowrap; }
.v-conversation .ctxcol { display: none; min-height: 0; overflow-y: auto; padding: var(--s5) 0 var(--s6) var(--s6); border-left: 1px solid var(--line); font-size: 13.5px; }
.v-conversation .ctxcol > .eyebrow { margin-bottom: var(--s4); }
@media (min-width: 1900px) { .v-conversation { grid-template-columns: clamp(248px, 17vw, 340px) minmax(0, 1fr) clamp(340px, 21vw, 440px); } .v-conversation .ctxcol { display: block; } }
@media (max-width: 1100px) { .v-conversation { grid-template-columns: 200px minmax(0, 1fr); gap: var(--s5); } }
@media (max-width: 760px) { .v-conversation { grid-template-columns: 1fr; } .v-conversation .threads { display: none; } }
`;

const human = (s) => String(s || '').replace(/[_-]+/g, ' ').trim();
const DOING = [
  [/^calendar_(add|create|move|update|cancel)/, 'changing something on your calendar'], [/^calendar/, 'looking at your calendar'],
  [/^task_(add|create|complete|update|drop)/, 'updating your tasks'], [/^task/, 'looking at your tasks'],
  [/^home_set/, 'adjusting the simulated home'], [/^home/, 'checking the simulated home'],
  [/^life/, 'reading your personal records'], [/^memory_search/, 'searching what the habitat remembers'], [/^memory/, 'reading what the habitat remembers'],
  [/^remember|^propose/, 'noting something for the habitat to keep'], [/^orient/, 'getting its bearings in the habitat'],
  [/^say/, 'writing to you'], [/^web_search/, 'searching the web'], [/^web_fetch/, 'reading a page'],
  [/^vault|^note/, 'working in the vault'], [/^checkpoint/, 'saving its place'], [/^report/, 'wrapping up'],
];
const doingFor = (cap) => { for (const [re, t] of DOING) if (re.test(cap || '')) return t; return `using ${human(cap)}`; };
function describeRequest(a) {
  if (a.summary) return a.summary;
  const args = a.args || a.args_preview || {};
  const bits = Object.entries(args).filter(([, v]) => v != null && typeof v !== 'object' && String(v).length < 80).slice(0, 4).map(([k, v]) => `${human(k)} ${v}`);
  return `It asked to ${human(a.capability)}${bits.length ? ' (' + bits.join(', ') + ')' : ''}, which is beyond what it was granted.`;
}

export default {
  id: 'conversation', title: 'Conversation',
  mount(root, ctx) {
    const { h, api, fmt, icon } = ctx;
    if (!document.querySelector('style[data-view="conversation"]')) document.head.append(h('style', { dataset: { view: 'conversation' }, text: CSS }));
    let alive = true; const offs = [];
    let threads = [], cur = null, messages = [], approvals = [];
    let pending = null; // {mission_id, doing, since}
    let draft = ctx.params.draft || '';
    let want = ctx.params.thread || null;

    const list = h('div', { class: 'list' });
    const newBtn = h('button', { class: 'btn', type: 'button', onclick: newThread }, icon('plus'), 'New conversation');
    const side = h('div', { class: 'threads' }, newBtn, list);
    const titleEl = h('h1', { class: 'title' }); const subEl = h('p', { class: 'sub' });
    const rtSel = h('select', { 'aria-label': 'Who answers next', onchange: setRuntime });
    const whoNext = h('label', { class: 'who-next' }, 'Who answers next', rtSel);
    const msgs = h('div', { class: 'msgs' }); const scroll = h('div', { class: 'scroll' }, msgs);
    const foot = h('div');
    const ctxBody = h('div'); let ctxFor = null;
    const ctxCol = h('aside', { class: 'ctxcol', 'aria-label': 'About the latest reply' }, h('p', { class: 'eyebrow', text: 'The latest reply' }), ctxBody);
    root.append(side, h('div', { class: 'pane' }, h('header', null, h('div', null, titleEl, subEl), whoNext), scroll, foot), ctxCol);
    function renderCtx() {
      const m = [...messages].reverse().find((x) => x.role === 'inhabitant' && x.mission_id);
      const key = m ? m.id : (cur ? 'none:' + cur.id : 'none'); if (key === ctxFor) return; ctxFor = key;
      ctxBody.replaceChildren(m ? didBody(m) : h('p', { class: 'empty', text: 'When an inhabitant replies, what it did to answer appears here: the actions it took through the habitat, what was refused, and what it cost.' }));
    }

    const ta = h('textarea', { rows: 1, placeholder: 'Say something to whoever is inhabiting…', 'aria-label': 'Message', onkeydown: (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } }, oninput: grow });
    const sendBtn = h('button', { class: 'btn primary', type: 'button', onclick: send }, 'Send');
    const composer = h('div', { class: 'composer' }, h('div', { class: 'box' }, ta, sendBtn), h('p', { class: 'hint', text: 'Enter sends · Shift+Enter for a new line · the habitat summons an inhabitant for each turn' }));
    function grow() { ta.style.height = 'auto'; ta.style.height = Math.min(180, ta.scrollHeight) + 'px'; }

    const tTitle = (t) => (t.kind === 'notices' ? 'Said unprompted' : (t.title || 'Untitled conversation'));
    function renderThreads() {
      const item = (t) => h('button', { class: 'th', type: 'button', 'aria-current': cur && t.id === cur.id ? 'true' : null, onclick: () => open(t.id) },
        h('b', { text: tTitle(t) }), h('span', { text: t.last ? `${t.last.role === 'owner' ? 'You: ' : ''}${t.last.text}` : 'Nothing said yet' }));
      const conv = threads.filter((t) => t.kind !== 'notices'); const notices = threads.filter((t) => t.kind === 'notices');
      list.replaceChildren(...[...conv.map(item), !conv.length ? h('p', { class: 'muted', style: { fontSize: '13px', padding: '0 12px' }, text: 'No conversations yet.' }) : null,
        notices.length ? h('p', { class: 'eyebrow', text: 'From inhabitants' }) : null, ...notices.map(item)].filter(Boolean));
    }
    function renderRuntime() {
      const st = ctx.state() || {}; const opts = ['rotate', ...(st.runtimes || [])];
      const curRt = st.conversation_runtime || 'rotate'; if (!opts.includes(curRt)) opts.push(curRt);
      if (document.activeElement === rtSel) return;
      rtSel.replaceChildren(...opts.map((o) => h('option', { value: o, selected: o === curRt }, o === 'rotate' ? 'a different runtime each turn' : o)));
      whoNext.title = 'The runtime that will inhabit for the next turn. The conversation, memory and authority stay with the habitat.';
    }
    async function setRuntime() {
      try { await api('/api/conversation/runtime', { method: 'POST', body: { runtime: rtSel.value } }); ctx.toast(rtSel.value === 'rotate' ? 'A different runtime will answer each turn.' : `${rtSel.value} answers next.`, 'ok'); }
      catch (e) { ctx.toast(e.message, 'error'); }
    }

    function atBottom() { return scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 120; }
    function renderMessages(forceBottom) {
      const stick = forceBottom || atBottom(); const out = []; let lastRt = null, lastDay = '';
      const readOnly = cur && cur.kind === 'notices';
      for (const m of messages) {
        const day = fmt.day(m.ts); if (day !== lastDay) { out.push(h('p', { class: 'daymark', text: day === fmt.day(new Date()) ? 'Today' : day })); lastDay = day; }
        if (m.role === 'owner') out.push(h('div', { class: 'm owner', text: m.text, title: fmt.dayTime(m.ts) }));
        else if (m.role === 'habitat') out.push(h('div', { class: 'm habitat' }, icon('shield'), h('div', null, h('b', { text: 'The habitat' }), m.text)));
        else {
          if (m.runtime && lastRt && m.runtime !== lastRt && !readOnly) out.push(h('p', { class: 'shift', text: 'a different runtime picked this up; same conversation, same habitat' }));
          if (m.runtime) lastRt = m.runtime;
          out.push(h('div', { class: 'm inhabitant' }, h('div', { class: 'text', text: m.text }),
            h('div', { class: 'attr' }, h('span', null, readOnly ? 'said by an inhabitant on ' : 'answered by ', h('span', { class: 'rt', text: m.runtime || 'an inhabitant' })), h('span', { text: fmt.time(m.ts) }),
              m.mission_id ? h('button', { class: 'link', type: 'button', onclick: () => whatItDid(m) }, 'What it did') : null)));
        }
      }
      for (const a of approvals) out.push(askCard(a));
      if (pending) out.push(h('div', { class: 'doing', role: 'status' }, h('i'), h('span', { text: pending.doing }), pending.detail ? h('small', { text: pending.detail }) : null));
      if (!messages.length && !pending) {
        out.push(readOnly ? h('div', { class: 'empty' }, h('strong', { text: 'Nothing has been said unprompted' }), 'When an inhabitant notices something in your records and decides it is worth telling you, it appears here.')
          : h('div', { class: 'empty' }, h('strong', { text: 'A new conversation' }), 'Whoever inhabits can look at your calendar, tasks, records and the simulated home within what the habitat grants, and will say when something is beyond that.',
            h('div', { class: 'starters' }, ['How did I sleep this week?', 'What is on my calendar tomorrow?', 'What should I not forget this week?'].map((s) => h('button', { class: 'chip', type: 'button', style: { cursor: 'pointer', border: 0 }, onclick: () => { ta.value = s; grow(); ta.focus(); } }, s)))));
      }
      msgs.replaceChildren(...out); renderCtx();
      if (stick) scroll.scrollTop = scroll.scrollHeight;
    }
    function askCard(a) {
      const allow = h('button', { class: 'btn primary', type: 'button' }, icon('check'), 'Allow once'); const refuse = h('button', { class: 'btn', type: 'button' }, 'Refuse');
      const act = async (verb) => { allow.disabled = refuse.disabled = true; try { await api(`/api/approvals/${a.id}/${verb}`, { method: 'POST' }); ctx.toast(verb === 'approve' ? 'Allowed once.' : 'Refused. Nothing was done.', 'ok'); } catch (e) { ctx.toast(e.message, 'error'); } loadApprovals(); loadThread(); };
      allow.onclick = () => act('approve'); refuse.onclick = () => act('deny');
      const exact = h('button', { class: 'btn quiet', type: 'button', onclick: () => ctx.inspect('The exact request', h('div', { class: 'stack' },
        h('dl', { class: 'kv' }, h('dt', { text: 'Capability' }), h('dd', { class: 'mono', text: a.capability }), h('dt', { text: 'Rule' }), h('dd', { text: a.rule || '–' }), h('dt', { text: 'Reason' }), h('dd', { text: a.reason || '–' }), h('dt', { text: 'Approval' }), h('dd', { class: 'mono', text: a.id })),
        h('pre', { text: JSON.stringify(a.args || a.args_preview || {}, null, 2) }))) }, 'See the exact request');
      return h('div', { class: 'ask' }, h('span', { class: 'eyebrow', text: 'Needs your decision' }), h('p', { text: describeRequest(a) }), a.reason ? h('small', { text: a.reason }) : null, h('div', { class: 'row' }, allow, refuse, exact));
    }

    function whatItDid(m) { ctx.inspect('What it did', didBody(m)); }
    function didBody(m) { const body = h('div', { class: 'stack' }, h('span', { class: 'skeleton' }), h('span', { class: 'skeleton', style: { width: '70%' } })); fillDid(m, body); return body; }
    async function fillDid(m, body) {
      let evs; try { evs = await api(`/api/events?mission_id=${encodeURIComponent(m.mission_id)}&limit=500`); } catch (e) { body.replaceChildren(h('p', { class: 'empty', text: `The record of this turn could not be read: ${e.message}` })); return; }
      const steps = []; let cost = 0, calls = 0, tools = 0, refused = 0; let first = null, last = null;
      for (const ev of evs) {
        const d = ev.data || {}; const k = ev.kind; first = first || ev.ts; last = ev.ts;
        const step = (ic, title, detail, no) => steps.push(h('div', { class: 'v-insp-step' + (no ? ' no' : '') }, icon(ic), h('div', null, title, detail ? h('small', { text: detail }) : null), h('time', { text: fmt.time(ev.ts) })));
        if (k === 'capability.completed') { tools++; const args = d.args_preview || d.receipt?.detail; step('check', doingFor(d.capability).replace(/^./, (c) => c.toUpperCase()), `${d.capability}${args && Object.keys(args).length ? ' ' + JSON.stringify(args).slice(0, 160) : ''}`); }
        else if (k === 'capability.denied' || k === 'policy.denied') { refused++; step('shield', `The habitat refused: ${human(d.capability || d.tool || 'a request')}`, [d.rule, d.reason].filter(Boolean).join(' · '), true); }
        else if (k === 'capability.failed' || k === 'capability.cancelled') step('x', `${human(d.capability)} ${k.endsWith('failed') ? 'failed' : 'was cancelled'}`, d.error || d.reason || '', true);
        else if (k === 'approval.requested') step('alert', 'Asked for your decision', `${d.capability || ''} ${d.reason || ''}`.trim());
        else if (k === 'inference.settled') { calls++; const c = Number(d.cost_usd ?? d.actual_usd ?? d.cost ?? 0) || 0; cost += c; const tok = [d.input_tokens ?? d.usage?.input_tokens, d.output_tokens ?? d.usage?.output_tokens].filter((x) => x != null); step('cpu', `Thought (${d.model || 'model call'})`, `${tok.length === 2 ? `${tok[0]} tokens in, ${tok[1]} out · ` : ''}${fmt.money(c)}`); }
        else if (k === 'inference.refused' || k === 'inference.aborted') step('cpu', `A model call was ${k.endsWith('refused') ? 'refused by the gateway' : 'aborted'}`, d.reason || '', true);
        else if (k === 'session.issued') step('spark', `An inhabitant was summoned on ${d.runtime || 'a runtime'}`, d.model && d.model !== 'none' ? `model ${d.model}` : (d.model === 'none' ? 'no model (scripted)' : ''));
        else if (k === 'mission.verified') step('check', 'The habitat checked the result', (d.checks || []).map((c) => `${c.passed ? 'passed' : 'failed'}: ${human(c.name)}`).join(' · '), (d.checks || []).some((c) => !c.passed));
        else if (k === 'session.exited' || k === 'session.revoked') step('x', k.endsWith('revoked') ? 'Its session was revoked' : 'The inhabitant left', '');
      }
      const dur = first && last ? (new Date(last) - new Date(first)) / 1000 : 0;
      body.replaceChildren(
        h('p', { class: 'lede', style: { fontSize: '15px' }, text: `${tools} ${tools === 1 ? 'action' : 'actions'} through the habitat, ${calls} model ${calls === 1 ? 'call' : 'calls'}${refused ? `, ${refused} refused by policy` : ''}. ${fmt.duration(dur)}, ${fmt.money(cost)}.` }),
        h('div', null, steps.length ? steps : h('p', { class: 'empty', text: 'No recorded steps for this turn.' })),
        h('dl', { class: 'kv' }, h('dt', { text: 'Runtime' }), h('dd', { text: m.runtime || '–' }), h('dt', { text: 'Mission' }), h('dd', { class: 'mono', text: m.mission_id }), h('dt', { text: 'Session' }), h('dd', { class: 'mono', text: m.session_id || '–' })),
        h('button', { class: 'btn small', type: 'button', onclick: () => ctx.navigate('activity', { mission: m.mission_id }) }, 'Open the full record in Activity'));
    }

    async function loadThreads() {
      try { threads = await api('/api/threads') || []; } catch (e) { if (alive) list.replaceChildren(h('p', { class: 'empty', text: 'Conversations could not be read just now.' })); return; }
      if (alive) renderThreads();
    }
    async function loadApprovals() {
      try { const all = await api('/api/approvals?state=pending'); approvals = (all || []).filter((a) => cur && a.thread_id === cur.id); } catch { approvals = []; }
      if (alive) renderMessages();
    }
    async function loadThread(forceBottom) {
      if (!cur) return; const id = cur.id; let full;
      try { full = await api(`/api/threads/${id}`); } catch (e) { if (alive) msgs.replaceChildren(h('p', { class: 'empty', text: `This conversation could not be read: ${e.message}` })); return; }
      if (!alive || !cur || cur.id !== id) return;
      cur = full.thread || cur; messages = full.messages || [];
      titleEl.textContent = tTitle(cur);
      const lastM = messages[messages.length - 1];
      if (pending && messages.some((m) => m.role !== 'owner' && m.mission_id === pending.mission_id)) pending = null;
      if (!pending && lastM && lastM.role === 'owner' && lastM.mission_id && Date.now() - new Date(lastM.ts).getTime() < 120000) pending = { mission_id: lastM.mission_id, doing: 'The habitat is summoning an inhabitant…' };
      renderMessages(forceBottom);
    }
    function renderHead() {
      const ro = cur && cur.kind === 'notices';
      titleEl.textContent = cur ? tTitle(cur) : 'Conversation';
      subEl.textContent = !cur ? '' : ro ? 'Things inhabitants chose to tell you on their own initiative. Read-only.' : `Started ${fmt.rel(cur.created_at)} · kept by the habitat, not by any runtime`;
      whoNext.hidden = !!ro || !cur;
      foot.replaceChildren(!cur ? '' : ro ? h('p', { class: 'readonly' }, 'This thread is read-only. To reply, ', h('button', { class: 'link', type: 'button', onclick: newThread }, 'start a conversation'), '.') : composer);
      if (cur && !ro) { if (draft) { ta.value = draft; draft = ''; } grow(); ta.focus(); }
    }
    async function open(id) {
      cur = threads.find((t) => t.id === id) || null; messages = []; approvals = []; pending = null;
      renderThreads(); renderHead(); msgs.replaceChildren(h('span', { class: 'skeleton', style: { width: '55%' } }), h('span', { class: 'skeleton', style: { width: '35%' } }));
      await loadThread(true); loadApprovals();
    }
    async function newThread() {
      try { const t = await api('/api/threads', { method: 'POST', body: {} }); threads.unshift(t); await open(t.id); }
      catch (e) { ctx.toast(e.message, 'error'); }
    }
    async function send() {
      const text = ta.value.trim(); if (!text || !cur || sendBtn.disabled) return;
      if (ctx.state()?.kill?.engaged) { ctx.toast('Everything is stopped. Resume before starting a turn.', 'error'); return; }
      sendBtn.disabled = true;
      try {
        const r = await api(`/api/threads/${cur.id}/messages`, { method: 'POST', body: { text } });
        ta.value = ''; grow();
        if (r.message) messages.push(r.message);
        pending = { mission_id: r.mission_id, doing: 'The habitat is summoning an inhabitant…' };
        renderMessages(true); loadThreads();
      } catch (e) { ctx.toast(`Not sent: ${e.message}`, 'error'); }
      sendBtn.disabled = false; ta.focus();
    }

    let reloadT = null; const reload = () => { clearTimeout(reloadT); reloadT = setTimeout(() => { loadThread(); loadThreads(); }, 150); };
    offs.push(ctx.on('*', (ev) => {
      const k = ev.kind || ''; const d = ev.data || {};
      if (k.startsWith('conversation.')) { reload(); return; }
      if (k.startsWith('approval.')) { loadApprovals(); if (k !== 'approval.requested') reload(); }
      if (!pending || ev.mission_id !== pending.mission_id) return;
      let doing = null, detail = '';
      if (k === 'session.issued') doing = `An inhabitant arrived${d.runtime ? ` on ${d.runtime}` : ''}`;
      else if (k === 'capability.requested' || k === 'capability.started') doing = doingFor(d.capability).replace(/^./, (c) => c.toUpperCase()) + '…';
      else if (k === 'inference.reserved') doing = 'Thinking…';
      else if (k === 'policy.denied' || k === 'capability.denied') { doing = 'It asked for something it may not do'; detail = d.reason || ''; }
      else if (k === 'approval.requested') doing = 'It asked for something that needs your decision';
      else if (k === 'mission.reported') doing = 'Wrapping up…';
      else if (k === 'mission.completed' || k === 'mission.failed' || k === 'mission.blocked' || k === 'mission.released') {
        const said = messages.some((m) => m.role !== 'owner' && m.mission_id === pending.mission_id); pending = null;
        if (!said && k !== 'mission.completed') ctx.toast(k === 'mission.blocked' ? 'This turn was held back by the habitat.' : 'This turn ended without a reply.', 'error');
        reload(); renderMessages(); return;
      }
      if (doing) { pending.doing = doing; pending.detail = detail; renderMessages(); }
    }));
    offs.push(ctx.onState(renderRuntime)); renderRuntime();

    (async () => {
      await loadThreads(); if (!alive) return;
      let target = null;
      if (want === 'notices') target = threads.find((t) => t.kind === 'notices'); else if (want) target = threads.find((t) => t.id === want);
      if (!target) target = threads.find((t) => t.kind !== 'notices');
      if (!target && draft) { await newThread(); return; }
      if (!target) target = threads[0];
      if (target) open(target.id); else { renderHead(); titleEl.textContent = 'Conversation'; msgs.replaceChildren(h('div', { class: 'empty' }, h('strong', { text: 'No conversations yet' }), 'Start one and the habitat will summon an inhabitant to answer.')); }
    })();
    return () => { alive = false; clearTimeout(reloadT); offs.forEach((f) => f()); };
  },
};
