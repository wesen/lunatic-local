// Run from the repository root. Offline fixture only, no server.
import { readFileSync, readdirSync } from 'node:fs'
import { tk } from '../../../../../../tools/compiler-toolkit/packages/toolkit/src/index.ts'

const root = 'ttmp/2026/12/19'
const dir = readdirSync(root).find(p => p.startsWith('DC-002--'))
const histogram = new Map()
const ir = tk.ir('width-probe').use(tk.frag.cfg, tk.frag.ssa)
  .op('width', { eval: () => (row) => row.width })
  .op('count', { args: 1, eval: ([key]) => row => {
    const k = key(row)
    histogram.set(k, (histogram.get(k) ?? 0) + 1)
  } })
const mod = ir.module()
mod.fn('observe', [], b => b.ret(b.count(b.width())))
mod.apply(tk.std.verifySSA)
const observe = mod.run('observe', [])
const trace = readFileSync(root + '/' + dir + '/scripts/compiled.log', 'utf8')
for (const line of trace.split('\n')) {
  if (line.startsWith('TRACE ')) JSON.parse(line.slice(6)).rounds.forEach(observe)
}
console.log(Object.fromEntries(histogram))
