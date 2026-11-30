// Shared chart helpers for the Life and Memory workspaces. Hand-rolled SVG, no dependencies.
// Everything drawn here comes from stored records passed in by the caller; nothing is interpolated or invented.

const NS = 'http://www.w3.org/2000/svg';

export function el(tag, attrs, ...kids) {
  const n = document.createElement(tag);
  setAttrs(n, attrs);
  append(n, kids);
  return n;
}
export function sv(tag, attrs, ...kids) {
  const n = document.createElementNS(NS, tag);
  setAttrs(n, attrs);
  append(n, kids);
  return n;
}
function setAttrs(n, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') n.setAttribute('class', v);
    else if (k === 'text') n.textContent = v;
    else if (k === 'style') n.setAttribute('style', v);
    else if (k.startsWith('on') && typeof v === 'function') n.addEventListener(k.slice(2).toLowerCase(), v);
    else n.setAttribute(k, v === true ? '' : String(v));
  }
}
function append(n, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    n.appendChild(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}

// ---- days -------------------------------------------------------------------------------------------------
export function dayNum(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  return m ? Math.floor(Date.UTC(+m[1], +m[2] - 1, +m[3]) / 864e5) : null;
}
const F_SHORT = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', timeZone: 'UTC' });
const F_LONG = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' });
export function dayLabel(n, long) {
  return (long ? F_LONG : F_SHORT).format(new Date(n * 864e5));
}
export function clock(v) {
  const t = ((v % 24) + 24) % 24;
  let hh = Math.floor(t), mm = Math.round((t - hh) * 60);
  if (mm === 60) { hh = (hh + 1) % 24; mm = 0; }
  return String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0');
}

// ---- shared hover: every panel on a page shows its crosshair on the same day --------------------------------
export function createSync() {
  const subs = new Set();
  return {
    sub(f) { subs.add(f); return () => subs.delete(f); },
    set(day, src) { subs.forEach(f => f(day, src)); },
  };
}

function niceTicks(lo, hi, n) {
  if (lo === hi) { lo -= 1; hi += 1; }
  const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) || raw;
  const a = Math.floor(lo / step) * step, b = Math.ceil(hi / step) * step, out = [];
  for (let v = a; v <= b + step / 2; v += step) out.push(+v.toFixed(6));
  return out;
}

export const PAD = { l: 56, r: 14 };

function xTicks(t0, t1) {
  const n = t1 - t0 + 1, step = n <= 16 ? 2 : n <= 60 ? 7 : Math.ceil(n / 8 / 7) * 7, out = [];
  for (let d = t1; d >= t0; d -= step) out.push(d);
  return out;
}

function mountResponsive(wrap, draw) {
  let w = 0;
  const ro = new ResizeObserver(() => {
    const nw = Math.floor(wrap.clientWidth);
    if (nw && nw !== w) { w = nw; draw(w); }
  });
  ro.observe(wrap);
  wrap._dispose = () => ro.disconnect();
}

function tip(wrap) {
  const t = el('div', { class: 'hc-tip', role: 'status' });
  t.hidden = true;
  wrap.appendChild(t);
  return {
    show(x, y, lines, w) {
      t.replaceChildren(...lines.map((l, i) => el('div', { class: i ? 'hc-tip-sub' : 'hc-tip-main', text: l })));
      t.hidden = false;
      const tw = t.offsetWidth;
      t.style.left = Math.max(0, Math.min(w - tw, x + 10 + tw > w ? x - tw - 10 : x + 10)) + 'px';
      t.style.top = Math.max(0, y - 14) + 'px';
    },
    hide() { t.hidden = true; },
  };
}

/**
 * One time-series panel. opts:
 *  t0, t1 (day numbers, inclusive), points [{d, v, v2?, n, recs}] sorted by d,
 *  type 'line' | 'bar' | 'span' (v..v2, clock axis), color (css), fmt(v) -> text with unit,
 *  axisFmt(v), height, showX, sync, onPick(point), label (for the accessible name)
 */
export function panel(opts) {
  const wrap = el('div', { class: 'hc-panel' });
  const T = tip(wrap);
  const { t0, t1, points, type = 'line', color = 'var(--c1)', height = 132, showX = true } = opts;
  const fmt = opts.fmt || (v => String(v)), axisFmt = opts.axisFmt || (v => String(v));
  const byDay = new Map(points.map(p => [p.d, p]));
  let state = null;

  function draw(W) {
    const H = height, top = 10, bot = showX ? 22 : 6, iw = W - PAD.l - PAD.r, ih = H - top - bot;
    const n = t1 - t0 + 1, band = iw / n;
    const x = d => PAD.l + (d - t0 + 0.5) * band;
    let lo, hi, ticks;
    const vals = points.flatMap(p => (p.v2 != null ? [p.v, p.v2] : [p.v]));
    if (!vals.length) { lo = 0; hi = 1; ticks = []; }
    else if (type === 'span') {
      lo = Math.floor(Math.min(...vals)); hi = Math.ceil(Math.max(...vals)); ticks = [];
      const st = hi - lo > 8 ? 3 : 2;
      for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) ticks.push(v);
    } else {
      const mn = type === 'bar' ? 0 : Math.min(...vals), mx = Math.max(...vals);
      const pad = type === 'bar' ? 0 : (mx - mn || 1) * 0.12;
      ticks = niceTicks(mn - pad, mx + pad, 3);
      if (type === 'bar') ticks = ticks.filter(v => v >= 0);
      if (opts.clamp) ticks = ticks.filter(v => v >= opts.clamp[0] && v <= opts.clamp[1]);
      lo = ticks[0]; hi = ticks[ticks.length - 1];
      if (opts.clamp) { lo = opts.clamp[0]; hi = opts.clamp[1]; ticks = []; for (let v = Math.ceil(lo); v <= hi; v += 1) ticks.push(v); }
      if (lo === hi) hi = lo + 1;
    }
    const y = type === 'span'
      ? v => top + ((v - lo) / (hi - lo)) * ih
      : v => top + (1 - (v - lo) / (hi - lo)) * ih;
    const svg = sv('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': opts.label || 'chart' });
    for (const t of ticks) {
      svg.appendChild(sv('line', { x1: PAD.l, x2: W - PAD.r, y1: y(t), y2: y(t), class: 'hc-grid' }));
      svg.appendChild(sv('text', { x: PAD.l - 8, y: y(t) + 3.5, class: 'hc-axis', 'text-anchor': 'end', text: axisFmt(t) }));
    }
    if (showX) for (const d of xTicks(t0, t1)) {
      svg.appendChild(sv('line', { x1: x(d), x2: x(d), y1: H - bot, y2: H - bot + 4, class: 'hc-tick' }));
      svg.appendChild(sv('text', { x: x(d), y: H - 5, class: 'hc-axis', 'text-anchor': 'middle', text: dayLabel(d) }));
    }
    const g = sv('g', { style: `--hc:${color}` });
    svg.appendChild(g);
    if (type === 'bar') {
      const bw = Math.max(2, Math.min(18, band * 0.62));
      for (const p of points) g.appendChild(sv('rect', { x: x(p.d) - bw / 2, y: y(p.v), width: bw, height: Math.max(1, y(lo) - y(p.v)), rx: Math.min(2, bw / 2), class: 'hc-bar' }));
    } else if (type === 'span') {
      const bw = Math.max(3, Math.min(10, band * 0.5));
      for (const p of points) {
        if (p.v2 != null) g.appendChild(sv('rect', { x: x(p.d) - bw / 2, y: y(p.v), width: bw, height: Math.max(2, y(p.v2) - y(p.v)), rx: bw / 2, class: 'hc-span' }));
        else g.appendChild(sv('circle', { cx: x(p.d), cy: y(p.v), r: 2.5, class: 'hc-dot' }));
      }
    } else {
      // A line only joins consecutive days: a missing day is a gap, never an interpolated segment.
      let dstr = '', prev = null;
      for (const p of points) {
        dstr += (prev != null && p.d - prev === 1 ? 'L' : 'M') + x(p.d).toFixed(1) + ' ' + y(p.v).toFixed(1);
        prev = p.d;
      }
      // Soft fill under each run of consecutive days only; gaps stay empty.
      let run = [];
      const flush = () => { if (run.length > 1) g.appendChild(sv('path', { class: 'hc-area', d: 'M' + run.map(p => x(p.d).toFixed(1) + ' ' + y(p.v).toFixed(1)).join('L') + `L${x(run[run.length - 1].d).toFixed(1)} ${y(lo)}L${x(run[0].d).toFixed(1)} ${y(lo)}Z` })); run = []; };
      for (const p of points) { if (run.length && p.d - run[run.length - 1].d !== 1) flush(); run.push(p); }
      flush();
      g.appendChild(sv('path', { d: dstr, class: 'hc-line', pathLength: 1 }));
      if (points.length) { const lp = points[points.length - 1]; g.appendChild(sv('circle', { cx: x(lp.d), cy: y(lp.v), r: 5.5, class: 'hc-latest' })); }
      const r = band < 9 ? 1.8 : 2.6;
      for (const p of points) g.appendChild(sv('circle', { cx: x(p.d), cy: y(p.v), r, class: 'hc-dot' }));
    }
    const cross = sv('line', { y1: top, y2: H - bot, class: 'hc-cross', visibility: 'hidden' });
    const mark = sv('circle', { r: 4.5, class: 'hc-mark', style: `--hc:${color}`, visibility: 'hidden' });
    svg.append(cross, mark);
    svg.addEventListener('mousemove', e => {
      const mx = e.clientX - svg.getBoundingClientRect().left;
      const d = Math.max(t0, Math.min(t1, t0 + Math.floor((mx - PAD.l) / band)));
      (opts.sync ? opts.sync.set(d, wrap) : onDay(d));
    });
    svg.addEventListener('mouseleave', () => (opts.sync ? opts.sync.set(null) : onDay(null)));
    svg.addEventListener('click', () => { const p = byDay.get(state && state.day); if (p && opts.onPick) opts.onPick(p); });
    state = { W, x, y, cross, mark, day: null };
    wrap.querySelector('svg')?.remove();
    wrap.prepend(svg);
  }
  function onDay(d) {
    if (!state) return;
    state.day = d;
    const { cross, mark, x, y, W } = state;
    if (d == null || d < t0 || d > t1) { cross.setAttribute('visibility', 'hidden'); mark.setAttribute('visibility', 'hidden'); T.hide(); return; }
    cross.setAttribute('x1', x(d)); cross.setAttribute('x2', x(d)); cross.setAttribute('visibility', 'visible');
    const p = byDay.get(d);
    wrap.style.cursor = p && opts.onPick ? 'pointer' : 'default';
    if (!p) { mark.setAttribute('visibility', 'hidden'); T.show(x(d), 18, [dayLabel(d, true), 'no reading'], W); return; }
    mark.setAttribute('cx', x(d)); mark.setAttribute('cy', y(p.v)); mark.setAttribute('visibility', 'visible');
    const lines = [fmt(p.v, p), dayLabel(d, true)];
    if (p.n > 1) lines.push(`mean of ${p.n} readings`);
    T.show(x(d), y(p.v), lines, W);
  }
  const unsub = opts.sync ? opts.sync.sub(onDay) : null;
  mountResponsive(wrap, draw);
  const ro = wrap._dispose;
  wrap._dispose = () => { ro(); unsub && unsub(); };
  return wrap;
}

/**
 * Rows of marks on the same day axis as the panels (words against numbers).
 * opts: t0, t1, rows [{label, color, items: [{d, title, text, rec}]}], sync, onPick(item)
 */
export function strip(opts) {
  const wrap = el('div', { class: 'hc-panel hc-strip' });
  const T = tip(wrap);
  const { t0, t1, rows } = opts, RH = 26;
  let state = null;
  function draw(W) {
    const H = rows.length * RH + 24, iw = W - PAD.l - PAD.r, band = iw / (t1 - t0 + 1);
    const x = d => PAD.l + (d - t0 + 0.5) * band;
    const svg = sv('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'group', 'aria-label': 'Written entries by day' });
    rows.forEach((r, i) => {
      const cy = i * RH + RH / 2;
      svg.appendChild(sv('line', { x1: PAD.l, x2: W - PAD.r, y1: cy, y2: cy, class: 'hc-grid' }));
      svg.appendChild(sv('text', { x: PAD.l - 8, y: cy + 3.5, class: 'hc-axis', 'text-anchor': 'end', text: r.label }));
      const seen = new Map();
      for (const it of r.items) {
        const k = seen.get(it.d) || 0; seen.set(it.d, k + 1);
        const m = sv('circle', {
          cx: x(it.d), cy: cy - k * 6, r: 5, class: 'hc-word', style: `--hc:${r.color}`, tabindex: 0, role: 'button',
          'aria-label': `${r.label}, ${dayLabel(it.d, true)}: ${it.title}`,
        });
        const open = () => opts.onPick && opts.onPick(it);
        m.addEventListener('click', open);
        m.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
        const show = () => T.show(x(it.d), cy + 22, [it.title, dayLabel(it.d, true) + ' · ' + r.label, it.text], W);
        m.addEventListener('mouseenter', show); m.addEventListener('focus', show);
        m.addEventListener('mouseleave', () => T.hide()); m.addEventListener('blur', () => T.hide());
        svg.appendChild(m);
      }
    });
    const base = rows.length * RH;
    for (const d of xTicks(t0, t1)) {
      svg.appendChild(sv('line', { x1: x(d), x2: x(d), y1: base, y2: base + 4, class: 'hc-tick' }));
      svg.appendChild(sv('text', { x: x(d), y: H - 5, class: 'hc-axis', 'text-anchor': 'middle', text: dayLabel(d) }));
    }
    const cross = sv('line', { y1: 0, y2: base, class: 'hc-cross', visibility: 'hidden' });
    svg.appendChild(cross);
    svg.addEventListener('mousemove', e => {
      const mx = e.clientX - svg.getBoundingClientRect().left;
      opts.sync && opts.sync.set(Math.max(t0, Math.min(t1, t0 + Math.floor((mx - PAD.l) / band))), wrap);
    });
    svg.addEventListener('mouseleave', () => opts.sync && opts.sync.set(null));
    state = { x, cross };
    wrap.querySelector('svg')?.remove();
    wrap.prepend(svg);
  }
  const unsub = opts.sync ? opts.sync.sub(d => {
    if (!state) return;
    if (d == null || d < t0 || d > t1) return state.cross.setAttribute('visibility', 'hidden');
    state.cross.setAttribute('x1', state.x(d)); state.cross.setAttribute('x2', state.x(d)); state.cross.setAttribute('visibility', 'visible');
  }) : null;
  mountResponsive(wrap, draw);
  const ro = wrap._dispose;
  wrap._dispose = () => { ro(); unsub && unsub(); };
  return wrap;
}

export function disposeAll(root) {
  root.querySelectorAll('.hc-panel').forEach(p => p._dispose && p._dispose());
}

// Record kinds: a plain name and what the kind means, used wherever a record is shown.
export const KINDS = {
  observation: { name: 'Observation', cls: 'kind-observation', token: '--k-observation', note: 'Evidence: something recorded or measured.' },
  self_report: { name: 'Own words', cls: 'kind-self', token: '--k-self', note: 'What the owner said about herself.' },
  interpretation: { name: 'Hypothesis', cls: 'kind-hypothesis', token: '--k-hypothesis', note: 'Somebody’s reading of the evidence, not a fact.' },
  outcome: { name: 'Outcome', cls: 'kind-outcome', token: '--k-outcome', note: 'A verified result.' },
  source: { name: 'Outside source', cls: 'kind-source', token: '--k-source', note: 'A claim from outside, kept as a claim.' },
};
export function kindMark(kind) {
  const k = KINDS[kind] || { name: kind, cls: '', token: '--ink-3' };
  return el('span', { class: 'hc-kind ' + k.cls, style: `--hk:var(${k.token})`, title: k.note || '' },
    el('i', { 'aria-hidden': 'true' }), k.name);
}
export function sourceLabel(src) {
  if (!src) return 'unknown source';
  if (src === 'owner') return 'Odile, directly';
  if (src.startsWith('inhabitant:')) return 'an inhabitant';
  if (src.startsWith('habitat')) return 'the habitat';
  return src;
}
export function whenLabel(rec) {
  const d = dayNum(rec.occurred_at || rec.created_at);
  return d == null ? 'undated' : dayLabel(d, true);
}

export function injectChartCss() {
  if (document.querySelector('style[data-view="charts"]')) return;
  const P = ':is(.v-life,.v-memory)';
  document.head.appendChild(el('style', { 'data-view': 'charts', text: `
${P} .hc-panel{position:relative;width:100%;min-width:0}
${P} .hc-panel svg{display:block;overflow:visible}
${P} .hc-grid{stroke:var(--line);stroke-width:1;opacity:.65}
${P} .hc-area{fill:var(--hc);opacity:.07;stroke:none}
${P} .hc-latest{fill:none;stroke:var(--hc);stroke-width:1.5;opacity:.7}
@keyframes hc-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:no-preference){${P} .hc-line{stroke-dasharray:1;animation:hc-draw 560ms var(--ease,ease) both}}
${P} .hc-tick{stroke:var(--line-strong);stroke-width:1}
${P} .hc-axis{font:11px var(--font-text);fill:var(--ink-3);font-variant-numeric:tabular-nums}
${P} .hc-line{fill:none;stroke:var(--hc);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
${P} .hc-dot{fill:var(--hc)}
${P} .hc-bar{fill:var(--hc);opacity:.82}
${P} .hc-span{fill:var(--hc);opacity:.8}
${P} .hc-cross{stroke:var(--ink-3);stroke-width:1;stroke-dasharray:2 3;pointer-events:none}
${P} .hc-mark{fill:var(--surface);stroke:var(--hc);stroke-width:2;pointer-events:none}
${P} .hc-word{fill:var(--surface);stroke:var(--hc);stroke-width:2;cursor:pointer;transform-box:fill-box;transform-origin:center;transition:fill var(--dur,180ms) var(--ease,ease),transform var(--dur,180ms) var(--ease,ease)}
${P} .hc-word:hover,${P} .hc-word:focus{fill:var(--hc);outline:none;transform:scale(1.3)}
${P} .hc-tip{position:absolute;z-index:5;pointer-events:none;background:var(--ink);color:var(--surface);padding:6px 10px;border-radius:var(--r1,4px);font:12px/1.35 var(--font-text);max-width:260px;box-shadow:var(--shadow-2,var(--shadow-1))}
${P} .hc-tip-main{font-weight:600;font-variant-numeric:tabular-nums}
${P} .hc-tip-sub{opacity:.78;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
${P} .hc-kind{display:inline-flex;align-items:center;gap:6px;font:500 11px var(--font-text);letter-spacing:.06em;text-transform:uppercase;color:var(--hk,var(--ink-3));background:none;border:0;padding:0}
${P} .hc-kind i{width:7px;height:7px;border-radius:50%;background:var(--hk,var(--ink-3));display:inline-block}
${P} .hc-kind.kind-hypothesis i{background:none;border:1.5px dashed var(--hk);width:8px;height:8px}
${P} .hc-kind.kind-self i{border-radius:1px}
` }));
}
