// Life workspace: the owner's recorded days as charts, read against her own words.
// Every mark is a stored memory record (tags value:/metric:/unit:/date:). No scores, no interpolation.
import { el, panel, strip, createSync, dayNum, dayLabel, clock, disposeAll, injectChartCss, kindMark, sourceLabel, whenLabel } from '/app/charts.js';

const META = {
  sleep_hours: { label: 'Sleep duration', unit: 'h', digits: 1 },
  sleep_score: { label: 'Sleep score (as given by the export)', unit: '', digits: 0 },
  bedtime: { label: 'Bedtime', clock: true },
  wake_time: { label: 'Wake time', clock: true },
  resting_hr: { label: 'Resting heart rate', unit: 'bpm', digits: 0 },
  hrv_ms: { label: 'Heart-rate variability', unit: 'ms', digits: 0 },
  steps: { label: 'Steps', unit: 'steps', digits: 0, bar: true },
  active_minutes: { label: 'Active minutes', unit: 'min', digits: 0, bar: true },
  calories: { label: 'Calories', unit: 'kcal', digits: 0, bar: true },
  protein_g: { label: 'Protein', unit: 'g', digits: 0, bar: true },
  caffeine_mg: { label: 'Caffeine', unit: 'mg', digits: 0, bar: true },
  alcohol_units: { label: 'Alcohol', unit: 'units', digits: 1, bar: true },
  mood: { label: 'Mood, own rating', unit: 'of 5', digits: 1, clamp: [1, 5] },
  energy: { label: 'Energy, own rating', unit: 'of 5', digits: 1, clamp: [1, 5] },
};
const DOMAINS = [
  ['sleep', 'Sleep', 'var(--c1)'], ['physiology', 'Recovery and physiology', 'var(--c2)'],
  ['reflection', 'Mood and own ratings', 'var(--c3)'], ['activity', 'Activity', 'var(--c4)'],
  ['nutrition', 'Nutrition', 'var(--c5)'],
];
const WORDS = [['journal', 'Journal'], ['dream', 'Dreams'], ['reflection', 'Reflections']];
const RANGES = [['2w', '2 weeks', 14], ['6w', '6 weeks', 42], ['all', 'All', 0]];

const CSS = `
.v-life .lf-head{display:flex;align-items:flex-end;justify-content:space-between;gap:var(--s5);flex-wrap:wrap;margin-bottom:var(--s6)}
.v-life .lf-head .lede{max-width:56ch;margin:var(--s2) 0 0}
.v-life .lf-sec{border-top:1px solid var(--line);padding:var(--s5) 0 var(--s6)}
.v-life .lf-sec>h2{margin:0 0 var(--s2)}
.v-life .lf-note{color:var(--ink-3);font-size:13px;max-width:70ch;margin:0 0 var(--s4)}
.v-life .lf-signals{list-style:none;margin:0;padding:0;display:grid;gap:var(--s3) var(--s6);grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr))}
.v-life .lf-signals li{display:grid;grid-template-columns:auto 1fr;gap:var(--s3);align-items:baseline}
.v-life .lf-signals p{margin:0;font-family:var(--font-display);font-size:18px;line-height:1.4;color:var(--ink)}
.v-life .lf-signals small{color:var(--ink-3);font-size:12px;display:block;margin-top:2px;font-family:var(--font-text)}
.v-life .lf-dash{width:18px;height:1px;background:var(--accent);display:inline-block;transform:translateY(-5px)}
.v-life .lf-link{background:none;border:0;padding:0;color:var(--accent);font:inherit;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.v-life .lf-pick{display:flex;gap:var(--s3);align-items:center;flex-wrap:wrap;margin:var(--s3) 0 var(--s4);color:var(--ink-2);font-size:14px}
.v-life .lf-pick select{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--line-strong);border-radius:var(--r1);padding:6px 10px}
.v-life .lf-m{margin:var(--s5) 0 0;min-width:0}
.v-life .lf-grid{display:grid;grid-template-columns:minmax(0,1fr);gap:0 var(--s7)}
@media (min-width:1500px){.v-life .lf-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.v-life .lf-grid .lf-read{min-height:3.1em}}
@media (min-width:2200px){.v-life .lf-grid[data-many]{grid-template-columns:repeat(3,minmax(0,1fr))}}
.v-life .lf-mh{display:flex;align-items:baseline;gap:var(--s3);flex-wrap:wrap;margin-bottom:var(--s1)}
.v-life .lf-mh h3{margin:0;font:600 14px var(--font-text);color:var(--ink)}
.v-life .lf-sw{width:10px;height:10px;border-radius:2px;display:inline-block;transform:translateY(1px)}
.v-life .lf-read{color:var(--ink-2);font-size:13px;margin:0 0 var(--s2);font-variant-numeric:tabular-nums;max-width:80ch}
.v-life .lf-read b{color:var(--ink);font-weight:600}
.v-life .lf-caption{margin-top:var(--s3);padding-left:var(--s3);border-left:2px solid var(--attention);color:var(--ink-2);font-size:13px;max-width:72ch}
.v-life.lf-insp{padding:0}
.v-life.lf-insp .lf-rec{padding:var(--s4) 0;border-bottom:1px solid var(--line)}
.v-life.lf-insp .lf-rec p{font-family:var(--font-display);font-size:17px;line-height:1.5;margin:var(--s2) 0;color:var(--ink);white-space:pre-wrap}
.v-life.lf-insp dl{display:grid;grid-template-columns:auto 1fr;gap:4px var(--s4);font-size:13px;margin:var(--s2) 0;color:var(--ink-2)}
.v-life.lf-insp dt{color:var(--ink-3)}
.v-life.lf-insp dd{margin:0}
`;

function parse(records) {
  const metrics = new Map(), words = [], text = [];
  for (const r of records) {
    if (r.status !== 'active') continue;
    const tag = p => { const t = (r.tags || []).find(t => t.startsWith(p)); return t ? t.slice(p.length) : null; };
    const metric = tag('metric:'), value = tag('value:');
    const d = dayNum(tag('date:') || r.occurred_at);
    if (d == null) continue;
    if (metric && value != null && isFinite(+value)) {
      if (!metrics.has(metric)) metrics.set(metric, { name: metric, domain: r.domain, unit: tag('unit:') || '', days: new Map() });
      const m = metrics.get(metric);
      if (!m.days.has(d)) m.days.set(d, []);
      m.days.get(d).push({ v: +value, rec: r });
    } else if (metric) text.push({ d, metric, rec: r });
    else if (r.kind !== 'interpretation') words.push({ d, rec: r });
  }
  for (const m of metrics.values()) {
    // One point per day; several readings on a day are averaged and the count is kept for the tooltip.
    m.points = [...m.days.entries()].sort((a, b) => a[0] - b[0]).map(([d, xs]) => ({
      d, v: xs.reduce((s, x) => s + x.v, 0) / xs.length, n: xs.length, recs: xs.map(x => x.rec),
    }));
    m.meta = META[m.name] || { label: m.name.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()), unit: m.unit, digits: 1 };
  }
  return { metrics, words, text };
}

function fmtOf(m) {
  if (m.meta.clock) return v => clock(v);
  const nf = new Intl.NumberFormat(undefined, { maximumFractionDigits: m.meta.digits ?? 1, minimumFractionDigits: m.meta.digits ?? 0 });
  return v => nf.format(v) + (m.meta.unit ? ' ' + m.meta.unit : '');
}
function axisOf(m) {
  if (m.meta.clock) return v => clock(v);
  const nf = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1, notation: 'compact' });
  return v => nf.format(v);
}
const mean = xs => xs.reduce((s, x) => s + x.v, 0) / xs.length;

function reading(m, pts, t1) {
  if (!pts.length) return el('p', { class: 'lf-read', text: 'No readings in this range.' });
  const f = fmtOf(m), last = pts[pts.length - 1];
  const recent = pts.filter(p => p.d > t1 - 7), earlier = pts.filter(p => p.d <= t1 - 7);
  const kids = ['Latest ', el('b', { text: f(last.v) }), ` on ${dayLabel(last.d, true)}.`];
  if (recent.length && earlier.length) kids.push(` Last 7 days average ${f(mean(recent))} over ${recent.length} ${recent.length === 1 ? 'day' : 'days'}; the ${earlier.length} recorded days before that, ${f(mean(earlier))}.`);
  else kids.push(` Average ${f(mean(pts))} over ${pts.length} recorded ${pts.length === 1 ? 'day' : 'days'}.`);
  const multi = pts.filter(p => p.n > 1).length;
  if (multi) kids.push(` ${multi} ${multi === 1 ? 'day has' : 'days have'} several readings, shown as that day’s mean.`);
  return el('p', { class: 'lf-read' }, kids);
}

export default {
  id: 'life',
  title: 'Life',
  mount(root, ctx) {
    injectChartCss();
    if (!document.querySelector('style[data-view="life"]')) document.head.appendChild(el('style', { 'data-view': 'life', text: CSS }));
    let alive = true, data = null, signals = [], range = '6w', pair = [null, null];
    const body = el('div');
    const seg = el('div', { class: 'seg', role: 'group', 'aria-label': 'Time range' },
      RANGES.map(([id, label]) => el('button', { type: 'button', 'aria-pressed': String(id === range), 'data-r': id, text: label, onclick: () => { range = id; seg.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.r === id))); render(); } })));
    root.append(
      el('header', { class: 'lf-head' },
        el('div', {}, el('h1', { class: 'display', text: 'Life' }),
          el('p', { class: 'lede', text: 'What was recorded about Odile’s days, set beside what she wrote. All of it is synthetic sample data.' })),
        seg),
      body);

    function openRecords(title, recs) {
      const box = el('div', { class: 'v-life lf-insp' }, recs.map(r => el('div', { class: 'lf-rec' },
        kindMark(r.kind),
        el('p', { text: r.statement }),
        el('dl', {}, el('dt', { text: 'When' }), el('dd', { text: whenLabel(r) }), el('dt', { text: 'Source' }), el('dd', { text: sourceLabel(r.source) })),
        el('button', { type: 'button', class: 'btn quiet', text: 'See in Memory', onclick: () => ctx.navigate('memory', { focus: r.id }) }))));
      ctx.inspect(title, box);
    }

    function chartFor(m, t0, t1, sync, color) {
      const pts = m.points.filter(p => p.d >= t0 && p.d <= t1), f = fmtOf(m);
      return panel({
        t0, t1, points: pts, type: m.meta.bar ? 'bar' : 'line', color, fmt: f, axisFmt: axisOf(m), clamp: m.meta.clamp, sync,
        label: `${m.meta.label}, ${pts.length} daily points from ${dayLabel(t0)} to ${dayLabel(t1)}`,
        onPick: p => openRecords(`${m.meta.label} · ${dayLabel(p.d, true)}`, p.recs),
      });
    }
    function metricBlock(m, t0, t1, sync, color) {
      const pts = m.points.filter(p => p.d >= t0 && p.d <= t1);
      return el('div', { class: 'lf-m' },
        el('div', { class: 'lf-mh' }, el('span', { class: 'lf-sw', style: `background:${color}` }), el('h3', { text: m.meta.label + (m.meta.unit && !m.meta.clock ? ` (${m.meta.unit})` : '') })),
        reading(m, pts, t1), chartFor(m, t0, t1, sync, color));
    }

    function render() {
      disposeAll(body);
      if (!data) return;
      const { metrics, words, text } = data;
      const all = [...metrics.values()].flatMap(m => m.points.map(p => p.d));
      if (!all.length) {
        body.replaceChildren(el('div', { class: 'empty' }, el('p', { text: 'No daily measurements have been recorded yet. Bring in a sleep or activity export from Memory and it will appear here.' }),
          el('button', { class: 'btn', type: 'button', text: 'Open Memory', onclick: () => ctx.navigate('memory') })));
        return;
      }
      const t1 = Math.max(...all), span = RANGES.find(r => r[0] === range)[2];
      const t0 = span ? t1 - span + 1 : Math.min(...all);
      const sync = createSync(), out = [];
      const colorOf = d => (DOMAINS.find(x => x[0] === d) || [0, 0, 'var(--c6)'])[2];

      // What the habitat noticed
      if (signals.length) out.push(el('section', { class: 'lf-sec' },
        el('h2', { class: 'section', text: 'What the habitat noticed' }),
        el('p', { class: 'lf-note', text: 'Plain comparisons computed from the records, with the window each one covers. They describe; they do not explain.' }),
        el('ul', { class: 'lf-signals' }, signals.map(s => el('li', {}, el('span', { class: 'lf-dash' }),
          el('div', {}, el('p', { text: s.summary }),
            el('small', {}, s.window_days ? `Window: ${s.window_days} days. ` : '', (s.evidence || []).length ? `${s.evidence.length} records behind it.` : '')))))));

      // Side by side
      const list = [...metrics.values()];
      if (list.length >= 2) {
        if (!metrics.has(pair[0])) pair[0] = metrics.has('sleep_hours') ? 'sleep_hours' : list[0].name;
        const others = () => list.filter(m => m.domain !== metrics.get(pair[0]).domain);
        if (!metrics.has(pair[1]) || metrics.get(pair[1]).domain === metrics.get(pair[0]).domain)
          pair[1] = (others().find(m => m.name === 'caffeine_mg') || others()[0] || list.find(m => m.name !== pair[0])).name;
        const sel = (i, opts) => {
          const s = el('select', { 'aria-label': i ? 'Second metric' : 'First metric', onchange: () => { pair[i] = s.value; render(); } });
          const groups = new Map();
          for (const m of opts) { if (!groups.has(m.domain)) groups.set(m.domain, []); groups.get(m.domain).push(m); }
          for (const [d, ms] of groups) s.appendChild(el('optgroup', { label: (DOMAINS.find(x => x[0] === d) || [0, d])[1] }, ms.map(m => el('option', { value: m.name, text: m.meta.label, selected: m.name === pair[i] }))));
          return s;
        };
        const a = metrics.get(pair[0]), b = metrics.get(pair[1]);
        const da = new Set(a.points.filter(p => p.d >= t0 && p.d <= t1).map(p => p.d));
        const both = b.points.filter(p => p.d >= t0 && p.d <= t1 && da.has(p.d)).length;
        out.push(el('section', { class: 'lf-sec' },
          el('h2', { class: 'section', text: 'Side by side' }),
          el('div', { class: 'lf-pick' }, sel(0, list), el('span', { text: 'beside' }), sel(1, others().length ? others() : list)),
          metricBlock(a, t0, t1, sync, 'var(--c1)'), metricBlock(b, t0, t1, sync, 'var(--c2)'),
          el('p', { class: 'lf-caption', text: `Both were recorded on ${both} of ${t1 - t0 + 1} days in this range. Seeing two measures together does not show that one causes the other; a third thing, or chance, can move both.` }),
          el('p', { class: 'lf-note', style: 'margin-top:var(--s3)' }, el('button', { type: 'button', class: 'lf-link', text: 'Ask about these two in conversation',
            onclick: () => ctx.navigate('conversation', { draft: `Looking at ${a.meta.label.toLowerCase()} and ${b.meta.label.toLowerCase()} between ${dayLabel(t0)} and ${dayLabel(t1)}: what do the records show, and what can't they show?` }) }))));
      }

      // Words on the same axis
      const rows = WORDS.map(([dom, label], i) => ({
        label, color: `var(--k-self)`,
        items: words.filter(w => w.rec.domain === dom && w.d >= t0 && w.d <= t1).map(w => ({ d: w.d, rec: w.rec, title: w.rec.subject || label, text: w.rec.statement })),
      })).filter(r => r.items.length);
      const tx = new Map();
      for (const t of text) if (t.d >= t0 && t.d <= t1) { if (!tx.has(t.metric)) tx.set(t.metric, []); tx.get(t.metric).push({ d: t.d, rec: t.rec, title: t.rec.statement, text: '' }); }
      for (const [k, items] of tx) rows.push({ label: k === 'workout' ? 'Workouts' : k.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()), color: 'var(--k-observation)', items });
      if (rows.length) out.push(el('section', { class: 'lf-sec' },
        el('h2', { class: 'section', text: 'In her own words, same days' }),
        el('p', { class: 'lf-note', text: 'Each mark is an entry she wrote, or a logged event, on the same day axis as every chart on this page. Move across any chart and the line follows here. Open a mark to read it.' }),
        strip({ t0, t1, rows, sync, onPick: it => openRecords(`${whenLabel(it.rec)}`, [it.rec]) })));

      // By domain
      const doms = [...DOMAINS.map(d => d[0]), ...new Set(list.map(m => m.domain).filter(d => !DOMAINS.some(x => x[0] === d)))];
      for (const d of doms) {
        const ms = list.filter(m => m.domain === d);
        if (!ms.length) continue;
        const color = colorOf(d), kids = [];
        const bed = metrics.get('bedtime'), wake = metrics.get('wake_time');
        for (const m of ms) {
          if (d === 'sleep' && bed && wake && (m === bed || m === wake)) continue;
          kids.push(metricBlock(m, t0, t1, sync, color));
        }
        if (d === 'sleep' && bed && wake) {
          const wk = new Map(wake.points.map(p => [p.d, p]));
          const pts = bed.points.filter(p => p.d >= t0 && p.d <= t1).map(p => {
            const w = wk.get(p.d);
            return { d: p.d, v: p.v, v2: w ? (w.v < p.v ? w.v + 24 : w.v) : null, n: p.n, recs: [...p.recs, ...(w ? w.recs : [])], w };
          });
          kids.push(el('div', { class: 'lf-m' },
            el('div', { class: 'lf-mh' }, el('span', { class: 'lf-sw', style: `background:${color}` }), el('h3', { text: 'Asleep, by the clock' })),
            el('p', { class: 'lf-read' }, 'Each bar runs from bedtime down to wake time, as clock times. Bedtime: ', ...reading(bed, bed.points.filter(p => p.d >= t0 && p.d <= t1), t1).childNodes),
            panel({ t0, t1, points: pts, type: 'span', color, height: 132, sync, axisFmt: clock,
              fmt: (v, p) => p.w ? `${clock(p.v)} to ${clock(p.w.v)}` : `Bedtime ${clock(p.v)}`,
              label: 'Bedtime and wake time as clock times per night',
              onPick: p => openRecords(`Night of ${dayLabel(p.d, true)}`, p.recs) })));
        }
        out.push(el('section', { class: 'lf-sec' }, el('h2', { class: 'section', text: (DOMAINS.find(x => x[0] === d) || [0, d.replace(/^./, c => c.toUpperCase())])[1] }), el('div', { class: 'lf-grid', 'data-many': kids.length >= 3 }, kids)));
      }
      body.replaceChildren(...out);
    }

    async function load() {
      try {
        const [recs, world] = await Promise.all([
          ctx.api('/api/memory?status=active&limit=5000'),
          ctx.api('/api/world').catch(() => null),
        ]);
        if (!alive) return;
        data = parse(recs);
        const life = world && (world.organs || []).find(o => o.state && Array.isArray(o.state.signals));
        signals = life ? life.state.signals : [];
        render();
      } catch (e) {
        if (!alive) return;
        body.replaceChildren(el('div', { class: 'empty' }, el('p', { text: 'The records could not be loaded (' + (e.message || 'error') + ').' }),
          el('button', { class: 'btn', type: 'button', text: 'Try again', onclick: load })));
      }
    }
    body.append(el('div', { class: 'skeleton', style: 'height:120px;margin-bottom:var(--s5)' }), el('div', { class: 'skeleton', style: 'height:260px' }));
    load();
    let timer = null;
    const refresh = () => { clearTimeout(timer); timer = setTimeout(load, 600); };
    const offs = ['memory.added', 'memory.revised', 'world.changed'].map(k => { try { return ctx.on(k, refresh); } catch { return null; } });
    return () => { alive = false; clearTimeout(timer); offs.forEach(f => f && f()); disposeAll(body); };
  },
};
