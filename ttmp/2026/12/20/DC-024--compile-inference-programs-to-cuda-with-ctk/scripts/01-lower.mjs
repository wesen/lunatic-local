// From the repo root run node path/to/01-lower.mjs.
// --probe writes a self-contained Python probe for a trusted Spark.
import { tk } from '../../../../../../tools/compiler-toolkit/packages/toolkit/src/index.ts'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const bits = x => new Uint32Array(new Float32Array([x]).buffer)[0]
const point = tk.ir('logit').use(tk.frag.cfg, tk.frag.ssa)
  .op('score', {args: 0})
  .op('scale', {args: 1, attrs: {factor: 'num'}})
  .op('clip', {args: 1, attrs: {lo: 'num', hi: 'num'}})
const ops = tk.ir('device-ops').use(tk.frag.cfg, tk.frag.ssa)
  .op('start', {args: 0, eval: () => []})
  .op('mul', {args: 1, attrs: {k: 'num'},
    eval: ([a], {k}) => [...a, {mul_bits: k}]})
  .op('bound', {args: 1, attrs: {lo: 'num', hi: 'num'},
    eval: ([a], {lo,hi}) => [...a, {clamp_bits: [lo,hi]}]})
const lower = tk.lower(point, ops, 'logit-device')
  .op('score', (v,b) => b.start())
  .op('scale', (v,b,[x]) => b.mul(x,bits(v.factor)))
  .op('clip', (v,b,[x]) => b.bound(x,bits(v.lo),bits(v.hi)))

function example(factor) {
  const m = point.module()
  m.fn('map', [], b => b.ret(b.clip(b.scale(b.score(), factor), -2, 2)))
  m.apply(tk.std.verifySSA)
  const device = lower.run(m)
  device.apply(tk.std.verifySSA)
  return device.run('map', [])
}
const cases = [0.5, 0.25, 0.5].map(example)
assert.deepEqual(cases[0], [{mul_bits:1056964608}, {clamp_bits:[3221225472,1073741824]}])
assert.deepEqual(cases[0], cases[2])
assert.notDeepEqual(cases[0], cases[1])
if (process.argv[2] === '--probe') {
  const script = readFileSync(new URL('./02-spark.py', import.meta.url), 'utf8')
  console.log(script.replace('# INSERT_CASES', 'cases = ' + JSON.stringify(cases)))
} else {
  console.log(JSON.stringify(cases))
}
