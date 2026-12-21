import "../public/js/core.js"
import test from "node:test"
import assert from "node:assert/strict"
import { probePanels } from "../src/probes.ts"
import { bind, instruments } from "../src/metrics.ts"
import { reduceTurn, type Answer } from "../src/run.ts"

test("two calls share one answer and combine worker time and histogram samples", () => {
  const a: Answer = {
    id: "r1",
    mode: "Trace@8",
    permission: "read",
    settings: { max_tokens: 512, temperature: 0, seed: 42 },
    parts: [],
    invocations: [],
    status: "running",
  }
  const push = reduceTurn(
    a,
    new (globalThis as any).RelayCore.RunReducer(a.parts, { newPart() {}, bump() {}, log() {} }),
  )
  for (const id of ["1", "2"]) {
    const first = id === "1"
    push({ type: "inference.start", id })
    push({ type: "text.delta", id, text: first ? "First" : "Second" })
    push({ type: "program.event", id, channel: "round", program: "Trace", value: { width: 4 } })
    push({
      type: "program.result",
      id,
      program: "Trace",
      value: { accepted: first ? 1 : 2, evaluated: 8, latency: { 4: first ? { 10: 2 } : { 30: 1, 40: 1 } } },
    })
    push({
      type: "inference.complete",
      id,
      queue_us: 500,
      run_us: first ? 1e6 : 3e6,
      usage: { completion_tokens: 4, cached_tokens: 2, prompt_tokens: 10 },
    })
  }
  push({ type: "turn.done" })
  const d = instruments(a)
  assert.equal(d.summary.rate, 2)
  assert.equal(d.summary.queue, 1)
  assert.equal(d.summary.ratio, "3 / 16")
  assert.deepEqual(d.histogram, [[4, 4, 20, 40]])
  assert.deepEqual(bind({ rows: "$events.round", last: "$results.Trace.accepted" }, d), {
    rows: d.events.round,
    last: 2,
  })
  assert.equal(d.events.round[1].invocation, "2")
  assert.equal(bind("$summary.constructor", d), undefined)
  assert.deepEqual(
    a.parts.filter((p) => p.t === "text").map((p) => p.md),
    ["First", "Second"],
  )
})

function toolStream() {
  const a: Answer = {
    id: "run",
    mode: "Trace@9",
    permission: "ask",
    settings: { max_tokens: 8192, temperature: 0, seed: 42 },
    parts: [],
    invocations: [],
    status: "running",
  }
  const push = reduceTurn(
    a,
    new (globalThis as any).RelayCore.RunReducer(a.parts, { newPart() {}, bump() {}, log() {} }),
  )
  push({ type: "inference.start", id: "1" })
  const piece = (text: string, first = false) => push({ type: "tool.delta", call_id: "call_1_0", text, first })
  return { a, push, piece }
}

test("a split Qwen artifact streams as inert source on one card before approval", () => {
  const { a, push, piece } = toolStream()
  piece("<fun", true)
  piece("ction=create_artifact>\n<parameter=title>Demo</parameter>\n<par")
  piece("ameter=code>\r\n<script>let x = '♟'")
  const [card] = a.parts
  assert.equal(card.name, "create_artifact")
  assert.equal(card.lang, "html")
  assert.equal(card.input, "<script>let x = '♟'")
  assert.equal(card.state, "input")
  assert.equal(card.args, undefined)
  push({ type: "program.event", id: "1", channel: "round", value: { width: 4 } })
  assert.equal(a.invocations[0].events.length, 1)
  piece("</script></para")
  piece("meter>\n</function>")
  assert.equal(card.input, "<script>let x = '♟'</script>")
  const args = { title: "Demo", code: "<b>authoritative</b>" }
  push({ type: "tool.call", call_id: "call_1_0", name: "create_artifact", arguments: args })
  assert.equal(a.parts.length, 1)
  assert.equal(card.input, args.code)
  assert.equal(card.args, args)
  assert.equal(card.state, "pending")
  push({ type: "tool.proposed", call_id: "call_1_0", id: "approval" })
  push({ type: "tool.ask", id: "approval" })
  assert.equal(card.state, "ask")
})

test("an interrupted tool never looks successful, even after the turn closes", () => {
  const { a, push, piece } = toolStream()
  piece("<function=run_js><parameter=code>return 4", true)
  push({ type: "inference.complete", id: "1", finish_reason: "length", usage: {} })
  push({ type: "turn.done" })
  assert.equal(a.parts[0].state, "stopped")
  assert.equal(a.parts[0].input, "return 4")
  assert.equal(a.parts[0].args, undefined)
})

function scoreCall(id: string, rows: number, revision = 7, edges = [0.25, 1]) {
  const owner = { program: "Margins", revision }
  const plan = {
    ...owner,
    site: "target_projection",
    units: "score",
    map: [],
    counter: "rows",
    histogram: "gap",
    edges,
    channel: "closeChoice",
    threshold: 0.25,
  }
  const event = {
    ...owner,
    type: "program.event",
    channel: plan.channel,
    hook: "logits",
    value: { head: 1, row: 0, gap: 0.125 },
  }
  return {
    id,
    start: { type: "inference.start", probes: [plan] },
    events: [event, { ...event, revision: revision + 1 }],
    results: [{
      ...owner,
      type: "program.result",
      value: { rows, gap: { 0: 1, 1: 3, 2: rows - 4 } },
      probe_complete: true,
      lost: 0,
      device_lost: 0,
      dropped: 0,
      saturated: false,
    }],
    complete: {
      type: "inference.complete",
      usage: { completion_tokens: 1, prompt_tokens: 1, cached_tokens: 0 },
      run_us: 1,
      queue_us: 0,
    },
  }
}

test("probe bins merge across compatible calls while each tile keeps its measurement scope", () => {
  const { a } = toolStream()
  const first = scoreCall("11", 49)
  const last = scoreCall("12", 57)
  last.results[0].device_lost = 2
  last.results[0].lost = 1
  a.invocations = [first, last]
  const data = instruments(a)
  const [g] = data.probes
  assert.equal(data.results.Margins.rows, 57)
  assert.equal(data.summary.tokens, 2)
  assert.equal(g.rows, 106)
  assert.deepEqual(g.bins, [2, 6, 98])
  assert.deepEqual(g.details.map((v) => v.invocation), ["11", "12"])
  const widgets = probePanels(g).map(({ kind, props }) => (globalThis as any).RelayCore.normalizeWidget(kind, props))
  for (const { props } of widgets) {
    assert.match(props.caption, /calls 11, 12/)
    assert.match(props.caption, /2 device omissions · 1 queue loss/)
    assert.match(props.caption, /edges 0.25, 1/)
  }
  assert.equal(widgets[0].props.items[0].n, "106")
  assert.equal(widgets[1].props.bars, true)
  assert.deepEqual(widgets[1].props.rows.map((r: any) => r.count), g.bins)
  assert.equal(widgets[2].props.rows.length, 2)
  assert.equal(instruments({ ...a, invocations: [first] }).probes[0].rows, 49)
  a.invocations.push(scoreCall("13", 11, 8), scoreCall("14", 12, 7, [0.5, 1]))
  assert.deepEqual(instruments(a).probes.map((p) => p.rows), [106, 11, 12])
})

test("interruption, missing totals, unbalanced bins and saturation cannot turn into complete observations", () => {
  const { a } = toolStream()
  const bad = scoreCall("1", 49)
  bad.results[0].value.gap[1] = 0
  const saturated = scoreCall("2", 57)
  saturated.results[0].probe_complete = false
  saturated.results[0].saturated = true
  a.invocations = [
    bad,
    saturated,
    { ...scoreCall("3", 42), results: [] },
    { ...scoreCall("4", 11), complete: undefined },
  ]
  const [g] = instruments(a).probes
  assert.deepEqual(g.incomplete, ["1", "2", "3"])
  assert.deepEqual(g.pending, ["4"])
  assert.equal(g.completed, 0)
  assert.equal(g.details.length, 4)
  const panels = probePanels(g)
  assert.deepEqual(panels.map((p) => p.kind), ["stats", "table"])
  assert.equal(panels[0].props.items[0].value, "—")
  assert.match(panels[0].props.caption, /pending completion 4/)
})
