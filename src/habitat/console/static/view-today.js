// Today — a personal overview: decisions first, then what was noticed, the days ahead,
// what was said unprompted, and what happened lately. Everything is habitat state.

const CSS = `
.v-today .head { padding: var(--s5) 0 var(--s6); }
.v-today .head .display { margin-top: var(--s2); }
.v-today .head .lede { margin-top: var(--s3); }
.v-today .cols { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(320px, 1fr); grid-template-areas: 'a d' 'c d'; column-gap: clamp(32px, 4vw, 72px); align-items: start; }
.v-today .col-a { grid-area: a; min-width: 0; } .v-today .col-c { grid-area: c; min-width: 0; } .v-today aside { grid-area: d; min-width: 0; }
.v-today .noticed p, .v-today .said blockquote p, .v-today .decision .what { max-width: var(--measure); }
@media (min-width: 1900px) { .v-today .cols { grid-template-columns: minmax(0, 1.25fr) minmax(360px, .9fr) minmax(0, 1.1fr); grid-template-areas: 'a d c'; } }
.v-today .blk { padding: var(--s5) 0 var(--s6); border-top: 1px solid var(--line); }
.v-today .blk > .split { margin-bottom: var(--s4); }
.v-today .blk .more { font-size: 13px; white-space: nowrap; }
.v-today .decision { padding: var(--s4) var(--s5); background: var(--attention-soft); border-radius: var(--r2); display: grid; gap: var(--s3); }
.v-today .decision + .decision { margin-top: var(--s3); }
.v-today .decision .what { font-family: var(--font-display); font-size: 19px; line-height: 1.35; font-weight: 420; }
.v-today .decision .why { font-size: 13.5px; color: var(--ink-2); }
.v-today .noticed { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--s4); }
.v-today .noticed li { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: var(--s3); align-items: start; }
.v-today .noticed svg { color: var(--accent); margin-top: 3px; }
.v-today .noticed p { font-size: 16px; line-height: 1.5; }
.v-today .noticed small { display: block; font-size: 12.5px; color: var(--ink-3); margin-top: 2px; }
.v-today .said { display: grid; gap: var(--s4); }
.v-today .said blockquote { margin: 0; padding-left: var(--s4); border-left: 2px solid var(--accent); }
.v-today .said blockquote p { font-family: var(--font-display); font-size: 17px; line-height: 1.5; font-weight: 380; display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.v-today .said footer { font-size: 12.5px; color: var(--ink-3); margin-top: 6px; }
.v-today .lately { list-style: none; margin: 0; padding: 0; }
.v-today .lately li { display: grid; grid-template-columns: 14px minmax(0, 1fr) auto; gap: var(--s3); align-items: baseline; padding: 9px 0; }
.v-today .lately li + li { border-top: 1px solid var(--line); }
.v-today .lately .st { width: 7px; height: 7px; border-radius: 50%; background: var(--line-strong); transform: translateY(-1px); }
.v-today .lately .st.run { background: var(--accent); animation: pulse 1.6s ease-in-out infinite; }
.v-today .lately .st.bad { background: var(--danger); }
.v-today .lately .st.done { background: var(--ok); }
.v-today .lately .t { font-size: 14.5px; }
.v-today .lately .t span { color: var(--ink-3); }
.v-today .lately time { font-size: 12.5px; color: var(--ink-3); white-space: nowrap; }
.v-today aside { position: sticky; top: var(--s4); padding-top: var(--s5); border-top: 1px solid var(--line); }
.v-today .day { padding: var(--s3) 0 var(--s4); }
.v-today .day + .day { border-top: 1px solid var(--line); }
.v-today .day h4 { font-size: 12.5px; font-weight: 600; color: var(--ink-2); margin-bottom: var(--s2); }
.v-today .day h4 b { font-family: var(--font-display); font-size: 16px; font-weight: 480; color: var(--ink); margin-right: 6px; }
.v-today .ev { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: var(--s3); padding: 4px 0; font-size: 14px; }
.v-today .ev time { color: var(--ink-3); font-size: 12.5px; padding-top: 2px; }
.v-today .ev small { display: block; color: var(--ink-3); font-size: 12.5px; }
.v-today .ev.task time { color: var(--accent); }
.v-today .ev.over time { color: var(--attention); font-weight: 600; }
.v-today .ev .by { color: var(--accent); }
.v-today .free { font-size: 13.5px; color: var(--ink-3); }
@media (max-width: 1180px) { .v-today .cols { grid-template-columns: minmax(0, 1fr) 280px; column-gap: var(--s6); } }
@media (max-width: 900px) { .v-today .cols { grid-template-columns: 1fr; grid-template-areas: 'a' 'd' 'c'; } .v-today aside { position: static; } }
`;

const SIGNAL_ICON = { sleep_debt: 'moon', low_recovery: 'heart', mood_dip: 'leaf', activity_drop: 'footprints', inactivity: 'footprints' };
const human = (s) => String(s || '').replace(/[_-]+/g, ' ').trim();
const cap1 = (s) => { s = human(s); return s.charAt(0).toUpperCase() + s.slice(1); };

export function describeRequest(a) {
  if (a.summary) return a.summary;
  const args = a.args || a.args_preview || {};
  const bits = Object.entries(args).filter(([, v]) => v != null && typeof v !== 'object' && String(v).length < 80).slice(0, 4).map(([k, v]) => `${human(k)} ${v}`);
  return `An inhabitant asked to ${human(a.capability)}${bits.length ? ' (' + bits.join(', ') + ')' : ''}, which is beyond what it was granted.`;
}

export default {
  id: 'today', title: 'Today',
  mount(root, ctx) {
    const { h, api, fmt, icon } = ctx;
    if (!document.querySelector('style[data-view="today"]')) document.head.append(h('style', { dataset: { view: 'today' }, text: CSS }));
    let alive = true; const offs = [];
    const now = new Date(); const hr = now.getHours();
    const owner = (ctx.state()?.owner?.name || '').split(' ')[0];
    const greet = hr < 5 ? 'Still up' : hr < 12 ? 'Good morning' : hr < 18 ? 'Good afternoon' : 'Good evening';
    const lede = h('p', { class: 'lede' }, h('span', { class: 'skeleton', style: { width: '360px' } }));
    const head = h('header', { class: 'head' },
      h('p', { class: 'eyebrow', text: now.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }) }),
      h('h1', { class: 'display', text: `${greet}${owner ? ', ' + owner : ''}.` }), lede);
    const sec = (title, link) => { const body = h('div', null, h('span', { class: 'skeleton', style: { width: '60%' } })); const el = h('section', { class: 'blk' }, h('div', { class: 'split' }, h('h2', { class: 'section', text: title }), link || null), body); return { el, body }; };
    const go = (label, id, params) => h('button', { class: 'link more', type: 'button', onclick: () => ctx.navigate(id, params) }, label, ' →');
    const sDec = sec('Waiting for your decision');
    const sNot = sec('Noticed in your records', go('Open Life', 'life'));
    const sSaid = sec('Said unprompted', go('Read in Conversation', 'conversation', { thread: 'notices' }));
    const sLate = sec('Now and lately', go('Open Activity', 'activity'));
    const ahead = h('div', null, h('span', { class: 'skeleton' }));
    const aside = h('aside', null, h('div', { class: 'split' }, h('h2', { class: 'section', text: 'The days ahead' }), go('World', 'world')), ahead);
    sDec.el.hidden = true;
    root.append(head, h('div', { class: 'cols' }, h('div', { class: 'col-a' }, sDec.el, sNot.el), aside, h('div', { class: 'col-c' }, sSaid.el, sLate.el)));

    const counts = { dec: null, sig: null, today: null };
    const say = () => {
      const p = [];
      if (counts.dec) p.push(counts.dec === 1 ? 'One decision is waiting for you.' : `${counts.dec} decisions are waiting for you.`);
      if (counts.sig != null) p.push(counts.sig ? `The habitat noticed ${counts.sig === 1 ? 'one thing' : counts.sig + ' things'} in your records.` : 'Nothing unusual in your records.');
      if (counts.today != null) p.push(counts.today ? `${counts.today === 1 ? 'One commitment' : counts.today + ' commitments'} left today.` : 'Nothing else is on the calendar today.');
      if (p.length) lede.textContent = p.join(' ');
    };

    async function decide(a, verb, btns) {
      btns.forEach((b) => { b.disabled = true; });
      try { await api(`/api/approvals/${a.id}/${verb}`, { method: 'POST' }); ctx.toast(verb === 'approve' ? 'Allowed once. The habitat carries out exactly that request.' : 'Refused. Nothing was done.', 'ok'); }
      catch (e) { ctx.toast(e.message, 'error'); }
      loadDecisions();
    }
    async function loadDecisions() {
      let list; try { list = await api('/api/approvals?state=pending'); } catch { list = null; }
      if (!alive) return;
      if (!list) { sDec.el.hidden = true; return; }
      counts.dec = list.length; say();
      sDec.el.hidden = !list.length;
      sDec.body.replaceChildren(...list.map((a) => {
        const allow = h('button', { class: 'btn primary', type: 'button' }, icon('check'), 'Allow once');
        const refuse = h('button', { class: 'btn', type: 'button' }, 'Refuse');
        allow.onclick = () => decide(a, 'approve', [allow, refuse]); refuse.onclick = () => decide(a, 'deny', [allow, refuse]);
        const exact = h('button', { class: 'btn quiet', type: 'button', onclick: () => ctx.inspect('The exact request', h('div', { class: 'stack' },
          h('dl', { class: 'kv' }, h('dt', { text: 'Capability' }), h('dd', { class: 'mono', text: a.capability }), h('dt', { text: 'Rule' }), h('dd', { text: a.rule || '–' }), h('dt', { text: 'Reason' }), h('dd', { text: a.reason || '–' }),
            h('dt', { text: 'Asked' }), h('dd', { text: fmt.dayTime(a.requested_at) }), h('dt', { text: 'Approval' }), h('dd', { class: 'mono', text: a.id }), h('dt', { text: 'Mission' }), h('dd', { class: 'mono', text: a.mission_id || '–' })),
          h('p', { class: 'eyebrow', text: 'Arguments' }), h('pre', { text: JSON.stringify(a.args || a.args_preview || {}, null, 2) }),
          h('p', { class: 'muted', text: 'Allowing permits this exact request, once. The habitat carries it out itself; no inhabitant gains wider authority.' }))) }, 'See the exact request');
        return h('div', { class: 'decision' }, h('p', { class: 'what', text: describeRequest(a) }), a.reason ? h('p', { class: 'why', text: `${a.reason} · asked ${fmt.rel(a.requested_at)}` }) : null, h('div', { class: 'row' }, allow, refuse, exact));
      }));
    }

    async function loadWorld() {
      let w; try { w = await api('/api/world'); } catch (e) { if (alive) { sNot.body.replaceChildren(h('p', { class: 'empty', text: 'The world could not be read just now.' })); ahead.replaceChildren(h('p', { class: 'empty', text: 'The calendar could not be read just now.' })); } return; }
      if (!alive) return;
      const organ = (n) => (w.organs || []).find((o) => o.name === n);
      const life = organ('life'); const signals = life?.state?.signals || [];
      counts.sig = life ? signals.length : null;
      sNot.el.hidden = !life;
      sNot.body.replaceChildren(signals.length
        ? h('ul', { class: 'noticed' }, signals.map((s) => h('li', null, icon(SIGNAL_ICON[s.kind] || 'spark'), h('div', null, h('p', { text: s.summary }),
          h('small', null, `${cap1(s.kind)}${s.window_days ? ` · looking at ${s.window_days} days` : ''}${s.evidence?.length ? ` · ${s.evidence.length} records as evidence` : ''}`)))))
        : h('p', { class: 'empty', text: 'Nothing stands out against your own recent baseline.' }));

      // The days ahead: calendar commitments and tasks, grouped by local day.
      const cal = organ('calendar'); const tasks = organ('tasks');
      const start = new Date(); start.setHours(0, 0, 0, 0); const DAY = 86400000; const days = [];
      for (let i = 0; i < 6; i++) days.push({ d: new Date(start.getTime() + i * DAY), items: [] });
      const idx = (d) => Math.floor((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - start) / DAY);
      let left = 0;
      for (const e of cal?.state?.events || []) {
        if (e.status === 'cancelled') continue; const s = new Date(e.start); const i = idx(s);
        if (i < 0 || i >= days.length) continue;
        if (i === 0 && new Date(e.end || e.start) > new Date()) left++;
        days[i].items.push({ t: s.getTime(), el: h('div', { class: 'ev' }, h('time', { class: 'num', text: fmt.time(s) }), h('div', null, e.title,
          h('small', null, [e.location, e.flexible ? 'flexible' : null].filter(Boolean).join(' · '), String(e.created_by || '').startsWith('inhabitant') ? h('span', { class: 'by', text: ' · added by an inhabitant' }) : null))) });
      }
      const over = [];
      for (const t of tasks?.state?.tasks || []) {
        if (t.status !== 'open' || !t.due) continue; const d = new Date(String(t.due).slice(0, 10) + 'T00:00:00'); const i = idx(d);
        if (i < 0) over.push(h('div', { class: 'ev task over' }, h('time', { text: 'Overdue' }), h('div', null, t.title, h('small', { text: `was due ${fmt.day(d)}` }))));
        else if (i < days.length) days[i].items.push({ t: d.getTime() + DAY - 1, el: h('div', { class: 'ev task' }, h('time', { text: 'Due' }), h('div', null, t.title)) });
      }
      counts.today = cal ? left : null; say();
      const names = ['Today', 'Tomorrow'];
      ahead.replaceChildren(...[...days.map((day, i) => {
        day.items.sort((a, b) => a.t - b.t);
        const extra = i === 0 ? over : [];
        if (i > 1 && !day.items.length) return null;
        return h('div', { class: 'day' }, h('h4', null, h('b', { text: names[i] || day.d.toLocaleDateString('en-GB', { weekday: 'long' }) }), `${day.d.getDate()} ${day.d.toLocaleDateString('en-GB', { month: 'short' })}`),
          ...extra, ...day.items.map((x) => x.el), !day.items.length && !extra.length ? h('p', { class: 'free', text: 'Nothing planned.' }) : null);
      }), !cal && !tasks ? h('p', { class: 'empty', text: 'No calendar or task organ is attached to this habitat.' }) : null].filter(Boolean));
    }

    async function loadSaid() {
      let msgs = []; let none = false;
      try { const th = await api('/api/threads'); const n = (th || []).find((t) => t.kind === 'notices'); if (n) { const full = await api(`/api/threads/${n.id}`); msgs = (full.messages || []).filter((m) => m.role !== 'owner').slice(-2).reverse(); } else none = true; }
      catch { none = true; }
      if (!alive) return;
      sSaid.body.replaceChildren(msgs.length
        ? h('div', { class: 'said' }, msgs.map((m) => h('blockquote', null, h('p', { text: m.text }), h('footer', { text: `${m.role === 'habitat' ? 'the habitat' : (m.runtime ? `an inhabitant on ${m.runtime}` : 'an inhabitant')} · ${fmt.rel(m.ts)}` }))))
        : h('p', { class: 'empty', text: none ? 'Nothing has been said unprompted.' : 'No inhabitant has spoken on its own initiative yet.' }));
    }

    const STATE = { pending: ['waiting to start', ''], claimed: ['in progress', 'run'], running: ['in progress', 'run'], completed: ['finished', 'done'], failed: ['did not succeed', 'bad'], blocked: ['held back', 'bad'] };
    async function loadLately() {
      let ms; try { ms = await api('/api/missions?limit=6'); } catch { ms = null; }
      if (!alive) return;
      if (!ms || !ms.length) { sLate.body.replaceChildren(h('p', { class: 'empty', text: ms ? 'No inhabitant has been summoned yet. The habitat holds everything in the meantime.' : 'Missions could not be read just now.' })); return; }
      sLate.body.replaceChildren(h('ul', { class: 'lately' }, ms.map((m) => {
        const [word, cls] = STATE[m.state] || [human(m.state), ''];
        const ts = m.updated_at || m.completed_at || m.created_at;
        return h('li', null, h('span', { class: `st ${cls}` }), h('div', { class: 't' }, cap1(m.responsibility), ' ', h('span', { text: `· ${word}` })), ts ? h('time', { text: fmt.rel(ts), title: fmt.dayTime(ts) }) : h('span'));
      })));
    }

    loadDecisions(); loadWorld(); loadSaid(); loadLately();
    let t = null; const soon = (fn) => { clearTimeout(t); t = setTimeout(fn, 300); };
    offs.push(ctx.on('*', (ev) => {
      const k = ev.kind || '';
      if (k.startsWith('approval.')) loadDecisions();
      else if (k.startsWith('mission.')) soon(loadLately);
      else if (k === 'world.changed' || k === 'memory.added') soon(loadWorld);
      else if (k.startsWith('conversation.')) loadSaid();
    }));
    return () => { alive = false; clearTimeout(t); offs.forEach((f) => f()); };
  },
};
