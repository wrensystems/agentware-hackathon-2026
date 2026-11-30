// Settings: what the habitat runs on, what it may spend, when it may speak unprompted, and what is true about privacy.
// Read-only wherever the habitat has no endpoint to change something.

const CSS = `
.v-settings{display:flex;flex-direction:column;gap:var(--s7)}
.v-settings .s-head{display:flex;flex-direction:column;gap:var(--s3)}
.v-settings .s-sec{display:grid;grid-template-columns:220px 1fr;gap:var(--s4) var(--s6);border-top:1px solid var(--line-strong);padding-top:var(--s5)}
.v-settings .s-sec>h2{margin:0}
.v-settings .s-cols{display:flex;flex-direction:column;gap:var(--s7)}
@media (min-width:1500px){
.v-settings .s-cols{display:block;column-count:2;column-gap:var(--s8)}
.v-settings .s-sec{break-inside:avoid;margin-bottom:var(--s7);grid-template-columns:180px minmax(0,1fr)}
}
.v-settings .s-body{display:flex;flex-direction:column;gap:var(--s4);max-width:66ch}
.v-settings .s-body p{margin:0;color:var(--ink-2)}
.v-settings .seg{align-self:flex-start;flex-wrap:wrap}
.v-settings .s-meta{font-size:13px;color:var(--ink-3)}
.v-settings dl{display:grid;grid-template-columns:150px 1fr;gap:var(--s2) var(--s4);margin:0}
.v-settings dt{font-size:13px;color:var(--ink-3)}
.v-settings dd{margin:0;overflow-wrap:anywhere}
.v-settings .s-bar{height:4px;background:var(--surface-2);border-radius:2px;overflow:hidden}
.v-settings .s-bar i{display:block;height:100%;background:var(--accent)}
.v-settings .s-bar.over i{background:var(--danger)}
.v-settings .s-line{display:flex;gap:var(--s3);align-items:center;flex-wrap:wrap}
.v-settings .s-line input{font:inherit;padding:4px 8px;border:1px solid var(--line-strong);border-radius:var(--r1);background:var(--surface);color:var(--ink)}
.v-settings .s-line input[type=number]{width:72px}
.v-settings .s-list{margin:0;padding-left:var(--s4);color:var(--ink-2);display:flex;flex-direction:column;gap:var(--s2)}
@media (max-width:820px){.v-settings .s-sec{grid-template-columns:1fr}}
`;

const cap1 = (s) => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const nice = (s) => String(s ?? '').replace(/[_-]/g, ' ');

export default {
  id: 'settings',
  title: 'Settings',
  mount(root, ctx) {
    const { h, fmt } = ctx;
    if (!document.querySelector('style[data-view="settings"]')) {
      const st = document.createElement('style'); st.dataset.view = 'settings'; st.textContent = CSS; document.head.append(st);
    }
    let settings; let resp = []; let alive = true; let localState = null;
    const elBody = h('div', { class: 's-cols' });
    root.append(
      h('div', { class: 's-head' },
        h('div', { class: 'eyebrow' }, 'Settings'),
        h('h1', { class: 'display' }, 'How this habitat is set up'),
        h('p', { class: 'lede' }, 'What it thinks with, what it may spend, when it may speak first, and what is true about your data. Where the habitat offers no way to change something from here, it is shown as it is.')),
      elBody);

    const sec = (title, ...body) => h('section', { class: 's-sec' }, h('h2', { class: 'title' }, title), h('div', { class: 's-body' }, ...body.flat().filter(Boolean)));
    const dl = (rows) => { const d = h('dl', {}); for (const [k, v] of rows) if (v != null && v !== '') d.append(h('dt', {}, k), h('dd', {}, v)); return d; };
    const state = () => localState || ctx.state() || {};

    function model() {
      const st = state(); const live = st.provider && st.provider !== 'none';
      const prov = st.providers;
      return sec('Model and runtimes',
        h('p', {}, live ? `Inhabitants think with ${st.model} from ${st.provider}, always through the habitat’s own gateway, which meters every call and can refuse it.`
          : 'No model provider is connected in this mode. The inhabitant is a labelled scripted stand-in: it exercises the real habitat but understands nothing.'),
        dl([['Mode', nice(st.mode)], ['Provider', st.provider === 'none' ? 'None' : st.provider], ['Model', live ? st.model : `${st.model || 'not set'} (configured, not in use)`],
          ['Runtimes installed', (st.runtimes || []).join(', ')], ['Web', st.web === 'fixture' ? 'Local fixtures (simulated), not the live web' : nice(st.web)], ['Prices', st.prices_source]]),
        prov ? h('div', {}, h('button', { class: 'btn quiet', onclick: () => ctx.inspect('Providers, as reported', h('pre', { style: 'font:12px/1.5 var(--font-mono);white-space:pre-wrap;overflow-wrap:anywhere' }, JSON.stringify(prov, null, 2))) }, 'Provider details')) : null,
        h('p', { class: 's-meta' }, 'The provider, model and installed runtimes are fixed when the habitat starts (its environment and command line). There is no endpoint to change them while it runs.'));
    }

    function conversation() {
      const st = state(); const cur = st.conversation_runtime;
      const opts = ['rotate', ...(st.runtimes || [])];
      const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Who answers next' });
      for (const o of opts) seg.append(h('button', { 'aria-pressed': String(o === cur), onclick: async () => {
        try { await ctx.api('/api/conversation/runtime', { method: 'POST', body: { runtime: o } }); localState = await ctx.api('/api/state'); ctx.toast(o === 'rotate' ? 'A different runtime will answer each turn.' : `${o} will answer next.`, 'ok'); render(); }
        catch (err) { ctx.toast('Could not change it: ' + err.message, 'danger'); }
      } }, o === 'rotate' ? 'Rotate each turn' : o));
      return sec('Who answers next',
        h('p', {}, 'Inhabitants are replaceable. In conversation you can choose which agent runtime is summoned for your next message, or let the habitat rotate so each turn is a different one working from the same habitat state.'),
        seg,
        (st.runtimes || []).length < 2 ? h('p', { class: 's-meta' }, 'Only one runtime is available in this mode, so rotating has nothing to rotate between.') : null);
    }

    function budgets() {
      const sp = state().spend || {}; const ceil = Number(sp.ceiling_usd || 0); const spent = Number(sp.spent_usd || 0);
      const rows = resp.map((r) => { const b = (r.grant || {}).budget || {}; return [cap1(nice(r.name)), `up to $${Number(b.max_cost_usd || 0).toFixed(2)} a run · ${b.max_turns ?? '?'} turns · ${b.max_seconds != null ? fmt.duration(b.max_seconds) : '?'} · ${b.max_attempts ?? '?'} attempts`]; });
      return sec('Budgets and spend',
        h('p', {}, ceil ? `${fmt.money(spent)} of a ${fmt.money(ceil)} ceiling is spent. ${fmt.money(sp.this_habitat_usd || 0)} of that was this habitat; the spend ledger is shared by every habitat on this machine.` : 'No spend ceiling is reported.'),
        ceil ? h('div', { class: 's-bar' + (spent >= ceil ? ' over' : '') }, h('i', { style: `width:${Math.min(100, (spent / ceil) * 100).toFixed(1)}%` })) : null,
        ceil && spent >= ceil ? h('p', { class: 's-meta' }, 'The ceiling is reached: the gateway refuses every further model call until the ceiling is raised where the habitat is started.') : null,
        rows.length ? h('div', { class: 'stack' }, h('h3', { class: 'section' }, 'Per automation'), dl(rows)) : null,
        h('p', { class: 's-meta' }, 'The ceiling is set when the habitat starts and each automation’s budget is part of its grant. Neither can be changed from here.'));
    }

    function proactivity() {
      if (settings === undefined) return sec('Speaking first', h('div', { class: 'skeleton', style: 'height:60px' }));
      const p = settings && settings.proactivity;
      if (!p) return sec('Speaking first', h('p', {}, 'Proactivity preferences (quiet hours, a daily limit, snooze) are not in this build, so nothing is shown or settable here. Each automation that can speak unprompted can still be turned off under Automations.'),
        h('div', {}, h('button', { class: 'btn', onclick: () => ctx.navigate('automations') }, 'Open Automations')));
      const save = async (body, msg) => {
        try { const r = await ctx.api('/api/settings/proactivity', { method: 'POST', body }); settings = Object.assign({}, settings, { proactivity: (r && r.proactivity) || r || p }); ctx.toast(msg, 'ok'); }
        catch (err) { ctx.toast('The habitat did not accept that: ' + err.message, 'danger'); }
        render();
      };
      const q = p.quiet_hours || {};
      const start = h('input', { type: 'time', value: q.start || '', 'aria-label': 'Quiet hours start' });
      const end = h('input', { type: 'time', value: q.end || '', 'aria-label': 'Quiet hours end' });
      const saveQuiet = () => { if (start.value && end.value && (start.value !== q.start || end.value !== q.end)) save({ quiet_hours: { start: start.value, end: end.value } }, `Quiet between ${start.value} and ${end.value}.`); };
      start.addEventListener('change', saveQuiet); end.addEventListener('change', saveQuiet);
      const max = h('input', { type: 'number', min: 0, max: 50, step: 1, value: p.max_unprompted_per_day ?? '', 'aria-label': 'Unprompted messages per day' });
      max.addEventListener('change', () => { if (max.value !== '' && Number(max.value) !== p.max_unprompted_per_day) save({ max_unprompted_per_day: Number(max.value) }, `At most ${max.value} unprompted messages a day.`); });
      const snoozed = p.snooze_until && new Date(p.snooze_until) > new Date();
      const snooze = (hours) => save({ snooze_until: new Date(Date.now() + hours * 3600e3).toISOString() }, `Snoozed for ${hours} hour${hours === 1 ? '' : 's'}.`);
      return sec('Speaking first',
        h('p', {}, 'Some automations may tell you something without being asked. These limits apply to all of them; they never stop the habitat answering when you write.'),
        h('div', { class: 's-line' }, h('button', { class: 'btn', onclick: () => save({ enabled: p.enabled === false }, p.enabled === false ? 'The habitat may speak first again.' : 'The habitat will not speak first.') }, p.enabled === false ? 'Turn on' : 'Turn off'),
          h('span', {}, p.enabled === false ? 'The habitat will not speak to you unprompted.' : 'The habitat may speak to you unprompted, within the limits below.')),
        h('div', { class: 's-line' }, h('span', {}, 'Quiet from'), start, h('span', {}, 'until'), end),
        h('div', { class: 's-line' }, h('span', {}, 'At most'), max, h('span', {}, 'unprompted messages a day')),
        h('div', { class: 's-line' }, h('span', {}, snoozed ? `Snoozed until ${fmt.dayTime(p.snooze_until)}.` : 'Not snoozed.'),
          h('button', { class: 'btn', onclick: () => snooze(1) }, 'Snooze 1 hour'), h('button', { class: 'btn', onclick: () => snooze(8) }, 'Snooze 8 hours'),
          snoozed ? h('button', { class: 'btn quiet', onclick: () => save({ snooze_until: null }, 'Snooze cleared.') }, 'End snooze') : null));
    }

    function privacy() {
      const st = state(); const o = st.owner || {};
      return sec('Privacy, plainly',
        h('ul', { class: 's-list' },
          h('li', {}, `${o.name || 'The owner'} is a fictional person${o.synthetic === false ? '' : ', and everything about them in this habitat is synthetic sample data'}. ${o.note && !/fictional/i.test(o.note) ? o.note : 'No real person’s records are here.'}`),
          h('li', {}, 'All durable state lives in one local database file and a local vault folder owned by this habitat process', st.vault ? ` (vault: ${st.vault})` : '', '. Nothing is synced anywhere by this interface.'),
          h('li', {}, 'This owner API listens on this machine only and has no login. Requests that change state are refused when they come from another website in your browser, but any program running on this machine can call it.'),
          h('li', {}, 'An inhabitant has exactly two channels, both owned by the habitat: its tools and the inference gateway. It cannot reach this API, and its web reading refuses loopback and private addresses.'),
          st.provider && st.provider !== 'none' ? h('li', {}, `When a model is in use, the text an inhabitant is given (including records served as context) is sent to ${st.provider} to get an answer.`) : h('li', {}, 'In this mode no model is called, so nothing is sent to a model provider.'),
          h('li', {}, 'The home is a simulation with real, inspectable state. No real devices, accounts or calendars are connected unless Connections says so.')),
        (st.labels || []).length ? h('div', { class: 'stack' }, h('h3', { class: 'section' }, 'What this habitat declares about itself'), h('ul', { class: 's-list' }, ...st.labels.map((l) => h('li', {}, l)))) : null);
    }

    function render() {
      const a = document.activeElement;
      if (a && elBody.contains(a) && a.tagName === 'INPUT') return; // never redraw under someone typing
      elBody.replaceChildren(model(), conversation(), budgets(), proactivity(), privacy());
    }
    async function load() {
      const [se, rs] = await Promise.all([ctx.api('/api/settings').catch(() => null), ctx.api('/api/responsibilities').catch(() => [])]);
      if (!alive) return; settings = se; resp = rs || []; render();
    }
    let off = null;
    if (ctx.onState) off = ctx.onState(() => { localState = null; render(); });
    render(); load();
    return () => { alive = false; if (typeof off === 'function') off(); };
  },
};
