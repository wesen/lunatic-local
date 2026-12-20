/* ---------- viewer: a Relay export, read-only (SLOP3-047) ----------
 * An exported HTML file carries core, ui, chat, views and images, then
 * standins.js and this file instead of export, store, agent, tools, sharing
 * and boot. This file stands in for export.js, reads the embedded JSON (the
 * database's document shapes) into DATA, and shows the exported tile.
 * Relay itself never runs it: export.js fetches it as text. */
DATA = JSON.parse(document.getElementById('relay-data').textContent);
AG.reason = 'This is an exported copy: it does not talk to a model.';
AG.limits.models = DATA.models || [];

/* ----- stand-ins for export.js (test/viewer.test.js keeps the list complete) ----- */
let EXPORTING = false;
const EXPORTS = {};
function exportMenuFor() {}
function tabMenu(t, tile) {
  const items = [];
  if (tile && !tile.virtual && tile.tabs.length > 1) items.push({ label: 'Move to a new tile on the right', on: () => placeTab(t.key, tile, 'r') }, { label: 'Move to a new tile below', on: () => placeTab(t.key, tile, 'b') });
  items.push({ label: 'Close', on: () => closeTab(t.key) });
  return items;
}

// Delivery order and verification order have different units. Use explicit
// zero-based indices, so dropped observations cannot shift later rows.
function deliveryTable(invocation) {
  const ids = new Map(), rounds = [];
  for (const e of invocation.events) {
    const v = e.value;
    if (e.hook === 'delivery_id' && Number.isInteger(v.index) && Number.isInteger(v.token_id))
      ids.set(v.index, v.token_id);
    if (e.hook === 'round_end' && Number.isInteger(v.first) && Number.isInteger(v.callbacks)) rounds.push(v);
  }
  if (!ids.size) return null;
  const total = invocation.complete?.usage.completion_tokens;
  const details = h('details', { class: 'deliveries' }, h('summary', null,
    'Delivered token IDs · ' + ids.size + (total == null ? '' : ' of ' + total) + ' recorded'));
  details.addEventListener('toggle', () => {
    if (!details.open || details.querySelector('table')) return;
    const table = h('table', { class: 'rt' }, h('thead', null, h('tr', null,
      ['Position', 'Output index', 'Width', 'Matched', 'Token IDs'].map(l => h('th', null, l)))));
    const body = h('tbody');
    table.append(body);
    let k = 0, prev, row;
    for (const [index, id] of ids) {
      while (k < rounds.length && index >= rounds[k].first + rounds[k].callbacks) k++;
      const r = rounds[k]?.first <= index ? rounds[k] : null;
      if (!row || r !== row.round || prev + 1 !== index) {
        const range = h('td', null, index), values = h('td', null, h('code', null, id));
        row = { start: index, round: r, range, values };
        body.append(h('tr', null, h('td', null, r?.position ?? (index === 0 ? 'First' : '—')),
          range, h('td', null, r?.width ?? '—'), h('td', null, r?.matched ?? '—'), values));
      } else {
        row.range.textContent = row.start + '–' + index;
        row.values.firstChild.append(' ', String(id));
      }
      prev = index;
    }
    details.append(h('p', { class: 'dim' }, 'Zero-based output indices. A dash indicates no recorded verification round.'), table);
  });
  return details;
}
function chatTurnView(turn) {
  const section = h('section', { class: 'export-turn' }, h('h2', null, 'Chat turn'),
    h('div', { class: 'msg user' }, h('div', { class: 'who' }, 'You'), h('div', { class: 'ut' }, turn.prompt)));
  const reply = h('div', { class: 'msg agent' }, h('div', { class: 'who' }, 'Relay'));
  section.append(reply);
  if (!turn.parts.length) reply.append(h('div', { class: 'dim' }, 'No saved response parts for this call.'));
  for (const p of turn.parts) {
    if (p.t === 'text') reply.append(mdEl(p.md, false));
    else if (p.t === 'tool') reply.append(h('details', null, h('summary', null, p.name, ' · ', p.state),
      h('pre', { class: 'src', html: hl(p.input || '', p.lang || 'text') })));
  }
  return section;
}

// Standalone instrumentation uses the same chart, table and YAML renderers
// as the live dock. Expand raw events on demand for long traces.
if (DATA.metrics) {
  VIEWNAME.metrics = 'Metrics';
  GLYPH.metrics = '∿';
  VIEWS.metrics = () => {
    const { mode, scope, invocations, losses, status, settings } = DATA.metrics;
    const body = h('div', { class: 'app metrics-report' },
      h('h1', null, 'Inference metrics'),
      h('div', { class: 'lede' }, mode, ' · ', scope,
        invocations ? ' · ' + status + ' · ' + invocations.reduce((n, i) => n + i.events.length, 0) + ' events' : ' · selected panels'));
    if (losses?.length) body.append(h('div', { class: 'error' }, losses.join(' · ')));
    if (DATA.metrics.turn) body.append(chatTurnView(DATA.metrics.turn));
    for (const w of S.objs.values()) {
      const section = h('section', null, h('h2', null, w.title,
        w.props.rows ? h('small', null, ' · ' + w.props.rows.length + (w.props.rows.length === 1 ? ' row' : ' rows')) : null));
      body.append(section);
      WIDGETS[w.kind](section, w, 'tile');
    }
    function record(name, data, events = false) {
      const d = h('details', null, h('summary', null, name));
      d.addEventListener('toggle', () => {
        if (!d.open || d.querySelector('pre')) return;
        d.append(events
          ? h('pre', null, data.map(e => JSON.stringify(e)).join('\n'))
          : h('pre', { class: 'yaml', html: hl(RelayCore.toYAML(data), 'yaml') }));
      });
      return d;
    }
    if (invocations) {
      body.append(h('h2', null, 'Calls and results'), record('Generation settings', settings));
      for (const i of invocations) {
        body.append(h('section', null, h('h3', null, 'Call ' + i.id),
          deliveryTable(i),
          record('Mode & programs', i.start),
          i.results.map(r => record(r.program + ' @' + r.revision, r)),
          i.complete ? record('Usage & GPU execution', i.complete) : h('p', null, 'No completion at export time.'),
          record('Program events · ' + i.events.length, i.events, true)));
      }
    }
    return { el: h('div', { class: 'view local' }, h('div', { class: 'sc prev' }, body)) };
  };
}

/* ----- boot ----- */
function viewerBoot() {
  restoreBundle(DATA);
  initHeader();
  S.sidebar = false; $('#sb').classList.add('off'); renderSidebar();
  on('objs', renderSidebarList); on('focus', renderSidebarList);
  viewerKeys();
  const root = DATA.root || {};
  if (!root.view || (root.ref && !S.objs.has(root.ref)) || !openTab(root.view, root.ref || null)) { S.tree = null; renderDock(); }
  renderSidebarList(); updateStatus();
  window.__relay = { S, AG, ST, DATA, ready: true, viewer: true };   // for the browser tests
}
viewerBoot();
