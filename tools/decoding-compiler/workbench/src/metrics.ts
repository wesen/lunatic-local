import { probeGroups } from "./probes.ts"
import { totals, type Answer } from "./run.ts"

export function field(data: any, key: string) {
  for (const k of key.split(".")) data = data && Object.hasOwn(data, k) ? data[k] : undefined
  return data
}
export function bind(v: any, data: any): any {
  if (typeof v === "string" && v.startsWith("$")) return field(data, v.slice(1))
  if (Array.isArray(v)) return v.map((x) => bind(x, data))
  if (v && typeof v === "object")
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, bind(x, data)]))
  return v
}
export function instruments(answer: Answer) {
  const t = totals(answer),
    events: Record<string, any[]> = Object.create(null),
    results: Record<string, any> = Object.create(null)
  const calls = [],
    samples = new Map<string, [number, number][]>()
  let accepted = 0,
    evaluated = 0
  for (const i of answer.invocations) {
    for (const e of i.events) {
      const rows = (events[e.channel] ??= [])
      rows.push({ ...e.value, program: e.program, revision: e.revision, invocation: i.id, step: rows.length + 1 })
    }
    for (const r of i.results) {
      results[r.program] = r.value
      if (typeof r.value.accepted === "number" && typeof r.value.evaluated === "number") {
        accepted += r.value.accepted
        evaluated += r.value.evaluated
      }
      for (const [width, bins] of Object.entries<any>(r.value.latency ?? r.value.latency_by_width ?? {})) {
        if (!bins || typeof bins !== "object" || !Number.isFinite(+width)) continue
        const durations = samples.get(width) ?? []
        for (const [us, n] of Object.entries<number>(bins)) {
          if (Number.isFinite(+us) && Number.isInteger(n) && n > 0) durations.push([+us, n])
        }
        if (durations.length) samples.set(width, durations)
      }
    }
    if (i.complete) {
      const u = i.complete.usage
      calls.push([
        i.id,
        u.prompt_tokens,
        u.cached_tokens,
        u.completion_tokens,
        Math.round(i.complete.run_us / 1000),
      ])
    }
  }
  const histogram = [...samples].map(([width, ds]) => {
    // Merge equal-width distributions without expanding the counts into individual samples.
    ds.sort(([a], [b]) => a - b)
    const count = ds.reduce((sum, [, n]) => sum + n, 0)
    function rank(index: number) {
      for (const [duration, n] of ds) {
        if (index < n) return duration
        index -= n
      }
      throw Error("Missing histogram sample")
    }
    const median = (rank(Math.floor(count / 2)) + rank(Math.floor((count - 1) / 2))) / 2
    return [+width, count, median, ds.at(-1)![0]]
  })
  return {
    events,
    results,
    probes: probeGroups(answer),
    histogram,
    calls,
    summary: {
      ...t,
      accepted,
      evaluated,
      speed: t.rate ? t.rate.toFixed(1) : "—",
      delay: t.tokens ? t.queue.toFixed(1) : "—",
      ratio: evaluated ? accepted + " / " + evaluated : "—",
    },
  }
}
