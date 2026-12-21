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

// A row has the same pure pointwise stages as a scalar map. Its ordered
// effects consume one margin per row. CTK carries named destinations on the
// effect itself. JSON encodes only the variable-length histogram operands.
point.op('scores', {args:0, attrs:{line:'num', layout:'str'}})
  .op('bestPair', {args:1, attrs:{line:'num'}})
  .op('separation', {args:1, attrs:{line:'num'}})
  .op('countRow', {args:1, attrs:{line:'num', dest:'str'}})
  .op('binMargin', {args:1, attrs:{line:'num', dest:'str'}})
  .op('selectMargin', {args:1, attrs:{line:'num', channel:'str', limit:'num'}})
device.op('startRows', {args:0, attrs:{line:'num', layout:'str'},
  eval:(_, {line,layout}) => [{line,op:{rows_state:JSON.parse(layout)}}]})
  .op('topTwo', {args:1, attrs:{line:'num'}, eval:([code],{line}) => [...code,{line,op:'top2'}]})
  .op('gap', {args:1, attrs:{line:'num'}, eval:([code],{line}) => [...code,{line,op:'margin'}]})
  .op('increment', {args:1, attrs:{line:'num', dest:'str'},
    eval:([code],{line,dest}) => [...code,{line,op:{rows_count:dest}}]})
  .op('bucket', {args:1, attrs:{line:'num', dest:'str'},
    eval:([code],{line,dest}) => [...code,{line,op:{rows_histogram:dest}}]})
  .op('detail', {args:1, attrs:{line:'num', channel:'str', hi:'num', lo:'num'},
    eval:([code],{line,channel,hi,lo}) => [...code,{line,op:{rows_event:[channel,[hi,lo]]}}]})
lower.op('scores', (v,b) => b.startRows(v.line,v.layout))
  .op('bestPair', (v,b,[x]) => b.topTwo(x,v.line))
  .op('separation', (v,b,[x]) => b.gap(x,v.line))
  .op('countRow', (v,b,[x]) => b.increment(x,v.line,v.dest))
  .op('binMargin', (v,b,[x]) => b.bucket(x,v.line,v.dest))
  .op('selectMargin', (v,b,[x]) => b.detail(x,v.line,v.channel,...words(v.limit)))

// Two JSON integers retain every bit of a binary64 constant, on any host.
export function words(value) {
  const view = new DataView(new ArrayBuffer(8))
  view.setFloat64(0,value)
  return [view.getUint32(0),view.getUint32(4)]
}

export function parseChain(p, program, row, checked, field) {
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
      if (field === 'values' && p.token !== 'clamp' && p.token !== row)
        p.error('top2 requires a row', at)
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
        if (field === 'values' && (!p.take('.') || !p.take(field)))
          p.error('top2 requires a row', at)
        if (field === 'value') { p.expect('.'); p.expect(field) }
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
  expr(0)
  return chain
}

export function parseLogit(p, program, row, checked) {
  p.expect('{')
  if (!p.take('return')) p.error('expected return of a logit expression')
  const chain = parseChain(p, program, row, checked, 'value')
  if (!chain.length) p.error('expected at least one multiply or clamp')
  p.take(';')
  p.expect('}')
  return params => ({version:1, hook:'transform_logit', shadow:false, code:lowerChain(b => chain.reduce((x,op) => op(b,x,params), b.score()))})
}

export function lowerChain(build) {
  const source = point.module()
  source.fn('map', [], b => b.ret(build(b)))
  source.apply(tk.std.verifySSA)
  const target = lower.run(source)
  target.apply(tk.std.verifySSA)
  return target.run('map',[])
}
