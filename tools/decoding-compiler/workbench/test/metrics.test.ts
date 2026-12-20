import "../public/js/core.js"
import test from "node:test"
import assert from "node:assert/strict"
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
