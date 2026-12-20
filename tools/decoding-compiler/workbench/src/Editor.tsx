import { useLayoutEffect, useRef } from "react"
import { basicSetup } from "codemirror"
import { EditorView, keymap } from "@codemirror/view"
import { EditorState } from "@codemirror/state"
import { StreamLanguage, syntaxHighlighting, HighlightStyle } from "@codemirror/language"
import { tags } from "@lezer/highlight"
import { autocompletion } from "@codemirror/autocomplete"
import { setDiagnostics } from "@codemirror/lint"
import hooks from "../../../../crates/inference-programs/schema.json"

const words =
  "program on use return output stream final mode param state counter histogram map if else emit pick native clamp inference prompt model generate".split(
    " ",
  )
const language = StreamLanguage.define({
  token(s) {
    if (s.eatSpace()) return null
    if (s.match("//")) {
      s.skipToEnd()
      return "comment"
    }
    if (s.match(/^"(?:[^"\\]|\\.)*"/)) return "string"
    if (s.match(/^\d+(\.\d+)?/)) return "number"
    if (s.match(/^[\w]+/)) {
      const w = s.current()
      if (words.includes(w)) return "keyword"
      if (Object.hasOwn(hooks, w)) return "variableName.function"
      if (/^(u32|f32|bool|[A-Z])/.test(w)) return "typeName"
      return "variableName"
    }
    s.next()
    return null
  },
})
const highlight = HighlightStyle.define([
  { tag: tags.keyword, color: "#f0a58a" },
  { tag: tags.comment, color: "#8b9d9d", fontStyle: "italic" },
  { tag: tags.string, color: "#b0da88" },
  { tag: tags.typeName, color: "#eaca83" },
  { tag: tags.number, color: "#d9a5ee" },
  { tag: tags.function(tags.variableName), color: "#78d4c4" },
])
const editorTheme = EditorView.theme(
  {
    "&": { height: "100%", backgroundColor: "#1e262b", color: "#dde6e8", fontSize: "13px" },
    ".cm-content": { padding: "12px 0", caretColor: "#ed986e" },
    ".cm-scroller": { fontFamily: "var(--c)", lineHeight: "1.64" },
    ".cm-gutters": { backgroundColor: "#1e262b", color: "#829199", border: "none" },
    ".cm-activeLine,.cm-activeLineGutter": { background: "#ffffff09" },
    ".cm-cursor": { borderLeftColor: "#ffffff" },
    ".cm-selectionBackground, &.cm-focused .cm-selectionBackground": { background: "#456070" },
    ".cm-foldGutter": { width: "14px" },
    "&.cm-focused": { outline: "none" },
    ".cm-tooltip": { background: "#27373d", color: "#e6eeec" },
  },
  { dark: true },
)
const choices = [...new Set([...words, ...Object.keys(hooks), ...Object.values(hooks).flat()])]
export function Editor({
  text,
  onChange,
  save,
  error,
  readOnly = false,
}: {
  text: string
  onChange?: (s: string) => void
  save?: () => void
  error?: string
  readOnly?: boolean
}) {
  const host = useRef<HTMLDivElement>(null),
    editor = useRef<EditorView | null>(null)
  const current = useRef({ onChange, save })
  current.current = { onChange, save }
  useLayoutEffect(() => {
    let changing = false
    const view = new EditorView({
      doc: text,
      parent: host.current!,
      extensions: [
        basicSetup,
        language,
        syntaxHighlighting(highlight),
        editorTheme,
        EditorState.readOnly.of(readOnly),
        keymap.of([
          {
            key: "Mod-s",
            run() {
              current.current.save?.()
              return true
            },
          },
        ]),
        autocompletion({
          override: [
            (ctx) => {
              const word = ctx.matchBefore(/\w*/)
              return !word || (!ctx.explicit && word.from === word.to)
                ? null
                : { from: word.from, options: choices.map((label) => ({ label })) }
            },
          ],
        }),
        EditorView.updateListener.of((u) => {
          if (u.docChanged && !changing) current.current.onChange?.(u.state.doc.toString())
        }),
      ],
    })
    editor.current = view
    const sync = (s: string) => {
      if (view.state.doc.toString() !== s) {
        changing = true
        view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: s } })
        changing = false
      }
    }
    syncText.current = sync
    return () => view.destroy()
  }, [readOnly])
  const syncText = useRef<(s: string) => void>(() => {})
  useLayoutEffect(() => {
    syncText.current(text)
    const v = editor.current!
    const pos = error?.match(/:(\d+):(\d+):/)
    const line = pos ? v.state.doc.line(Math.max(1, Math.min(v.state.doc.lines, +pos[1]))) : null
    const from = line && pos ? Math.min(line.to, line.from + Number(pos[2]) - 1) : 0
    if (line) v.dispatch({ effects: EditorView.scrollIntoView(from, { y: "center" }) })
    v.dispatch(
      setDiagnostics(
        v.state,
        error ? [{ from, to: line?.to ?? from, severity: "error", message: error }] : [],
      ),
    )
  }, [text, error])
  return <div className="editor" ref={host} />
}
