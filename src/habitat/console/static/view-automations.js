// Automations: the habitat's standing responsibilities, in plain language. Data: /api/responsibilities, /api/missions.

const CSS = `
.v-automations{display:flex;flex-direction:column;gap:var(--s6)}
.v-automations .m-head{display:flex;flex-direction:column;gap:var(--s3)}
.v-automations .m-meta{font-size:13px;color:var(--ink-3)}
.v-automations .m-pro{border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:var(--s4) 0;display:flex;justify-content:space-between;gap:var(--s4);align-items:baseline;flex-wrap:wrap;color:var(--ink-2)}
.v-automations .m-list{display:flex;flex-direction:column;min-width:0}
@media (min-width:1500px){
.v-automations .m-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 var(--s8);align-items:start}
.v-automations .m-facts{grid-template-columns:104px minmax(0,1fr)}
.v-automations .m-run{grid-template-columns:max-content max-content}
.v-automations .m-run span:nth-child(3){grid-column:1/-1}
.v-automations .m-top>div:first-child{min-height:132px}
}
@media (min-width:2200px){.v-automations .m-list{grid-template-columns:repeat(3,minmax(0,1fr))}}
.v-automations .m-item{border-top:1px solid var(--line-strong);padding:var(--s5) 0 var(--s6);display:flex;flex-direction:column;gap:var(--s4)}
.v-automations .m-item.off .m-name,.v-automations .m-item.off .m-desc{color:var(--ink-3)}
.v-automations .m-top{display:flex;justify-content:space-between;gap:var(--s5);align-items:flex-start}
.v-automations .m-name{font:400 24px/1.2 var(--font-display);margin:0}
.v-automations .m-desc{color:var(--ink-2);max-width:64ch;margin:var(--s2) 0 0}
.v-automations .m-ctl{display:flex;gap:var(--s2);align-items:center;flex-shrink:0}
.v-automations .m-facts{display:grid;grid-template-columns:132px 1fr;gap:var(--s2) var(--s4);margin:0;font-size:14px}
.v-automations .m-facts dt{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-3);padding-top:3px}
.v-automations .m-facts dd{margin:0;color:var(--ink-2);max-width:68ch}
.v-automations .m-run span:nth-child(-n+2){white-space:nowrap}
.v-automations .m-run{display:grid;grid-template-columns:150px 100px 1fr;gap:var(--s3);width:100%;border:0;border-top:1px solid var(--line);background:none;font:inherit;font-size:13px;text-align:left;padding:6px 0;color:var(--ink-2);cursor:pointer}
.v-automations .m-run:first-child{border-top:0}
.v-automations .m-run:hover{background:var(--surface-2)}
.v-automations .m-run .ok{color:var(--ok)}.v-automations .m-run .bad{color:var(--danger)}.v-automations .m-run .wait{color:var(--attention)}
.v-automations-ins{display:flex;flex-direction:column;gap:var(--s4);font-size:14px}
.v-automations-ins pre{font:12px/1.5 var(--font-mono);background:var(--surface-2);padding:var(--s3);border-radius:var(--r1);white-space:pre-wrap;overflow-wrap:anywhere;margin:0}
.v-automations-ins ul{margin:0;padding-left:var(--s4);color:var(--ink-2)}
`;

const cap1 = (s) => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const nice = (s) => String(s ?? '').replace(/_/g, ' ');
const clip = (s, n = 140) => { s = String(s ?? ''); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
const list = (a) => a.length <= 1 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
const TRIGGER = { inbox: 'a file arrives in the inbox', conversation: 'you say something', detect: 'the habitat notices something in your records or the time of day', schedule: 'the habitat’s schedule comes due' };

export default {
  id: 'automations',
  title: 'Automations',
  mount(root, ctx) {
    const { h, fmt } = ctx;
    if (!document.querySelector('style[data-view="automations"]')) {
      const st = document.createElement('style'); st.dataset.view = 'automations'; st.textContent = CSS; document.head.append(st);
    }
    let items = null; let missions = []; let caps = {}; let settings = null; let error = null; let alive = true; let timer = 0;
    const elPro = h('div', {}); const elList = h('div', { class: 'm-list' });
    root.append(
      h('div', { class: 'm-head' },
        h('div', { class: 'eyebrow' }, 'Automations'),
        h('h1', { class: 'display' }, 'What the habitat does on its own'),
        h('p', { class: 'lede' }, 'Each automation is a standing responsibility: something that starts it, a fixed grant of what an inhabitant may do while carrying it out, and a budget. An inhabitant is summoned for one run and then leaves.')),
      elPro, elList);

    function grantWords(g) {
      const names = g.capabilities || [];
      const reads = new Set(); const changes = [];
      for (const n of names) {
        const c = caps[n]; if (!c) continue;
        if (c.effectful) changes.push(nice(n) + (c.simulated ? ' (simulated)' : ''));
        else if (c.domain && c.domain !== 'core') reads.add(nice(c.domain));
      }
      const out = [];
      if (reads.size) out.push(`It may read from ${list([...reads])}.`);
      out.push(changes.length ? `It may act through ${list(changes)}.` : 'It is not granted anything that changes your world.');
      if ((g.vault_write_prefixes || []).length) out.push(`In the vault it may only add notes under ${list(g.vault_write_prefixes)}${g.allow_overwrite ? '' : ', and never overwrites or removes a note'}.`);
      out.push(g.web_search || g.web_fetch ? `Web: ${list([g.web_search ? 'search' : null, g.web_fetch ? 'fetching public pages' : null].filter(Boolean))}.` : 'No web access.');
      return out;
    }
    function limitWords(g) {
      const out = [];
      for (const [organ, lim] of Object.entries(g.limits || {})) for (const [k, v] of Object.entries(lim || {})) {
        out.push(`${cap1(nice(organ))}: ${nice(k)} ${Array.isArray(v) ? (v.length === 2 && v.every((x) => typeof x === 'number') ? v[0] + ' to ' + v[1] : v.map(nice).join(', ')) : nice(v)}`);
      }
      return out;
    }
    function budgetWords(b) {
      if (!b) return 'Not recorded.';
      const p = [];
      if (b.max_cost_usd != null) p.push(`up to $${Number(b.max_cost_usd).toFixed(2)} of inference`);
      if (b.max_turns != null) p.push(`${b.max_turns} turns`);
      if (b.max_seconds != null) p.push(fmt.duration(b.max_seconds));
      return `Each run gets ${p.join(', ')}${b.max_attempts != null ? `, and at most ${b.max_attempts} attempt${b.max_attempts === 1 ? '' : 's'}` : ''}.`;
    }
    function inspectGrant(r) {
      const g = r.grant || {}; const lim = limitWords(g);
      ctx.inspect(`${cap1(nice(r.name))}: full grant`, h('div', { class: 'v-automations-ins' },
        h('p', {}, 'This is the whole of what an inhabitant may do while carrying out this automation. Anything else is refused by the habitat’s policy; only you can widen it, one approval at a time.'),
        h('div', { class: 'eyebrow' }, 'Tools granted'), h('ul', {}, ...(g.capabilities || []).map((n) => h('li', {}, `${n}${caps[n] ? (caps[n].effectful ? ' (changes something)' : ' (reads only)') + (caps[n].simulated ? ' (simulated)' : '') : ''}`))),
        lim.length ? h('div', { class: 'eyebrow' }, 'Limits') : null, lim.length ? h('ul', {}, ...lim.map((l) => h('li', {}, l))) : null,
        h('div', { class: 'eyebrow' }, 'Grant as recorded'), h('pre', {}, JSON.stringify(g, null, 2))));
    }

    function item(r) {
      const trig = (r.triggers || []);
      const runs = missions.filter((m) => m.responsibility === r.name).slice(0, 4);
      const counts = r.missions || {};
      const canRun = trig.some((t) => t !== 'conversation');
      const toggle = h('button', { class: 'btn', title: r.enabled ? 'Turn this automation off: it will create no missions' : 'Turn this automation on', onclick: async () => {
        toggle.disabled = true;
        try { await ctx.api(`/api/responsibilities/${encodeURIComponent(r.name)}/enabled`, { method: 'POST', body: { enabled: !r.enabled } }); ctx.toast(`${cap1(nice(r.name))} is now ${r.enabled ? 'off' : 'on'}.`, 'ok'); await load(); }
        catch (err) { ctx.toast('Could not change it: ' + err.message, 'danger'); toggle.disabled = false; }
      } }, r.enabled ? 'Turn off' : 'Turn on');
      const run = canRun ? h('button', { class: 'btn primary', disabled: !r.enabled, title: r.enabled ? 'Ask the habitat to check this automation’s triggers now' : 'Turn it on first', onclick: async () => {
        run.disabled = true;
        try {
          const res = await ctx.api(`/api/responsibilities/${encodeURIComponent(r.name)}/run`, { method: 'POST', body: {} });
          const n = (res && res.created || []).length;
          ctx.toast(n ? `Started ${n} mission${n === 1 ? '' : 's'}. Follow it in Activity.` : 'Checked its triggers: nothing new to do right now.', n ? 'ok' : undefined);
          await load();
        } catch (err) { ctx.toast('Could not run it: ' + err.message, 'danger'); }
        run.disabled = !r.enabled;
      } }, 'Run now') : null;
      const g = r.grant || {};
      const dl = h('dl', { class: 'm-facts' });
      const row = (k, v) => dl.append(h('dt', {}, k), h('dd', {}, v));
      row('Starts when', trig.length ? cap1(list(trig.map((t) => TRIGGER[t] || nice(t)))) + '.' : 'Nothing starts it on its own.');
      row('Allowed to', h('div', {}, grantWords(g).join(' '), ' ', h('button', { class: 'btn quiet', onclick: () => inspectGrant(r) }, 'Full grant and limits')));
      row('Budget', budgetWords(g.budget));
      const total = Object.values(counts).reduce((a, b) => a + (Number(b) || 0), 0);
      const runBox = h('div', {});
      for (const m of runs) {
        const tone = m.state === 'completed' ? 'ok' : ['failed', 'cancelled'].includes(m.state) ? 'bad' : 'wait';
        runBox.append(h('button', { class: 'm-run', title: 'Open this run in Activity', onclick: () => ctx.navigate('activity', { mission: m.id }) },
          h('span', {}, fmt.dayTime(m.created_at)), h('span', { class: tone }, cap1(nice(m.state))), h('span', {}, clip(m.summary || m.objective, 120))));
      }
      row('Recent runs', runs.length ? h('div', {}, runBox, h('div', { class: 'm-meta' }, `${total} in all: ${counts.completed || 0} completed, ${counts.failed || 0} failed, ${counts.blocked || 0} blocked, ${(counts.pending || 0) + (counts.claimed || 0)} under way.`))
        : `It has not run yet${r.last_fired ? '' : ''}.`);
      return h('article', { class: 'm-item' + (r.enabled ? '' : ' off') },
        h('div', { class: 'm-top' },
          h('div', {}, h('h2', { class: 'm-name' }, cap1(nice(r.name))), h('p', { class: 'm-desc' }, r.description || '')),
          h('div', { class: 'm-ctl' }, h('span', { class: 'm-meta' }, r.enabled ? 'On' : 'Off: creates no missions'), run, toggle)),
        dl);
    }

    function render() {
      const p = settings && settings.proactivity;
      if (p) {
        const q = p.quiet_hours || {};
        elPro.replaceChildren(h('div', { class: 'm-pro' },
          h('span', {}, p.enabled === false ? 'The habitat will not speak to you unprompted: proactivity is off.'
            : `Unprompted messages: ${q.start && q.end ? `quiet between ${q.start} and ${q.end}` : 'no quiet hours set'}${p.max_unprompted_per_day != null ? `, at most ${p.max_unprompted_per_day} a day` : ''}${p.snooze_until && new Date(p.snooze_until) > new Date() ? `, snoozed until ${fmt.dayTime(p.snooze_until)}` : ''}.`),
          h('button', { class: 'btn quiet', onclick: () => ctx.navigate('settings') }, 'Change in Settings')));
      } else elPro.replaceChildren();
      if (error) { elList.replaceChildren(h('p', { class: 'empty' }, `The automations could not be read (${error}).`)); return; }
      if (!items) { elList.replaceChildren(h('div', { class: 'skeleton', style: 'height:160px' })); return; }
      if (!items.length) { elList.replaceChildren(h('p', { class: 'empty' }, 'No automations are registered in this habitat.')); return; }
      elList.replaceChildren(...items.map(item));
    }

    async function load() {
      try {
        const [rs, ms, cs, se] = await Promise.all([
          ctx.api('/api/responsibilities'), ctx.api('/api/missions?limit=200').catch(() => []),
          ctx.api('/api/capabilities').catch(() => []), ctx.api('/api/settings').catch(() => null)]);
        if (!alive) return;
        items = rs || []; missions = ms || []; settings = se; error = null;
        for (const c of cs || []) caps[c.name] = c;
      } catch (err) { error = err.message || 'unknown error'; }
      if (alive) render();
    }
    const soon = () => { clearTimeout(timer); timer = setTimeout(load, 400); };
    const offs = ['mission.created', 'mission.completed', 'mission.failed', 'mission.blocked'].map((k) => ctx.on(k, soon));
    render(); load();
    return () => { alive = false; clearTimeout(timer); offs.forEach((f) => { try { f(); } catch (_) { /* ignore */ } }); };
  },
};
