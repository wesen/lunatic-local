// A tiny compiler from a CTK decision tree to Rust. No JS in the server.
// The only possible result is a requested total width, including the anchor.
import { tk } from '../compiler-toolkit/packages/toolkit/src/index.ts'
import { readFileSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const policy = tk.ir('request-width').use(tk.frag.cfg, tk.frag.ssa)
  .op('width', { attrs: { n: 'u8' }, eval: (_, { n }) => () => n })
  .op('extended', {
    args: 2, attrs: { atLeast: 'u8' },
    eval: ([yes, no], { atLeast }) => (ext, ema) => (ext >= atLeast ? yes : no)(ext, ema)
  })
  .op('low', {
    args: 2, attrs: { threshold: 'num' },
    eval: ([yes, no], { threshold }) => (ext, ema) =>
      (Math.fround(ema) < Math.fround(threshold) ? yes : no)(ext, ema)
  })

// Check the requested extent under the facts on each path, not merely
// the set of literal widths. This IR is constructed locally by this file.
const check = tk.pass('available-rows').run(f => {
  if (f.blocks.length !== 1 || f.params.length || f.values('ret').length !== 1)
    throw Error('expected a closed decision tree')
  function walk(v, rows) {
    if (v.is('width')) {
      if (![4, 8, 12, 16].includes(v.n) || v.n > rows)
        throw Error('requested ' + v.n + ' with only ' + rows + ' initialized rows')
    } else if (v.is('extended')) {
      if (![12, 16].includes(v.atLeast)) throw Error('unsupported extension threshold')
      walk(v.arg(0), Math.max(rows, v.atLeast))
      walk(v.arg(1), rows)
    } else if (v.is('low')) {
      if (!Number.isFinite(v.threshold) || v.threshold < 0 || v.threshold > 32)
        throw Error('invalid decision threshold')
      walk(v.arg(0), rows)
      walk(v.arg(1), rows)
    } else throw Error('forbidden op ' + v.kind)
  }
  walk(f.values('ret')[0].arg(0), 8)
})

const indent = code => code.split('\n').map(line => '    ' + line).join('\n')
const branch = (test, yes, no) => {
  const otherwise = no.startsWith('if ') ? no : '{\n' + indent(no) + '\n}'
  return 'if ' + test + ' {\n' + indent(yes) + '\n} else ' + otherwise
}
const rust = tk.ir('rust-width-expr').use(tk.frag.cfg, tk.frag.ssa)
  .op('literal', { attrs: { n:'u8' }, eval: (_, {n}) => String(n) })
  .op('branch', { args:2, attrs:{test:'str'},
    eval: ([yes,no], {test}) => branch(test,yes,no) })
const lower = tk.lower(policy, rust, 'emit-rust')
  .op('width', (v,b) => b.literal(v.n))
  .op('extended', (v,b,[yes,no]) => b.branch(yes,no, 'ext_w >= ' + v.atLeast))
  .op('low', (v,b,[yes,no]) => b.branch(yes,no, 'score < ' + v.threshold + '_f32'))

// Check the fixed-draft operation that the single-slot DFlash backend fuses.
// Every binary prefix visible to the finite observer is covered. Longer
// proposals have identical finite observations once the horizon is reached.
import { Infer, compile } from './calculus/ir.ts'
import { H } from './calculus/model.ts'
import { seal } from './calculus/proof.ts'
const verified = new Set()
function qualify(width) {
  const n = Math.min(width - 1, H)
  if (verified.has(n)) return
  for (let bits = 0; bits < 2 ** n; bits++) {
    const m = Infer.module()
    m.fn('block', [], b => {
      let k = b.draw() // bonus
      for (let i = n - 1; i >= 0; i--) {
        const joint = b.couple(b.draft(String((bits >> i) & 1)))
        k = b.verify(joint, k, b.idle())
      }
      b.ret(k)
    })
    const matrix = compile(m)
    assert.equal(matrix.fn('block').values('fixedDraw').length, n)
    seal(matrix.run('block'))
  }
  verified.add(n)
}

// GB10-041 fitted this cutoff on the first seed, before the held-out tests.
// Rust supplies either recent acceptance or predicted progress per unit work.
const routes = JSON.parse(readFileSync(new URL('routes.json', import.meta.url), 'utf8'))
for (const k of ['distinct','groups','mean_extra_repeats']) assert.ok(Number.isFinite(routes[k]))
// Repeated IDs in the added four rows range from zero through four.
for (const slope of [routes.groups, routes.distinct]) {
  for (const repeats of [0, 4]) {
    const cost = Math.fround(1 + Math.fround(Math.fround(slope) *
      Math.fround(repeats - Math.fround(routes.mean_extra_repeats))))
    assert.ok(Number.isFinite(cost) && cost > 0, 'invalid incremental work estimate')
  }
}
const src = policy.module()
for (const [name, cutoff] of [['request', 2.15], ['confidence', 1.6287028789520264]]) {
  src.fn(name, [], b => {
    b.loc('host.rs', 'DflashRound ' + name)
    const base = b.low(b.width(4), b.width(8), cutoff)
    b.ret(b.extended(b.width(16), b.extended(b.width(12), base, 12), 16))
  })
}
src.apply(tk.seq(tk.std.verifySSA, check))
const bad = policy.module()
bad.fn('uninitialized', [], b => b.ret(b.low(b.width(16), b.width(4), 2.15)))
assert.throws(() => bad.apply(check), /only 8 initialized/)
// The indexer can shorten any leaf to every positive smaller width.
for (const fn of src.fns) for (const leaf of fn.values('width'))
  for (let n = 1; n <= leaf.n; n++) qualify(n)
const choose = src.run('request', [])
const dst = lower.run(src).apply(tk.std.verifySSA)
const expr = dst.run('request', [])
const output = [
  '// Generated by tools/decoding-compiler/compile.mjs. Do not edit.',
  '/// The runner still applies verify_span and the existing context guards.',
  '#[inline]',
  'pub(crate) fn qwen4_verify_width(ext_w: usize, score: f32) -> usize {',
  indent(expr), '}', '',
  '#[inline]',
  'pub(crate) fn confidence_width(ext_w: usize, score: f32) -> usize {',
  indent(dst.run('confidence', [])), '}', '',
  '// GB10-028 fitted coefficients, normalized by incremental work.',
  'pub(crate) const DISTINCT: f32 = ' + Math.fround(routes.distinct).toString() + ';',
  'pub(crate) const GROUPS: f32 = ' + Math.fround(routes.groups).toString() + ';',
  'pub(crate) const MEAN_REPEATS: f32 = ' + Math.fround(routes.mean_extra_repeats).toString() + ';', '',
  '/// Lower the checked width into one existing fused target/commit operation.',
  'pub(crate) fn plan(ready: usize, ema: f32, pos: usize, budget: usize) -> super::DflashRound {',
  '    super::DflashRound::new(qwen4_verify_width(ready, ema), pos, budget)',
  '}', ''
].join('\n')

// Build test vectors from the source interpreter, using exact f32 bits.
// Include both neighbors of 2.15f32, +/- infinity, NaN and signed zero.
const bits = new Uint32Array(new Float32Array([2.15]).buffer)[0]
const boundary = new Uint32Array(new Float32Array([1.6287028789520264]).buffer)[0]
const values = [boundary-1,boundary,boundary+1,0,0x80000000,bits-1,bits,bits+1,0x7fc00000,0xff800000,0x7f800000]
const confidence = src.run('confidence', [])
let rows = []
for (let ext=0; ext<=32; ext++) {
  for (const raw of values) {
    const ema = new Float32Array(new Uint32Array([raw]).buffer)[0]
    rows.push([ext,raw,choose(ext,ema),confidence(ext,ema)].join(' '))
  }
}
const files = {'generated.rs': output, 'vectors.txt': rows.join('\n')+'\n'}
for (const [file, data] of Object.entries(files)) {
  const name = new URL('../../crates/cuda/src/host/' + file, import.meta.url)
  if (process.argv.includes('--check')) assert.equal(readFileSync(name,'utf8'),data)
  else writeFileSync(name,data)
}
console.log(String(src.fn('request')))
dst.fn('request').values('branch')[0].trace().print()
console.log(output, rows.length, 'source vectors. The invalid width policy was rejected.')

// Recorded native traces can contain deliberately injected first blocks.
// These are inputs to the verifier, not decisions by the policy.
const replay = process.argv.indexOf('--replay')
if (replay >= 0) {
  let checked = 0
  for (const line of readFileSync(process.argv[replay + 1], 'utf8').split('\n')) {
    if (!line.startsWith('TRACE ')) continue
    const item = JSON.parse(line.slice(6))
    for (const [i, r] of item.rounds.entries()) {
      if (r.forced ?? (!item.baseline && i === 0)) continue
      assert.equal(choose(r.available, r.ema), r.requested, 'position ' + r.position)
      checked++
    }
  }
  assert.ok(checked > 0)
  console.log(checked, 'native decisions matched')
}
