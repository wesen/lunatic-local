import { test } from "node:test"
import assert from "node:assert/strict"
import { writeFileSync, readFileSync, mkdtempSync, rmSync, renameSync, symlinkSync, linkSync } from "node:fs"
import { join } from "node:path"
import { Catalog } from "../server/catalog.ts"
import { inspect } from "../server/tools.ts"
import { runTurn, decisions } from "../server/turn.ts"
const { normalizeWidget, diffCounts } = (globalThis as any).RelayCore
import type { TurnRequest, Wire } from "../src/shared.ts"

function temp(t: any) {
  const path = mkdtempSync("/tmp/relay-test-")
  t.after(() => rmSync(path, { recursive: true, force: true }))
  return path
}
const req: TurnRequest = {
  mode: "Test@3",
  messages: [{ role: "user", content: "Read a" }],
  permission: "ask",
  max_tokens: 256,
  seed: 42,
  temperature: 0,
}
const call = {
  name: "edit_file",
  call_id: "call_1",
  arguments: { path: "a", old_text: "before", new_text: "after" },
}
function fixture() {
  let i = 0
  return {
    async *infer(body: any) {
      assert.equal(body.mode, "Test@3")
      yield { type: "inference.start", mode: { ref: body.mode } }
      if (!i++) yield { type: "tool.call", ...call }
      else assert.equal(body.messages.at(-1).tool_call_id, call.call_id)
      yield { type: "inference.complete" }
    },
  }
}

test("hot replacement retains leased code, rejects stale edits and reuses unchanged definitions", async (t) => {
  const root = temp(t)
  const name = "trace.inference"
  const src = readFileSync("../programs/" + name, "utf8")
  const file = join(root, name)
  writeFileSync(file, src)
  const removed: string[] = []
  let i = 0
  const catalog = new Catalog(root, {
    install: async (_, d: any) => ({ ref: d.name + "@" + ++i }),
    remove: async (path) => {
      removed.push(path)
    },
  })
  await catalog.refresh()
  const orig = catalog.files.get(name)!
  const pin = orig.live!.modes[1]
  const release = catalog.hold(pin.ref)
  await catalog.save(name, orig.hash, "bad source")
  assert.ok(catalog.files.get(name)?.error)
  assert.equal(catalog.files.get(name)?.live?.modes[1].ref, pin.ref)
  await assert.rejects(catalog.save(name, orig.hash, "lost"), /changed on disk/)
  const watcher = catalog.watch()
  t.after(() => watcher.close())
  const changed = new Promise<void>((resolve) => {
    catalog.changed = () => resolve()
  })
  writeFileSync(file + ".tmp", src.replace("pick(4)", "pick(8)"))
  renameSync(file + ".tmp", file)
  await changed
  await catalog.pending
  const next = catalog.files.get(name)!
  assert.equal(next.live!.modes[0].ref, orig.live!.modes[0].ref)
  assert.notEqual(next.live!.modes[1].ref, pin.ref)
  await catalog.save(name, next.hash, src.replace("pick(4)", "pick(12)"))
  assert.deepEqual(removed, [])
  release()
  await catalog.pending
  assert.deepEqual(removed, ["modes/" + pin.ref, "programs/" + pin.programs[1]])
})
test("editing one logit factor republishes only that mode and preserves the active pin", async (t) => {
  const root = temp(t)
  const name = "logits.inference"
  const source = readFileSync("../programs/" + name, "utf8")
  const factors = new Map<string, number>()
  let revision = 0
  const catalog = new Catalog(root, {
    install: async (table, d: any) => {
      const ref = d.name + "@" + ++revision
      if (table === "programs") factors.set(ref, d.artifact.code[0].op.mul_bits)
      return { ref }
    },
    remove: async () => {},
  })
  await catalog.save(name, "", source)
  const original = catalog.files.get(name)!
  const [half, quarter] = original.live!.modes
  const release = catalog.hold(half.ref)
  await catalog.save(name, original.hash, source.replace("factor = 0.5", "factor = 0.75"))
  const [changed, kept] = catalog.files.get(name)!.live!.modes
  assert.equal(kept.ref, quarter.ref)
  assert.notEqual(changed.ref, half.ref)
  assert.equal(factors.get(half.programs[0]), 0x3f000000)
  assert.equal(factors.get(changed.programs[0]), 0x3f400000)
  assert.equal(factors.size, 3)
  release()
  await catalog.pending
})
test("a denied or cancelled call cannot write, even with a delayed approval", async (t) => {
  const root = temp(t)
  writeFileSync(join(root, "a"), "before")
  for (const choice of ["deny", "abort", "read", "allow"]) {
    const c = new AbortController(),
      events: Wire[] = []
    const run = runTurn(
      fixture(),
      root,
      { ...req, permission: choice === "read" ? "read" : "ask" },
      (e) => {
        events.push(e)
        if (e.type === "tool.ask") {
          if (choice === "abort") c.abort()
          else decisions.get(e.id)!(choice === "allow")
        }
      },
      c.signal,
    )
    if (choice === "abort") await assert.rejects(run)
    else await run
    assert.equal(decisions.size, 0)
    assert.equal(readFileSync(join(root, "a"), "utf8"), choice === "allow" ? "after" : "before")
    if (choice === "read") assert.ok(events.some((e) => e.state === "blocked"))
  }
})
test("symlinks, hardlinks, outside files, hidden configuration and programs are unavailable", (t) => {
  const root = temp(t)
  const outside = join(temp(t), "outside")
  writeFileSync(outside, "private")
  symlinkSync(outside, join(root, "link"))
  linkSync(outside, join(root, "hard"))
  for (const path of ["link", "hard", "../a", "/absolute", "source.inference", ".env"])
    assert.throws(() => inspect(root, { ...call, arguments: { ...call.arguments, path } }))
})
test("an isolated command cannot see private files or change the checkout", async (t) => {
  const root = temp(t)
  writeFileSync(join(root, "a"), "before")
  writeFileSync(join(root, ".private"), "not shared")
  const action = inspect(root, {
    ...call,
    name: "run_command",
    arguments: { command: "test ! -e .private && echo after > a && cat a" },
  })
  assert.equal(await action.run(new AbortController().signal), "after\n")
  assert.equal(readFileSync(join(root, "a"), "utf8"), "before")
})
test("Relay's widget contract and line counts", () => {
  assert.equal(normalizeWidget("chart", { x: "step", rows: [{ step: 1, width: 4 }] }).props.ys[0], "width")
  assert.deepEqual(diffCounts("a", "b"), { adds: 1, dels: 1 })
  assert.throws(() => normalizeWidget("chart", { rows: [] }))
})
