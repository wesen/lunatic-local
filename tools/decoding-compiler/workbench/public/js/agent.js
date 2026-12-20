// Relay's run and chat lifecycle. The inference stream and tools are coordinated locally.
// Streams per connection: over HTTP/2 or 3 many streams share one connection; over
// HTTP/1.1 each open session holds one of the six connections the browser
// allows per host, and a run whose requests find none free hangs. So on HTTP/1.1
// run fewer chats at once and keep no idle sessions (see trimSessions).
function connectionBudget() {
  const proto = performance.getEntriesByType('navigation')[0]?.nextHopProtocol || '';
  const multiplexed = /^h[23]/.test(proto);
  return { proto, runs: multiplexed ? 6 : 2, kids: multiplexed ? 2 : 1, idle: multiplexed ? 2 : 0 };
}
// A slot for a top-level run; subagents run inside their parent's slot.
const slotWaiters = [];
function runningTop() { return [...AG.runs.values()].filter(r => !r.c.parent && r.slot).length; }
function acquireSlot(run) {
  if (run.c.parent || runningTop() < AG.budget.runs) { run.slot = true; return Promise.resolve(true); }
  return new Promise(res => {
    const w = { run, res };
    slotWaiters.push(w);
    run.ctl.signal.addEventListener('abort', () => { const i = slotWaiters.indexOf(w); if (i >= 0) slotWaiters.splice(i, 1); res(false); }, { once: true });
  });
}
function releaseSlot(run) {
  if (!run.slot) return;
  run.slot = false;
  while (slotWaiters.length && runningTop() < AG.budget.runs) { const w = slotWaiters.shift(); w.run.slot = true; w.res(true); }
}
const AG={available:true,runs:new Map(),budget:connectionBudget()};
const RC=RelayCore, STARTERS=RC.STARTERS;
const seesImages=()=>false;
function logEv(c, m, type, data, cat = 'meta', sum = '') {
  c.events.push({ t: (now() - c.t0) / 1000, type, cat, msg: m?.id, data, sum });
  if (c.events.length > 3000) {
    const dropped = c.events.length - 3000;
    c.events.splice(0, dropped);
    c.eventOffset = (c.eventOffset || 0) + dropped;
  }
  touch(c.id);
}
class Run {
  constructor(c, m) {
    this.c = c; this.m = m; this.ctl = new AbortController(); this.t0 = now();
    this.parts = m.branches[m.bi];
    this.after = new Map(); // callId -> number of parts already inserted after its card
    this.waits = new Set(); // pending approvals/forms: resolve(false) on stop
    this.reducer = new RC.RunReducer(this.parts, {
      newPart: p => { p._c = c.id; p.v = 1; p.id ||= uid('p'); touch(c.id); },
      bump: p => { p._c = c.id; bump(p); ST.saveMsgSoon(c, m); },
      log: (type, data, cat, sum) => logEv(c, m, type, data, cat, sum),
      now,
    });
  }
  onEvent(ev) {
    if (this.done) return;
    this.reducer.apply(ev);
  }
  card(callId, spec, input) {
    const t = this.reducer.tool(callId, spec.name);
    if (t && input && t.args === undefined) this.reducer.setInput(t, input);
    if (spec.name === 'run_js' && input?.label) t.label = String(input.label).slice(0, 80);
    return t;
  }
  // Put an object part right after the card of the tool call that made it.
  insertAfter(callId, part) {
    const card = this.reducer.tools.get(callId);
    let i = card ? this.parts.indexOf(card) : -1;
    if (i < 0) i = this.parts.length - 1;
    const n = this.after.get(callId) || 0;
    this.parts.splice(i + 1 + n, 0, part);
    this.after.set(callId, n + 1);
    part._c = this.c.id; part.v = 1; part.id ||= uid('p');
    touch(this.c.id); ST.saveMsgSoon(this.c, this.m);
    return part;
  }
  // Wait for the person: resolves with what the button gives, or with `none` on stop.
  waitFor(p, signal, none = false) {
    return new Promise(res => {
      const done = v => { this.waits.delete(fin); p._resolve = null; signal?.removeEventListener('abort', ab); res(v); };
      const fin = () => done(none);
      const ab = () => done(none);
      p._resolve = v => done(v);
      this.waits.add(fin);
      signal?.addEventListener('abort', ab, { once: true });
      bump(p);
    });
  }
  stop() {
    this.ctl.abort();
    for (const f of [...this.waits]) f();
  }
}

/* ----- sending ----- */
function sendUser(c, text, starterId, att) {
  if (c.run) { c.queue.push({ text, starterId, att: att ?? c.attach.splice(0) }); touch(c.id); toast('Queued: it is sent when this reply ends'); return; }
  const st = starterId ? RC.STARTERS.find(s => s.id === starterId) : null;
  if (st?.mode) c.mode = st.mode;
  let ids = att ?? c.attach.splice(0);
  if (st?.attach && !ids.length) { const im = sampleImage(st.attach, c.id); ST.uploadImage(im); ST.saveObj(im); ids = [im.id]; }
  if (!text && !ids.length) return;
  if (!AG.available) { toast(AG.reason || 'The model is not available', true); c.attach.push(...ids); touch(c.id); return; }
  const parts = [];
  if (ids.length) parts.push({ t: 'images', ids, v: 1 });
  if (text) parts.push({ t: 'text', md: text, v: 1 });
  const um = { id: uid('m'), n: c.msgs.length, role: 'user', branches: [parts], bi: 0, status: 'done', created: Date.now() };
  c.msgs.push(um);
  if (c.auto) { c.title = (text || S.objs.get(ids[0])?.title || 'Image').replace(/^\//, '').replace(/\s+/g, ' ').slice(0, 48); c.auto = false; emit('objs'); }
  ST.saveMsg(c, um); ST.saveChat(c);
  touch(c.id);
  startRun(c, { prompt: text, images: ids });
}
function runStarter(c, id) {
  const s = RC.STARTERS.find(x => x.id === id); if (!s) return;
  if (c.auto) { c.title = s.title; c.auto = false; emit('objs'); }
  sendUser(c, s.prompt, id);
}
function runStarterSomewhere(id) {
  const t = S.tabs.get(focusTile()?.active);
  let c = t?.view === 'chat' ? S.objs.get(t.ref) : null;
  if (!c || c.run || c.msgs.length) { c = newChat(); }
  runStarter(c, id);
}
// Choice and Retry buttons are disabled while the chat runs; a part is redrawn
// only when its version changes, so bump them whenever a run starts or ends.
function refreshChoices(c) {
  for (const m of c.msgs) for (const b of m.branches) for (const p of b) if ((p.t === 'choices' && p.picked == null) || (p.t === 'fail' && p.retry)) bump(p);
}
async function startRun(c, o) {
  let m = o.msg;
  const images = (o.images || []).map(id => S.objs.get(id)).filter(Boolean);
  if (!m) {
    m = { id: uid('m'), n: c.msgs.length, role: 'agent', branches: [[]], bi: 0, status: 'streaming', prompt: o.prompt || '', images: images.map(i => i.id), model: c.model, agent: c.parent ? 'Subagent' : null, created: Date.now() };
    c.msgs.push(m);
  } else { m.status = 'streaming'; m.model = c.model; }
  const run = new Run(c, m);
  c.run = run; AG.runs.set(c.id, run);
  refreshChoices(c);
  touch(c.id); updateStatus();
  try {
    if (!await acquireSlot(run))throw new DOMException('Stopped','AbortError');
    await Workbench.generate(run,images);
  } catch(error) {
    run.error=error.name==='AbortError'?{code:'cancelled'}:error;
  } finally {
    finishRun(c,run);
  }
}
const ERR_TEXT={};
function finishRun(c, run) {
  const m = run.m;
  run.done = true;
  releaseSlot(run);
  for (const f of [...run.waits]) f();
  const e = run.error;
  let status = 'done';
  if (e) {
    if (e.code === 'cancelled') status = 'stopped';
    else if (e.code === 'run_active') { status = 'error'; toast('Another tab is answering in this chat', true); }
    else status = 'error';
  } else if (run.reducer.status === 'error') status = 'error';
  else if (run.reducer.status === 'stopped') status = 'stopped';
  run.reducer.closeLive(status === 'done' ? 'done' : 'stopped');
  for (const p of run.parts) {
    if ((p.t === 'form' || p.t === 'confirm') && p.state === 'wait') { p.state = p.t === 'form' ? 'sent' : 'no'; p.at = 'when the run stopped'; p._resolve = null; bump(p); }
  }
  if (status === 'stopped') run.parts.push({ t: 'note', text: 'Stopped by you. What streamed so far is kept.', v: 1, _c: c.id, id: uid('p') });
  if (status === 'error') {
    const err = e || run.reducer.error || {};
    const [title, message, retry] = ERR_TEXT[err.code] || ['Something failed', (err.message || 'the run failed') + (err.code ? ' (' + err.code + ')' : ''), true];
    run.parts.push({ t: 'fail', title, message: err.code && ERR_TEXT[err.code] ? message + (err.message && err.code === 'upstream_error' ? ' ' + err.message : '') : message, retry, v: 1, _c: c.id, id: uid('p') });
    logEv(c, m, 'error', { code: err.code, message: err.message }, 'error', (err.code || 'error') + ' · ' + (err.message || ''));
  }
  if (run.truncated) run.parts.push({ t: 'note', text: 'Cut short at the round limit. Ask to continue.', v: 1, _c: c.id, id: uid('p') });
  m.status = status;
  m.ms = now() - run.t0;
  m.inTok = run.reducer.usage.input; m.tokens = run.reducer.usage.output; m.rounds = run.reducer.usage.rounds;
  m.modelName = run.reducer.model || m.modelName || '';
  if (c.run === run) c.run = null;
  if (AG.runs.get(c.id) === run) AG.runs.delete(c.id);
  refreshChoices(c);
  ST.saveMsg(c, m); ST.saveChat(c);
  touch(c.id); emit('objs'); updateStatus();
  const q = c.queue.shift();
  if (q) setTimeout(() => sendUser(c, q.text, q.starterId, q.att), 150);
}

function stopChat(c) { if (c.run) c.run.stop(); }

// Regenerate a reply: a new branch, so a new server conversation seeded with
// the transcript before this message (design 7.1, "Regenerate").
function regenerate(c, m) {
  if (c.run || m.role !== 'agent') return;
  c.branchSeq = (c.branchSeq || 0) + 1; c.branch = c.branchSeq;
  m.branches.push([]); m.bi = m.branches.length - 1;
  ST.saveChat(c);
  startRun(c, { prompt: m.prompt, images: m.images || [], msg: m });
}
