import { useState } from "react"
import { Undo2, Save, FileDiff, RefreshCcw, FileCode2 } from "lucide-react"
import type { SourceFile } from "./shared"
import { api, store } from "./api"
import { Editor } from "./Editor"
import { Diff } from "./Chat"

export type Draft = { source: string; hash: string }
export function Program({
  file: f,
  draft,
  change,
}: {
  file: SourceFile
  draft?: Draft
  change: (d?: Draft) => void
}) {
  const [diff, setDiff] = useState(false)
  const [publish, { isLoading, error, reset }] = api.useSaveMutation()
  const source = draft?.source ?? f.source
  const conflict = draft && draft.hash !== f.hash
  const fallback = f.error ? f.live : f.previous
  function edit(source: string) {
    reset()
    change(source === f.source ? undefined : { source, hash: draft?.hash ?? f.hash })
  }
  async function save(text = source) {
    if (conflict || isLoading) return
    const res = await publish({ name: f.name, source: text, hash: f.hash })
    if (res.data) {
      // Use the response immediately so a pending watch notification cannot flash stale text.
      store.dispatch(api.util.upsertQueryData("state", undefined, res.data))
      change(undefined)
      setDiff(false)
    }
  }
  const params = [...source.matchAll(/(?:param\s+|[(,]\s*)(\w+)(?::\s*\w+)?\s*=\s*(-?\d+(?:\.\d+)?)/g)]
  const refs = f.live?.modes ?? []
  const before = draft ? f.source : fallback?.source
  return (
    <section className="program">
      <div className="filebar">
        <FileCode2 size={16} />
        <b>{f.name}</b>
        {draft && <span className="dot" />}
        <span className="grow" />
        {before !== undefined && (
          <button className={diff ? "selected" : ""} title="Compare source" onClick={() => setDiff(!diff)}>
            <FileDiff size={16} />
          </button>
        )}
        {draft ? (
          <button
            title="Discard draft and reload disk"
            onClick={() => {
              change()
              reset()
              setDiff(false)
            }}
          >
            <RefreshCcw size={15} />
            Reload
          </button>
        ) : (
          fallback && (
            <button
              title="Restore last working source"
              disabled={isLoading}
              onClick={() => save(fallback.source)}
            >
              <Undo2 size={15} />
              Restore
            </button>
          )
        )}
        <button className="solid" disabled={!draft || !!conflict || isLoading} onClick={() => save()}>
          <Save size={14} />
          Publish
        </button>
      </div>
      {error && <div className="error">{(error as any).data?.error ?? "Save failed"}</div>}
      {conflict && <div className="error">File changed on disk. Compare your draft before reloading.</div>}
      {f.error && (
        <div className="error">
          {f.live ? "Using last good revision. " : ""}
          {f.error}
        </div>
      )}
      {diff && before !== undefined ? (
        <Diff before={before} after={source} />
      ) : (
        <Editor
          key={f.name}
          text={source}
          readOnly={isLoading}
          onChange={edit}
          save={() => {
            if (draft) void save()
          }}
          error={draft ? undefined : f.error}
        />
      )}
      <div className="statusbar">
        {params.map((m, j) => {
          const pos = m.index! + m[0].length - m[2].length
          return (
            <label key={j + "-" + m[2]}>
              {m[0].startsWith("param") ? "default " : ""}
              {m[1]}{" "}
              <input
                aria-label={m[0]}
                defaultValue={m[2]}
                type="number"
                step="any"
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur()
                }}
                onBlur={(e) => {
                  if (e.target.value)
                    edit(source.slice(0, pos) + e.target.value + source.slice(pos + m[2].length))
                  else e.target.value = m[2]
                }}
              />
            </label>
          )
        })}
        {refs.map((m) => (
          <code key={m.ref} title={m.programs.join(", ")}>
            {m.ref}
          </code>
        ))}
      </div>
    </section>
  )
}
