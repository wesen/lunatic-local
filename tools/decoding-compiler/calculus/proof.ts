import { type Q, one, unit, at, add, equal, bind, type Kernel, type Law } from './rational.ts'
import { states, H, end, checkRow, alphabet, p1, mass, finish } from './model.ts'

// FLOW discharges K ; W = W from the row of K alone. Both signs of
// the *destination* bit are marginalized. The source bit stays fixed.
export function flow(s: string, row: Law) {
  checkRow(s, row)
  const h = s.slice(1),
    reach: Law = new Map(),
    stop: Law = new Map()
  for (const [t, w] of row) {
    const v = t.slice(1)
    for (let i = h.length; i <= v.length; ++i) add(reach, v.slice(0, i), w)
    add(stop, v, w)
  }
  for (const [u, r] of reach)
    if (u.length < H) {
      const c = r.sub(at(stop, u))
      for (const x of alphabet) {
        const expected = c.mul(mass(p1(u), x)),
          actual = at(reach, u + x)
        if (!actual.eq(expected))
          throw Error(
            'FLOW entry ' +
              s +
              ', edge ' +
              (u || 'ε') +
              ' -> ' +
              u +
              x +
              ', actual ' +
              actual +
              ', expected ' +
              expected +
              ', residual ' +
              actual.sub(expected),
          )
      }
    }
  return { reach, stop }
}
export function seal(k: Kernel) {
  for (const s of states) flow(s, k(s))
  return k
}

// The canonical stopped target sampler. Given the chosen history,
// disintegrate the exit flag so the entire transition law is recovered.
export function reconstruct(s: string, row: Law): Law {
  const { reach, stop } = flow(s, row)
  const out: Law = new Map()
  function walk(u: string, incoming: Q) {
    if (incoming.n === 0n) return
    const r = at(reach, u),
      d = at(stop, u),
      stopping = incoming.mul(d.div(r))
    if (d.n)
      for (const tag of ['+', '-']) {
        const t = tag + u
        add(out, t, stopping.mul(at(row, t).div(d)))
      }
    if (u.length < H)
      for (const x of alphabet) walk(u + x, incoming.sub(stopping).mul(mass(p1(u), x)))
  }
  walk(s.slice(1), one)
  return out
}

// Independent reference test for the semantic judgment [A] K [B].
export function cutHolds(a: Kernel, k: Kernel, b: Kernel) {
  return states.every((s) => equal(a(s), bind(k(s), b)))
}
export function compare(source: Kernel, target: Kernel) {
  for (const s of states) {
    const a = source(s),
      b = target(s)
    checkRow(s, a)
    checkRow(s, b)
    if (!equal(a, b)) throw Error('lowering changed full state law at ' + s)
  }
  if (!cutHolds(finish, target, finish)) throw Error('completion mismatch')
}
export function repeat(k: Kernel): Kernel {
  seal(k)
  for (const s of states)
    if (!end(s))
      for (const [t, w] of k(s))
        if (w.n && t.length === s.length) throw Error('no strict progress at ' + s)
  const run: Kernel = (s) => (end(s) ? unit(s) : bind(k(s), run))
  return run
}
