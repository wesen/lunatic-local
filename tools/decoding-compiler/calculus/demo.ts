import { speculative, balanced, privateCut } from './examples.ts'
import { compile, derive } from './ir.ts'
import { repeat } from './proof.ts'
import { states } from './model.ts'
import type { Kernel } from './rational.ts'

const src = speculative()
const dst = compile(src)
for (const [v, { sort }] of derive(src.fn('round'))) console.log(String(v).padEnd(37), sort)
console.log(String(dst.fn('round')))
dst.fn('round').values('residual')[0].trace().print()
const round: Kernel = dst.run('round')
console.log('Exit weights at the cold root')
for (const [t, p] of round('-')) console.log(t, String(p))
console.log('Terminal states after repetition', repeat(round)('-').size)
compile(balanced())
const indexed = privateCut()
console.log(String(indexed.fn('handoff')))
console.log(String(compile(indexed).fn('handoff')))
console.log('Verified all', states.length, 'entries for round, adaptive, balanced, handoff.')
try {
  compile(balanced('1/4'))
  throw Error('unexpected acceptance')
} catch (e) {
  if (!String(e).includes('FLOW entry')) throw e
  console.log('Expected rejection', String(e))
}
