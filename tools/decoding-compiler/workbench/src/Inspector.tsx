import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { Activity, Settings2, RotateCcw } from "lucide-react"
import { chatTurn, publishWidget } from "./workspace"
const { normalizeWidget } = RelayCore
import type { Answer } from "./run"
import { probePanels } from "./probes"
import { bind, field, instruments } from "./metrics"

type Definition = { title: string; kind: string; props: any; when?: string }
const dashboard: Definition[] = [
  {
    kind: "stats",
    title: "Generation",
    props: {
      items: [
        { label: "Throughput", value: "$summary.speed", detail: "tokens / sec" },
        { label: "Delivered", value: "$summary.tokens", detail: "tokens" },
        { label: "Matched / evaluated", value: "$summary.ratio", detail: "positions" },
        { label: "Queue", value: "$summary.delay", detail: "milliseconds" },
      ],
    },
  },
  {
    kind: "chart",
    title: "Verification rounds",
    when: "events.round",
    props: { rows: "$events.round", x: "step", ys: ["width", "matched"], labels: ["Width", "Matched"] },
  },
  {
    kind: "chart",
    title: "Rejection latency · μs",
    when: "events.rejection",
    props: { rows: "$events.rejection", x: "step", ys: ["elapsed"] },
  },
  {
    kind: "table",
    title: "Latency by width · μs",
    when: "histogram",
    props: { columns: ["Width", "Samples", "Median", "Max"], rows: "$histogram" },
  },
  {
    kind: "table",
    title: "Model calls",
    when: "calls",
    props: { columns: ["ID", "Prompt", "Cached", "Output", "Run ms"], rows: "$calls" },
  },
]
const initial = JSON.stringify(dashboard, null, 2)

// Keep the bound series intact for export. Only the live panel and its tile
// apply Relay's rendering limits.
function livePanel(d: Definition) {
  const limit = d.kind === "chart" ? 500 : 1000
  const rows = d.props.rows
  if (!Array.isArray(rows) || rows.length <= limit) return d
  return { ...d, title: d.title + " · last " + limit, props: { ...d.props, rows: rows.slice(-limit) } }
}

export function Widget({ spec, onExport }: { spec: Definition; onExport?: (anchor: HTMLElement) => void }) {
  const el = useRef<HTMLDivElement>(null)
  const id = useRef(crypto.randomUUID())
  const key = JSON.stringify(spec)
  useEffect(() => {
    const host = el.current!
    host.replaceChildren()
    try {
      const v = normalizeWidget(spec.kind, spec.props)
      const renderer = (WIDGETS as any)[spec.kind]
      renderer(host, { ...v, id: id.current }, "inline")
    } catch (e: any) {
      host.textContent = e.message
    }
    return () => host.querySelectorAll(".chart").forEach((chart) => (chart as any).dispose?.())
  }, [key])
  return (
    <section className={"widget " + spec.kind + "Widget"}>
      <div className="row">
        <strong>{String(spec.title ?? spec.kind)}</strong>
        <span className="grow" />
        {onExport && (
          <button className="btn sm" aria-label={"Export " + spec.title} onClick={(e) => onExport(e.currentTarget)}>
            Export…
          </button>
        )}
        <button className="btn sm" onClick={() => publishWidget(spec)}>
          ↗ tile
        </button>
      </div>
      <div ref={el} />
    </section>
  )
}
export function Inspector({ answer }: { answer?: Answer }) {
  const [view, setView] = useState("Overview")
  const [scope, setScope] = useState("")
  const [json, setJson] = useState(() => localStorage.getItem("relay.panels") || initial)
  const [draft, setDraft] = useState(json),
    [error, setError] = useState("")
  const all = answer?.invocations ?? [],
    selected = all.find((i) => i.id === scope)
  const data = answer ? instruments(selected ? { ...answer, invocations: [selected] } : answer) : null
  const rows = selected ? [selected] : all
  const events = rows.flatMap((i) => i.events),
    results = rows.flatMap((i) => i.results)
  const losses = results.flatMap((r) => {
    const counts = [
      r.device_lost && r.device_lost + (r.device_lost === 1 ? " device detail omitted" : " device details omitted"),
      r.probe && !r.probe_complete && "incomplete probe totals",
      r.lost && r.lost + (r.lost === 1 ? " event lost" : " events lost"),
      r.dropped && r.dropped + (r.dropped === 1 ? " statistic update dropped" : " statistic updates dropped"),
      r.overwritten && r.overwritten + (r.overwritten === 1 ? " record overwritten" : " records overwritten"),
      r.saturated && "counter saturated",
    ].filter(Boolean)
    return counts.length ? [r.program + " · call " + r.id + " · " + counts.join(", ")] : []
  })
  const panels: Definition[] = data
    ? JSON.parse(json)
        .filter((d: Definition) => !d.when || field(data, d.when)?.length)
        .map((d: Definition) => ({ ...d, props: bind(d.props, data) }))
    : []
  if (data) panels.push(...data.probes.flatMap(probePanels))
  // Capture once when a menu opens. The next token can mutate the invocation
  // while the user is choosing a format. Chat content is opt-in and kept separate.
  function capture() {
    return structuredClone({
      mode: answer!.mode,
      scope: selected ? "Call " + selected.id : "All calls",
      status: answer!.status,
      settings: answer!.settings,
      summary: data!.summary,
      probes: data!.probes,
      invocations: rows,
      losses,
    })
  }
  useLayoutEffect(() => {
    if (!data) return
    EXPORTS.metrics = () => metricExports(capture(), panels, chatTurn(answer!, selected?.id))
    return () => {
      delete EXPORTS.metrics
    }
  })
  const save = () => {
    try {
      const list = JSON.parse(draft)
      if (!Array.isArray(list)) throw Error("Expected an array of widgets")
      for (const d of list) {
        if (
          !Object.hasOwn(WIDGETS, d.kind) ||
          !d.props ||
          typeof d.title !== "string" ||
          (d.when !== undefined && typeof d.when !== "string")
        )
          throw Error("Use a Relay kind, title and props")
        if (data && (!d.when || field(data, d.when)?.length))
          normalizeWidget(d.kind, livePanel({ ...d, props: bind(d.props, data) }).props)
      }
      localStorage.setItem("relay.panels", draft)
      setJson(draft)
      setError("")
      setView("Overview")
    } catch (e: any) {
      setError(e.message)
    }
  }
  return (
    <div className="inspect">
      <div className="tabs">
        <Activity size={16} color="var(--teal)" />
        {["Overview", "Events", "Results"].map((v) => (
          <button key={v} className={view === v ? "selected" : ""} onClick={() => setView(v)}>
            {v}
            {v === "Events" && events.length > 0 ? <small>{events.length}</small> : null}
          </button>
        ))}
        <span className="grow" />
        {all.length > 0 && (
          <select title="Invocation" value={selected?.id ?? ""} onChange={(e) => setScope(e.target.value)}>
            <option value="">All calls</option>
            {all.map((i) => (
              <option key={i.id} value={i.id}>
                Call {i.id}
              </option>
            ))}
          </select>
        )}
        <button
          disabled={!data}
          aria-label="Export metrics"
          onClick={(e) => exportMenuFor({ view: "metrics" }, e.currentTarget)}
        >
          Export…
        </button>
        <button
          title="Edit instrumentation widgets"
          className={view === "Widgets" ? "selected" : ""}
          onClick={() => setView(view === "Widgets" ? "Overview" : "Widgets")}
        >
          <Settings2 size={16} />
        </button>
      </div>
      <div className="inspectBody">
        {view === "Widgets" ? (
          <div className="widgetsForm">
            <b>Instrumentation widgets</b>
            <p>
              Relay definitions with bindings to <code>$summary</code>, <code>$events.channel</code>,{" "}
              <code>$results.program</code>, <code>$histogram</code> or <code>$calls</code>. Events include
              step, revision and invocation. Results use the latest call. <code>$probes</code> groups device totals by revision and boundaries.
            </p>
            <textarea
              aria-label="Widget definitions"
              spellCheck={false}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
            />
            {error && <div className="error">{error}</div>}
            <div className="row">
              <button className="solid" onClick={save}>
                Apply widgets
              </button>
              <button onClick={() => setDraft(initial)}>
                <RotateCcw size={14} /> Restore defaults
              </button>
            </div>
          </div>
        ) : !data ? (
          <div className="empty">
            <Activity />
            <b>Waiting for a turn</b>
            <span>Live program events and measurements will appear here.</span>
          </div>
        ) : (
          <>
            <div className="subrow">
              <code>{answer!.mode}</code>
              <span className="grow" />
              {rows.length} {rows.length === 1 ? "call" : "calls"} · {events.length} events
            </div>
            {losses.length > 0 && (
              <div className="error">{losses.join(" · ")}. See Results for details.</div>
            )}
            {view === "Overview" &&
              panels.map((d, k) => (
                <Widget
                  key={k}
                  spec={livePanel(d)}
                  onExport={(anchor) => exportMetricPanel(anchor, d, answer!.mode, selected?.id)}
                />
              ))}
            {view === "Events" &&
              (!events.length ? (
                <div className="empty">No program events for this selection.</div>
              ) : (
                events.map((e) => (
                  <details key={e.id + "-" + e.seq}>
                    <summary>
                      <code>
                        #{e.id}.{e.seq}
                      </code>{" "}
                      <b>{e.channel}</b> {e.program} <span className="dim">{JSON.stringify(e.value)}</span>
                    </summary>
                    <pre>{JSON.stringify(e, null, 2)}</pre>
                  </details>
                ))
              ))}
            {view === "Results" &&
              rows.map((i) => (
                <div key={i.id}>
                  <h4>Call {i.id}</h4>
                  {[i.start, ...i.results, ...(i.complete ? [i.complete] : [])].map((r, k) => (
                    <details key={k}>
                      <summary>
                        {r.program ??
                          (r.type === "inference.start" ? "Mode & programs" : "Usage & GPU execution")}{" "}
                        {r.revision ? "@" + r.revision : ""}
                      </summary>
                      <pre
                        className="yaml"
                        dangerouslySetInnerHTML={{ __html: hl(RelayCore.toYAML(r), "yaml") }}
                      />
                    </details>
                  ))}
                </div>
              ))}
          </>
        )}
      </div>
    </div>
  )
}
