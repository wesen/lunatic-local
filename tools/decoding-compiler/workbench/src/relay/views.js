// Adapted from slop-computer/apps/relay at 7d1ce04c. See README for source boundaries.
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC[c]);
const now = () => performance.now();
function h(tag, a, ...kids) {
  const el = document.createElement(tag);
  if (a) for (const k in a) {
    const v = a[k];
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  add(el, kids);
  return el;
}
function add(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    el.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
  return el;
}
const fmtMs = ms => ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(ms < 10000 ? 2 : 1) + ' s';
const fmtUsd = (v, d = 0) => '$' + Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
function seg(opts, val, set, cls = 'seg sm') {
  const el = h('div', { class: cls, role: 'group' });
  const draw = v => { el.textContent = ''; opts.forEach(([k, l]) => el.append(h('button', { type: 'button', class: k === v ? 'on' : '', 'aria-pressed': k === v ? 'true' : 'false', onclick: () => { set(k); draw(k); } }, l))); };
  draw(val); el.set = draw; return el;
}
/* ---------- widgets (generative UI) ---------- */
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WIDGETS = {};
function slider(id, label, st, k, o, after) {
  const out = h('b', null, o.fmt(st[k]));
  const inp = h('input', { type: 'range', id, min: o.min, max: o.max, step: o.step || 1, value: st[k] });
  inp.addEventListener('input', () => { st[k] = +inp.value; out.textContent = o.fmt(st[k]); after(); });
  return h('label', { class: 'ctrl', for: id }, h('span', { class: 'l' }, label, out), inp);
}
function segCtl(label, st, k, opts, after) {
  return h('div', { class: 'ctrl' }, h('span', { class: 'l' }, label), seg(opts.map(o => [o, String(o)]), st[k], v => { st[k] = v; after(); }));
}
function statsEl(items, wide) {
  return h('div', { class: 'stats' + (wide ? ' wide' : '') }, items.map(s => h('div', { class: 'stat' }, h('span', { class: 'l' }, s.l), h('span', { class: 'n' }, s.n), s.d && h('span', { class: 'd' }, s.d))));
}
function mortgage(P, rate, years, extra = 0) {
  const r = rate / 100 / 12, n = years * 12, pay = r ? P * r / (1 - (1 + r) ** -n) : P / n;
  let bal = P, tot = 0, months = 0; const rows = [];
  for (let y = 1; y <= years && bal > 0.5; y++) {
    let pi = 0, ii = 0;
    for (let k = 0; k < 12 && bal > 0.5; k++) { const int = bal * r; let pr = pay + extra - int; if (pr > bal) pr = bal; bal -= pr; pi += pr; ii += int; months++; }
    tot += ii; rows.push({ y, pi, ii, bal });
  }
  return { pay, rows, tot, months };
}
function niceStep(x) { const p = 10 ** Math.floor(Math.log10(x)), f = x / p; return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p; }
function shortNum(v) { return v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? Math.round(v / 1e3) + 'k' : String(Math.round(v * 100) / 100); }
function lineChart(rows, xk, yks, labels, H, fmt = v => fmtUsd(v)) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const tip = h('div', { class: 'tip' }, 'Point at the chart to read values');
  const wrap = h('div', { class: 'chart' }, svg, tip);
  let geo = null;
  const draw = () => {
    const W = wrap.clientWidth; if (W < 60) return;
    const L = 46, R = 10, T = 8, B = 20, vals = rows.flatMap(r => yks.map(k => r[k]));
    let lo = Math.min(...vals), hi = Math.max(...vals); const sp = hi - lo || 1; lo = lo >= 0 ? Math.max(0, lo - sp * .2) : lo - sp * .1; hi += sp * .1;
    const st = niceStep((hi - lo) / 4), t0 = Math.ceil(lo / st) * st;
    const X = i => L + i * (W - L - R) / Math.max(1, rows.length - 1), Y = v => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    let s = '';
    for (let v = t0; v <= hi && v+st>v; v += st) s += `<line class="gr" x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ax" x="${L - 6}" y="${Y(v) + 3}" text-anchor="end">${shortNum(v)}</text>`;
    // label every k-th point so labels keep ~56 px apart
    const every = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor((W - L - R) / 56))));
    rows.forEach((r, i) => { if (i % every) return; const x = String(r[xk]); const lab = /^\d{4}-\d{2}$/.test(x) ? MONTHS.at(+x.slice(5) - 1) : x; s += `<text class="ax" x="${X(i)}" y="${H - 5}" text-anchor="middle">${esc(lab)}</text>`; });
    yks.forEach((k, j) => {
      s += `<path class="s${j + 1}" d="${rows.map((r, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(r[k]).toFixed(1)).join('')}"/>`;
      if (yks.length > 1) { const lr = rows[rows.length - 1]; s += `<text class="ax" x="${W - R}" y="${Y(lr[k]) - 6}" text-anchor="end">${esc(labels[j])}</text>`; }
    });
    s += `<line class="cur" y1="${T}" y2="${H - B}" x1="0" x2="0" opacity="0"/>`;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H); svg.innerHTML = s;
    geo = { X, n: rows.length, L, R, W };
  };
  svg.addEventListener('pointermove', e => {
    if (!geo) return; const r = svg.getBoundingClientRect(), x = e.clientX - r.left;
    const i = Math.max(0, Math.min(geo.n - 1, Math.round((x - geo.L) / (geo.W - geo.L - geo.R) * (geo.n - 1))));
    const c = svg.querySelector('.cur'); c.setAttribute('x1', geo.X(i)); c.setAttribute('x2', geo.X(i)); c.setAttribute('opacity', 1);
    tip.textContent = rows[i][xk] + ' · ' + yks.map((k, j) => labels[j] + ' ' + fmt(rows[i][k])).join(' · ');
  });
  svg.addEventListener('pointerleave', () => svg.querySelector('.cur')?.setAttribute('opacity', 0));
  const ro = new ResizeObserver(draw); ro.observe(wrap);
  wrap.dispose = () => ro.disconnect();
  return wrap;
}
WIDGETS.chart = (el, w, size) => {
  const p = w.props;
  el.append(h('div', { class: 'legend' }, p.labels.map((l, j) => h('span', null, h('i', { style: { background: 'none', borderTop: j ? '1.5px dashed var(--ink-2)' : '1.5px solid var(--ink)', height: '0', verticalAlign: '3px' } }), l))),
    lineChart(p.rows, p.x, p.ys, p.labels, size === 'tile' ? 300 : 180, p.format === 'usd' ? v => fmtUsd(v) : p.format === 'percent' ? v => (+v).toLocaleString('en-US', { maximumFractionDigits: 1 }) + '%' : v => shortNum(v)));
};
WIDGETS.stats = (el, w) => el.append(statsEl(w.props.items));
WIDGETS.calc = (el, w, size) => {
  const st = w.state; Object.assign(st, { P: 400000, rate: 6.25, years: 30, ...st });
  const out = h('div');
  const draw = () => {
    const m = mortgage(st.P, st.rate, st.years);
    out.textContent = '';
    out.append(statsEl([{ l: 'Monthly payment', n: fmtUsd(m.pay) }, { l: 'Total interest', n: fmtUsd(m.tot) }, { l: 'Interest share', n: Math.round(m.tot / (m.tot + st.P) * 100) + '%' }], size === 'tile'));
    const share = m.tot / (m.tot + st.P) * 100;
    out.append(h('div', { class: 'bars', style: { marginTop: '8px' } }, h('div', { class: 'brw' }, h('span', null, 'Paid'), h('span', { class: 'tr' }, h('span', { class: 'a', style: { width: (100 - share) + '%' } }), h('span', { class: 'b', style: { width: share + '%' } })), h('span', { class: 'v' }, Math.round(share) + '% interest'))));
    if (size === 'tile') out.append(h('p', { class: 'h3', style: { margin: '14px 0 6px' } }, 'Paid each year'), yearBars(m.rows));
  };
  el.append(h('div', { class: 'ctrls' },
    slider(`${w.id}-${size}-P`, 'Principal', st, 'P', { min: 50000, max: 1000000, step: 5000, fmt: v => fmtUsd(v) }, draw),
    slider(`${w.id}-${size}-r`, 'Rate', st, 'rate', { min: .5, max: 10, step: .05, fmt: v => v.toFixed(2) + '%' }, draw),
    segCtl('Years', st, 'years', [10, 15, 20, 30], draw)), out);
  draw();
};
function yearBars(rows) {
  const mx = Math.max(...rows.map(r => r.pi + r.ii));
  return h('div', null, h('div', { class: 'legend', style: { marginBottom: '6px' } }, h('span', null, h('i', { style: { background: 'var(--ink)' } }), 'principal'), h('span', null, h('i', { style: { background: 'var(--faint)' } }), 'interest')),
    h('div', { class: 'bars' }, rows.map(r => h('div', { class: 'brw' }, h('span', null, 'Year ' + r.y), h('span', { class: 'tr' }, h('span', { class: 'a', style: { width: r.pi / mx * 100 + '%' } }), h('span', { class: 'b', style: { width: r.ii / mx * 100 + '%' } })), h('span', { class: 'v' }, fmtUsd(r.bal))))));
}
WIDGETS.table = (el, w) => {
  const p = w.props, st = w.state; st.sort ||= p.sort || p.cols[0].k; st.dir ||= -1;
  const t = h('table', { class: 'rt' }), wrap = h('div', { class: 'tw' }, t);
  const draw = () => {
    const rows = [...p.rows].sort((a, b) => (a[st.sort] > b[st.sort] ? 1 : a[st.sort] < b[st.sort] ? -1 : 0) * st.dir);
    t.innerHTML = '';
    t.append(h('thead', null, h('tr', null, p.cols.map(c => h('th', { class: 'sortable', onclick: () => { st.dir = st.sort === c.k ? -st.dir : -1; st.sort = c.k; draw(); } }, c.l + (st.sort === c.k ? (st.dir > 0 ? ' ↑' : ' ↓') : ''))))),
      h('tbody', null, rows.map(r => h('tr', null, p.cols.map(c => h('td', { style: c.n ? { textAlign: 'right' } : null }, c.f ? c.f(r[c.k], r) : r[c.k]))))));
  };
  draw(); el.append(wrap);
};
WIDGETS.pricing = (el, w, size) => {
  const st = w.state; Object.assign(st, { plan: 'Pro', seats: 25, ...st });
  const out = h('div');
  const draw = () => {
    const plans = w.props.plans || { Free: 0, Pro: 20, Team: 30 };
    if (!(st.plan in plans)) st.plan = Object.keys(plans)[0];
    const list = plans[st.plan] * st.seats, disc = st.seats >= 100 ? .2 : st.seats >= 50 ? .1 : 0, tot = list * (1 - disc);
    out.textContent = '';
    out.append(statsEl([{ l: 'Monthly total', n: fmtUsd(tot), d: disc ? `after a ${disc * 100}% volume discount` : 'no volume discount under 50 seats' }, { l: 'Per seat', n: fmtUsd(st.seats ? tot / st.seats : 0, 2) }], size === 'tile'));
    out.append(h('p', { class: 'h3', style: { margin: '12px 0 4px' } }, 'how the total is computed'),
      h('table', { class: 'rt' }, h('thead', null, h('tr', null, h('th', null, 'node'), h('th', null, 'depends on'), h('th', { style: { textAlign: 'right' } }, 'value'))),
        h('tbody', null, [['plan', 'input', st.plan], ['seats', 'input', st.seats], ['list', 'plan, seats', fmtUsd(list)], ['discount', 'seats', disc * 100 + '%'], ['total', 'list, discount', fmtUsd(tot)]].map(([n, d, v]) =>
          h('tr', null, h('td', null, h('code', null, n)), h('td', { class: 'dim' }, d), h('td', { style: { textAlign: 'right', fontWeight: n === 'total' ? 700 : 400 } }, v))))));
  };
  el.append(h('div', { class: 'ctrls' }, segCtl('Plan', st, 'plan', Object.keys(w.props.plans || { Free: 0, Pro: 20, Team: 30 }), draw), slider(`${w.id}-${size}-s`, 'Seats', st, 'seats', { min: 1, max: 500, fmt: v => String(v) }, draw)), out);
  draw();
};
WIDGETS.meter = (el, w) => {
  const st = w.state; st.target ??= 60; const sc = w.props.scores;
  const out = h('div', { class: 'bars', style: { marginTop: '10px' } });
  const draw = () => {
    out.textContent = '';
    for (const [k, v] of Object.entries(sc)) out.append(h('div', { class: 'brw' }, h('span', null, k), h('span', { class: 'tr', style: { position: 'relative' } }, h('span', { class: v >= st.target ? 'a' : 'hot', style: { width: v + '%' } }), h('span', { style: { position: 'absolute', left: st.target + '%', top: '-3px', bottom: '-3px', width: '1px', background: 'var(--ink)' } })), h('span', { class: 'v' }, v + (v >= st.target ? ' · on target' : ' · below'))));
  };
  el.append(h('div', { class: 'ctrls' }, slider(`${w.id}-t`, 'Target', st, 'target', { min: 0, max: 100, fmt: v => String(v) }, draw)), out);
  draw();
};

export {WIDGETS, fmtMs};
