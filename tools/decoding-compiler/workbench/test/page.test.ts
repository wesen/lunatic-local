import { test } from "node:test"
import assert from "node:assert/strict"
import { runTurn, decisions, results } from "../server/turn.ts"
import type { TurnRequest, Wire } from "../src/shared.ts"

const req: TurnRequest = {
  mode: "Trace@9",
  permission: "ask",
  temperature: 0,
  max_tokens: 4096,
  seed: 42,
  messages: [{ role: "user", content: "Evaluate the selected revision." }],
}
function engine(name: string) {
  let count = 0
  const history: any[] = []
  return {
    history,
    async *infer(body: any) {
      history.push(structuredClone(body))
      yield { type: "inference.start", mode: { ref: req.mode } }
      if (!count++) yield { type: "tool.call", name, arguments: { code: "return 21*2" }, call_id: "call_0" }
      yield { type: "inference.complete" }
    },
  }
}

test("Relay execution awaits approval and returns a typed result to the next call", async () => {
  const e = engine("run_js"),
    events: Wire[] = []
  await runTurn(
    e,
    ".",
    req,
    (event) => {
      events.push(event)
      if (event.type === "tool.ask") decisions.get(event.id)!(true)
      if (event.type === "tool.page") results.get(event.id)!({ ok: true, output: "42" })
    },
    new AbortController().signal,
  )
  assert.deepEqual(
    events.filter((v) => v.type.startsWith("tool.")).map((v) => v.type),
    ["tool.call", "tool.proposed", "tool.ask", "tool.running", "tool.page", "tool.result"],
  )
  assert.equal(e.history[1].mode, req.mode)
  assert.deepEqual(e.history[1].messages.at(-1), { role: "tool", tool_call_id: "call_0", content: "42" })
  assert.equal(decisions.size + results.size, 0)
})

test("a stopped page operation releases the pending result and sends no follow-up", async () => {
  const c = new AbortController(),
    e = engine("run_js")
  await assert.rejects(
    runTurn(
      e,
      ".",
      { ...req, permission: "auto" },
      (event) => {
        if (event.type === "tool.page") c.abort()
      },
      c.signal,
    ),
    /abort/i,
  )
  assert.equal(e.history.length, 1)
  assert.equal(results.size, 0)
})
test("read-only edits never reach the browser and project tools stay separate", async () => {
  const events: Wire[] = []
  const e = engine("update_artifact")
  await runTurn(e, ".", { ...req, permission: "read" }, (v) => events.push(v), new AbortController().signal)
  assert.ok(events.some((v) => v.state === "blocked"))
  assert.ok(!events.some((v) => v.type === "tool.page"))
  const names = e.history[0].tools.map((t: any) => t.function.name)
  assert.equal(new Set(names).size, names.length)
  for (const name of [
    "read_file",
    "create_artifact",
    "run_js",
    "show_widget",
    "write_doc_section",
    "ask_user",
    "render_svg",
  ])
    assert.ok(names.includes(name))
})

test("draft input alone never requests approval or runs a tool", async () => {
  const partial = {
    async *infer() {
      yield { type: "inference.start", mode: { ref: req.mode } }
      yield { type: "tool.delta", call_id: "x", first: true, text: "<function=run_js>" }
      yield { type: "inference.complete", finish_reason: "length" }
    },
  }
  const events: string[] = []
  await runTurn(partial, ".", req, (e) => events.push(e.type), new AbortController().signal)
  assert.deepEqual(events, ["inference.start", "tool.delta", "inference.complete", "turn.done"])
})
