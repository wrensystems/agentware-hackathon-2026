// Memory workspace: reading through what is held, and the connections proposed between records.
// The connections drawing uses only stored relationships (interpretation records) and their evidence_refs.
import { el, sv, dayNum, dayLabel, injectChartCss, kindMark, sourceLabel, whenLabel, KINDS } from '/app/charts.js';

const CSS = `
.v-memory .mm-head{display:flex;align-items:flex-end;justify-content:space-between;gap:var(--s5);flex-wrap:wrap;margin-bottom:var(--s5)}
.v-memory .mm-head .lede{max-width:56ch;margin:var(--s2) 0 0}
.v-memory .mm-acts{display:flex;gap:var(--s2);flex-wrap:wrap}
.v-memory .mm-tabs{display:flex;align-items:center;gap:var(--s4);margin-bottom:var(--s5);flex-wrap:wrap}
.v-memory .mm-wait{border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:var(--s4) 0 var(--s2);margin-bottom:var(--s5)}
.v-memory .mm-wait h2{margin:0 0 var(--s1)}
.v-memory .mm-wait>p{color:var(--ink-3);font-size:13px;margin:0 0 var(--s3);max-width:72ch}
.v-memory .mm-wlist{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:0 var(--s6)}
.v-memory .mm-w{display:grid;grid-template-columns:1fr;gap:var(--s3);align-content:space-between;padding:var(--s3) 0 var(--s4);border-top:1px dashed var(--line-strong)}
.v-memory .mm-w p{margin:var(--s1) 0 0;font-family:var(--font-display);font-size:17px;line-height:1.45;color:var(--ink)}
.v-memory .mm-w .mm-meta{margin-top:var(--s1)}
.v-memory .mm-btns{display:flex;gap:var(--s2);flex-wrap:wrap}
.v-memory .mm-read{display:grid;grid-template-columns:200px minmax(0,var(--measure,74ch));gap:var(--s6)}
.v-memory .mm-side{display:none}
@media (min-width:1700px){.v-memory .mm-read{grid-template-columns:220px minmax(0,var(--measure,74ch)) minmax(360px,1fr);gap:var(--s7)}.v-memory .mm-read .mm-side.mm-side{display:block;position:sticky;top:var(--s4);align-self:start;max-height:calc(100vh - 140px);overflow:auto;border-left:1px solid var(--line);padding-left:var(--s5);max-width:560px}}
@media (max-width:820px){.v-memory .mm-read{grid-template-columns:1fr}.v-memory .mm-index{position:static}}
@media (max-width:1180px){.v-memory .mm-conn{grid-template-columns:1fr !important}.v-memory .mm-detail{border-left:0 !important;padding-left:0 !important;border-top:1px solid var(--line);padding-top:var(--s4)}}
.v-memory .mm-index{list-style:none;margin:0;padding:0;position:sticky;top:var(--s4);align-self:start}
.v-memory .mm-index button{display:flex;justify-content:space-between;gap:var(--s2);width:100%;background:none;border:0;border-left:2px solid transparent;padding:5px var(--s3);font:14px var(--font-text);color:var(--ink-2);cursor:pointer;text-align:left;transition:color var(--dur) var(--ease)}
.v-memory .mm-index button:hover{color:var(--ink)}
.v-memory .mm-index button[aria-current="true"]{color:var(--ink);border-left-color:var(--accent);font-weight:600}
.v-memory .mm-index span{color:var(--ink-3);font-size:12px;font-variant-numeric:tabular-nums;font-weight:400}
.v-memory .mm-index .mm-ih{font:500 11px var(--font-text);letter-spacing:.08em;text-transform:uppercase;color:var(--ink-3);padding:var(--s4) var(--s3) var(--s1)}
.v-memory .mm-filters{display:flex;gap:var(--s3);align-items:center;flex-wrap:wrap;margin-bottom:var(--s4)}
.v-memory .mm-filters input{flex:1;min-width:180px;font:15px var(--font-text);color:var(--ink);background:var(--surface);border:1px solid var(--line-strong);border-radius:var(--r1);padding:8px 12px}
.v-memory .mm-count{color:var(--ink-3);font-size:12px;margin:0 0 var(--s2)}
.v-memory .mm-e{display:block;width:100%;text-align:left;background:none;border:0;border-top:1px solid var(--line);padding:var(--s4) 0;cursor:pointer;color:inherit;font:inherit}
.v-memory .mm-e{transition:box-shadow var(--dur) var(--ease),padding var(--dur) var(--ease)}
.v-memory .mm-e:hover,.v-memory .mm-e:focus-visible{box-shadow:inset 2px 0 0 var(--accent);padding-left:var(--s3)}
.v-memory .mm-e:hover .mm-st{color:var(--accent)}
.v-memory .mm-meta{display:flex;gap:var(--s3);align-items:center;flex-wrap:wrap;color:var(--ink-3);font-size:12px}
.v-memory .mm-e h3{margin:var(--s2) 0 0;font:600 15px var(--font-text);color:var(--ink)}
.v-memory .mm-st{margin:var(--s1) 0 0;font-family:var(--font-display);font-size:17px;line-height:1.5;color:var(--ink);max-width:68ch;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;white-space:pre-line;transition:color var(--dur) var(--ease)}
.v-memory .mm-e.mm-small{padding:var(--s2) 0}
.v-memory .mm-e.mm-small .mm-st{font:14px var(--font-text);color:var(--ink-2);margin:2px 0 0}
.v-memory .mm-e.mm-prop .mm-st{font-style:italic}
.v-memory .mm-conn{display:grid;grid-template-columns:minmax(0,1fr) clamp(360px,24vw,440px);gap:var(--s5);align-items:start}
.v-memory .mm-graph{min-width:0;position:relative}
.v-memory .mm-graph svg{display:block;overflow:visible}
.v-memory .mm-lane{stroke:var(--line);stroke-width:1}
.v-memory .mm-lbl{font:11px var(--font-text);fill:var(--ink-3)}
.v-memory .mm-edge{fill:none;stroke:var(--ink-3);stroke-width:1;opacity:.28;transition:opacity var(--dur) var(--ease)}
.v-memory .mm-edge.on{stroke:var(--accent);opacity:.9;stroke-width:1.4}
.v-memory .mm-edge.prop{stroke-dasharray:3 3}
.v-memory .mm-node{fill:var(--nc);stroke:var(--bg);stroke-width:1.5;cursor:pointer;transition:opacity var(--dur) var(--ease)}
.v-memory .mm-node.dim,.v-memory .mm-edge.dim{opacity:.12}
.v-memory .mm-rel{fill:var(--k-hypothesis);stroke:var(--k-hypothesis);stroke-width:1.75;cursor:pointer}
.v-memory .mm-rel.prop{fill:var(--bg);stroke-dasharray:3 2.5}
.v-memory .mm-rel{transition:stroke-width 150ms var(--ease)}
.v-memory .mm-rel:hover{stroke-width:2.75}
.v-memory .mm-rel.on{stroke:var(--accent);stroke-width:2.75}
.v-memory .mm-rel:focus,.v-memory .mm-node:focus{outline:2px solid var(--accent);outline-offset:2px}
.v-memory .mm-legend{display:flex;gap:var(--s4);flex-wrap:wrap;color:var(--ink-3);font-size:12px;margin-top:var(--s3)}
.v-memory .mm-detail{border-left:1px solid var(--line);padding-left:var(--s5);min-height:200px}
.v-memory .mm-detail .mm-big,.v-memory.mm-insp .mm-big{font-family:var(--font-display);font-size:19px;line-height:1.45;color:var(--ink);margin:var(--s2) 0 var(--s3);white-space:pre-line}
.v-memory dl.mm-dl{display:grid;grid-template-columns:auto 1fr;gap:6px var(--s4);font-size:13px;margin:var(--s3) 0;color:var(--ink-2)}
.v-memory dl.mm-dl dt{color:var(--ink-3)}
.v-memory dl.mm-dl dd{margin:0}
.v-memory .mm-h{font:500 11px var(--font-text);letter-spacing:.08em;text-transform:uppercase;color:var(--ink-3);margin:var(--s4) 0 var(--s1)}
.v-memory .mm-ev{display:block;width:100%;text-align:left;background:none;border:0;border-top:1px solid var(--line);padding:var(--s2) 0;font:13px/1.4 var(--font-text);color:var(--ink-2);cursor:pointer}
.v-memory .mm-ev:hover{color:var(--ink)}
.v-memory .mm-ev[aria-pressed="true"]{color:var(--ink)}
.v-memory .mm-ev[aria-pressed="true"] b{color:var(--accent)}
.v-memory .mm-ev b{display:block;font-weight:500;font-size:11px;color:var(--ink-3)}
.v-memory .mm-hyp{font-size:12px;color:var(--ink-3);border-left:2px solid var(--k-hypothesis);padding-left:var(--s3);margin:var(--s3) 0}
.v-memory.mm-insp{padding:0}
.v-memory.mm-insp label{display:block;font-size:12px;color:var(--ink-3);margin:var(--s3) 0 var(--s1)}
.v-memory.mm-insp input[type=text],.v-memory.mm-insp textarea,.v-memory.mm-insp select{width:100%;box-sizing:border-box;font:14px var(--font-text);color:var(--ink);background:var(--surface);border:1px solid var(--line-strong);border-radius:var(--r1);padding:8px 10px}
.v-memory.mm-insp textarea{min-height:120px;resize:vertical}
.v-memory.mm-insp details{margin-top:var(--s4);font-size:12px;color:var(--ink-3)}
.v-memory.mm-insp details code{font:11px var(--font-mono);word-break:break-all}
.v-memory.mm-insp .mm-result{margin-top:var(--s3);font-size:13px;color:var(--ink-2)}
.v-memory.mm-insp .mm-result li{margin:2px 0}
@media (prefers-reduced-motion:reduce){.v-memory *{transition:none !important}}
`;

const cap = s => (s || '').replace(/[_-]/g, ' ').replace(/^./, c => c.toUpperCase());
const isMetric = r => (r.tags || []).some(t => t.startsWith('metric:'));
const RELATIONS = { co_occurs: 'Happen together', precedes: 'One comes before the other', echoes: 'One echoes the other', contrasts: 'They contrast',
  revises: 'One revises the other', supports: 'One supports the other', may_explain: 'One may help explain the other', interprets: 'A reading of these records' };
const relLabel = r => RELATIONS[r] || cap(r);
const LANE_COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)'];
function confText(c) {
  if (c == null) return 'not stated';
  return `${Math.round(c * 100)}%, as estimated by whoever proposed it`;
}
function statusText(r) {
  if (r.status === 'proposed') return 'Proposed. Not part of what inhabitants are told until you accept it.';
  if (r.status === 'active') return r.kind === 'interpretation' ? 'Accepted as a working hypothesis. Still a hypothesis.' : 'Held';
  if (r.status === 'retracted') return 'Withdrawn (kept in history)';
  return cap(r.status);
}

export default {
  id: 'memory',
  title: 'Memory',
  mount(root, ctx) {
    injectChartCss();
    if (!document.querySelector('style[data-view="memory"]')) document.head.appendChild(el('style', { 'data-view': 'memory', text: CSS }));
    let alive = true, records = [], byId = new Map(), relExtra = new Map();
    let tab = 'read', domain = '', kind = '', q = '', limit = 60, selected = null, focusDone = false, ro = null, pinned = null;
    const body = el('div'), waitBox = el('div'), tabs = el('div', { class: 'mm-tabs' });
    root.append(
      el('header', { class: 'mm-head' },
        el('div', {}, el('h1', { class: 'display', text: 'Memory' }),
          el('p', { class: 'lede', text: 'What the habitat holds about Odile: her own words, what was recorded, and the readings anyone has proposed of them.' })),
        el('div', { class: 'mm-acts' },
          el('button', { type: 'button', class: 'btn', text: 'Add in your own words', onclick: openAdd }),
          el('button', { type: 'button', class: 'btn quiet', text: 'Bring in a file', onclick: openIngest }))),
      waitBox, tabs, body);

    const rels = () => records.filter(r => r.kind === 'interpretation' && (r.evidence_refs || []).length);
    const proposed = () => records.filter(r => r.status === 'proposed');
    const citing = id => records.filter(r => r.kind === 'interpretation' && (r.evidence_refs || []).includes(id));

    async function act(r, verb, done) {
      try {
        await ctx.api(`/api/memory/${encodeURIComponent(r.id)}/${verb}`, { method: 'POST' });
        ctx.toast({ accept: 'Accepted as a working hypothesis.', reject: 'Rejected. It is kept in history, not used.', retract: 'Withdrawn. It is kept in history, not used.' }[verb], 'ok');
        ctx.closeInspector();
        if (selected === r.id && verb !== 'accept') selected = null;
        await load();
        done && done();
      } catch (e) { ctx.toast('That did not go through: ' + (e.message || 'error'), 'error'); }
    }
    function discuss(r) {
      const what = r.kind === 'interpretation' ? 'the hypothesis' : 'this record';
      ctx.navigate('conversation', { draft: `About ${what} from ${whenLabel(r)}: "${r.statement.slice(0, 220)}" What supports it, what would count against it, and how sure can we be?` });
    }
    function actions(r) {
      const b = (text, cls, fn) => el('button', { type: 'button', class: 'btn ' + cls, text, onclick: fn });
      const out = [];
      if (r.status === 'proposed') out.push(b('Accept', 'primary', () => act(r, 'accept')), b('Reject', '', () => act(r, 'reject')));
      out.push(b('Discuss this', 'quiet', () => discuss(r)));
      if (r.status === 'active') out.push(b(r.kind === 'interpretation' ? 'Retract' : 'Withdraw', 'quiet', () => act(r, 'retract')));
      return el('div', { class: 'mm-btns' }, out);
    }
    function evButton(id) {
      const r = byId.get(id);
      if (!r) {
        // Evidence can also be something said in conversation (a message id), which is kept in the thread, not here.
        const said = String(id).startsWith('msg_');
        return el('div', { class: 'mm-ev', text: said ? 'Something said in conversation; it is kept in that thread.' : 'A record that is not among those loaded here.' });
      }
      return el('button', { type: 'button', class: 'mm-ev', onclick: () => openRecord(r) }, el('b', { text: `${whenLabel(r)} · ${cap(r.domain)}` }), r.statement.length > 160 ? r.statement.slice(0, 160) + '…' : r.statement);
    }

    function openRecord(r) {
      const cites = citing(r.id), ev = r.evidence_refs || [], x = relExtra.get(r.id) || {};
      const k = KINDS[r.kind] || {};
      const box = el('div', { class: 'v-memory mm-insp' },
        kindMark(r.kind),
        el('p', { class: 'mm-big', text: r.statement }),
        r.kind === 'interpretation' ? el('p', { class: 'mm-hyp', text: 'This is a reading of the evidence, not an established fact, a cause, or a medical conclusion.' }) : null,
        el('dl', { class: 'mm-dl' },
          el('dt', { text: 'What it is' }), el('dd', { text: k.note || r.kind }),
          el('dt', { text: 'When' }), el('dd', { text: whenLabel(r) }),
          el('dt', { text: 'Territory' }), el('dd', { text: cap(r.domain) }),
          el('dt', { text: r.kind === 'interpretation' ? 'Proposed by' : 'Source' }), el('dd', { text: sourceLabel(r.source) }),
          x.relation ? [el('dt', { text: 'Kind of relation' }), el('dd', { text: relLabel(x.relation) })] : null,
          x.significance ? [el('dt', { text: 'Why it may matter' }), el('dd', { text: x.significance })] : null,
          r.kind === 'interpretation' ? [el('dt', { text: 'Confidence' }), el('dd', { text: confText(r.confidence) })] : null,
          el('dt', { text: 'Status' }), el('dd', { text: statusText(r) })),
        actions(r),
        ev.length ? [el('h4', { class: 'mm-h', text: `Evidence it rests on (${ev.length})` }), ev.map(evButton)] : null,
        el('h4', { class: 'mm-h', text: 'Hypotheses that cite this' }),
        cites.length ? cites.map(c => el('button', { type: 'button', class: 'mm-ev', onclick: () => openRecord(c) }, el('b', { text: `${c.status === 'proposed' ? 'Proposed' : 'Accepted'} · ${sourceLabel(c.source)}` }), c.statement))
          : el('p', { class: 'muted', style: 'font-size:13px;margin:0', text: 'None so far.' }),
        el('details', {}, el('summary', { text: 'Technical details' }),
          el('p', {}, 'Record ', el('code', { text: r.id })), el('p', {}, 'Subject ', el('code', { text: r.subject || '' })),
          el('p', {}, 'Source ', el('code', { text: r.source || '' })), el('p', {}, 'Stored ', el('code', { text: r.created_at || '' })),
          (r.tags || []).length ? el('p', {}, 'Tags ', el('code', { text: r.tags.join(', ') })) : null));
      const side = tab === 'read' && window.matchMedia('(min-width:1700px)').matches ? body.querySelector('.mm-side') : null;
      if (side) { pinned = r.id; ctx.closeInspector(); side.replaceChildren(box); side.scrollTop = 0; }
      else ctx.inspect(r.kind === 'interpretation' ? 'Hypothesis' : (KINDS[r.kind] || {}).name || 'Record', box);
    }

    function openAdd() {
      const doms = [...new Set(['belief', 'preference', 'reflection', 'journal', 'dream', 'aspiration', 'relationship', 'history', ...records.map(r => r.domain)])];
      const d = el('select', { id: 'mm-a-d' }, doms.map(x => el('option', { value: x, text: cap(x) })));
      const s = el('input', { type: 'text', id: 'mm-a-s', placeholder: 'A few words to name it' });
      const t = el('textarea', { id: 'mm-a-t', placeholder: 'In your own words' });
      const go = el('button', { type: 'button', class: 'btn primary', text: 'Keep this', onclick: async () => {
        if (!t.value.trim()) { t.focus(); return; }
        go.disabled = true;
        try {
          await ctx.api('/api/memory', { method: 'POST', body: { domain: d.value, subject: s.value.trim() || t.value.trim().slice(0, 60), statement: t.value.trim(), kind: 'self_report' } });
          ctx.toast('Kept, in your own words.', 'ok'); ctx.closeInspector(); domain = d.value; kind = ''; q = ''; tab = 'read'; load();
        } catch (e) { go.disabled = false; ctx.toast('Could not keep that: ' + (e.message || 'error'), 'error'); }
      } });
      ctx.inspect('Add in your own words', el('div', { class: 'v-memory mm-insp' },
        el('p', { class: 'muted', style: 'font-size:13px', text: 'This is recorded as your own statement and is available to inhabitants straight away.' }),
        el('label', { for: 'mm-a-d', text: 'Where it belongs' }), d, el('label', { for: 'mm-a-s', text: 'Subject' }), s,
        el('label', { for: 'mm-a-t', text: 'Statement' }), t, el('div', { class: 'mm-btns', style: 'margin-top:var(--s4)' }, go)));
    }
    function openIngest() {
      const f = el('input', { type: 'file', id: 'mm-f', accept: '.md,.txt,.csv,.json,text/*' });
      const res = el('div', { class: 'mm-result', role: 'status' });
      f.addEventListener('change', async () => {
        const file = f.files[0]; if (!file) return;
        res.replaceChildren('Reading ' + file.name + '…');
        try {
          const out = await ctx.api('/api/ingest', { method: 'POST', body: { filename: file.name, content: await file.text() } });
          const diag = out.diagnostics || [];
          res.replaceChildren(
            el('p', {}, el('b', { text: out.added === 1 ? '1 record added' : `${out.added || 0} records added` }), ` from ${file.name}.`, out.added ? '' : ' Nothing new was recognised in it.'),
            diag.length ? el('p', { text: 'Notes from reading the file:' }) : null,
            diag.length ? el('ul', {}, diag.slice(0, 40).map(x => el('li', { text: x }))) : null);
          if (out.added) load();
        } catch (e) { res.replaceChildren('The file could not be brought in: ' + (e.message || 'error')); }
      });
      ctx.inspect('Bring in a file', el('div', { class: 'v-memory mm-insp' },
        el('p', { class: 'muted', style: 'font-size:13px', text: 'A journal entry (Markdown or text) or a daily export (CSV). It is read by fixed rules into typed records, with no model involved; anything that cannot be read is listed, not guessed.' }),
        el('label', { for: 'mm-f', text: 'Choose a file' }), f, res));
    }

    function openConnect() {
      const chosen = new Set();
      const st = el('textarea', { id: 'mm-c-t', placeholder: 'How do you think these relate? It will be kept as your hypothesis.' });
      const rl = el('select', { id: 'mm-c-r' }, Object.entries(RELATIONS).filter(([k]) => k !== 'interprets').map(([k, v]) => el('option', { value: k, text: v })));
      st.maxLength = 400;
      const sg = el('input', { type: 'text', id: 'mm-c-s', placeholder: 'Optional' });
      const find = el('input', { type: 'text', id: 'mm-c-f', placeholder: 'Search records to cite' });
      const hits = el('div'), picked = el('p', { class: 'mm-result', text: 'No records chosen yet.' });
      const showHits = () => {
        const n = find.value.trim().toLowerCase();
        const list = n ? records.filter(r => r.kind !== 'interpretation' && (r.statement + ' ' + r.domain).toLowerCase().includes(n)).slice(0, 12) : [];
        hits.replaceChildren(...list.map(r => el('button', { type: 'button', class: 'mm-ev', 'aria-pressed': String(chosen.has(r.id)), onclick: () => { chosen.has(r.id) ? chosen.delete(r.id) : chosen.add(r.id); picked.textContent = chosen.size ? `${chosen.size} ${chosen.size === 1 ? 'record' : 'records'} chosen as evidence.` : 'No records chosen yet.'; showHits(); } },
          el('b', { text: `${chosen.has(r.id) ? '✓ chosen · ' : ''}${whenLabel(r)} · ${cap(r.domain)}` }), r.statement.slice(0, 140))));
      };
      find.addEventListener('input', showHits);
      const go = el('button', { type: 'button', class: 'btn primary', text: 'Record this connection', onclick: async () => {
        if (!st.value.trim() || !chosen.size || chosen.size > 8) { ctx.toast('A connection needs a statement and between one and eight records as evidence.', 'info'); return; }
        go.disabled = true;
        try {
          const body = { relation: rl.value, statement: st.value.trim(), evidence: [...chosen] };
          if (sg.value.trim()) body.significance = sg.value.trim();
          const out = await ctx.api('/api/relationships', { method: 'POST', body });
          ctx.toast('Recorded as your hypothesis.', 'ok'); ctx.closeInspector(); tab = 'conn'; selected = (out && out.id) || null; load();
        } catch (e) {
          go.disabled = false;
          ctx.toast(e.status === 404 ? 'Recording your own connections is not part of this build.' : 'Could not record that: ' + (e.message || 'error'), 'error');
        }
      } });
      ctx.inspect('A connection of your own', el('div', { class: 'v-memory mm-insp' },
        el('p', { class: 'muted', style: 'font-size:13px', text: 'Link records you think belong together. It is stored as a hypothesis with the records you cite, like any other.' }),
        el('label', { for: 'mm-c-t', text: 'What you think connects them' }), st,
        el('label', { for: 'mm-c-r', text: 'Kind of relation' }), rl,
        el('label', { for: 'mm-c-s', text: 'Why it may matter' }), sg,
        el('label', { for: 'mm-c-f', text: 'Evidence' }), find, picked, hits,
        el('div', { class: 'mm-btns', style: 'margin-top:var(--s4)' }, go)));
    }

    // ---- waiting for the owner --------------------------------------------------------------------------
    function renderWait() {
      const ps = proposed();
      if (!ps.length || tab === 'conn') return waitBox.replaceChildren();
      waitBox.replaceChildren(el('section', { class: 'mm-wait' },
        el('h2', { class: 'section', text: ps.length === 1 ? 'One hypothesis is waiting for you' : `${ps.length} hypotheses are waiting for you` }),
        el('p', { text: 'Proposed readings are kept apart. Inhabitants are not told them as part of what is known about you unless you accept them.' }),
        el('div', { class: 'mm-wlist' }, ps.map(r => el('div', { class: 'mm-w' },
          el('div', {}, el('div', { class: 'mm-meta' }, kindMark(r.kind), el('span', { text: `proposed by ${sourceLabel(r.source)} · ${whenLabel(r)} · confidence ${r.confidence == null ? 'not stated' : Math.round(r.confidence * 100) + '%'}` })),
            el('p', { text: r.statement })),
          el('div', { class: 'mm-btns' },
            el('button', { type: 'button', class: 'btn primary', text: 'Accept', onclick: () => act(r, 'accept') }),
            el('button', { type: 'button', class: 'btn', text: 'Reject', onclick: () => act(r, 'reject') }),
            el('button', { type: 'button', class: 'btn quiet', text: 'See the evidence', onclick: () => { if ((r.evidence_refs || []).length) { tab = 'conn'; selected = r.id; render(); body.scrollIntoView({ block: 'start', behavior: 'smooth' }); } else openRecord(r); } })))))));
    }

    // ---- reading ----------------------------------------------------------------------------------------
    function entry(r) {
      const small = isMetric(r);
      return el('button', { type: 'button', class: 'mm-e' + (small ? ' mm-small' : '') + (r.status === 'proposed' ? ' mm-prop' : ''), 'data-inspect': '1', onclick: () => openRecord(r) },
        el('div', { class: 'mm-meta' }, kindMark(r.kind), el('span', { text: whenLabel(r) }), el('span', { text: cap(r.domain) }), el('span', { text: 'from ' + sourceLabel(r.source) }),
          r.status === 'proposed' ? el('span', { text: 'proposed, not accepted' }) : null),
        !small && r.subject && r.kind !== 'interpretation' && !/[:_]/.test(r.subject) ? el('h3', { text: cap(r.subject) }) : null,
        el('p', { class: 'mm-st', text: r.statement }));
    }
    function renderRead() {
      const counts = new Map();
      for (const r of records) counts.set(r.domain, (counts.get(r.domain) || 0) + 1);
      const written = records.filter(r => !isMetric(r));
      const wordDoms = [...counts.keys()].filter(d => records.some(r => r.domain === d && !isMetric(r))).sort();
      const measDoms = [...counts.keys()].filter(d => !wordDoms.includes(d)).sort();
      const item = (id, label, n) => el('li', {}, el('button', { type: 'button', 'aria-current': String(domain === id), onclick: () => { domain = id; limit = 60; render(); } }, label, el('span', { text: String(n) })));
      const index = el('ul', { class: 'mm-index', 'aria-label': 'Territories' },
        item('', 'Everything written', written.length),
        wordDoms.map(d => item(d, cap(d), counts.get(d))),
        measDoms.length ? el('li', { class: 'mm-ih', text: 'Daily measurements' }) : null,
        measDoms.map(d => item(d, cap(d), counts.get(d))));
      const needle = q.trim().toLowerCase();
      let list = (domain ? records.filter(r => r.domain === domain) : (needle ? records : written));
      if (kind) list = list.filter(r => r.kind === kind);
      if (needle) list = list.filter(r => (r.statement + ' ' + r.subject + ' ' + r.domain).toLowerCase().includes(needle));
      list = [...list].sort((a, b) => String(b.occurred_at || b.created_at).localeCompare(String(a.occurred_at || a.created_at)));
      const search = el('input', { type: 'search', placeholder: 'Search what is held', 'aria-label': 'Search memory', value: q });
      let t = null;
      search.addEventListener('input', () => { clearTimeout(t); t = setTimeout(() => { q = search.value; limit = 60; const pos = search.selectionStart; render(); const s2 = body.querySelector('input[type=search]'); if (s2) { s2.focus(); s2.setSelectionRange(pos, pos); } }, 180); });
      const kseg = el('div', { class: 'seg', role: 'group', 'aria-label': 'Kind of record' },
        [['', 'All'], ...Object.entries(KINDS).map(([k, v]) => [k, v.name])].map(([k, label]) => el('button', { type: 'button', 'aria-pressed': String(kind === k), text: label, title: (KINDS[k] || {}).note || '', onclick: () => { kind = k; limit = 60; render(); } })));
      const shown = list.slice(0, limit);
      const sideCol = el('aside', { class: 'v-memory mm-insp mm-side', 'aria-label': 'Selected record' }, el('p', { class: 'muted', style: 'font-size:14px', text: 'Select an entry to keep it open here, with its source and any hypotheses that cite it.' }));
      body.replaceChildren(el('div', { class: 'mm-read' }, index, el('div', {},
        el('div', { class: 'mm-filters' }, search, kseg),
        el('p', { class: 'mm-count', text: list.length ? `${list.length} ${list.length === 1 ? 'record' : 'records'}, newest first` + (!domain && !needle ? '. Daily measurements are listed under their own territories.' : '') : '' }),
        shown.length ? shown.map(entry) : el('div', { class: 'empty' }, el('p', { text: records.length ? 'Nothing held matches that.' : 'Nothing is held yet. Add something in your own words, or bring in a file.' })),
        list.length > limit ? el('button', { type: 'button', class: 'btn quiet', style: 'margin-top:var(--s4)', text: `Show more (${list.length - limit} further)`, onclick: () => { limit += 120; render(); } }) : null), sideCol));
      if (pinned && byId.has(pinned) && window.matchMedia('(min-width:1700px)').matches) openRecord(byId.get(pinned));
    }

    // ---- connections ------------------------------------------------------------------------------------
    function detail(r) {
      if (!r) return el('div', { class: 'mm-detail' }, el('p', { class: 'muted', style: 'font-size:14px', text: 'Select a hypothesis (a diamond) to see what it says, who proposed it, and the records it rests on. Select a record (a dot) to read it.' }));
      const x = relExtra.get(r.id) || {}, ev = r.evidence_refs || [];
      return el('div', { class: 'mm-detail' },
        el('div', { class: 'mm-meta' }, kindMark('interpretation'), el('span', { text: r.status === 'proposed' ? 'proposed, not accepted' : 'accepted as a working hypothesis' })),
        el('p', { class: 'mm-big', text: r.statement }),
        el('p', { class: 'mm-hyp', text: 'A possible connection between records. It is not an established fact, a cause, or a medical conclusion.' }),
        el('dl', { class: 'mm-dl' },
          x.relation ? [el('dt', { text: 'Kind of relation' }), el('dd', { text: relLabel(x.relation) })] : null,
          x.significance ? [el('dt', { text: 'Why it may matter' }), el('dd', { text: x.significance })] : null,
          el('dt', { text: 'Proposed by' }), el('dd', { text: `${sourceLabel(r.source)}, ${whenLabel(r)}` }),
          el('dt', { text: 'Confidence' }), el('dd', { text: confText(r.confidence) }),
          el('dt', { text: 'Status' }), el('dd', { text: statusText(r) })),
        actions(r),
        el('h4', { class: 'mm-h', text: `Evidence (${ev.length})` }), ev.map(evButton));
    }
    function renderConn() {
      const R = rels();
      if (!R.length) {
        body.replaceChildren(el('div', { class: 'empty' }, el('p', { text: 'No connections have been proposed between records yet. When an inhabitant, or you, links records with a hypothesis, it is drawn here with its evidence.' })));
        return;
      }
      if (selected && !R.some(r => r.id === selected)) selected = null;
      const graph = el('div', { class: 'mm-graph' }), side = el('div');
      const wrap = el('div', { class: 'mm-conn' }, el('div', { style: 'min-width:0' }, graph,
        el('div', { class: 'mm-legend' }, el('span', { text: '◆ accepted hypothesis' }), el('span', { text: '◇ proposed (dashed), not accepted' }), el('span', { text: '● a record, in its territory’s row, on the day it happened' }), el('span', { text: 'Lines are stored evidence links only.' }))), side);
      body.replaceChildren(wrap);
      const evs = new Map();
      for (const r of R) for (const id of r.evidence_refs) { const e = byId.get(id); if (e && dayNum(e.occurred_at || e.created_at) != null) evs.set(id, e); }
      const lanes = [...new Set([...evs.values()].map(e => e.domain))].sort();
      const days = [...evs.values()].map(e => dayNum(e.occurred_at || e.created_at));
      const t0 = Math.min(...days) - 1, t1 = Math.max(...days) + 1;
      function draw() {
        const W = Math.max(320, Math.floor(graph.clientWidth)), L = 96, Rr = 16, top = 26, big = W > 1000, relH = big ? 44 : 34, laneH = big ? Math.max(68, Math.min(150, (Math.min(window.innerHeight * 0.62, 760) - 170) / Math.max(1, lanes.length))) : 46;
        const x = d => L + ((d - t0) / Math.max(1, t1 - t0)) * (W - L - Rr);
        // relationship nodes sit above their evidence, at its mean day; staggered into rows when they would collide
        const rn = R.map(r => { const xs = r.evidence_refs.map(id => evs.get(id)).filter(Boolean).map(e => x(dayNum(e.occurred_at || e.created_at))); return { r, x: xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : L }; }).sort((a, b) => a.x - b.x);
        const rowsEnd = [];
        for (const n of rn) { let i = rowsEnd.findIndex(e => n.x - e > 30); if (i < 0) { i = rowsEnd.length; rowsEnd.push(0); } rowsEnd[i] = n.x; n.y = top + i * relH; }
        const lanesTop = top + rowsEnd.length * relH + 22, H = lanesTop + lanes.length * laneH + 26;
        const laneY = d => lanesTop + lanes.indexOf(d) * laneH + laneH / 2;
        const svg = sv('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'group', 'aria-label': 'Hypotheses and the records they cite, by day' });
        svg.appendChild(sv('text', { x: 0, y: top + 4, class: 'mm-lbl', text: 'Hypotheses' }));
        lanes.forEach(d => { svg.appendChild(sv('line', { x1: L, x2: W - Rr, y1: laneY(d), y2: laneY(d), class: 'mm-lane' })); svg.appendChild(sv('text', { x: 0, y: laneY(d) + 4, class: 'mm-lbl', text: cap(d) })); });
        const step = Math.max(1, Math.ceil((t1 - t0) / Math.max(2, Math.floor((W - L - Rr) / 70))));
        for (let d = t1 - 1; d > t0; d -= step) svg.appendChild(sv('text', { x: x(d), y: H - 6, class: 'mm-lbl', 'text-anchor': 'middle', text: dayLabel(d) }));
        const pos = new Map(), stack = new Map();
        for (const e of [...evs.values()].sort((a, b) => a.id.localeCompare(b.id))) {
          const d = dayNum(e.occurred_at || e.created_at), key = e.domain + d, k = stack.get(key) || 0; stack.set(key, k + 1);
          pos.set(e.id, { x: x(d), y: laneY(e.domain) + (k ? (k % 2 ? -1 : 1) * Math.ceil(k / 2) * 11 : 0) });
        }
        const gE = sv('g'), gN = sv('g');
        svg.append(gE, gN);
        const sel = selected ? R.find(r => r.id === selected) : null, selEv = new Set(sel ? sel.evidence_refs : []);
        for (const n of rn) {
          const on = sel && n.r.id === sel.id;
          for (const id of n.r.evidence_refs) { const p = pos.get(id); if (!p) continue; const my = (n.y + p.y) / 2;
            gE.appendChild(sv('path', { d: `M${n.x} ${n.y + 8}C${n.x} ${my} ${p.x} ${my} ${p.x} ${p.y - 6}`, class: 'mm-edge' + (n.r.status === 'proposed' ? ' prop' : '') + (on ? ' on' : sel ? ' dim' : '') })); }
          const s = 8, node = sv('path', { d: `M${n.x} ${n.y - s}L${n.x + s} ${n.y}L${n.x} ${n.y + s}L${n.x - s} ${n.y}Z`, class: 'mm-rel' + (n.r.status === 'proposed' ? ' prop' : '') + (on ? ' on' : ''), tabindex: 0, role: 'button', 'aria-pressed': String(!!on),
            'aria-label': `${n.r.status === 'proposed' ? 'Proposed' : 'Accepted'} hypothesis: ${n.r.statement}` }, sv('title', { text: n.r.statement }));
          const pick = () => { selected = on ? null : n.r.id; draw(); side.replaceChildren(detail(selected ? n.r : null)); };
          node.addEventListener('click', pick); node.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
          gN.appendChild(node);
        }
        for (const [id, p] of pos) {
          const e = evs.get(id), c = sv('circle', { cx: p.x, cy: p.y, r: 5, class: 'mm-node' + (sel && !selEv.has(id) ? ' dim' : ''), style: `--nc:${LANE_COLORS[lanes.indexOf(e.domain) % LANE_COLORS.length]}`, tabindex: 0, role: 'button', 'data-inspect': '1', 'aria-label': `${whenLabel(e)}, ${e.domain}: ${e.statement}` }, sv('title', { text: `${whenLabel(e)} · ${e.statement}` }));
          c.addEventListener('click', () => openRecord(e)); c.addEventListener('keydown', ev => { if (ev.key === 'Enter') openRecord(e); });
          gN.appendChild(c);
        }
        graph.replaceChildren(svg);
      }
      draw();
      side.replaceChildren(detail(selected ? byId.get(selected) : null));
      ro && ro.disconnect();
      let w = graph.clientWidth;
      ro = new ResizeObserver(() => { if (graph.isConnected && Math.abs(graph.clientWidth - w) > 2) { w = graph.clientWidth; draw(); } });
      ro.observe(graph);
    }

    function render() {
      renderWait();
      const n = rels().length;
      tabs.replaceChildren(el('div', { class: 'seg', role: 'group', 'aria-label': 'Way of looking' },
        el('button', { type: 'button', 'aria-pressed': String(tab === 'read'), text: 'Reading', onclick: () => { tab = 'read'; render(); } }),
        el('button', { type: 'button', 'aria-pressed': String(tab === 'conn'), text: n ? `Connections (${n})` : 'Connections', onclick: () => { tab = 'conn'; render(); } })),
        tab === 'conn' ? el('span', { class: 'muted', style: 'font-size:13px', text: 'Hypotheses about how records relate, drawn with the evidence each one cites.' }) : '',
        tab === 'conn' ? el('button', { type: 'button', class: 'btn quiet', style: 'margin-left:auto', text: 'Record a connection of your own', onclick: openConnect }) : '');
      tab === 'conn' ? renderConn() : renderRead();
    }

    async function load() {
      try {
        const [recs, graph] = await Promise.all([
          ctx.api('/api/memory?status=active,proposed&limit=5000'),
          ctx.api('/api/graph?status=active,proposed&limit=500').catch(() => null),   // not in every build
        ]);
        if (!alive) return;
        records = recs; byId = new Map(recs.map(r => [r.id, r]));
        relExtra = new Map(((graph && graph.relationships) || []).map(r => [r.id, r]));
        const f = ctx.params && ctx.params.focus;
        if (f && !focusDone) {
          focusDone = true;
          let r = byId.get(f);
          if (!r) r = await ctx.api('/api/memory/' + encodeURIComponent(f)).catch(() => null);
          if (r && r.kind === 'interpretation' && (r.evidence_refs || []).length && byId.has(r.id)) { tab = 'conn'; selected = r.id; }
          else if (r) { if (!isMetric(r)) domain = ''; else domain = r.domain; setTimeout(() => alive && openRecord(r), 0); }
        }
        render();
      } catch (e) {
        if (!alive) return;
        body.replaceChildren(el('div', { class: 'empty' }, el('p', { text: 'Memory could not be loaded (' + (e.message || 'error') + ').' }),
          el('button', { class: 'btn', type: 'button', text: 'Try again', onclick: load })));
      }
    }
    body.append(el('div', { class: 'skeleton', style: 'height:64px;margin-bottom:var(--s4)' }), el('div', { class: 'skeleton', style: 'height:64px;margin-bottom:var(--s4)' }), el('div', { class: 'skeleton', style: 'height:200px' }));
    load();
    let timer = null;
    const refresh = () => { clearTimeout(timer); timer = setTimeout(load, 700); };
    const offs = ['memory.added', 'memory.revised', 'memory.retracted', 'memory.accepted', 'memory.rejected'].map(k => { try { return ctx.on(k, refresh); } catch { return null; } });
    return () => { alive = false; clearTimeout(timer); ro && ro.disconnect(); offs.forEach(f => f && f()); };
  },
};
