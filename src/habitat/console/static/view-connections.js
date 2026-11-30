// Connections: what the habitat is joined to. Driven by GET /api/connections; without it, only what /api/state and /api/world prove.

const CSS = `
.v-connections{display:flex;flex-direction:column;gap:var(--s6)}
.v-connections .c-head{display:flex;flex-direction:column;gap:var(--s3)}
.v-connections .c-meta{font-size:13px;color:var(--ink-3)}
.v-connections .c-note{border-left:2px solid var(--line-strong);padding:var(--s2) var(--s4);color:var(--ink-2)}
.v-connections .c-group{display:flex;flex-direction:column;min-width:0}
.v-connections .c-grid{display:flex;flex-direction:column;gap:var(--s6)}
@media (min-width:1500px){.v-connections .c-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s7) var(--s8);align-items:start}}
@media (min-width:2200px){.v-connections .c-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
.v-connections .c-group h2{margin:0 0 var(--s2)}
.v-connections .c-item{display:grid;grid-template-columns:minmax(0,1fr) 180px;gap:var(--s3) var(--s5);padding:var(--s4) 0;border-top:1px solid var(--line)}
.v-connections .c-name{font-size:16px;color:var(--ink);font-weight:500;display:flex;gap:var(--s2);align-items:baseline;flex-wrap:wrap}
.v-connections .c-sum{color:var(--ink-2);max-width:62ch;margin:var(--s1) 0 0}
.v-connections .c-status{font-size:13px;display:flex;flex-direction:column;gap:2px;color:var(--ink-3)}
.v-connections .c-status b{font-weight:500;font-size:14px}
.v-connections .c-status .connected{color:var(--ok)}.v-connections .c-status .available,.v-connections .c-status .planned{color:var(--ink-2)}
.v-connections .c-status .experimental,.v-connections .c-status .simulated{color:var(--attention)}.v-connections .c-status .error{color:var(--danger)}
.v-connections .c-acts{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s3)}
.v-connections .c-acts .btn{font-size:13px}
.v-connections-ins{display:flex;flex-direction:column;gap:var(--s4);font-size:14px}
.v-connections-ins dl{display:grid;grid-template-columns:130px 1fr;gap:var(--s2) var(--s3);margin:0}
.v-connections-ins dt{font-size:12px;color:var(--ink-3)}
.v-connections-ins dd{margin:0;overflow-wrap:anywhere}
.v-connections-ins form{display:flex;flex-direction:column;gap:var(--s3)}
.v-connections-ins pre{font:12px/1.5 var(--font-mono);background:var(--surface-2);padding:var(--s3);border-radius:var(--r1);white-space:pre-wrap;overflow-wrap:anywhere;margin:0}
`;

const cap1 = (s) => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const nice = (s) => String(s ?? '').replace(/[_-]/g, ' ');
const STATUS = { connected: 'Connected', available: 'Available, not configured', experimental: 'Experimental', simulated: 'Simulated', planned: 'Planned, not built', error: 'Error' };
const ACCESS = { read: 'Read only', 'read-write': 'Read and write', none: 'No access' };

export default {
  id: 'connections',
  title: 'Connections',
  mount(root, ctx) {
    const { h, fmt } = ctx;
    if (!document.querySelector('style[data-view="connections"]')) {
      const st = document.createElement('style'); st.dataset.view = 'connections'; st.textContent = CSS; document.head.append(st);
    }
    let conns = null; let registry = true; let world = null; let error = null; let alive = true;
    const elBody = h('div', { class: 'stack', style: 'gap:var(--s6)' });
    root.append(
      h('div', { class: 'c-head' },
        h('div', { class: 'eyebrow' }, 'Connections'),
        h('h1', { class: 'display' }, 'What the habitat is joined to'),
        h('p', { class: 'lede' }, 'Each connection says honestly what it is: connected, available but not configured, experimental, simulated, or only planned. Nothing here pretends to sync.')),
      elBody);

    async function run(c, a, body) {
      try {
        const res = await ctx.api(`/api/connections/${encodeURIComponent(c.name)}/${encodeURIComponent(a.name)}`, { method: 'POST', body: body || {} });
        ctx.toast(`${a.label || cap1(nice(a.name))}: done.`, 'ok');
        if (res && res.result != null) ctx.inspect(`${c.title || c.name}: ${a.label || a.name}`, h('div', { class: 'v-connections-ins' }, h('p', {}, 'The habitat returned:'), h('pre', {}, typeof res.result === 'string' ? res.result : JSON.stringify(res.result, null, 2))));
        await load();
      } catch (err) { ctx.toast(`${a.label || a.name} did not go through: ${err.message}`, 'danger'); }
    }
    function actionForm(c, a) {
      const inputs = [];
      const form = h('form', {});
      for (const arg of a.args || []) {
        const t = arg.type || 'string';
        const input = t === 'boolean' ? h('input', { type: 'checkbox' }) : h('input', { type: t === 'number' || t === 'integer' ? 'number' : t === 'secret' || t === 'password' ? 'password' : 'text', autocomplete: 'off' });
        if (arg.required && t !== 'boolean') input.required = true;
        inputs.push([arg, input, t]);
        form.append(h('label', { class: 'field' }, h('span', {}, (arg.label || cap1(nice(arg.name))) + (arg.required ? '' : ' (optional)')), input));
      }
      const btn = h('button', { class: 'btn ' + (a.destructive ? 'danger' : 'primary'), type: 'submit' }, a.label || cap1(nice(a.name)));
      form.append(h('div', { class: 'row' }, btn, h('button', { class: 'btn quiet', type: 'button', onclick: () => ctx.closeInspector() }, 'Not now')));
      form.addEventListener('submit', async (ev) => {
        ev.preventDefault(); const body = {};
        for (const [arg, input, t] of inputs) { if (t === 'boolean') body[arg.name] = input.checked; else if (input.value !== '') body[arg.name] = t === 'number' || t === 'integer' ? Number(input.value) : input.value; }
        btn.disabled = true; ctx.closeInspector(); await run(c, a, body);
      });
      ctx.inspect(`${c.title || c.name}: ${a.label || a.name}`, h('div', { class: 'v-connections-ins' },
        a.destructive ? h('p', {}, 'This removes or disconnects something. It is sent to the habitat only when you confirm below.') : null, form));
    }
    function details(c) {
      const dl = h('dl', {});
      const row = (k, v) => { if (v == null || v === '') return; dl.append(h('dt', {}, k), h('dd', {}, typeof v === 'object' ? JSON.stringify(v) : String(v))); };
      row('Status', STATUS[c.status] || c.status); row('Access', ACCESS[c.access] || c.access); row('Territory', c.territory);
      row('Last sync', c.last_sync ? `${fmt.dayTime(c.last_sync)} (${c.last_sync})` : 'Never');
      row('Needs', (c.requires || []).join(', '));
      for (const [k, v] of Object.entries(c.detail || {})) row(cap1(nice(k)), v);
      ctx.inspect(c.title || c.name, h('div', { class: 'v-connections-ins' }, h('p', {}, c.summary || ''), dl));
    }
    function item(c) {
      const status = c.simulated && c.status !== 'simulated' ? 'simulated' : c.status;
      const acts = h('div', { class: 'c-acts' });
      for (const a of c.actions || []) acts.append(h('button', { class: 'btn' + (a.destructive ? ' danger' : ''), onclick: () => ((a.args || []).length || a.destructive ? actionForm(c, a) : run(c, a)) }, a.label || cap1(nice(a.name))));
      if (c.detail && Object.keys(c.detail).length || registry) acts.append(h('button', { class: 'btn quiet', onclick: () => details(c) }, 'Details'));
      const needs = (c.requires || []);
      return h('div', { class: 'c-item' },
        h('div', {},
          h('div', { class: 'c-name' }, c.title || cap1(nice(c.name)), c.simulated ? h('span', { class: 'sim' }, 'simulated') : null),
          h('p', { class: 'c-sum' }, c.summary || ''),
          needs.length && c.status !== 'connected' ? h('p', { class: 'c-meta' }, `Needs: ${needs.join(', ')}.`) : null,
          acts.childNodes.length ? acts : null),
        h('div', { class: 'c-status' },
          h('b', { class: status }, STATUS[status] || cap1(nice(status || 'unknown'))),
          c.access ? h('span', {}, ACCESS[c.access] || c.access) : null,
          registry && !['planned', 'available'].includes(c.status) ? h('span', {}, c.last_sync ? `Last sync ${fmt.rel(c.last_sync)}` : 'No sync recorded') : null));
    }

    function verifiable() {
      const st = ctx.state() || {}; const out = [];
      out.push({ name: 'inference', title: 'Inference provider', territory: 'Thought', status: st.provider && st.provider !== 'none' ? 'connected' : 'available', access: st.provider && st.provider !== 'none' ? 'read-write' : 'none',
        summary: st.provider && st.provider !== 'none' ? `Model calls go to ${st.provider} (${st.model}) through the habitat’s own gateway, which meters and can refuse every call.` : 'No model provider is connected in this mode. The inhabitant is a labelled scripted stand-in with no model.',
        requires: st.provider && st.provider !== 'none' ? [] : ['a provider key in the habitat’s environment'], detail: { provider: st.provider, model: st.model, runtimes: (st.runtimes || []).join(', '), prices: st.prices_source } });
      out.push({ name: 'web', title: 'Web search and reading', territory: 'The outside world', status: st.web === 'fixture' ? 'simulated' : 'connected', simulated: st.web === 'fixture', access: 'read',
        summary: st.web === 'fixture' ? 'Search results and pages are labelled local fixtures, not the live web.' : 'Search and public pages through the habitat’s web provider chain. Loopback and private addresses are refused.', detail: { provider: st.web } });
      for (const o of (world || [])) out.push({ name: o.name, title: (o.title || o.name).replace(/\s*\(simulated\)/i, ''), territory: 'Kept by the habitat itself', status: o.simulated ? 'simulated' : 'connected', simulated: !!o.simulated,
        access: Object.keys(o.owner_actions || {}).length ? 'read-write' : 'read', summary: o.description || '', detail: { 'owner actions': Object.keys(o.owner_actions || {}).join(', ') || 'none' } });
      return out;
    }

    function render() {
      if (error) { elBody.replaceChildren(h('p', { class: 'empty' }, `Connections could not be read (${error}).`)); return; }
      if (!conns && !world) { elBody.replaceChildren(h('div', { class: 'skeleton', style: 'height:160px' })); return; }
      const list = registry ? conns : verifiable();
      const groups = new Map();
      for (const c of list) { const k = c.territory || 'Other'; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(c); }
      const nodes = [];
      if (!registry) nodes.push(h('p', { class: 'c-note' }, 'The connector registry is not in this build, so there is nothing to connect or configure here. What follows is only what the habitat itself reports as true right now.'));
      else {
        const n = (s) => list.filter((c) => c.status === s).length;
        nodes.push(h('p', { class: 'c-meta' }, `${n('connected')} connected · ${n('available')} available · ${n('experimental')} experimental · ${list.filter((c) => c.status === 'simulated' || c.simulated).length} simulated · ${n('planned')} planned`));
      }
      if (!list.length) nodes.push(h('p', { class: 'empty' }, 'The habitat reports no connections.'));
      nodes.push(h('div', { class: 'c-grid' }, ...[...groups].map(([k, cs]) => h('section', { class: 'c-group' }, h('h2', { class: 'title' }, cap1(nice(k))), ...cs.map(item)))));
      elBody.replaceChildren(...nodes);
    }

    async function load() {
      try {
        try { const r = await ctx.api('/api/connections'); conns = Array.isArray(r) ? r : (r && r.connections) || []; registry = true; }
        catch (err) { if (err.status !== 404) throw err; registry = false; const w = await ctx.api('/api/world'); world = (w && w.organs) || []; }
        error = null;
      } catch (err) { error = err.message || 'unknown error'; }
      if (alive) render();
    }
    render(); load();
    return () => { alive = false; };
  },
};
