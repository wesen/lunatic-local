// Keep every proof obligation in Q. There is deliberately no epsilon.
export class Q {
  readonly n: bigint
  readonly d: bigint
  constructor(n: bigint, d = 1n) {
    if (d <= 0n) throw Error('a rational needs a positive denominator')
    let x = n < 0n ? -n : n,
      y = d
    while (y !== 0n) [x, y] = [y, x % y]
    this.n = n / x
    this.d = d / x
  }
  add(b: Q) {
    return new Q(this.n * b.d + b.n * this.d, this.d * b.d)
  }
  sub(b: Q) {
    return new Q(this.n * b.d - b.n * this.d, this.d * b.d)
  }
  mul(b: Q) {
    return new Q(this.n * b.n, this.d * b.d)
  }
  div(b: Q) {
    return new Q(this.n * b.d, this.d * b.n)
  } // positive divisors only
  eq(b: Q) {
    return this.n === b.n && this.d === b.d
  }
  min(b: Q) {
    return this.n * b.d <= b.n * this.d ? this : b
  }
  toString() {
    return this.d === 1n ? String(this.n) : this.n + '/' + String(this.d)
  }
}
export const zero = new Q(0n),
  one = new Q(1n)
export function prob(x: string) {
  if (typeof x !== 'string' || !/^\d+(\/\d+)?$/.test(x)) throw Error('expected a rational string')
  const [n, d = '1'] = x.split('/')
  const p = new Q(BigInt(n), BigInt(d))
  if (p.n > p.d) throw Error('probability above one')
  return p
}

export type Law = Map<string, Q>
export type Kernel = (s: string) => Law
export const at = (m: Law, x: string) => m.get(x) ?? zero
export function add(m: Law, x: string, w: Q) {
  if (w.n < 0n) throw Error('negative mass')
  if (w.n) m.set(x, at(m, x).add(w))
}
export const unit: Kernel = (s) => new Map([[s, one]])
export const bind = (a: Law, f: Kernel) => {
  const result: Law = new Map()
  for (const [x, p] of a) for (const [y, q] of f(x)) add(result, y, p.mul(q))
  return result
}
export const seq =
  (a: Kernel, b: Kernel): Kernel =>
  (s) =>
    bind(a(s), b)
export const mix =
  (w: Q, a: Kernel, b: Kernel): Kernel =>
  (s) => {
    const out: Law = new Map()
    for (const [k, p] of a(s)) add(out, k, w.mul(p))
    for (const [k, p] of b(s)) add(out, k, one.sub(w).mul(p))
    return out
  }
export function equal(a: Law, b: Law) {
  return [...a.keys(), ...b.keys()].every((k) => at(a, k).eq(at(b, k)))
}
