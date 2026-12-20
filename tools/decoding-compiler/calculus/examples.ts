import { Infer } from './ir.ts'

// If x matches y, verify a second proposal. After a mismatch the
// correction y has already been emitted, so the continuation is idle.
export function speculative() {
  const m = Infer.module()
  m.fn('round', [], (b) => {
    b.loc('examples.ts:9', 'speculative round with a bonus token')
    const j = b.couple(b.draft('2/3'))
    const miss = b.idle()
    const next = b.verify(j, b.draw(), miss)
    b.ret(b.verify(j, next, miss))
  })
  m.fn('adaptive', [], (b) => {
    const idle = b.idle()
    const step = b.verify(b.couple(b.draft('1/3')), idle, idle)
    b.ret(b.chain(step, b.ifHot(b.draw(), idle)))
  })
  return m
}

// At the cold root the two arms are biased. A fair choice cancels
// the biases. Seal the whole region before handing control back.
export function balanced(w = '1/2') {
  const m = Infer.module()
  m.fn('balanced', [], (b) => {
    const a = b.table('{"-":{"-0":"1"}}')
    const c = b.table('{"-":{"-1":"1"}}')
    b.ret(b.seal(b.mixture(a, c, w)))
  })
  return m
}

// K emits 0 with probability 1/2 and otherwise defers. L fills an
// unresolved first position with 1. Each would be biased on its own.
export function privateCut() {
  const m = Infer.module()
  m.fn('handoff', [], (b) => {
    const w = b.reference()
    const k = b.table('{"-":{"-0":"1/2","-":"1/2"},"+":{"-0":"1/2","+":"1/2"}}')
    const l = b.table('{"-":{"-1":"1"},"+":{"-1":"1"}}')
    const mid = b.wp(l, w)
    const left = b.prove(w, k, mid)
    const right = b.prove(mid, l, w)
    b.ret(b.publish(b.cut(left, right)))
  })
  return m
}
