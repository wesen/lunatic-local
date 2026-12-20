// Adapted from slop-computer/apps/relay at 7d1ce04c. See README for source boundaries.
  function partialJsonString(raw, field) {
    if (typeof raw !== 'string') return null;
    const re = new RegExp('"' + field.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '"\\s*:\\s*"', 'g');
    let m, at = -1, depth = 0;
    // only a top-level key: track brace depth up to each match
    while ((m = re.exec(raw))) {
      depth = depthAt(raw, m.index);
      if (depth === 1) { at = m.index + m[0].length; break; }
    }
    if (at < 0) return null;
    let out = '';
    for (let i = at; i < raw.length; i++) {
      const ch = raw[i];
      if (ch === '"') return out;
      if (ch !== '\\') { out += ch; continue; }
      const nx = raw[i + 1];
      if (nx === undefined) return out;
      const map = { n: '\n', t: '\t', r: '\r', b: '\b', f: '\f', '"': '"', '\\': '\\', '/': '/' };
      if (nx === 'u') {
        const hex = raw.slice(i + 2, i + 6);
        if (hex.length < 4) return out;
        out += String.fromCharCode(parseInt(hex, 16)); i += 5; continue;
      }
      out += map[nx] ?? nx; i++;
    }
    return out;
  }
  function depthAt(s, end) {
    let d = 0, inStr = false;
    for (let i = 0; i < end; i++) {
      const c = s[i];
      if (inStr) { if (c === '\\') i++; else if (c === '"') inStr = false; continue; }
      if (c === '"') inStr = true; else if (c === '{' || c === '[') d++; else if (c === '}' || c === ']') d--;
    }
    return d;
  }

  /* ---------- line diff (counts for tool results) ---------- */
  function diffCounts(a, b) {
    const A = String(a).split('\n'), B = String(b).split('\n');
    if (A.length * B.length > 4e6) return { adds: B.length, dels: A.length };
    const n = A.length, m = B.length, dp = Array.from({ length: n + 1 }, () => new Int32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    const same = dp[0][0];
    return { adds: m - same, dels: n - same };
  }

  /* ---------- widgets ---------- */
  const WIDGET_KINDS = ['chart', 'stats', 'table', 'meter', 'calc', 'pricing'];
  const bad = msg => { const e = new Error(msg); e.forModel = true; return e; };
  const num = (v, name) => { const n = typeof v === 'string' ? Number(v.replace(/[$,%\s]/g, '')) : v; if (typeof n !== 'number' || !isFinite(n)) throw bad(name + ' must be a number; got ' + JSON.stringify(v)); return n; };
  const str = (v, name, max = 200) => { if (v === undefined || v === null) throw bad(name + ' is required'); return String(v).slice(0, max); };
  // Each normalizer takes the model's props (the schema's names) and returns
  // {props, state, summary}: props in the renderer's shape (views.js WIDGETS).
  const WIDGET_NORMALIZERS = {
    chart(p) {
      const rows = p.rows;
      if (!Array.isArray(rows) || !rows.length || typeof rows[0] !== 'object') throw bad('props.rows must be a non-empty array of objects, one per x value; got ' + (Array.isArray(rows) ? rows.length + ' rows' : typeof rows));
      if (rows.length > 500) throw bad('props.rows has ' + rows.length + ' rows; at most 500');
      const x = str(p.x, 'props.x');
      if (!(x in rows[0])) throw bad('props.x is "' + x + '" but the rows have no such field; fields: ' + Object.keys(rows[0]).join(', '));
      let ys = Array.isArray(p.ys) ? p.ys.map(String) : p.ys ? [String(p.ys)] : Object.keys(rows[0]).filter(k => k !== x && typeof rows[0][k] === 'number');
      if (!ys.length || ys.length > 6) throw bad('props.ys must name 1 to 6 numeric fields of the rows');
      const clean = rows.map((r, i) => { const o = { [x]: r[x] }; for (const k of ys) o[k] = num(r[k], 'rows[' + i + '].' + k); return o; });
      const labels = Array.isArray(p.labels) && p.labels.length === ys.length ? p.labels.map(String) : ys;
      const format = ['usd', 'number', 'percent'].includes(p.format) ? p.format : 'number';
      return { props: { rows: clean, x, ys, labels, format }, state: {}, summary: rows.length + ' rows, ' + ys.length + ' series (' + ys.join(', ') + ')' };
    },
    stats(p) {
      const items = p.items;
      if (!Array.isArray(items) || !items.length || items.length > 8) throw bad('props.items must be an array of 1 to 8 {label, value, detail?}');
      const out = items.map((it, i) => ({ l: str(it.label ?? it.l, 'items[' + i + '].label', 60), n: str(it.value ?? it.n, 'items[' + i + '].value', 40), d: it.detail ?? it.d ? String(it.detail ?? it.d).slice(0, 120) : null }));
      return { props: { items: out }, state: {}, summary: out.map(o => o.l + ' ' + o.n).join(', ') };
    },
    table(p) {
      const rows = p.rows;
      let cols = p.columns ?? p.cols;
      if (!Array.isArray(rows) || !rows.length) throw bad('props.rows must be a non-empty array (objects keyed by column, or arrays in column order)');
      if (rows.length > 1000) throw bad('props.rows has ' + rows.length + ' rows; at most 1000');
      if (!Array.isArray(cols) || !cols.length) cols = Array.isArray(rows[0]) ? rows[0].map((_, i) => 'col' + (i + 1)) : Object.keys(rows[0]);
      const cs = cols.map((c, i) => typeof c === 'string' ? { k: 'c' + i, l: c } : { k: 'c' + i, l: str(c.label ?? c.key ?? c.name, 'columns[' + i + '].label', 60), key: c.key });
      const keys = cols.map(c => typeof c === 'string' ? c : (c.key ?? c.label ?? c.name));
      const out = rows.map(r => { const o = {}; cs.forEach((c, i) => { const v = Array.isArray(r) ? r[i] : r[keys[i]]; o[c.k] = v; }); return o; });
      cs.forEach(c => { c.n = out.every(o => typeof o[c.k] === 'number'); delete c.key; });
      return { props: { cols: cs, rows: out }, state: {}, summary: out.length + ' rows × ' + cs.length + ' columns' };
    },
    meter(p) {
      let sc = p.scores;
      if (Array.isArray(sc)) sc = Object.fromEntries(sc.map(s => [s.label ?? s.name, s.value ?? s.score]));
      if (!sc || typeof sc !== 'object' || !Object.keys(sc).length) throw bad('props.scores must be an object {name: 0..100} or [{label, value}]');
      const out = {};
      for (const [k, v] of Object.entries(sc).slice(0, 20)) out[String(k).slice(0, 60)] = Math.max(0, Math.min(100, num(v, 'scores.' + k)));
      const target = p.target === undefined ? 60 : Math.max(0, Math.min(100, num(p.target, 'props.target')));
      return { props: { scores: out }, state: { target }, summary: Object.keys(out).length + ' scores, target ' + target };
    },
    calc(p) {
      const P = p.principal === undefined ? 400000 : num(p.principal, 'props.principal');
      const rate = p.rate === undefined ? 6.25 : num(p.rate, 'props.rate');
      const years = p.years === undefined ? 30 : num(p.years, 'props.years');
      return { props: {}, state: { P, rate, years: [10, 15, 20, 30].includes(years) ? years : 30 }, summary: 'mortgage calculator, principal ' + P + ', rate ' + rate + '%, ' + years + ' years' };
    },
    pricing(p) {
      let plans = p.plans;
      if (Array.isArray(plans)) plans = Object.fromEntries(plans.map(x => [x.name ?? x.label, x.perSeat ?? x.price]));
      if (!plans || typeof plans !== 'object' || !Object.keys(plans).length) plans = { Free: 0, Pro: 20, Team: 30 };
      const out = {};
      for (const [k, v] of Object.entries(plans).slice(0, 5)) out[String(k).slice(0, 30)] = num(v, 'plans.' + k);
      const names = Object.keys(out);
      const seats = p.seats === undefined ? 25 : Math.max(1, Math.min(500, Math.round(num(p.seats, 'props.seats'))));
      return { props: { plans: out }, state: { plan: names[Math.min(1, names.length - 1)], seats }, summary: names.length + ' plans (' + names.join(', ') + '), ' + seats + ' seats' };
    },
  };
  function normalizeWidget(kind, props) {
    if (!WIDGET_KINDS.includes(kind)) throw bad('kind must be one of ' + WIDGET_KINDS.join(', ') + '; got ' + JSON.stringify(kind));
    return WIDGET_NORMALIZERS[kind](props && typeof props === 'object' ? props : {});
  }

  const obj = (properties, required) => ({ type: 'object', properties, required: required || [] });
  const S_ = (description, extra) => Object.assign({ type: 'string', description }, extra || {});
  const TOOL_SPECS = [
    { name: 'show_widget', writes: false,
      description: 'Show an interactive widget inline in the chat. Prefer this over a Markdown table of numbers. kinds and their props: chart {rows: [{<x>: label, <series>: number,…}], x: field name of the x axis, ys: [numeric field names, 1-6], labels?: [legend names], format?: "usd"|"number"|"percent"}; stats {items: [{label, value, detail?}], 1-8}; table {columns: [names or {key, label}], rows: [objects keyed by column, or arrays]}; meter {scores: {name: 0-100}, target?: 0-100}; calc {principal?, rate? (percent), years? (10|15|20|30)}: a mortgage calculator; pricing {plans: {name: price per seat per month}, seats?}. Returns a short confirmation.',
      inputSchema: obj({ kind: S_('chart, stats, table, meter, calc or pricing', { enum: WIDGET_KINDS }), title: S_('a short title'), props: { type: 'object', description: 'the widget\'s data; see the description for each kind' } }, ['kind', 'title', 'props']) },
  ];
  const TOOL_BY_NAME = {edit_file:{writes:true},create_file:{writes:true},run_command:{writes:true}};
  const TOOL_RANK = { input: 0, pending: 1, ask: 2, run: 3, ok: 4, err: 4, declined: 4, stopped: 4, blocked: 4 };
  const APPEND = new Set(['CHAT_STREAM_PATCH_MODE_APPEND', 'CHAT_STREAM_PATCH_MODE_UNSPECIFIED', '', undefined, null]);
  const STREAMED_FIELD = {};
  const evNum = v => (typeof v === 'number' ? v : typeof v === 'string' && v !== '' ? Number(v) : 0);
  const shortJSON = (v, n = 90) => { let s; try { s = typeof v === 'string' ? v : JSON.stringify(v); } catch { s = String(v); } s = String(s).replace(/\s+/g, ' '); return s.length > n ? s.slice(0, n) + '…' : s; };

  class RunReducer {
    constructor(parts, hooks) {
      this.parts = parts;
      this.hooks = hooks;
      this.runId = '';
      this.segs = new Map();   // segment messageId -> part
      this.tools = new Map();  // toolCallId -> part
      this.usage = { input: 0, output: 0, cached: 0, rounds: 0 };
      this.model = '';
      this.status = 'running';
      this.error = null;
      this.truncated = false;
    }
    now() { return this.hooks.now ? this.hooks.now() : Date.now(); }
    // Does this event name another run? (design 7.2, "Belonging")
    foreign(p) {
      if (!this.runId) return false;
      const id = typeof p.messageId === 'string' ? p.messageId : '';
      // chat-msg-<run>, chat-msg-<run>-user, chat-msg-<run>:text:…, chat-msg-<run>:thinking:…
      if (/^chat-msg-/.test(id)) {
        const run = id.split(':')[0].replace(/-user$/, '');
        if (run !== this.runId) return true;
      }
      if (p.parentMessageId && p.parentMessageId !== this.runId) return true;
      return false;
    }
    apply(ev) {
      if (!ev || !ev.name) return false;
      const p = ev.payload || {};
      if (ev.name === 'ChatRunStarted' && !this.runId) this.runId = p.messageId || '';
      else if (this.foreign(p)) return false;
      const L = (type, cat, sum) => this.hooks.log(type, p, cat, sum);
      switch (ev.name) {
        case 'ChatUserMessageAccepted': L('message_accepted', 'meta', 'the server accepted the message'); return true;
        case 'ChatRunStarted': this.model = p.model || ''; L('message_start', 'meta', (p.model || 'model') + ' · run started'); return true;
        case 'ChatReasoningSegmentStarted': case 'ChatReasoningPatch': case 'ChatReasoningSegmentFinished':
          return this.segment('think', ev.name, p);
        case 'ChatTextSegmentStarted': case 'ChatTextPatch': case 'ChatTextSegmentFinished':
          return this.segment('text', ev.name, p);
        case 'ChatToolCallStarted': { const t = this.tool(p.toolCallId, p.toolName); L('tool_use_start', 'tool', 'tool_use · ' + (p.toolName || t?.name || '')); return !!t; }
        case 'ChatToolArgumentsPatch': return this.args(p.toolCallId, p.arguments, p.mode);
        case 'ChatToolCallRequested': { const t = this.tool(p.toolCallId, p.toolName); if (t && p.input !== undefined && !t.raw) this.setInput(t, p.input); this.advance(t, 'pending'); L('tool_use_ready', 'tool', 'tool_use ready · ' + (t?.name || '')); return true; }
        case 'ChatFrontendToolCallRequested': { const t = this.tool(p.toolCallId, p.toolName); if (t && p.input !== undefined) this.setInput(t, p.input); this.advance(t, 'pending'); L('tool_execution', 'tool', 'the page runs ' + (t?.name || '')); return true; }
        case 'ChatFrontendToolResultReceived': { const t = this.tools.get(p.toolCallId); L('tool_result', p.status === 'error' ? 'error' : 'tool', (p.status || 'success') + ' · ' + shortJSON(p.result ?? p.error, 60)); if (t && t.state === 'run') { t.state = p.status === 'error' ? 'err' : 'ok'; this.hooks.bump(t); } return true; }
        case 'ChatProviderCallFinished': {
          const u = p.usage || {};
          this.usage.input += evNum(u.inputTokens); this.usage.output += evNum(u.outputTokens); this.usage.cached += evNum(u.cachedTokens) + evNum(u.cacheReadInputTokens); this.usage.rounds++;
          L('provider_call', 'meta', 'round ' + this.usage.rounds + ' · ' + evNum(u.inputTokens) + ' in · ' + evNum(u.outputTokens) + ' out' + (p.durationMs ? ' · ' + evNum(p.durationMs) + ' ms' : '') + (p.finishClass ? ' · ' + p.finishClass : ''));
          return true;
        }
        case 'ChatRunFinished': this.truncated = !!p.truncated; return this.end('done', 'end_turn' + (p.truncated ? ' · truncated' : ''));
        case 'ChatRunStopped': return this.end('stopped', 'stopped');
        case 'ChatRunFailed': this.error = { code: p.code || 'upstream_error', message: p.error || 'the run failed' }; return this.end('error', 'error · ' + (p.code || '') + ' ' + (p.error || ''));
        default: L(ev.name, 'meta', ''); return false;
      }
    }
    segment(kind, name, p) {
      const id = p.messageId || kind + ':' + this.parts.length;
      let part = this.segs.get(id);
      const finished = /SegmentFinished$/.test(name);
      if (!part) {
        if (finished && !(p.content || p.text)) return false;
        part = kind === 'think' ? { t: 'think', text: '', t0: this.now(), done: false } : { t: 'text', md: '', live: true };
        this.segs.set(id, part); this.parts.push(part); this.hooks.newPart(part);
        this.hooks.log('content_block_start', p, kind === 'think' ? 'thinking' : 'text', kind === 'think' ? 'thinking' : 'text');
      }
      const field = kind === 'think' ? 'text' : 'md';
      if (/Patch$/.test(name)) {
        const t = typeof p.text === 'string' ? p.text : '';
        part[field] = APPEND.has(p.mode) ? part[field] + t : t;
        this.hooks.log('content_block_delta', p, kind === 'think' ? 'thinking' : 'text', JSON.stringify(shortJSON(t, 70)));
      } else if (finished) {
        const final = typeof p.content === 'string' && p.content ? p.content : typeof p.text === 'string' && p.text ? p.text : null;
        if (final !== null) part[field] = final;
        if (kind === 'think') { part.done = true; part.t1 = this.now(); } else part.live = false;
        this.hooks.log('content_block_stop', p, kind === 'think' ? 'thinking' : 'text', kind === 'think' ? 'thinking · ' + (((part.t1 || this.now()) - part.t0) / 1000).toFixed(1) + ' s' : 'text · ' + part.md.length + ' chars');
      }
      this.hooks.bump(part);
      return true;
    }
    // The card for a tool call; created on the first event or execute that names it.
    tool(callId, name) {
      if (!callId) return null;
      let t = this.tools.get(callId);
      if (!t) {
        // a text segment that was streaming is complete once a tool call starts
        for (const s of this.segs.values()) if (s.t === 'text' && s.live) { s.live = false; this.hooks.bump(s); }
        t = { t: 'tool', callId, name: name || '', input: '', raw: '', lang: 'json', state: 'input', output: null, writes: !!(TOOL_BY_NAME[name] && TOOL_BY_NAME[name].writes), t0: this.now() };
        this.tools.set(callId, t); this.parts.push(t); this.hooks.newPart(t);
      } else if (name && !t.name) { t.name = name; t.writes = !!(TOOL_BY_NAME[name] && TOOL_BY_NAME[name].writes); }
      this.hooks.bump(t);
      return t;
    }
    args(callId, delta, mode) {
      const t = this.tool(callId);
      if (!t) return false;
      t.raw = APPEND.has(mode) ? t.raw + (delta || '') : (delta || '');
      const f = STREAMED_FIELD[t.name];
      const s = f ? partialJsonString(t.raw, f) : null;
      t.streamed = s;
      t.input = s !== null ? s : t.raw;
      t.lang = s !== null ? (f === 'markdown' ? 'md' : f === 'code' && t.name === 'run_js' ? 'js' : 'html') : 'json';
      if (this.hooks.onArgs) this.hooks.onArgs(t);
      this.hooks.bump(t);
      return true;
    }
    setInput(t, input) {
      if (!t) return;
      t.args = input;
      const f = STREAMED_FIELD[t.name];
      if (f && input && typeof input[f] === 'string') { t.input = input[f]; t.lang = f === 'markdown' ? 'md' : t.name === 'run_js' ? 'js' : 'html'; }
      else { t.input = shortInput(input); t.lang = 'json'; }
      this.hooks.bump(t);
    }
    // Tool states only move forward (design 7.2, "Two writers, one card").
    advance(t, state) {
      if (!t) return false;
      if ((TOOL_RANK[state] ?? 0) <= (TOOL_RANK[t.state] ?? 0)) return false;
      t.state = state; if (state === 'run') t.tr = this.now();
      this.hooks.bump(t);
      return true;
    }
    end(status, sum) {
      this.status = status;
      this.hooks.log('message_delta', { usage: this.usage, status }, status === 'error' ? 'error' : 'meta', sum + ' · ' + this.usage.output + ' tokens out');
      this.closeLive(status);
      this.hooks.log('message_stop', {}, 'meta', '');
      return true;
    }
    // Close every part that is still live (end of run, stop, failure).
    closeLive(status) {
      for (const p of this.parts) {
        if (p.t === 'think' && !p.done) { p.done = true; p.t1 = this.now(); this.hooks.bump(p); }
        if (p.t === 'text' && p.live) { p.live = false; this.hooks.bump(p); }
        if (p.t === 'tool' && TOOL_RANK[p.state] < 4) { p.state = status === 'done' ? 'ok' : 'stopped'; this.hooks.bump(p); }
      }
    }
  }
  function shortInput(input) {
    if (input === undefined || input === null) return '';
    if (typeof input === 'string') return input;
    try { return JSON.stringify(input, null, 1).replace(/\n\s*/g, ' ').slice(0, 4000); } catch { return String(input); }
  }
const curParts = m => m.branches[m.bi];
function partsText(m) { return curParts(m).filter(p => p.t === 'text').map(p => p.md).join('\n\n'); }
function diffLines(a, b) {
  const A = a.split('\n'), B = b.split('\n'), n = A.length, m = B.length;
  if (n*m>4e6) return [["-",a],["+",b]];
  const dp = Array.from({ length: n + 1 }, () => new Int32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out = []; let i = 0, j = 0;
  while (i < n && j < m) { if (A[i] === B[j]) { out.push([' ', A[i]]); i++; j++; } else if (dp[i + 1][j] >= dp[i][j + 1]) out.push(['-', A[i++]]); else out.push(['+', B[j++]]); }
  while (i < n) out.push(['-', A[i++]]); while (j < m) out.push(['+', B[j++]]);
  return out;
}
export {RunReducer, TOOL_RANK, normalizeWidget, TOOL_SPECS, diffLines, diffCounts, curParts, partsText};
