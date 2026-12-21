// Rebuild the projection consumed by Relay from the Spark measurement logs.
// Only probe records enter this comparison. Text and tools are absent.
import { instruments } from "../../../../../../tools/decoding-compiler/workbench/src/metrics.ts"
import { probePanels } from "../../../../../../tools/decoding-compiler/workbench/src/probes.ts"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"

for (const file of ["06-graph.jsonl", "07-direct.jsonl", "13-all-graph.jsonl", "14-all-direct.jsonl"]) {
  const records = readFileSync(new URL(file, import.meta.url), "utf8").trim().split("\n").map(row => JSON.parse(row))
  const invocations = records.filter(r => r.result).map(r => {
    const { probe, id, program, revision } = r.result
    return {
      id, start: {type:"inference.start", id, probes:[probe]},
      events: r.details.map(([head, row, gap]) => ({
        type:"program.event", id, program, revision, channel:probe.channel, hook:"logits",
        value:{head, row, gap},
      })),
      results:[r.result],
      complete:r,
    }
  })
  const { probes } = instruments({invocations})
  for (const group of probes) {
    const pins = invocations.filter(i => i.start.probes[0].revision === group.plan.revision)
    const count = pins.reduce((n, i) => n + i.complete.execution.row_probe.rows, 0)
    const received = pins.reduce((n, i) => n + i.events.length, 0)
    const chart = probePanels(group).find(p => p.kind === "chart")
    assert.equal(group.completed, pins.length)
    assert.equal(group.rows, count)
    assert.equal(group.details.length, received)
    assert.equal(chart.props.rows.reduce((n, r) => n + r.count, 0), count)
    console.log(file, chart.title, pins.length, "calls", count, "rows", group.bins, received, "details")
  }
  assert.equal(probes.length, file.includes("-all-") ? 1 : 4)
}
