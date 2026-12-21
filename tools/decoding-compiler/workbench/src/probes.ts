import type { Answer } from "./run"
import type { ProbeDescriptor } from "./shared"

function group(plan: ProbeDescriptor) {
  return {
    plan,
    calls: [] as string[],
    pending: [] as string[],
    incomplete: [] as string[],
    completed: 0,
    rows: 0,
    bins: plan.histogram ? new Array<number>(plan.edges.length + 1).fill(0) : [],
    details: [] as { invocation: string; head: number; row: number; gap: number }[],
    deviceLost: 0,
    lost: 0,
    dropped: 0,
    saturated: false,
  }
}
type Group = ReturnType<typeof group>

export function probeGroups(answer: Answer) {
  const groups = new Map<string, Group>()
  for (const call of answer.invocations) {
    for (const plan of call.start.probes ?? []) {
      const key = JSON.stringify([plan.program, plan.revision, plan.site, plan.edges])
      let g = groups.get(key)
      if (!g) groups.set(key, (g = group(plan)))
      g.calls.push(call.id)
      const same = (e: any) => e.program === plan.program && e.revision === plan.revision
      for (const e of call.events) {
        if (e.hook === "logits" && same(e) && e.channel === plan.channel) {
          const { head, row, gap } = e.value
          g.details.push({ invocation: call.id, head, row, gap })
        }
      }
      const result = call.results.find(same)
      if (result) {
        g.deviceLost += result.device_lost
        g.lost += result.lost
        g.dropped += result.dropped
        g.saturated ||= result.saturated
      }
      if (!call.complete) {
        g.pending.push(call.id)
        continue
      }
      // Only add finalized, reconciled counts. Detail losses are independent.
      const n = result?.value[plan.counter]
      const bins = plan.histogram && result?.value[plan.histogram]
      const counts = g.bins.map((_, i) => bins?.[i])
      if (
        !result?.probe_complete ||
        !Number.isSafeInteger(n) ||
        n < 0 ||
        !Number.isSafeInteger(g.rows + n) ||
        counts.some((v) => !Number.isSafeInteger(v) || v < 0) ||
        (plan.histogram && counts.reduce((a, b) => a + b, 0) !== n)
      ) {
        g.incomplete.push(call.id)
        continue
      }
      g.completed++
      g.rows += n
      counts.forEach((count, i) => (g.bins[i] += count))
    }
  }
  return [...groups.values()]
}

export function probePanels(g: Group) {
  const p = g.plan,
    ref = p.program + "@" + p.revision
  const caption = [
    p.site,
    p.units + " units",
    p.map.length && JSON.stringify(p.map),
    "calls " + g.calls.join(", "),
    g.pending.length && "pending completion " + g.pending.join(", "),
    g.incomplete.length && "excluded totals " + g.incomplete.join(", "),
    p.edges.length && "edges " + p.edges.join(", ") + " (equality goes up)",
    g.deviceLost + (g.deviceLost === 1 ? " device omission" : " device omissions"),
    g.lost + (g.lost === 1 ? " queue loss" : " queue losses"),
    g.dropped && g.dropped + " host updates dropped",
    g.saturated && "counter saturated",
  ].filter(Boolean).join(" · ")
  const panels: { kind: string; title: string; props: any }[] = [
    {
      kind: "stats",
      title: ref + " · Target scores",
      props: {
        caption,
        items: [
          { label: "Evaluated rows", value: g.completed ? g.rows : "—", detail: g.completed + (g.completed === 1 ? " complete call" : " complete calls") },
          { label: "Details received", value: g.details.length, detail: p.channel ?? "disabled" },
        ],
      },
    },
  ]
  if (g.completed && p.histogram) {
    const rows = g.bins.map((count, i) => ({
      interval: !i ? "<" + p.edges[0]
        : i === p.edges.length ? "≥" + p.edges[i - 1]
        : p.edges[i - 1] + "–" + p.edges[i],
      count,
    }))
    panels.push({
      kind: "chart",
      title: ref + " · Margin distribution",
      props: { caption, bars: true, rows, x: "interval", ys: ["count"], labels: ["Evaluated rows"] },
    })
  }
  if (g.details.length) {
    panels.push({
      kind: "table",
      title: ref + " · " + p.channel + " · margin < " + p.threshold,
      props: {
        caption,
        columns: ["Call", "Head", "Row", "Margin"],
        rows: g.details.map((e) => [e.invocation, e.head, e.row, e.gap]),
      },
    })
  }
  return panels
}
