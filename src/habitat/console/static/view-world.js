// World: the owner's territories (organs). State from GET /api/world; every control is built from an organ's owner_actions.

const CSS = `
.v-world{display:flex;flex-direction:column;gap:var(--s6)}
.v-world .w-head{display:flex;flex-direction:column;gap:var(--s3)}
.v-world .w-sechead{display:flex;justify-content:space-between;align-items:baseline;gap:var(--s4);flex-wrap:wrap}
.v-world .w-body{display:flex;flex-direction:column;gap:var(--s7)}
.v-world .w-panel{display:none;flex-direction:column;gap:var(--s5);min-width:0}
.v-world .w-panel.cur{display:flex}
@media (min-width:1500px){
.v-world>.seg{display:none}
.v-world .w-body{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:var(--s7) var(--s8);align-items:start}
.v-world .w-panel{display:flex}
.v-world .w-panel[data-organ=home],.v-world .w-panel.wide{grid-column:1/-1}
}
@media (min-width:2200px){
.v-world .w-body{grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) minmax(0,1.2fr)}
.v-world .w-panel[data-organ=home]{grid-column:auto}
.v-world .w-panel[data-organ=vault]{grid-column:1/3}
}
.v-world .w-meta{font-size:13px;color:var(--ink-3)}
.v-world .w-day{font:400 18px/1.3 var(--font-display);padding:var(--s5) 0 var(--s2);border-bottom:1px solid var(--line-strong)}
.v-world .w-day small{font:13px var(--font-text);color:var(--ink-3);margin-left:var(--s2)}
.v-world .seg{align-self:flex-start;flex-wrap:wrap}
.v-world .w-row{display:grid;grid-template-columns:160px 1fr auto;gap:var(--s4);padding:var(--s3) 0;border-bottom:1px solid var(--line);align-items:baseline}
.v-world .w-row .when{font-size:13px;color:var(--ink-2);font-variant-numeric:tabular-nums}
.v-world .w-row .what{font-size:15px;color:var(--ink)}
.v-world .w-row.off .what{text-decoration:line-through;color:var(--ink-3)}
.v-world .w-row .acts{display:flex;gap:var(--s1);opacity:.75}
.v-world .w-row:hover .acts,.v-world .w-row:focus-within .acts{opacity:1}
.v-world .w-row .btn{font-size:13px;padding:3px 8px}
.v-world .w-flex{color:var(--accent)}
.v-world .w-over{color:var(--danger)}
.v-world .w-check{width:18px;height:18px;border:1.5px solid var(--line-strong);border-radius:50%;background:var(--surface);cursor:pointer;padding:0;vertical-align:-3px;margin-right:var(--s3);transition:border-color var(--dur) var(--ease),background var(--dur) var(--ease)}
.v-world .w-check:hover{border-color:var(--accent);background:var(--accent-soft)}
.v-world .w-task{grid-template-columns:1fr auto}
.v-world .w-rooms{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:var(--s6) var(--s7)}
.v-world .w-room h3{font:400 20px/1.3 var(--font-display);margin:0 0 var(--s2);padding-bottom:var(--s2);border-bottom:1px solid var(--line-strong)}
.v-world .w-dev{padding:var(--s3) 0;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:var(--s2)}
.v-world .w-dev .nm{display:flex;justify-content:space-between;gap:var(--s3);align-items:baseline}
.v-world .w-set{display:flex;flex-wrap:wrap;gap:var(--s2) var(--s4);font-size:13px;color:var(--ink-2);align-items:center}
.v-world .w-set label{display:inline-flex;gap:var(--s2);align-items:center}
.v-world .w-set input[type=number],.v-world .w-set input[type=text]{width:72px;font:inherit;padding:2px 6px;border:1px solid var(--line-strong);border-radius:var(--r1);background:var(--surface);color:var(--ink)}
.v-world .w-never{font-size:12px;color:var(--attention)}
.v-world .w-simnote{border-left:2px solid var(--attention);padding:var(--s2) var(--s4);color:var(--ink-2);background:var(--attention-soft)}
.v-world .w-changes{display:flex;flex-direction:column}
.v-world .w-chg{display:grid;grid-template-columns:160px 150px 1fr;gap:var(--s3);font-size:13px;padding:6px 0;border-top:1px solid var(--line);color:var(--ink-2)}
.v-world .w-chg span:first-child{color:var(--ink-3)}
.v-world .w-add{border-top:1px solid var(--line);padding-top:var(--s4)}
.v-world .w-add>summary{cursor:pointer;color:var(--accent);font-weight:500;list-style:none}
.v-world .w-add>summary::-webkit-details-marker{display:none}
.v-world-form{display:flex;flex-direction:column;gap:var(--s3);padding-top:var(--s4);max-width:460px}
.v-world-form .hint{font-size:12px;color:var(--ink-3)}
.v-world-form label.ck{display:flex;gap:var(--s2);align-items:center}
`;

const cap1 = (s) => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const nice = (s) => String(s ?? '').replace(/_/g, ' ');
const pad = (n) => String(n).padStart(2, '0');
const localInput = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const dayKey = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const fmtv = (v) => v === true ? 'yes' : v === false ? 'no' : v == null ? 'nothing' : String(v);
const by = (a) => a === 'owner' ? 'you' : a === 'habitat' ? 'the habitat' : a === 'seed' || a === 'habitat:seed' ? 'the sample data' : String(a || '').startsWith('inhabitant') ? 'an inhabitant' : (a || 'not recorded');

export default {
  id: 'world',
  title: 'World',
  mount(root, ctx) {
    const { h, fmt } = ctx;
    if (!document.querySelector('style[data-view="world"]')) {
      const st = document.createElement('style'); st.dataset.view = 'world'; st.textContent = CSS; document.head.append(st);
    }
    let organs = null; let error = null; let changes = []; let alive = true; let timer = 0;
    let current = (ctx.params && ctx.params.organ) || 'calendar';
    const elNav = h('div', { class: 'seg', role: 'group', 'aria-label': 'Territory' });
    const elBody = h('div', { class: 'w-body' });
    root.append(
      h('div', { class: 'w-head' },
        h('div', { class: 'eyebrow' }, 'World'),
        h('h1', { class: 'display' }, 'The places the habitat can reach'),
        h('p', { class: 'lede' }, 'Your calendar, tasks, home and knowledge vault, as the habitat holds them. You can change anything here directly; inhabitants can only do what an automation’s grant allows, and every change records who made it.')),
      elNav, elBody);

    const organ = (n) => (organs || []).find((o) => o.name === n);

    // A form built from an owner action's JSON schema. `preset` values are sent but not shown.
    function actionForm(o, name, preset = {}, done) {
      const spec = (o.owner_actions || {})[name]; if (!spec) return null;
      const props = (spec.args && spec.args.properties) || {}; const req = new Set((spec.args && spec.args.required) || []);
      const inputs = {};
      const form = h('form', { class: 'v-world-form' });
      form.append(h('div', { class: 'hint' }, spec.description || ''));
      for (const [key, p] of Object.entries(props)) {
        if (key in preset && preset[key] !== undefined && preset.__show !== key && !(preset.__edit || []).includes(key)) continue;
        const types = [].concat(p.type || 'string'); const desc = p.description || '';
        let input; let kind = 'text';
        if (p.enum) { input = h('select', {}, ...(req.has(key) ? [] : [h('option', { value: '' }, 'No change')]), ...p.enum.map((v) => h('option', { value: v }, nice(v)))); kind = 'enum'; }
        else if (types.includes('boolean') && types.length === 1) { input = h('input', { type: 'checkbox' }); kind = 'bool'; }
        else if (types.includes('integer') || (types.includes('number') && types.length === 1)) { input = h('input', { type: 'number', min: p.minimum, max: p.maximum, step: types.includes('integer') ? 1 : 'any' }); kind = 'num'; }
        else if (/date-time/i.test(desc)) { input = h('input', { type: 'datetime-local' }); kind = 'dt'; }
        else if (/YYYY-MM-DD/.test(desc) || key === 'due') { input = h('input', { type: 'date' }); kind = 'date'; }
        else { input = h('input', { type: 'text', maxlength: p.maxLength }); kind = types.length > 1 ? 'any' : 'text'; }
        if (req.has(key) && kind !== 'bool') input.required = true;
        if (preset[key] !== undefined) { if (kind === 'bool') input.checked = !!preset[key]; else if (kind === 'dt') input.value = localInput(preset[key]); else input.value = preset[key]; }
        inputs[key] = [input, kind];
        const label = cap1(nice(key)) + (req.has(key) || kind === 'bool' ? '' : ' (optional)');
        form.append(kind === 'bool' ? h('label', { class: 'ck' }, input, label, desc ? h('span', { class: 'hint' }, desc) : null)
          : h('label', { class: 'field' }, h('span', {}, label), input, desc && kind !== 'dt' && kind !== 'date' ? h('span', { class: 'hint' }, desc) : null));
      }
      const btn = h('button', { class: 'btn primary', type: 'submit' }, cap1(nice(name)));
      form.append(h('div', { class: 'row' }, btn));
      form.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const body = {};
        for (const [k, v] of Object.entries(preset)) if (!k.startsWith('__') && v !== undefined && !(k in inputs)) body[k] = v;
        for (const [k, [input, kind]] of Object.entries(inputs)) {
          if (kind === 'bool') { body[k] = input.checked; continue; }
          const v = input.value; if (v === '') continue;
          if (kind === 'num') body[k] = Number(v);
          else if (kind === 'dt') body[k] = new Date(v).toISOString();
          else if (kind === 'any') body[k] = v === 'true' ? true : v === 'false' ? false : (v.trim() !== '' && !Number.isNaN(Number(v)) ? Number(v) : v);
          else body[k] = v;
        }
        btn.disabled = true;
        const ok = await act(o.name, name, body);
        btn.disabled = false;
        if (ok) { form.reset(); if (done) done(); }
      });
      return form;
    }

    async function act(organName, action, body) {
      try {
        await ctx.api(`/api/world/${encodeURIComponent(organName)}/${encodeURIComponent(action)}`, { method: 'POST', body });
        ctx.toast(`Done: ${nice(action)} (${nice(organName)}). Recorded as your change.`, 'ok');
        await load(); return true;
      } catch (err) { ctx.toast(`The habitat refused: ${err.message}`, 'danger'); return false; }
    }
    const has = (o, a) => !!(o.owner_actions || {})[a];
    const inspectForm = (title, o, name, preset) => { const f = actionForm(o, name, preset, () => ctx.closeInspector()); if (f) ctx.inspect(title, f); };
    const addBlock = (o, name, label) => has(o, name) ? h('details', { class: 'w-add' }, h('summary', {}, '+ ' + label), actionForm(o, name)) : null;

    function changesBlock(o) {
      const list = changes.filter((e) => (e.data || {}).organ === o.name).slice(-8).reverse();
      const box = h('div', { class: 'w-changes' });
      for (const e of list) {
        const d = e.data || {}; const det = d.detail || {};
        const bits = [det.title, det.device, det.setting != null ? `${nice(det.setting)} ${'from' in det ? fmtv(det.from) + ' → ' : '→ '}${fmtv('to' in det ? det.to : det.value)}` : null, det.name, det.filename, det.path,
          ...Object.entries(det.changes || {}).map(([k, v]) => Array.isArray(v) && v.length === 2 ? `${nice(k)} ${fmtv(v[0])} → ${fmtv(v[1])}` : nice(k)),
          ...['events', 'tasks', 'added'].filter((k) => typeof det[k] === 'number').map((k) => `${det[k]} ${k === 'added' ? 'records' : k}`)].filter((x) => x != null && x !== '');
        box.append(h('div', { class: 'w-chg' }, h('span', {}, fmt.dayTime(e.ts)), h('span', {}, 'by ' + by(e.actor)), h('span', {}, `${cap1(nice(d.change))}${bits.length ? ': ' + bits.join(', ') : ''}`)));
      }
      return h('div', { class: 'stack' }, h('h3', { class: 'section' }, 'Recent changes and who made them'),
        list.length ? box : h('p', { class: 'w-meta' }, 'No changes are recorded in the ledger for this territory yet.'));
    }

    function calendar(o) {
      const s = o.state || {}; const now = new Date(s.now || Date.now()); const today = dayKey(now);
      const evs = (s.events || []).slice().sort((a, b) => new Date(a.start) - new Date(b.start));
      const upcoming = evs.filter((e) => dayKey(e.end || e.start) >= today);
      const past = evs.length - upcoming.length;
      const out = h('div', {});
      let last = '';
      for (const e of upcoming) {
        const k = dayKey(e.start);
        if (k !== last) { last = k; out.append(h('div', { class: 'w-day' }, k === today ? 'Today' : fmt.day(e.start), k === today ? h('small', {}, fmt.day(e.start)) : null)); }
        const off = e.status === 'cancelled';
        const acts = h('div', { class: 'acts' });
        if (!off) {
          if (has(o, 'move')) acts.append(h('button', { class: 'btn quiet', onclick: () => inspectForm(`Move “${e.title}”`, o, 'move', { event_id: e.id, start: e.start, end: e.end, __edit: ['start', 'end'] }) }, 'Move'));
          if (has(o, 'set_flexible')) acts.append(h('button', { class: 'btn quiet', title: e.flexible ? 'Inhabitants may currently move this' : 'Inhabitants may not move this', onclick: () => act(o.name, 'set_flexible', { event_id: e.id, flexible: !e.flexible }) }, e.flexible ? 'Make fixed' : 'Make flexible'));
          if (has(o, 'cancel')) acts.append(h('button', { class: 'btn quiet', onclick: () => inspectForm(`Cancel “${e.title}”`, o, 'cancel', { event_id: e.id }) }, 'Cancel'));
        }
        out.append(h('div', { class: 'w-row' + (off ? ' off' : '') },
          h('div', { class: 'when' }, `${fmt.time(e.start)} – ${fmt.time(e.end)}`),
          h('div', {}, h('div', { class: 'what' }, e.title),
            h('div', { class: 'w-meta' }, off ? 'Cancelled · ' : '', e.flexible ? h('span', { class: 'w-flex' }, 'Flexible') : 'Fixed', ` · put there by ${by(e.created_by)}`, e.location ? ` · ${e.location}` : '', e.notes ? ` · ${e.notes}` : '')),
          acts));
      }
      return [
        h('div', { class: 'w-sechead' }, h('h2', { class: 'title' }, 'Calendar'), h('span', { class: 'w-meta' }, `${upcoming.length} ahead${past ? ` · ${past} earlier not shown` : ''} · inhabitants may look ${s.horizon_days ?? '?'} days ahead`)),
        h('p', { class: 'w-meta' }, o.description || ''),
        upcoming.length ? out : h('p', { class: 'empty' }, 'Nothing ahead on the calendar.'),
        addBlock(o, 'add', 'Add an event'), changesBlock(o)];
    }

    function tasks(o) {
      const s = o.state || {}; const today = dayKey(new Date());
      const all = s.tasks || [];
      const open = all.filter((t) => t.status === 'open').sort((a, b) => (a.due || '9999').localeCompare(b.due || '9999') || (a.priority || 9) - (b.priority || 9));
      const overdue = open.filter((t) => t.due && t.due < today);
      const closed = all.filter((t) => t.status !== 'open').sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)));
      const rowOf = (t) => {
        const isOpen = t.status === 'open'; const late = isOpen && t.due && t.due < today;
        const acts = h('div', { class: 'acts' });
        if (has(o, 'update')) acts.append(h('button', { class: 'btn quiet', onclick: () => inspectForm(`Change “${t.title}”`, o, 'update', { task_id: t.id, title: t.title, due: t.due || undefined, priority: t.priority, notes: t.notes || undefined, __edit: ['title', 'due', 'priority', 'notes'] }) }, 'Change'));
        return h('div', { class: 'w-row w-task' + (isOpen ? '' : ' off') },
          h('div', {},
            h('div', { class: 'what' }, isOpen && has(o, 'complete') ? h('button', { class: 'w-check', title: 'Mark done', 'aria-label': `Mark “${t.title}” done`, onclick: () => act(o.name, 'complete', { task_id: t.id }) }) : null, t.title),
            h('div', { class: 'w-meta' }, isOpen ? (t.due ? h('span', { class: late ? 'w-over' : '' }, (late ? 'Overdue since ' : 'Due ') + fmt.day(t.due + 'T12:00:00')) : 'No due date') : cap1(t.status) + (t.completed_at ? ' ' + fmt.rel(t.completed_at) : ''),
              t.priority ? ` · priority ${t.priority}` : '', ` · added by ${by(t.created_by)}`, t.notes ? ` · ${t.notes}` : '')),
          acts);
      };
      const list = h('div', {}); for (const t of open) list.append(rowOf(t));
      const doneBox = h('div', {}); for (const t of closed.slice(0, 12)) doneBox.append(rowOf(t));
      return [
        h('div', { class: 'w-sechead' }, h('h2', { class: 'title' }, 'Tasks'), h('span', { class: 'w-meta' }, `${open.length} open`, overdue.length ? h('span', { class: 'w-over' }, ` · ${overdue.length} overdue`) : '', ` · ${closed.length} closed`)),
        h('p', { class: 'w-meta' }, o.description || ''),
        open.length ? list : h('p', { class: 'empty' }, 'No open tasks.'),
        addBlock(o, 'add', 'Add a task'),
        closed.length ? h('div', { class: 'stack' }, h('h3', { class: 'section' }, 'Done and dropped'), doneBox) : null,
        changesBlock(o)];
    }

    function home(o) {
      const s = o.state || {}; const canSet = has(o, 'set');
      const lastBy = {};
      for (const e of changes) { const d = e.data || {}; if (d.organ === o.name && d.detail && d.detail.device) lastBy[d.detail.device] = e; }
      const rooms = h('div', { class: 'w-rooms' });
      for (const r of s.rooms || []) {
        const box = h('div', { class: 'w-room' }, h('h3', {}, cap1(nice(r.name))));
        for (const d of r.devices || []) {
          const set = h('div', { class: 'w-set' });
          const readOnly = d.kind === 'sensor' || !canSet;
          for (const [k, v] of Object.entries(d.state || {})) {
            if (readOnly || /^current/.test(k)) { set.append(h('span', {}, `${nice(k)}: ${typeof v === 'boolean' ? (v ? 'yes' : 'no') : v}`)); continue; }
            if (typeof v === 'boolean') set.append(h('button', { class: 'btn', 'aria-pressed': String(v), onclick: () => act(o.name, 'set', { device: d.id, setting: k, value: !v }) }, `${cap1(nice(k))}: ${v ? 'yes' : 'no'}`));
            else {
              const inp = h('input', { type: typeof v === 'number' ? 'number' : 'text', value: v, step: 'any', 'aria-label': `${d.name} ${nice(k)}` });
              inp.addEventListener('change', () => { const nv = typeof v === 'number' ? Number(inp.value) : inp.value; if (inp.value !== '' && nv !== v) act(o.name, 'set', { device: d.id, setting: k, value: nv }); });
              set.append(h('label', {}, nice(k), inp));
            }
          }
          const lb = lastBy[d.id];
          box.append(h('div', { class: 'w-dev' },
            h('div', { class: 'nm' }, h('span', {}, d.name, ' ', h('span', { class: 'w-meta' }, nice(d.kind))),
              d.controllable_by_inhabitants ? null : h('span', { class: 'w-never' }, d.kind === 'sensor' ? 'Read-only sensor' : 'Inhabitants may never control this')),
            set,
            lb ? h('div', { class: 'w-meta' }, `Last changed by ${by(lb.actor)}, ${fmt.rel(lb.ts)}`) : null));
        }
        rooms.append(box);
      }
      const scenes = (((o.owner_actions || {}).scene || {}).args || {}).properties;
      const sceneNames = scenes && scenes.name && scenes.name.enum ? scenes.name.enum : [];
      const readings = Object.entries(s.readings || {}).map(([k, v]) => `${nice(k)}: ${v}`).join(' · ');
      return [
        h('div', { class: 'w-sechead' }, h('h2', { class: 'title' }, 'Home ', h('span', { class: 'sim' }, 'simulated')), h('span', { class: 'w-meta' }, readings)),
        h('p', { class: 'w-simnote' }, (s.note || 'This is a stateful simulation of a home. No real devices are connected.') + ' The state below is real habitat state: it changes when you or an inhabitant act, and nothing outside the habitat is touched.'),
        sceneNames.length ? h('div', { class: 'row' }, h('span', { class: 'w-meta' }, 'Apply a scene'), ...sceneNames.map((n) => h('button', { class: 'btn', onclick: () => act(o.name, 'scene', { name: n }) }, cap1(nice(n))))) : null,
        rooms, changesBlock(o)];
    }

    function vault(o) {
      const s = o.state || {};
      const list = h('div', {});
      for (const n of s.recent || []) list.append(h('div', { class: 'w-row' },
        h('div', { class: 'when' }, n.committed_at ? fmt.dayTime(n.committed_at) : ''),
        h('div', {}, h('div', { class: 'what' }, n.title || n.path), h('div', { class: 'w-meta' }, `${n.path} · filed by ${by(n.by)}`)),
        h('div', { class: 'acts' }, h('button', { class: 'btn quiet', onclick: () => ctx.inspect('Note record', h('pre', { style: 'white-space:pre-wrap;font:12px var(--font-mono)' }, JSON.stringify(n, null, 2))) }, 'Details'))));
      return [
        h('div', { class: 'w-sechead' }, h('h2', { class: 'title' }, 'Knowledge vault'), h('span', { class: 'w-meta' }, `${s.notes ?? 0} notes`)),
        h('p', { class: 'w-meta' }, (o.description || '') + (s.path ? ` It lives at ${s.path}.` : '')),
        (s.recent || []).length ? list : h('p', { class: 'empty' }, 'No notes yet.'),
        h('p', { class: 'w-meta' }, 'The habitat offers no owner actions here: you edit the vault with your own tools, and inhabitants can only add notes where a grant allows.'),
        changesBlock(o)];
    }

    function generic(o) {
      const forms = Object.keys(o.owner_actions || {}).map((a) => h('details', { class: 'w-add' }, h('summary', {}, cap1(nice(a))), actionForm(o, a)));
      return [
        h('div', { class: 'w-sechead' }, h('h2', { class: 'title' }, o.title || cap1(nice(o.name)), o.simulated ? h('span', { class: 'sim' }, 'simulated') : null)),
        h('p', {}, o.description || ''),
        o.name === 'life' ? h('div', {}, h('button', { class: 'btn', onclick: () => ctx.navigate('life') }, 'Open the Life workspace')) : forms,
        changesBlock(o)];
    }

    const RENDER = { calendar, tasks, home, vault };
    function render() {
      if (error) { elNav.replaceChildren(); elBody.replaceChildren(h('p', { class: 'empty' }, `The habitat’s world could not be read (${error}).`)); return; }
      if (!organs) { elBody.replaceChildren(h('div', { class: 'skeleton', style: 'height:160px' })); return; }
      const order = ['calendar', 'tasks', 'home', 'vault'];
      const list = organs.slice().sort((a, b) => (order.indexOf(a.name) + 1 || 99) - (order.indexOf(b.name) + 1 || 99));
      if (!organ(current)) current = list[0] ? list[0].name : '';
      elNav.replaceChildren(...list.map((o) => h('button', { 'aria-pressed': String(o.name === current), onclick: () => { current = o.name; render(); } }, (o.title || nice(o.name)).replace(/\s*\(simulated\)/i, '') + (o.simulated ? ' · simulated' : ''))));
      const o = organ(current); if (!o) { elBody.replaceChildren(h('p', { class: 'empty' }, 'No territories are attached to this habitat.')); return; }
      const open = new Set([...elBody.querySelectorAll('details[open]')].map((d, i) => i));
      const focused = document.activeElement && elBody.contains(document.activeElement) && /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName);
      if (focused && elBody.dataset.organ === current) return; // do not redraw under someone typing
      elBody.dataset.organ = current;
      elBody.replaceChildren(...list.map((x) => h('section', { class: 'w-panel' + (x.name === current ? ' cur' : '') + (RENDER[x.name] ? '' : ' wide'), dataset: { organ: x.name } }, ...(RENDER[x.name] || generic)(x).flat().filter(Boolean))));
      [...elBody.querySelectorAll('details')].forEach((d, i) => { if (open.has(i)) d.open = true; });
    }

    async function load() {
      try {
        const [w, evs] = await Promise.all([ctx.api('/api/world'), ctx.api('/api/events?limit=5000').catch(() => [])]);
        if (!alive) return;
        organs = (w && w.organs) || []; error = null;
        changes = (evs || []).filter((e) => e.kind === 'world.changed');
      } catch (err) { error = err.message || String(err.status || 'unknown error'); }
      if (alive) render();
    }
    const off = ctx.on('world.changed', () => { clearTimeout(timer); timer = setTimeout(load, 200); });
    render(); load();
    return () => { alive = false; clearTimeout(timer); try { off(); } catch (_) { /* ignore */ } };
  },
};
