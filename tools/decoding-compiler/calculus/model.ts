import { Q, one, zero, prob, at, add, unit, bind, type Law, type Kernel } from './rational.ts'

// A state is a hit flag followed by the committed history, e.g. "+01".
// The observer sees only the final history. H is intentionally small.
export const H = 4,
  alphabet = ['0', '1']
export const states: string[] = []
function visit(h: string) {
  states.push('-' + h, '+' + h)
  if (h.length < H) for (const x of alphabet) visit(h + x)
}
visit('')
const domain = new Set(states)
export const end = (s: string) => s.length === H + 1
export const hot =
  (yes: Kernel, no: Kernel): Kernel =>
  (s) =>
    s[0] === '+' ? yes(s) : no(s)
export const p1 = (h: string) => prob(!h ? '1/2' : h.endsWith('1') ? '3/4' : '1/3')
export const mass = (p: Q, x: string) => (x === '1' ? p : one.sub(p))
export const draw: Kernel = (s) => {
  if (end(s)) return unit(s)
  const out: Law = new Map(),
    h = s.slice(1)
  for (const y of alphabet) add(out, '-' + h + y, mass(p1(h), y))
  return out
}

// Reference completion W is a separate check on finite examples.
export const finish: Kernel = (s) => (end(s) ? unit(s.slice(1)) : bind(draw(s), finish))

export function checkRow(s: string, row: Law) {
  if (!domain.has(s)) throw Error('unknown source ' + s)
  let total = zero
  for (const [t, w] of row) {
    if (!domain.has(t) || !t.slice(1).startsWith(s.slice(1)) || (end(s) && t !== s))
      throw Error('invalid extension ' + s + ' -> ' + t)
    if (w.n < 0n) throw Error('negative mass')
    total = total.add(w)
  }
  if (!total.eq(one)) throw Error('row ' + s + ' has mass ' + total)
}

// Missing source rows denote identity. Each written row completely replaces it.
export function table(json: string): Kernel {
  function entries(o: unknown) {
    if (typeof o !== 'object' || o === null || Array.isArray(o)) throw Error('expected an object')
    return Object.entries(o)
  }
  const rows = new Map<string, Law>()
  for (const [s, rec] of entries(JSON.parse(json))) {
    const row: Law = new Map()
    for (const [t, w] of entries(rec)) {
      if (!domain.has(t)) throw Error('unknown destination ' + t)
      add(row, t, prob(w))
    }
    checkRow(s, row)
    rows.set(s, row)
  }
  return (s) => rows.get(s) ?? unit(s)
}

// A joint law is indexed by the entry state and carries separate draft
// and target coordinates. Terminal entries never request a joint law.
export type Joint = (s: string) => Law
export function maximal(q: Q): Joint {
  return (s) => {
    const p = p1(s.slice(1)),
      joint: Law = new Map()
    const left: Law = new Map(),
      right: Law = new Map()
    let r = one
    for (const x of alphabet) {
      const a = mass(q, x),
        b = mass(p, x),
        common = a.min(b)
      add(joint, x + x, common)
      add(left, x, a.sub(common))
      add(right, x, b.sub(common))
      r = r.sub(common)
    }
    if (r.n) for (const [x, a] of left) for (const [y, b] of right) add(joint, x + y, a.mul(b).div(r))
    return joint
  }
}
export function checkJoint(q: Q, joint: Joint) {
  for (const s of states)
    if (!end(s)) {
      const rows: Law = new Map(),
        cols: Law = new Map()
      for (const [xy, w] of joint(s)) {
        if (!/^[01]{2}$/.test(xy)) throw Error('bad joint support')
        add(rows, xy[0], w)
        add(cols, xy[1], w)
      }
      for (const x of alphabet) {
        if (!at(rows, x).eq(mass(q, x))) throw Error('draft marginal at ' + s + ' token ' + x)
        if (!at(cols, x).eq(mass(p1(s.slice(1)), x)))
          throw Error('target marginal at ' + s + ' token ' + x)
      }
    }
}

// Continuations start AFTER committing y, including on a mismatch.
export const verify =
  (j: Joint, hit: Kernel, miss: Kernel): Kernel =>
  (s) => {
    if (end(s)) return unit(s)
    return bind(j(s), ([x, y]) => (x === y ? hit('+' + s.slice(1) + y) : miss('-' + s.slice(1) + y)))
  }
