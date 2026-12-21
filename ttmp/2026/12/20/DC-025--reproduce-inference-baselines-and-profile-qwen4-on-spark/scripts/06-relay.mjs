// Synthetic chat with the production turn loop and Relay's artifact tools.
// Run from a pinned Spark checkout with 05-typed.py relay.
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const root = resolve('tools/decoding-compiler/workbench')
const load = path => import(pathToFileURL(resolve(root, path)).href)
const { Engine } = await load('server/engine.ts')
const { runTurn, decisions, results } = await load('server/turn.ts')

// Only the checked-in tool implementations execute here. Use a deterministic
// workspace ID and in-memory storage in place of the browser's persistence.
const noop = () => {}
const page = runInNewContext(readFileSync(resolve(root, 'public/js/tools.js'), 'utf8') + '\nTOOLS', {
  RelayCore: globalThis.RelayCore, S: { objs: new Map() }, uid: () => 'a1',
  ST: { saveCode: noop, saveObj: noop, loadCode: (a, i) => a.versions[i].code },
  narrow: () => true, emit: noop, logEv: noop, touch: noop,
})
const allowed = new Set(['create_artifact', 'read_artifact', 'update_artifact'])
const engine = new Engine(process.argv[2], readFileSync(0, 'utf8'))
const prefs = { mode: process.argv[3], permission: 'ask', seed: 42, temperature: 0, max_tokens: 8192 }
const prompts = [
  'Make a small Sudoku game with create_artifact, titled Sudoku. A single offline HTML file, concise JS. Use the fixed puzzle 530070000600195000098000060800060003400803001700020006060000280000419005000080079 where 0 is empty. Use 81 divs with data-i="0" to data-i="80" in row-major order. Clicking an empty cell selects it. Keyboard digits enter the value, Backspace clears. Keep givens locked. Reject row, column or box duplicates before changing a cell. No other tools. After creation just say Done.',
  'Revise the same artifact a1. Use read_artifact and update_artifact only. Preserve the puzzle, data-i attributes, duplicate rejection, keyboard input and givens. Add a Pencil button with id pencil to toggle notes. In pencil mode, pressing digits toggles multiple small notes displayed together on an empty cell, which must survive selecting another cell. After the update just say Done.',
]
const output = obj => console.log(JSON.stringify(obj))
// Fix the system prefix across turns. Put changed object IDs into the
// assistant transcript, preserving all preceding messages byte for byte.
const workspace = globalThis.RelayCore.buildContext({ mode: prefs.permission })
const messages = []
for (const [turn, content] of prompts.entries()) {
  messages.push({ role: 'user', content })
  let answer = '', index = 0
  const ids = []
  const start = performance.now()
  const us = () => Math.round(1000 * (performance.now() - start))
  const capture = {
    async *infer(body, signal) {
      const row = { kind: 'call', turn, index: index++, start_us: us(), ids: [], results: [],
                    deltas: [], tools: [], complete_ids: true }
      let buf = ''
      for await (const e of engine.infer(body, signal)) {
        const at = us()
        if (e.type === 'text.delta') {
          answer += e.text
          if (e.text.trim()) row.first_text_us ??= at
        }
        if (e.type === 'tool.delta') {
          buf = (e.first ? '' : buf) + e.text
          row.deltas.push(at)
          if (/<!doctype html/i.test(buf)) row.first_code_us ??= at
        }
        if (e.type === 'tool.call') row.tools.push({ at, name: e.name, arguments: e.arguments })
        if (e.type === 'program.event' && e.channel === 'token') {
          row.complete_ids &&= row.ids.length === e.value.i
          row.ids.push(e.value.id)
        }
        if (e.type === 'program.result') {
          row.complete_ids &&= !e.lost && !e.dropped
          row.results.push(e)
        }
        if (e.type === 'inference.complete') {
          row.complete_ids &&= row.results.length > 0 && row.ids.length === e.usage.completion_tokens
          output({ ...row, body, complete: e, end_us: at })
        }
        yield e
      }
    }
  }
  const requests = new Map()
  const emit = e => {
    if (e.type === 'tool.proposed') requests.set(e.id, e.name)
    if (e.type === 'tool.ask') decisions.get(e.id)(allowed.has(requests.get(e.id)))
    if (e.type === 'tool.page') {
      const done = results.get(e.id)
      if (!allowed.has(e.name)) return done({ ok: false, output: 'Unavailable' })
      page[e.name]({ c: { id: 'example' }, insertAfter: noop }, e.arguments, { callId: e.call_id })
        .then(r => done({ ok: true, output: r.output }))
        .catch(err => done({ ok: false, output: err.message }))
    }
    if (e.type === 'tool.result') {
      const name = requests.get(e.id)
      answer += '\n[' + name + ' ' + e.state + ']\n'
      if (e.state === 'ok' && name === 'create_artifact') ids.push('a1')
      output({ kind: 'receipt', turn, at: us(), name: requests.get(e.id), state: e.state, output: e.output })
    }
  }
  await runTurn(capture, resolve(root, 'example'), { ...prefs, messages, workspace }, emit, new AbortController().signal)
  output({ kind: 'turn', turn, elapsed_us: us(), answer, prefs })
  messages.push({ role: 'assistant', content: [answer.trim(), ...ids].join('\n') })
}
