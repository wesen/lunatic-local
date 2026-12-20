import { useState } from "react"
import Markdown from "react-markdown"
import gfm from "remark-gfm"
import {
  Check,
  Columns2,
  GitBranch,
  RotateCw,
  Terminal,
  FileCode2,
  Activity,
  ChevronLeft,
  ChevronRight,
  X,
} from "lucide-react"
import { api } from "./api"
import { diffLines } from "./relay/core.js"
import { Widget } from "./Inspector"
import { totals, type Answer, type Exchange } from "./run"

export function Diff({ before, after }: { before: string; after: string }) {
  return (
    <pre className="diff">
      {diffLines(before, after).map(([mark, line], j) => (
        <div key={j} className={mark === "+" ? "add" : mark === "-" ? "del" : ""}>
          {mark} {line}
        </div>
      ))}
    </pre>
  )
}

function Tool({ part: p }: { part: any }) {
  const [decide, { error, isLoading }] = api.useDecideMutation()
  const ask = p.state === "ask"
  const command = p.args?.command
  return (
    <div className={"tool " + p.state}>
      <details open={ask || p.state === "err" || !!p.diff}>
        <summary>
          {command ? <Terminal size={15} /> : <FileCode2 size={15} />} <b>{p.name}</b>
          <code>{String(command ?? p.args?.path ?? p.args?.title ?? "")}</code>
          <span className="grow" />
          <small>{ask ? "Review" : p.state}</small>
        </summary>
        {p.diff ? <Diff {...p.diff} /> : <pre>{JSON.stringify(p.args, null, 2)}</pre>}
        {p.output && <pre>{p.output}</pre>}
      </details>
      {p.name === "show_widget" && p.state === "ok" && <Widget spec={p.args} />}
      {ask && (
        <div className="row actions">
          <button className="solid" disabled={isLoading} onClick={() => decide({ id: p.id, approved: true })}>
            <Check size={14} />
            Approve
          </button>
          <button disabled={isLoading} onClick={() => decide({ id: p.id, approved: false })}>
            <X size={14} />
            Decline
          </button>
          {error && <span className="error">Decision failed</span>}
        </div>
      )}
    </div>
  )
}

function Response({ answer: a, inspect, active }: { answer: Answer; inspect: () => void; active: boolean }) {
  const t = totals(a)
  return (
    <article>
      <button className={"byline " + (active ? "current" : "")} title="Inspect this answer" onClick={inspect}>
        <span className="mini">R</span> Relay <code>{a.mode}</code>
        <span className="grow" />
        <Activity size={15} />
      </button>
      {a.parts.map((p, j) =>
        p.t === "tool" ? (
          <Tool key={j} part={p} />
        ) : p.md ? (
          <div key={j} className="md">
            <Markdown remarkPlugins={[gfm]} disallowedElements={["img"]}>
              {p.md}
            </Markdown>
          </div>
        ) : null,
      )}
      {a.error && <div className="error">{a.error}</div>}
      {a.status === "running" && !a.parts.some((p) => p.state === "ask") && (
        <span className="running">Generating…</span>
      )}
      {a.status === "stopped" && <span className="dim">Stopped</span>}
      {a.invocations.at(-1)?.complete?.finish_reason === "length" && (
        <span className="error">Token limit reached</span>
      )}
      {t.tokens > 0 && (
        <div className="metrics">
          <span>{t.tokens} tokens</span>
          <span>{t.rate.toFixed(1)} tok/s</span>
          <span>{t.seconds.toFixed(2)}s run</span>
          <span>{t.cached} cached</span>
        </div>
      )}
    </article>
  )
}

type Props = {
  turn: Exchange
  last: boolean
  busy: boolean
  selected?: Answer
  choose: (k: number) => void
  inspect: (a: Answer) => void
  branch: () => void
  retry: () => void
}
export function Conversation({ turn: t, last, busy, selected, choose, inspect, branch, retry }: Props) {
  const [compare, setCompare] = useState(false)
  const versions = t.answers.length
  const indexes = compare && versions > 1 ? [t.index || 1, t.index ? t.index - 1 : 0].reverse() : [t.index]
  return (
    <section className="exchange">
      <div className="question">{t.prompt}</div>
      <div className={indexes.length > 1 ? "compare" : ""}>
        {indexes.map((k) => {
          const a = t.answers[k]
          return (
            <div key={k}>
              {indexes.length > 1 && (
                <div className="subrow">
                  v{k + 1} · {a.permission} · T {a.settings.temperature} · seed {a.settings.seed} · limit{" "}
                  {a.settings.max_tokens}
                </div>
              )}
              <Response answer={a} active={selected === a} inspect={() => inspect(a)} />
            </div>
          )
        })}
      </div>
      <div className="row versions">
        {versions > 1 && (
          <>
            <button
              title="Previous version"
              disabled={busy || !last || !t.index}
              onClick={() => choose(t.index - 1)}
            >
              <ChevronLeft size={14} />
            </button>
            {t.index + 1} / {versions}
            <button
              title="Next version"
              disabled={busy || !last || t.index === versions - 1}
              onClick={() => choose(t.index + 1)}
            >
              <ChevronRight size={14} />
            </button>
            <button onClick={() => setCompare(!compare)}>
              <Columns2 size={14} />
              {compare ? "Single" : "Compare"}
            </button>
          </>
        )}
        {last && (
          <button disabled={busy} onClick={retry}>
            <RotateCw size={14} />
            Regenerate
          </button>
        )}
        <button disabled={busy} onClick={branch}>
          <GitBranch size={14} />
          Branch
        </button>
      </div>
    </section>
  )
}
