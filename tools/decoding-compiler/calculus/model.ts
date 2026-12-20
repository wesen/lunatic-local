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

// Sun et al., Algorithm 2, https://arxiv.org/pdf/2403.10444#page=4.
// A joint distribution over H-1 draft tokens from the entry, with one
// remaining target draw. A realized candidate list supplies no such law.
export function blockVerify(drafts: Law): Kernel {
  if (!(drafts instanceof Map)) throw Error('block verification needs a joint draft law')
  const prefixes: Law[] = Array.from({ length: H }, () => new Map())
  for (const [path, w] of drafts) {
    if (path.length !== H - 1 || !domain.has('-' + path)) throw Error('bad draft path ' + path)
    for (let i = 0; i < H; i++) add(prefixes[i], path.slice(0, i), w)
  }
  if (!at(prefixes[0], '').eq(one)) throw Error('draft path mass must sum to one')

  return (s) => {
    // s includes the entry flag. Reserve the last position for the bonus.
    const g = H - s.length
    if (g <= 0) return draw(s)
    const out: Law = new Map()
    for (const [path, pathMass] of prefixes[g]) {
      const tests: { accept: Q; row: Law; total: Q }[] = []
      let r = one
      for (let i = 0; i < g; i++) {
        const prefix = path.slice(0, i),
          history = s.slice(1) + prefix,
          p = p1(history),
          q = (x: string) => at(prefixes[i + 1], prefix + x).div(at(prefixes[i], prefix))
        // Eq. 4 uses the capped likelihood ratio through i, before
        // observing token i+1. The final correction resets the hit bit.
        const row: Law = new Map()
        let total = zero
        for (const y of alphabet) {
          const residual = r.mul(mass(p, y)).sub(q(y))
          if (residual.n > 0n) {
            add(row, '-' + history + y, residual)
            total = total.add(residual)
          }
        }
        // Eq. 5. When r=1 and total=0 the next ratio is also 1 on
        // every supported edge, so a longer test succeeds with certainty.
        const accept = r.eq(one) ? one : total.div(total.add(one.sub(r)))
        tests.push({ accept, row, total })
        r = r.mul(mass(p, path[i])).div(q(path[i])).min(one)
      }
      tests.push({ accept: r, row: draw('-' + s.slice(1) + path), total: one })

      // Test i wins exactly when it succeeds and every longer test fails.
      let remaining = pathMass
      for (let i = g; i >= 0; i--) {
        const { accept, row, total } = tests[i],
          weight = remaining.mul(accept)
        remaining = remaining.sub(weight)
        if (!weight.n) continue
        for (const [exit, w] of row) add(out, exit, weight.mul(w).div(total))
      }
    }
    return out
  }
}
