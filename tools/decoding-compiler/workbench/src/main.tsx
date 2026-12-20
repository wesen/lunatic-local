import { useEffect, useReducer, useState, useRef, type ReactNode } from "react"
import { createRoot } from "react-dom/client"
import { Provider } from "react-redux"
import { api, store } from "./api"
import { Program, type Draft } from "./Program"
import { Inspector } from "./Inspector"
import * as work from "./workspace"
import { totals } from "./run"
import "./style.css"

function Programs() {
  const { data } = api.useStateQuery()
  const { data: paths } = api.useFilesQuery()
  const [file, set] = useState("trace.inference")
  const [drafts, update] = useState<Record<string, Draft | undefined>>({})
  const [add] = api.useSaveMutation()
  const [refresh] = api.useRefreshMutation()
  useEffect(() => on("file", set), [])
  const project = file.startsWith("project/")
  const read = api.useFileQuery(file.slice(8), { skip: !project })
  const source = data?.files.find((f) => f.name === file) ?? data?.files[0]
  async function create() {
    const name = prompt("Program filename", "experiment.inference")
    if (!name) return
    const result = await add({
      name,
      hash: "",
      source:
        source?.source
          .replace(/\bmode (\w+)/g, "mode $1Copy")
          .replace(/\buse (\w+)(?=\s+prompt\s*\{)/g, "use $1Copy") ?? "",
    })
    if (result.data) set(name)
    else toast((result.error as any)?.data?.error ?? "Unable to publish file", true)
  }
  return (
    <>
      <div className="bar">
        <select
          aria-label="Source or project file"
          value={project ? file : (source?.name ?? "")}
          onChange={(e) => set(e.target.value)}
        >
          <optgroup label="Watched programs">
            {data?.files.map((f) => (
              <option key={f.name} value={f.name}>
                {f.name}
                {f.error ? " · error" : drafts[f.name] ? " *" : ""}
              </option>
            ))}
          </optgroup>
          <optgroup label={data?.project ?? "Project"}>
            {paths?.map((p) => (
              <option key={p} value={"project/" + p}>
                {p}
              </option>
            ))}
          </optgroup>
        </select>
        <button className="btn sm" onClick={create}>
          Duplicate
        </button>
        <span className="sp" />
        <button
          className="btn sm"
          onClick={() => {
            refresh()
            store.dispatch(api.util.invalidateTags(["Project"]))
          }}
        >
          Refresh
        </button>
      </div>
      {data?.warning && <div className="error">{data.warning}</div>}
      {project ? (
        <pre className="sc">
          {read.currentData?.text ?? (read.error ? "Could not load file" : "Loading…")}
        </pre>
      ) : source ? (
        <Program
          key={source.name}
          file={source}
          draft={drafts[source.name]}
          change={(d) => update((old) => ({ ...old, [source.name]: d }))}
        />
      ) : (
        <p>No programs</p>
      )}
    </>
  )
}

function useTopic(topic: string) {
  const [, tick] = useReducer((x) => x + 1, 0)
  useEffect(() => on(topic, () => tick()), [topic])
}
function Measurements() {
  useTopic("metrics")
  return <Inspector answer={work.current()} />
}
function Eval() {
  const [code, change] = useState(
    () =>
      localStorage.getItem("relay.scratch") ??
      'const rows = env.inference.events("round")\nconsole.log(rows.length, "rounds")\nreturn env.inference.current()?.summary ?? env.artifacts.list()',
  )
  const [result, set] = useState<any>(null)
  const [running, start] = useState<AbortController>()
  async function evaluate() {
    if (running) return
    localStorage.setItem("relay.scratch", code)
    const ctl = new AbortController()
    start(ctl)
    try {
      set(await runInWorker(code, await workspaceSnapshot(), ctl.signal))
    } catch (e: any) {
      set({ ok: false, error: e.message })
    } finally {
      start(undefined)
    }
  }
  const tile = () => {
    const v = result.value
    if (v?.kind && v.props) return work.publishWidget(v)
    const rows = Array.isArray(v) ? v : [v]
    work.publishWidget({
      title: "Evaluation result",
      kind: "table",
      props: { rows: rows.map((x) => (x && typeof x === "object" ? x : { value: String(x) })) },
    })
  }
  return (
    <>
      <div className="bar">
        <b>JavaScript</b>
        <span className="dim">Isolated worker · Ctrl+Enter</span>
        <span className="sp" />
        {result?.ok && (
          <button className="btn sm" onClick={tile}>
            ↗ tile
          </button>
        )}
        <button className="btn pri sm" onClick={running ? () => running.abort() : evaluate}>
          {running ? "Stop" : "Run"}
        </button>
      </div>
      <textarea
        className="scratchcode"
        aria-label="JavaScript"
        spellCheck={false}
        value={code}
        onChange={(e) => change(e.target.value)}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === "Enter") evaluate()
        }}
      />
      <details className="help">
        <summary>Workspace API</summary>
        <pre>{`env.inference.list() / get(id) / current() / events(channel)
env.artifacts.list() / get(idOrTitle)
env.docs.list() / get(idOrTitle)
env.chats.list() / images.list() / widgets.list()
Return { kind, title, props } to create a widget tile.`}</pre>
      </details>
      <pre className={"sc evaluation " + (result && !result.ok ? "error" : "")}>
        {result
          ? [
              ...(result.logs ?? []),
              result.ok ? (JSON.stringify(result.value, null, 2) ?? "undefined") : result.error,
            ].join("\n")
          : "Run JavaScript over a copy of the workspace."}
      </pre>
    </>
  )
}
function Comparison() {
  useTopic("compare")
  const host = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const pair = S.comparison
    if (!pair || !host.current) return
    const { c, m } = pair
    host.current.replaceChildren()
    for (const [i, parts] of m.branches.entries()) {
      const a = m.runs[i],
        t = totals(a)
      const b = h(
        "button",
        {
          class: "btn sm",
          onclick: () => {
            work.select(a)
            openTab("metrics", null, { side: true })
          },
        },
        a.mode + " · " + t.tokens + " tokens · " + t.rate.toFixed(1) + " tok/s",
      )
      const head = h(
        "p",
        { class: "dim" },
        a.permission +
          " · T " +
          a.settings.temperature +
          " · seed " +
          a.settings.seed +
          " · limit " +
          a.settings.max_tokens,
      )
      host.current.append(
        h("div", { class: "version" }, b, head, ...parts.map((p: any) => renderPart(c, m, p))),
      )
    }
  }, [S.comparison])
  return (
    <div className="versions sc" ref={host}>
      {!S.comparison && "Select Compare on a regenerated answer."}
    </div>
  )
}

function view(node: ReactNode) {
  return () => {
    const el = h("div", { class: "view local" })
    const root = createRoot(el)
    root.render(<Provider store={store}>{node}</Provider>)
    return { el, destroy: () => root.unmount() }
  }
}
async function boot() {
  Object.assign(globalThis, { ST: work.storage, Workbench: work })
  Object.assign(VIEWS, {
    programs: view(<Programs />),
    metrics: view(<Measurements />),
    scratch: view(<Eval />),
    comparison: view(<Comparison />),
  })
  Object.assign(GLYPH, { programs: "⌘", metrics: "∿", scratch: "ƒ", comparison: "⇆" })
  Object.assign(VIEWNAME, {
    programs: "Programs",
    metrics: "Metrics",
    scratch: "eval()",
    comparison: "Compare",
  })
  const query = store.dispatch(api.endpoints.state.initiate())
  const data = await query.unwrap()
  await work.restore(data)
  let previous = data
  work.updateCatalog(data)
  const get = api.endpoints.state.select()
  store.subscribe(() => {
    const { data } = get(store.getState())
    if (data && data !== previous) {
      previous = data
      work.updateCatalog(data)
    }
  })
  const c = [...S.objs.values()].reverse().find((o) => o.type === "chat") ?? mkChat()
  const last = c.msgs.at(-1)
  work.select(last?.runs?.[last.bi])
  if (!S.tree) {
    const chat = mkTile([tabFor("chat", c.id).key])
    const programs = mkTile([tabFor("programs").key, tabFor("scratch").key, tabFor("library").key])
    S.tree = mkSplit("row", [chat, mkSplit("col", [programs, mkTile([tabFor("metrics").key])])], [1.12, 1])
    S.focus = chat.id
  }
  initHeader()
  setSidebar(S.sidebar)
  renderSidebar()
  on("objs", renderSidebarList)
  on("focus", renderSidebarList)
  on("dock", work.save)
  for (const k of ["programs", "metrics", "scratch"])
    document.getElementById(k)!.onclick = () => openTab(k, null, { side: true })
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault()
      openPalette()
    }
    if ((e.ctrlKey || e.metaKey) && e.key === "\\") {
      e.preventDefault()
      setSidebar(!S.sidebar)
    }
    if (e.key === "Escape") closeMenu()
  })
  let mobile = narrow()
  addEventListener("resize", () => {
    if (mobile !== narrow()) {
      mobile = narrow()
      if (mobile) setSidebar(false)
      renderDock()
    }
  })
  document.getElementById("dock")!.addEventListener("pointerdown", () => {
    if (narrow()) setSidebar(false)
  })
  renderDock()
}
boot().catch((e) => {
  console.error(e)
  toast("Could not load the local workspace", true)
})
