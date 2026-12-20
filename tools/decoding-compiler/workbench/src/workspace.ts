import { api, store, stream } from "./api"
import { type Answer, reduceTurn } from "./run"
import { instruments } from "./metrics"
import type { Snapshot, Wire } from "./shared"

// The chat tree and object documents belong to a single local project.
let db: IDBDatabase
let queued = false
export function save() {
  if (!db || queued) return
  queued = true
  queueMicrotask(() => {
    queued = false
    const objects = [...S.objs.values()].map((o) => {
      if (o.type !== "chat") return { ...o, part: undefined }
      return {
        id: o.id,
        type: "chat",
        ...DOCS.chat(o),
        pin: o.pin,
        settings: o.settings,
        events: o.events,
        msgs: o.msgs.map((m: any) => ({
          ...DOCS.msg(o, m),
          id: m.id,
          runs: m.runs?.map(({ parts, ...fields }: Answer) => fields),
        })),
      }
    })
    const t = db.transaction("workspaces", "readwrite")
    t.onabort = () => toast("Cannot save this workspace. Check browser storage.", true)
    t.objectStore("workspaces").put(
      { seq: S.seq, tree: S.tree, tabs: [...S.tabs], focus: S.focus, objects },
      catalog.projectId,
    )
  })
}
export async function restore(data: Snapshot) {
  catalog = data
  db = await new Promise<IDBDatabase>((resolve, reject) => {
    const r = indexedDB.open("relay-inference")
    r.onupgradeneeded = () => r.result.createObjectStore("workspaces")
    r.onsuccess = () => resolve(r.result)
    r.onerror = () => reject(r.error)
  })
  const doc: any = await new Promise((resolve, reject) => {
    const r = db.transaction("workspaces").objectStore("workspaces").get(data.projectId)
    r.onsuccess = () => resolve(r.result)
    r.onerror = () => reject(r.error)
  })
  if (doc) {
    S.tree = doc.tree
    S.tabs = new Map(doc.tabs)
    S.focus = doc.focus
    S.seq = doc.seq
    for (const o of doc.objects) {
      if (o.type === "chat") {
        Object.assign(o, { attach: [], queue: [], run: null, loaded: true, t0: performance.now() })
        for (const m of o.msgs) {
          m.runs?.forEach((a: Answer, k: number) => {
            a.parts = m.branches[k]
            if (a.status === "running") a.status = "stopped"
          })
          for (const p of m.branches.flat()) {
            if (p.t === "tool" && ["input", "pending", "ask", "run"].includes(p.state)) p.state = "stopped"
            if (p.state === "wait") p.state = "stopped"
            p.live = false
            p._c = o.id
          }
        }
      }
      S.objs.set(o.id, o)
    }
  }
}
export const storage = {
  saveObj: save,
  saveChat: save,
  saveMsg: save,
  saveObjSoon: save,
  saveCode: save,
  uploadImage: save,
  loadCode: async (a: any, i: number) => a.versions[i]?.code ?? "",
  // Persist completed segments and final tool output, not every token.
  saveMsgSoon: (_c: any, m: any) => {
    if (m.status !== "streaming") save()
  },
}
let catalog: Snapshot
let selection: Answer | undefined
export const current = () => selection
export function select(a?: Answer) {
  selection = a
  emit("metrics")
}
function options() {
  return catalog.files.flatMap(
    (f) =>
      f.live?.modes.map((m) => ({ ...m, key: f.name + "/" + m.name, file: f.name, diagnostic: f.error })) ??
      [],
  )
}
function ref(c: any) {
  const m = options().find((m) => m.key === c.model)
  return c.pin || m?.ref
}
export function updateCatalog(s: Snapshot) {
  catalog = s
  document.getElementById("mdl")!.textContent = "Qwen4 · " + options().length + " modes"
  emit("model")
  for (const c of S.objs.values()) if (c.type === "chat") touch(c.id)
}
const defaults = { temperature: 0, seed: 42, max_tokens: 8192 }
export function sync(c: any, model: HTMLSelectElement, pin: HTMLButtonElement) {
  const list = options()
  if (!c.msgs.length && !list.some((o) => o.key === c.model) && list.length) c.model = list[0].key
  const signature = JSON.stringify(list)
  if (model.dataset.options !== signature) {
    model.replaceChildren(
      ...list.map(
        (o) =>
          new Option(
            o.name +
              (o.diagnostic ? " (last good)" : "") +
              (list.some((p) => p.name === o.name && p.file !== o.file) ? " · " + o.file : ""),
            o.key,
          ),
      ),
    )
    model.dataset.options = signature
  }
  model.value = c.model
  pin.textContent = c.pin ? "Pinned " + c.pin : "Live " + (ref(c)?.match(/@.+/)?.[0] ?? "—")
  pin.title = c.pin ? "Follow latest" : "Pin this revision"
}
export function pick(c: any, key: string) {
  c.model = key
  c.pin = ""
  save()
  touch(c.id)
  emit("file", options().find((o) => o.key === key)?.file)
}
export function pin(c: any) {
  c.pin = c.pin ? "" : ref(c)
  save()
  touch(c.id)
}
export function settings(c: any) {
  const form = h("form", { class: "setting" })
  const dialog = h("dialog", {}, form)
  const values = { ...defaults, ...c.settings }
  form.append(h("b", null, "Generation settings"))
  for (const [name, value] of Object.entries(values))
    form.append(
      h(
        "label",
        null,
        name,
        h("input", {
          type: "number",
          step: name === "temperature" ? "any" : 1,
          min: name === "max_tokens" ? 1 : 0,
          required: true,
          name,
          value,
        }),
      ),
    )
  form.append(
    h("button", { class: "btn pri" }, "Apply"),
    h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, "Cancel"),
  )
  form.onsubmit = (e: Event) => {
    e.preventDefault()
    c.settings = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, Number(v)]))
    save()
    dialog.close()
  }
  dialog.onclose = () => dialog.remove()
  document.body.append(dialog)
  dialog.showModal()
}
function runs(): Answer[] {
  return [...S.objs.values()].flatMap((o) =>
    o.type === "chat" ? o.msgs.flatMap((m: any) => m.runs ?? []) : [],
  )
}
// Only the chosen answer branch. File diffs, tool results, uploaded images
// and the other messages in this conversation never enter a metrics export.
export function chatTurn(answer: Answer, call?: string) {
  let prompt = ""
  for (const o of S.objs.values()) {
    if (o.type !== "chat") continue
    const message = o.msgs.find((m: any) => m.runs?.includes(answer))
    if (message) {
      prompt = message.prompt || ""
      break
    }
  }
  const parts = []
  for (const p of answer.parts) {
    if (p.t === "text") {
      // Earlier Relay versions saved paragraphs without their invocation ID.
      if (!call || p.invocationId === call || answer.invocations.length === 1)
        parts.push({ t: "text", md: p.md, invocationId: p.invocationId })
    } else if (p.t === "tool" && (!call || p.callId?.startsWith("call_" + call + "_"))) {
      parts.push({ t: "tool", name: p.name, input: p.input, lang: p.lang, state: p.state, callId: p.callId })
    }
  }
  return { prompt, parts }
}

export function snapshot() {
  return {
    runs: runs().map((a) => ({ id: a.id, mode: a.mode, status: a.status, ...instruments(a) })),
    selected: selection?.id,
  }
}
export function inspect(c: any, m: any, open = false) {
  select(m.runs?.[m.bi])
  save()
  if (open) openTab("metrics", null, { side: true, from: tabFor("chat", c.id).key })
}
export function branch(c: any, m: any) {
  const child = mkChat("Branch · " + c.title)
  child.mode = c.mode
  child.model = c.model
  child.settings = c.settings
  child.msgs = c.msgs.slice(0, m.n + 1).map((row: any) => {
    const copy = { ...DOCS.msg(c, row), id: uid("m") }
    copy.branches.flat().forEach((p: any) => (p._c = child.id))
    copy.runs = row.runs?.map((a: Answer, k: number) => ({ ...a, id: uid("r"), parts: copy.branches[k] }))
    return copy
  })
  openTab("chat", child.id)
  select(child.msgs.at(-1)?.runs?.[m.bi])
  save()
}
export function compare(c: any, m: any) {
  S.comparison = { c, m }
  openTab("comparison", null, { side: true, from: tabFor("chat", c.id).key })
  emit("compare")
}

async function pageTool(run: any, e: Wire) {
  const signal = run.ctl.signal
  signal.throwIfAborted()
  let result
  try {
    const spec = RelayCore.TOOL_BY_NAME[e.name]
    if (!Object.hasOwn(TOOLS, e.name) || !spec) throw Error("Unknown Relay tool")
    const r = await TOOLS[e.name](
      run,
      e.arguments,
      { callId: e.call_id, signal },
      run.reducer.tools.get(e.call_id),
    )
    result = { ok: true, output: String(r.output ?? "") }
  } catch (error: any) {
    result = { ok: false, output: String(error.message) }
  }
  const response = await fetch("/api/page-result", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: e.id, ...result }),
    signal,
  })
  if (!response.ok) throw Error("Could not return Relay result")
}
export async function generate(run: any, images: any[]) {
  const { c, m } = run,
    signal = run.ctl.signal
  const mode = ref(c)
  if (!mode) throw Error("Select a published inference mode")
  const a: Answer = {
    id: uid("r"),
    mode,
    permission: c.mode,
    parts: run.parts,
    invocations: [],
    status: "running",
    settings: { ...defaults, ...c.settings },
  }
  ;(m.runs ??= [])[m.bi] = a
  select(a)
  const reduce = reduceTurn(a, run.reducer)
  const messages = c.msgs.slice(0, m.n).map((row: any) => {
    const text = curParts(row)
      .map((p: any) => (p.t === "text" ? p.md : p.t === "tool" ? "[" + p.name + " " + p.state + "]" : null))
      .filter(Boolean)
      .join("\n")
    const objects = curParts(row)
      .map((p: any) => p.aid || p.did || p.wid)
      .filter(Boolean)
    return { role: row.role === "agent" ? "assistant" : "user", content: [text, ...objects].join("\n") }
  })
  const workspace = [
    RelayCore.buildContext({ mode: c.mode, objects: [...S.objs.values()].reverse(), attached: images }),
  ]
  for (const im of images)
    workspace.push("Attached " + im.id + " (pixel statistics only) " + statsYaml(await analyzeImage(im)))
  try {
    await stream(
      {
        mode,
        ...a.settings,
        permission: c.mode,
        child: !!c.parent,
        messages,
        workspace: workspace.join("\n"),
      },
      signal,
      async (e) => {
        reduce(e)
        if (e.type === "tool.ask") {
          const card = run.parts.find((p: any) => p.actionId === e.id)
          const approved = await run.waitFor(card, signal)
          if (!signal.aborted)
            await store.dispatch(api.endpoints.decide.initiate({ id: e.id, approved })).unwrap()
        }
        if (e.type === "tool.page") await pageTool(run, e)
        if (e.type === "tool.result") store.dispatch(api.util.invalidateTags(["Project"]))
        if (e.type === "program.event" || e.type === "program.result" || e.type === "inference.complete")
          logEv(c, m, e.type, e, "meta", e.channel || e.program || e.id)
        if (selection === a && e.type !== "tool.delta" && e.type !== "text.delta") emit("metrics")
      },
    )
    if (a.invocations.at(-1)?.complete?.finish_reason === "length")
      run.parts.push({ t: "note", text: "Token limit reached", v: 1 })
  } catch (error) {
    a.status = signal.aborted ? "stopped" : "error"
    run.ctl.abort()
    throw error
  } finally {
    emit("metrics")
  }
}

export function publishWidget(spec: any) {
  try {
    const { props, state } = RelayCore.normalizeWidget(spec.kind, spec.props)
    const w = {
      id: uid("w"),
      type: "widget",
      title: String(spec.title ?? spec.kind),
      kind: spec.kind,
      props,
      state,
      location: "tile",
      created: Date.now(),
    }
    S.objs.set(w.id, w)
    emit("objs")
    openTab("widget", w.id, { side: true })
    save()
  } catch (e: any) {
    toast(e.message, true)
  }
}
