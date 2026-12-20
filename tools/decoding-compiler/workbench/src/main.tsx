import { useRef, useState, useLayoutEffect } from "react"
import { createRoot } from "react-dom/client"
import { Provider } from "react-redux"
import {
  MessageSquare,
  Plus,
  FileCode2,
  RefreshCw,
  FolderOpen,
  ArrowUp,
  Square,
  Trash2,
  X,
  Pin,
  Radio,
  SlidersHorizontal,
  PanelLeft,
  Layers3,
} from "lucide-react"
import { api, store, stream } from "./api"
import { type Permission, type Snapshot } from "./shared"
import { type Chat, type Answer, createChat, messages, reduceTurn } from "./run"
import { Conversation } from "./Chat"
import { Program, type Draft } from "./Program"
import { Inspector } from "./Inspector"
import "./relay/widgets.css"
import "./style.css"

function Workbench({ data }: { data: Snapshot }) {
  const key = "relay.history." + data.projectId
  const [chats, setChats] = useState<Chat[]>(
    () => JSON.parse(localStorage.getItem(key) || "null") ?? [createChat()],
  )
  const [id, setId] = useState(chats[0].id)
  const chat = chats.find((c) => c.id === id)!
  const [warning, warn] = useState("")
  const [permission, policy] = useState<Permission>("ask")
  const [settings, configure] = useState({ temperature: 0, seed: 42, max_tokens: 4096 })
  const [advanced, toggle] = useState(false)
  const [collapse, hide] = useState(false)
  const [active, select] = useState<Answer>()
  const [prompt, type] = useState("")
  const [busy, working] = useState(false)
  const abort = useRef<AbortController | null>(null)
  const log = useRef<HTMLDivElement>(null)
  const bottom = useRef(true)
  const [refresh] = api.useRefreshMutation()
  const [save] = api.useSaveMutation()
  const { data: paths } = api.useFilesQuery()
  const [path, open] = useState("")
  const project = api.useFileQuery(path, { skip: !path })
  const [drafts, setDrafts] = useState<Record<string, Draft | undefined>>({})
  const [pinned, pin] = useState("")
  const [mode, pick] = useState(localStorage.getItem("relay.mode") ?? "trace.inference/Trace")
  const options = data.files.flatMap(
    (f) => f.live?.modes.map((m) => ({ ...m, file: f.name, key: f.name + "/" + m.name })) ?? [],
  )
  const available = data.files.flatMap((f) => [...(f.live?.modes ?? []), ...(f.previous?.modes ?? [])])
  const choice = options.find((o) => o.key === mode) ?? options[0]
  const ref = pinned || choice?.ref
  const ready = available.some((m) => m.ref === ref)
  const [filename, show] = useState(choice?.file)
  const file = data.files.find((f) => f.name === filename) ?? data.files[0]
  const last = chat.turns.at(-1)
  const inspected = active ?? last?.answers[last.index]
  useLayoutEffect(() => {
    if (bottom.current && log.current) log.current.scrollTop = log.current.scrollHeight
  })
  function commit(next = chats) {
    setChats([...next])
    try {
      localStorage.setItem(key, JSON.stringify(next))
    } catch {
      warn("Chat history exceeds local storage. Delete old chats to save.")
    }
  }
  function navigate(c: Chat) {
    setId(c.id)
    select(undefined)
    type("")
    bottom.current = true
  }
  function add(c: Chat) {
    commit([c, ...chats])
    navigate(c)
  }
  async function createFile() {
    const name = window.prompt("New program filename", "experiment.inference")
    if (!name) return
    const source =
      file?.source
        .replace(/\bmode (\w+)/g, "mode $1Copy")
        .replace(/\buse (\w+)(?=\s+prompt\s*\{)/g, "use $1Copy") ?? ""
    const res = await save({ name, source, hash: "" })
    if (res.data) {
      show(name)
      open("")
    } else warn((res.error as any)?.data?.error ?? "Could not add source")
  }
  async function send(retry = false) {
    if (busy || !ready || (!retry && !prompt.trim())) return
    bottom.current = true
    const ctl = new AbortController()
    abort.current = ctl
    working(true)
    if (!retry) {
      if (!chat.turns.length) chat.title = prompt.trim().split("\n")[0]
      chat.turns.push({ prompt: prompt.trim(), answers: [], index: 0 })
      type("")
    }
    const turn = chat.turns.at(-1)!
    const answer: Answer = { mode: ref, permission, parts: [], status: "running", invocations: [], settings }
    turn.index = turn.answers.push(answer) - 1
    select(answer)
    const apply = reduceTurn(answer)
    let frame = 0
    try {
      await stream(
        {
          mode: ref,
          permission,
          ...settings,
          messages: [...messages(chat.turns.slice(0, -1)), { role: "user", content: turn.prompt }],
        },
        ctl.signal,
        (e) => {
          apply(e)
          if (e.type === "tool.result") store.dispatch(api.util.invalidateTags(["Project"]))
          if (!frame)
            frame = requestAnimationFrame(() => {
              setChats([...chats])
              frame = 0
            })
        },
      )
    } catch (e: any) {
      apply({ type: ctl.signal.aborted ? "turn.stopped" : "turn.error", message: e.message })
    } finally {
      cancelAnimationFrame(frame)
      working(false)
      abort.current = null
      commit()
    }
  }
  const remove = () => {
    if (!window.confirm("Delete this conversation and its measurements?")) return
    const rest = chats.filter((c) => c !== chat)
    if (!rest.length) rest.push(createChat())
    commit(rest)
    navigate(rest[0])
  }
  return (
    <div className={"workspace " + (collapse ? "compact" : "")}>
      <header>
        <button title="Toggle sidebar" onClick={() => hide(!collapse)}>
          <PanelLeft size={18} />
        </button>
        <div className="brand">
          <Layers3 size={24} />
          Relay
        </div>
        <span className="subtitle">Inference workbench</span>
        <span className="grow" />
        <div className="status">
          <i className={options.length ? "online" : ""} />
          {options.length} modes · Qwen4
        </div>
        <button
          title="Refresh project and retry publication"
          onClick={() => {
            refresh()
            store.dispatch(api.util.invalidateTags(["Project"]))
          }}
        >
          <RefreshCw size={15} />
        </button>
      </header>
      {!collapse && (
        <aside>
          <button className="new" disabled={busy} onClick={() => add(createChat())}>
            <Plus size={17} />
            New chat
          </button>
          <h5>Conversations</h5>
          <nav>
            {chats.map((c) => (
              <button
                key={c.id}
                disabled={busy}
                className={c === chat ? "active" : ""}
                onClick={() => navigate(c)}
              >
                <MessageSquare size={15} />
                <span>{c.title}</span>
              </button>
            ))}
          </nav>
          <h5>
            Programs <span className="grow" />
            <button title="Duplicate as new source" onClick={createFile}>
              <Plus size={15} />
            </button>
          </h5>
          <nav>
            {data.files.map((f) => (
              <button
                key={f.name}
                className={f === file && !path ? "active" : ""}
                onClick={() => {
                  show(f.name)
                  open("")
                }}
              >
                <FileCode2 size={15} />
                <span>{f.name}</span>
                {f.error || drafts[f.name] ? <i className="dot" /> : null}
              </button>
            ))}
          </nav>
          <h5>
            <FolderOpen size={14} />
            {data.project}
          </h5>
          <nav>
            {paths?.map((p) => (
              <button key={p} className={path === p ? "active" : ""} onClick={() => open(p)}>
                <FileCode2 size={14} />
                <span>{p}</span>
              </button>
            ))}
          </nav>
          <div className="grow" />
          <div className="note">
            <Radio size={16} />
            Watching .inference files
          </div>
        </aside>
      )}
      <main>
        <div className="bar">
          <label>
            Mode{" "}
            <select
              aria-label="Inference mode"
              value={choice?.key ?? ""}
              onChange={(e) => {
                const m = options.find((o) => o.key === e.target.value)!
                pin("")
                pick(m.key)
                localStorage.setItem("relay.mode", m.key)
                show(m.file)
                open("")
              }}
            >
              {options.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.name}
                  {options.some((o) => o.name === m.name && o.key !== m.key) ? " · " + m.file : ""}
                </option>
              ))}
            </select>
          </label>
          <button
            className={"pin " + (pinned ? "fixed" : "")}
            disabled={!ref}
            title={pinned ? "Follow latest" : "Pin this revision"}
            onClick={() => pin(pinned ? "" : ref)}
          >
            {pinned ? <Pin size={14} /> : <Radio size={14} />}
            {pinned || "Live @" + (ref?.split("@")[1] ?? "—")}
          </button>
          {data.files.find((f) => f.name === choice?.file)?.error && <small>Last good</small>}
          <span className="grow" />
          <button title="Delete chat" onClick={remove} disabled={busy}>
            <Trash2 size={15} />
          </button>
        </div>
        {(!ready || warning || data.warning) && (
          <div className="error" onClick={() => warn("")}>
            {warning || data.warning || "Revision unavailable. Select a published mode."}
          </div>
        )}
        <div
          className="log"
          ref={log}
          onScroll={(e) => {
            const el = e.currentTarget
            bottom.current = el.scrollHeight - el.scrollTop - el.clientHeight <= 2
          }}
        >
          {!last && (
            <div className="intro">
              <Layers3 size={38} />
              <h1>Test a mode in chat</h1>
              <p>
                Try a coding task in <b>{data.project}</b>. Inspect each model call and compare replies across
                revisions.
              </p>
              {[
                "Inspect the project and explain how to run the tests.",
                "Run the tests, fix the bug, then verify the change.",
                "Show a table of line counts per file using show_widget.",
              ].map((s) => (
                <button key={s} onClick={() => type(s)}>
                  {s}
                </button>
              ))}
            </div>
          )}
          {chat.turns.map((t, i) => (
            <Conversation
              key={chat.id + i}
              turn={t}
              selected={inspected}
              inspect={select}
              busy={busy}
              last={last === t}
              retry={() => send(true)}
              choose={(j) => {
                t.index = j
                select(t.answers[j])
                commit()
              }}
              branch={() =>
                add({
                  ...createChat(),
                  title: "Branch · " + chat.title,
                  turns: structuredClone(chat.turns.slice(0, i + 1)),
                })
              }
            />
          ))}
        </div>
        <div className="composer">
          {advanced && (
            <div className="settings">
              {Object.entries(settings).map(([k, v]) => (
                <label key={k}>
                  {k}
                  <input
                    type="number"
                    step="any"
                    value={v}
                    onChange={(e) => configure({ ...settings, [k]: Number(e.target.value) })}
                  />
                </label>
              ))}
            </div>
          )}
          <textarea
            aria-label="Chat message"
            placeholder="Ask Relay to inspect, edit or test code…"
            rows={3}
            value={prompt}
            onChange={(e) => type(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                void send()
              }
            }}
          />
          <div className="row">
            <select
              title="Tool permission"
              value={permission}
              onChange={(e) => policy(e.target.value as Permission)}
              disabled={busy}
            >
              <option value="ask">Ask before tools</option>
              <option value="read">Read-only</option>
              <option value="auto">Auto-approve</option>
            </select>
            <button
              title="Generation settings"
              className={advanced ? "selected" : ""}
              onClick={() => toggle(!advanced)}
            >
              <SlidersHorizontal size={16} />
            </button>
            <span className="grow" />
            <small>{busy ? "Running " + last?.answers[last.index].mode : "↵ Send"}</small>
            {busy ? (
              <button className="submit" title="Stop" onClick={() => abort.current?.abort()}>
                <Square size={16} />
              </button>
            ) : (
              <button
                className="submit"
                title="Send"
                disabled={!ready || !prompt.trim()}
                onClick={() => send()}
              >
                <ArrowUp size={20} />
              </button>
            )}
          </div>
        </div>
      </main>
      <div className="lab">
        {path ? (
          <section className="program">
            <div className="filebar">
              {path}
              <span className="grow" />
              Project file
              <button onClick={() => open("")}>
                <X size={16} />
              </button>
            </div>
            <pre className="project">
              {project.currentData?.text ?? (project.error ? "Cannot read file" : "Loading…")}
            </pre>
          </section>
        ) : file ? (
          <Program
            key={file.name}
            file={file}
            draft={drafts[file.name]}
            change={(d) => setDrafts((old) => ({ ...old, [file.name]: d }))}
          />
        ) : (
          <div className="empty">Add a .inference file to get started.</div>
        )}
        <Inspector answer={inspected} />
      </div>
    </div>
  )
}
function App() {
  const { data, error } = api.useStateQuery()
  return data ? (
    <Workbench data={data} />
  ) : (
    <p>{error ? "Cannot reach the workbench" : "Loading programs…"}</p>
  )
}
createRoot(document.getElementById("root")!).render(
  <Provider store={store}>
    <App />
  </Provider>,
)
