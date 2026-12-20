import { tk, type ModuleOf, type FnOf, type ValueOf } from '../../compiler-toolkit/packages/toolkit/src/index.ts'
import { prob, unit, seq, mix, add, type Kernel, type Q, type Law } from './rational.ts'
import { end, p1, mass, alphabet, draw, hot, table, maximal, checkJoint, verify } from './model.ts'
import { seal, compare, cutHolds } from './proof.ts'
import { finish } from './model.ts'

// Judgment values carry proof indices only in the source IR. Tests for
// equality are extensional over the declared domain, including both flags.
type Judgment = { pre: Kernel; plan: Kernel; post: Kernel }
function prove(pre: Kernel, plan: Kernel, post: Kernel): Judgment {
  if (!cutHolds(pre, plan, post)) throw Error('invalid continuation judgment')
  return { pre, plan, post }
}
function cut(l: Judgment, r: Judgment): Judgment {
  if (!cutHolds(l.post, unit, r.pre)) throw Error('CUT index mismatch')
  return { pre: l.pre, plan: seq(l.plan, r.plan), post: r.post }
}
function publish(j: Judgment): Kernel {
  if (!cutHolds(finish, unit, j.pre) || !cutHolds(finish, unit, j.post))
    throw Error('publish requires W on both sides')
  return j.plan
}

// SSA values denote pure kernels and joint *laws*, never realized draws.
// The toolkit checks builder shapes. The pass below checks semantic sorts.
export const Infer = tk
  .ir('infer')
  .use(tk.frag.cfg, tk.frag.ssa)
  .op('draft', { attrs: { p: 'str' }, eval: (_, { p }) => prob(p) })
  .op('couple', { args: 1, eval: ([q]) => maximal(q) })
  .op('idle', { eval: () => unit })
  .op('draw', { eval: () => draw })
  .op('verify', { args: 3, eval: ([j, a, b]) => verify(j, a, b) })
  .op('chain', { args: 2, eval: ([a, b]) => seq(a, b) })
  .op('ifHot', { args: 2, eval: ([a, b]) => hot(a, b) })
  .op('mixture', { args: 2, attrs: { p: 'str' }, eval: ([a, b], { p }) => mix(prob(p), a, b) })
  .op('table', { attrs: { rows: 'str' }, eval: (_, { rows }) => table(rows) })
  .op('seal', { args: 1, eval: ([k]) => k })
  .op('reference', { eval: () => finish })
  .op('wp', { args: 2, eval: ([k, w]) => seq(k, w) })
  .op('prove', { args: 3, eval: ([a, k, b]) => prove(a, k, b) })
  .op('cut', { args: 2, eval: ([l, r]) => cut(l, r) })
  .op('publish', { args: 1, eval: ([j]) => publish(j) })

type Sort = 'Proposal' | 'Joint' | 'Raw' | 'Exact' | 'Observer' | 'Judgment'
type Entry = { sort: Sort; den: unknown }
export type Source = ModuleOf<typeof Infer>
export function derive(f: FnOf<typeof Infer>) {
  if (
    f.ir !== Infer ||
    f.blocks.length !== 1 ||
    f.params.length ||
    f.values('ret').length !== 1 ||
    f.values().at(-1)?.kind !== 'ret'
  )
    throw Error('expected a closed straight-line function')
  const env = new Map<ValueOf<typeof Infer>, Entry>()
  for (const v of f.values()) {
    try {
      const inputs = v.args.map((x) => {
        const a = env.get(x)
        if (!a) throw Error('undefined operand')
        return a
      })
      function need(...expected: (Sort | 'Plan')[]) {
        if (expected.length !== inputs.length) throw Error('wrong arity')
        expected.forEach((e, i) => {
          const got = inputs[i].sort
          if (e === 'Plan' ? got !== 'Exact' && got !== 'Raw' : got !== e)
            throw Error('operand ' + i + ' expects ' + e + ', got ' + got)
        })
      }
      let sort: Sort
      switch (v.kind) {
        case 'ret':
          need('Exact')
          continue
        case 'draft':
          need()
          sort = 'Proposal'
          break
        case 'couple':
          need('Proposal')
          sort = 'Joint'
          break
        case 'idle':
        case 'draw':
          need()
          sort = 'Exact'
          break
        case 'table':
          need()
          sort = 'Raw'
          break
        case 'seal':
          need('Plan')
          sort = 'Exact'
          break
        case 'reference':
          need()
          sort = 'Observer'
          break
        case 'wp':
          need('Plan', 'Observer')
          sort = 'Observer'
          break
        case 'prove':
          need('Observer', 'Plan', 'Observer')
          sort = 'Judgment'
          break
        case 'cut':
          need('Judgment', 'Judgment')
          sort = 'Judgment'
          break
        case 'publish':
          need('Judgment')
          sort = 'Exact'
          break
        case 'verify':
        case 'chain':
        case 'mixture':
        case 'ifHot':
          if (v.kind === 'verify') need('Joint', 'Plan', 'Plan')
          else need('Plan', 'Plan')
          sort = inputs.some((i) => i.sort === 'Raw') ? 'Raw' : 'Exact'
          break
        default:
          throw Error('outside the calculus')
      }
      const den = v.spec.eval!(
        inputs.map((i) => i.den),
        v.attrs,
        {},
      )
      if (v.kind === 'couple') checkJoint(inputs[0].den as Q, den)
      if (v.kind === 'seal') seal(den)
      env.set(v, { sort, den })
    } catch (e) {
      throw Error(f.name + ' / ' + String(v) + ' / ' + (e as Error).message)
    }
  }
  return env
}
const checker = tk.pass('check-proofs').run((f) => {
  derive(f)
})

// Target semantics compute the two subprobability kernels directly,
// without enumerating pairs. The flag encodes the branch to take.
function part(q: Q, matched: boolean): Kernel {
  return (s) => {
    if (end(s)) return matched ? unit(s) : new Map()
    const out: Law = new Map(),
      h = s.slice(1),
      p = p1(h)
    for (const y of alphabet) {
      const py = mass(p, y),
        shared = py.min(mass(q, y))
      add(out, (matched ? '+' : '-') + h + y, matched ? shared : py.sub(shared))
    }
    return out
  }
}
function sum(a: Kernel, b: Kernel): Kernel {
  return (s) => {
    const out = new Map(a(s))
    for (const [t, w] of b(s)) add(out, t, w)
    return out
  }
}
// A fixed proposal leaves exactly one nonzero joint row. Tag the
// ordinary target draw with equality, retaining the match flag for select.
function fixedDraw(draft: string): Kernel {
  return (s) => {
    if (end(s)) return unit(s)
    const out: Law = new Map()
    for (const [t, w] of draw(s)) add(out, (t.endsWith(draft) ? '+' : '-') + t.slice(1), w)
    return out
  }
}
const Matrix = tk
  .ir('matrix')
  .use(tk.frag.cfg, tk.frag.ssa)
  .op('weight', { attrs: { p: 'str' }, eval: (_, { p }) => prob(p) })
  .op('fixedDraw', { attrs: { token: 'str' }, eval: (_, { token }) => fixedDraw(token) })
  .op('common', { args: 1, eval: ([q]) => part(q, true) })
  .op('residual', { args: 1, eval: ([q]) => part(q, false) })
  .op('sum', { args: 2, eval: ([a, b]) => sum(a, b) })
  .op('identity', { eval: () => unit })
  .op('target', { eval: () => draw })
  .op('observer', { eval: () => finish })
  .op('matmul', { args: 2, eval: ([a, b]) => seq(a, b) })
  .op('select', { args: 2, eval: ([a, b]) => hot(a, b) })
  .op('blend', { args: 2, attrs: { p: 'str' }, eval: ([a, b], { p }) => mix(prob(p), a, b) })
  .op('matrix', { attrs: { rows: 'str' }, eval: (_, { rows }) => table(rows) })

const lower = tk
  .lower(Infer, Matrix, 'erase-proofs')
  .op('draft', (v, b) => b.weight(v.p))
  .op('couple', (v, b, [q]) => {
    const d = v.args[0]
    if (d.is('draft') && (d.p === '0' || d.p === '1')) return b.fixedDraw(d.p)
    return b.sum(b.common(q), b.residual(q))
  })
  .op('idle', (_, b) => b.identity())
  .op('draw', (_, b) => b.target())
  .op('table', (v, b) => b.matrix(v.rows))
  .op('verify', (_, b, [j, yes, no]) => b.matmul(j, b.select(yes, no)))
  .op('chain', (_, b, [a, c]) => b.matmul(a, c))
  .op('ifHot', (_, b, [a, c]) => b.select(a, c))
  .op('mixture', (v, b, [a, c]) => b.blend(a, c, v.p))
  .op('seal', (_, b, [k]) => k)
  .op('reference', (_, b) => b.observer())
  .op('wp', (_, b, [k, w]) => b.matmul(k, w))
  .op('prove', (_, b, [_a, k]) => k)
  .op('cut', (_, b, [l, r]) => b.matmul(l, r))
  .op('publish', (_, b, [k]) => k)

// Validate before erasure, then independently validate translation.
// The returned toolkit module remains mutable. Recheck after editing it.
export function compile(src: Source) {
  if (src.ir !== Infer || src.fns.length === 0) throw Error('expected an Infer module')
  src.apply(tk.seq(tk.std.verifySSA, checker))
  const out = lower.run(src).apply(tk.seq(tk.std.dce, tk.std.verifySSA))
  for (const f of src.fns) compare(src.run(f.name), out.run(f.name))
  return out
}
