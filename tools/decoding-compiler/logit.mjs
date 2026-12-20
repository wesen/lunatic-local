// A logit expression has one free value. Lower its operations to an ordered
// accumulator program. Only the engine can turn these data into CUDA source.
import {tk} from '../compiler-toolkit/packages/toolkit/src/index.ts'

export const bits = x => new Uint32Array(new Float32Array([x]).buffer)[0]
const point = tk.ir('logit').use(tk.frag.cfg, tk.frag.ssa)
  .op('score', {args:0})
  .op('scale', {args:1, attrs:{line:'num', factor:'num'}})
  .op('clip', {args:1, attrs:{line:'num', lo:'num', hi:'num'}})
const device = tk.ir('device-ops').use(tk.frag.cfg, tk.frag.ssa)
  .op('start', {args:0, eval:() => []})
  .op('mul', {args:1, attrs:{line:'num', k:'num'},
    eval:([code], {line,k}) => { code.push({line,op:{mul_bits:k}}); return code }})
  .op('bound', {args:1, attrs:{line:'num', lo:'num', hi:'num'},
    eval:([code], {line,lo,hi}) => { code.push({line,op:{clamp_bits:[lo,hi]}}); return code }})
const lower = tk.lower(point, device, 'logit-device')
  .op('score', (_,b) => b.start())
  .op('scale', (v,b,[x]) => b.mul(x,v.line,bits(v.factor)))
  .op('clip', (v,b,[x]) => b.bound(x,v.line,bits(v.lo),bits(v.hi)))

export function parseLogit(p, program, row, checked) {
  const chain = []
  // Use the same upper bound as the aggregate instruction budget.
  function append(op) {
    if (chain.length >= 256) p.error('instruction budget exceeded')
    chain.push(op)
  }
  function operand() {
    const at = p.location
    if (/^[-.0-9]/.test(p.token)) {
      const value = checked(p, 'f32', p.number(), at)
      return () => value
    }
    const key = p.id(), sym = program.symbols.get(key)
    if (sym?.kind !== 'param' || sym.type !== 'f32') p.error('expected f32 parameter', at)
    return params => params.get(key)
  }
  function expr(depth) {
    if (depth > 256) p.error('logit expression nesting exceeds instruction budget')
    const at = p.location
    if (p.take('(')) {
      expr(depth + 1)
      p.expect(')')
    } else {
      const name = p.id()
      if (name === 'clamp' && p.take('(')) {
        expr(depth + 1)
        p.expect(',')
        const lo = operand()
        p.expect(',')
        const hi = operand()
        p.expect(')')
        append((b,x,params) => {
          const l = lo(params), h = hi(params)
          if (l > h) p.error('reversed clamp bounds', at)
          return b.clip(x,at.line+1,l,h)
        })
      } else {
        if (name !== row) p.error('expected bound logit value', at)
        p.expect('.')
        p.expect('value')
      }
    }
    while (p.token === '*') {
      const loc = p.location
      p.next()
      const factor = operand()
      append((b,x,params) => {
        const k = factor(params)
        if (Math.abs(k) > 1) p.error('multiplier magnitude exceeds one', loc)
        return b.scale(x,loc.line+1,k)
      })
    }
  }
  p.expect('{')
  if (!p.take('return')) p.error('expected return of a logit expression')
  expr(0)
  if (!chain.length) p.error('expected at least one multiply or clamp')
  p.take(';')
  p.expect('}')
  return params => {
    const source = point.module()
    source.fn('map', [], b => b.ret(chain.reduce((x,op) => op(b,x,params), b.score())))
    source.apply(tk.std.verifySSA)
    const target = lower.run(source)
    target.apply(tk.std.verifySSA)
    return {version:1, hook:'transform_logit', shadow:false, code:target.run('map',[])}
  }
}
