// One row -> one pair -> one gap. Only named counter and histogram cells
// survive a launch. The values view never becomes a host expression.
import {lowerChain, parseChain, words} from './logit.mjs'

export function parseDevice(p, program, at, name) {
  const kind = p.id()
  if (kind !== 'counter' && kind !== 'histogram') p.error('expected device counter or histogram', at)
  const key = name(p)
  if (program.symbols.has(key)) p.error('duplicate declaration ' + key, at)
  const sym = {kind:'device ' + kind, at}
  if (kind === 'histogram') {
    p.expect('(')
    sym.edges = []
    do {
      const loc = p.location, n = p.number()
      if (n <= sym.edges.at(-1)) p.error('expected strictly increasing boundaries', loc)
      sym.edges.push(n)
      // Include the open-ended bin and one bucket for the row counter.
      if (sym.edges.length + 2 > 256) p.error('device statistic budget exceeded', loc)
    } while (p.take(','))
    p.expect(')')
  }
  program.symbols.set(key, sym)
}

export function parseRows(p, program, row, checked, name) {
  function destination(kind, key, at) {
    const sym = program.symbols.get(key)
    if (sym?.kind !== 'device ' + kind) p.error('expected device ' + kind + ' destination', at)
    sym.updated = true
    program.results.push(key)
    program.resultTypes[key] = kind === 'counter' ? 'counter' : 'map'
    return sym
  }
  p.expect('{')
  p.expect('let')
  const loc = p.location, local = name(p)
  if (local === row || program.symbols.has(local)) p.error('conflicting local ' + local, loc)
  p.expect('=')
  let marginLine = p.line
  const scalar = p.take('margin')
  if (scalar) p.expect('(')
  const pairLine = p.line
  p.expect('top2')
  p.expect('(')
  const chain = parseChain(p, program, row, checked, 'values')
  p.expect(')')
  if (scalar) p.expect(')')
  p.take(';')

  const countLine = p.line, at = p.location, counter = name(p)
  const state = destination('counter', counter, at)
  p.expect('+=')
  p.expect('1')
  p.take(';')
  let histogram, event
  if (p.take('observe')) {
    if (!scalar) {
      marginLine = p.line
      p.expect('margin')
      p.expect('(')
      p.expect(local)
      p.expect(')')
    } else p.expect(local)
  } else {
    if (!scalar) p.error('expected observe margin of the pair')
    const line = p.line, at = p.location, key = name(p)
    const {edges} = destination('histogram', key, at)
    histogram = {line, key, edges}
    p.expect('.')
    p.expect('observe')
    p.expect('(')
    p.expect(local)
    p.expect(')')
  }
  p.take(';')
  if (scalar && p.take('if')) {
    const line = p.line
    p.expect(local)
    p.expect('<')
    const limit = p.number()
    p.expect('{')
    p.expect('emit')
    const channel = name(p)
    p.expect('{')
    p.expect('row')
    p.expect(':')
    p.expect(row)
    p.expect('.')
    p.expect('row')
    p.expect(',')
    p.expect('gap')
    p.expect(':')
    p.expect(local)
    p.take(',')
    p.expect('}')
    p.take(';')
    p.expect('}')
    p.take(';')
    event = {line,channel,limit}
    program.events.logits = {channel,fields:['head','row','gap']}
  }
  p.expect('}')
  const layout = JSON.stringify([counter,histogram ? [histogram.key,histogram.edges.map(words)] : null])
  return params => {
    const code = lowerChain(b => {
      const values = b.scores(state.at.line+1,layout)
      const mapped = chain.reduce((x,op) => op(b,x,params), values)
      const gap = b.separation(b.bestPair(mapped,pairLine),marginLine)
      let summary = b.countRow(gap,countLine,counter)
      if (histogram) summary = b.binMargin(summary,histogram.line,histogram.key)
      if (event) summary = b.selectMargin(summary,event.line,event.channel,event.limit)
      return summary
    })
    return {version:1,hook:'logits',shadow:false,code}
  }
}
