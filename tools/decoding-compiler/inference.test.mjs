import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
import {compile} from './inference.mjs'
import {compile as compileTS} from './programs.mjs'

const fixture = file => readFileSync(new URL('programs/' + file, import.meta.url), 'utf8')
const ops = handler => handler.code.map(i => i.op)
const code = fixture('code.inference')
const program = body => compile('program P {' + body + '}').programs[0]
const observe = body => program('on round_end(r) {' + body + '}')

test('compilation opt-in and affine routing stay scoped to their hooks', () => {
  for (const [hook, expr, name] of [['before_route','rank_scale(1, 0.5)','rank_scale'],
                                    ['before_sample','fuse()','fuse']]) {
    const a = program(`on ${hook}(r) { r.${expr} }`).artifact
    const b = compileTS(`on("${hook}", r=>{r.${expr}})`)
    assert.equal(ops(a).at(-1).edit[0], name)
    assert.equal(ops(b).at(-1).edit[0], name)
    const other = hook === 'before_route' ? 'before_sample' : 'before_route'
    assert.throws(() => program(`on ${other}(r) { r.${expr} }`), /unknown transform/)
    assert.throws(() => compileTS(`on("${other}", r=>{r.${expr}})`))
  }
})

test('wire document for the complete example, including source locations and result aliases', () => {
  const {programs, modes, functions:[fn]} = compile(code)
  const [adaptive, metrics, sampler] = programs
  assert.deepEqual(modes, [{name:'FastCode', programs:['AdaptiveSpeculation', 'AcceptanceMetrics', 'CodeSampler']}])
  const [select, resolved] = adaptive.artifact.handlers
  assert.equal(adaptive.artifact.version, 2)
  assert.equal(select.code[0].line, 7)
  assert.ok(ops(select).some(op => op.const?.[1] === 1.5))
  assert.deepEqual(ops(select).filter(op => op.pick).map(op => op.pick), ['16', '4', '4', 'native'])
  assert.deepEqual(ops(resolved).filter(op => op.store).map(op => op.store[0]), ['last_matches', 'rounds'])
  assert.deepEqual(metrics.events.round_end, {channel:'rejection', fields:['position','width','elapsed']})
  assert.deepEqual(metrics.results, ['evaluated','accepted','latency_by_width'])
  assert.deepEqual({...metrics.result_types}, {evaluated:'counter',accepted:'counter',latency_by_width:'histogram'})
  assert.equal(metrics.artifact.version, 1)
  const event = ops(metrics.artifact).slice(-5)
  assert.deepEqual(event.slice(0, 4), [
    {field:[0,'position']}, {field:[1,'width']}, {field:[2,'elapsed_us']}, {emit:[0,1,2]},
  ])
  assert.deepEqual(ops(sampler.artifact).filter(op => op.edit).map(op => op.edit[0]), ['top_k','top_p'])
  assert.equal(fn.return.metrics, 'generation.AcceptanceMetrics.result')
  assert.equal(fn.steps[0].programs.FastCode.AcceptanceMetrics, 'AcceptanceMetrics')
  assert.equal(fn.steps[0].parameters.temperature, 0.6)
})

test('the two front ends produce identical operations for a map and a feedback bundle', () => {
  const widths = program(`
    map widths(width:u32)
    on round_end(r) { widths[r.width] += 1 }
    on request_end(r) { return {widths} }`)
  assert.equal(widths.result_types.widths, 'map')
  assert.deepEqual(ops(widths.artifact), ops(compileTS(fixture('widths.ts'))))
  const feedback = compile(fixture('feedback.inference')).programs[0]
  assert.deepEqual(feedback.artifact.handlers.map(ops), compileTS(fixture('feedback.ts')).handlers.map(ops))
  assert.deepEqual(feedback.results, ['latency'])
})

test('canonical parameters share one specialization, distinct values avoid name collisions', () => {
  const {programs,modes,functions:[fn]} = compile(`
    mode A { use M(n = 2) }
    mode B { use M(f = 1.6, n = 2) }
    mode C { use M(n = 4, f = 1.5) }
    program M {
      param n: u32
      param f: f32 = 1.6
      counter sent
      on request_end(r) {
        sent += r.sent * n
        emit measured {value:f}
        return {sent}
      }
    }
    program M__2 { on request_start(r) { emit info {prompt:r.prompt} } }
    inference Run(q:string) {
      use C prompt { user q } generate { max_tokens = 64 }
      return { total:M.result.sent }
    }`)
  assert.deepEqual(programs.map(p => p.name), ['M','M__3','M__2'])
  assert.deepEqual(modes.map(m => m.programs), [['M'],['M'],['M__3']])
  const values = p => ops(p.artifact).filter(op => op.const).map(op => op.const[1])
  assert.deepEqual(values(programs[0]), [0, 2, Math.fround(1.6)])
  assert.deepEqual(values(programs[1]), [0, 4, 1.5])
  assert.equal(fn.steps[0].programs.C.M, 'M__3')
})

test('nonzero state initializes before the request handler, preserving all unsigned bits', () => {
  const p = program(`
    state maximum: u32 = 4294967295
    state zero: u32 = 0
    on request_start(r) { zero = maximum }
    on request_end(r) { emit result {value:zero} }`)
  assert.deepEqual(ops(p.artifact.handlers[0]), [
    {const:[0,65535]}, {const:[1,65536]}, {binary:[2,'*',0,1]},
    {const:[3,65535]}, {binary:[4,'+',2,3]}, {store:['maximum',4]},
    {load:[0,'maximum']}, {store:['zero',0]},
  ])
})

test('arithmetic precedence, short-circuit branches and transform effects', () => {
  const h = observe(`
    if (r.width >= 8 && r.matched != 0) || r.position < 50 {
      emit event {value:r.position + 2 * r.width}
    } else { emit event {value:0} }`).artifact
  assert.deepEqual(ops(h).filter(o => o.binary).map(o => o.binary[1]).slice(0,4), ['>=','!=','*','+'])
  ops(h).forEach((op,i) => {
    const to = op.jump ?? op.jump_false?.[1]
    if (to !== undefined) assert.ok(i < to && to <= h.code.length)
  })
  const sampler = program('on before_sample(s) { s.mask(7) s.min_p(0.1) s.bias(8, -1.5) s.square() }')
  assert.deepEqual(ops(sampler.artifact).filter(o => o.edit).map(o => o.edit[0]), ['mask','min_p','bias','square'])
  const router = program('on before_route(l) { if l.layer == 0 { l.bias(1, 0.5) } }')
  assert.ok(ops(router.artifact).some(o => o.edit?.[0] === 'bias'))
  const expert = program('counter rows on expert_layer(e) { rows += e.groups }')
  assert.ok(ops(expert.artifact).some(o => o.add))
})

test('one active owner can coexist with shadow observations and positional captures', () => {
  const {programs} = compile(`
    program Observer {
      shadow select_batch(r) { return pick("plain") }
      on round_end(r) {
        remember(r.position, r.width)
        if r.matched == 0 { trigger("rejected") }
      }
    }
    program Active {
      on select_batch(r) { return pick("spec") }
      on select_proposer(p) { return pick(dflash) }
    }
    mode Both { use Observer use Active }`)
  const [batch,capture] = programs[0].artifact.handlers
  assert.equal(batch.shadow, true)
  assert.deepEqual(Object.keys(programs[0].events), [])
  assert.equal(ops(capture).filter(o => o.remember).length, 1)
  assert.ok(ops(capture).some(o => o.trigger === 'rejected'))
})

test('diagnostics for unknown fields, invalid types, effects and undeclared outputs', () => {
  assert.throws(() => compile('program P {\n on round_end(r) { emit x {value:r.match} }\n}', 'bad.inference'),
    /bad.inference:2:[0-9]+: round_end has no field match/)
  for (const [body, expected] of [
    ['state n:u32=0.1', /expected u32/],
    ['param n:f32=1e39', /finite f32/],
    ['param n:u32=4294967296', /expected u32/],
    ['state n:f32 state n:u32', /duplicate declaration/],
    ['counter r on round_end(r) {}', /binding conflicts/],
    ['counter n on request_end(r) { return {n} }', /no update/],
    ['on request_end(r) { return {missing} }', /unknown aggregate/],
    ['on request_end(r) { if r.sent > 0 { return {missing} } }', /unconditional/],
    ['state n:u32 on verify_end(r) { n = r.width }', /only request_start/],
    ['state n:u32 on select_batch(r) { if n < 1 { return native } }', /not visible/],
    ['state n:u32 on request_start(r) { n = r.temperature }', /expected u32/],
    ['counter n on before_sample(r) { n += 1 }', /cannot update/],
    ['on before_route(r) { r.mask(1) }', /unknown transform/],
    ['on before_sample(r) { emit event {x:r.index} }', /cannot publish/],
    ['on select_verify_width(r) { return pick(5) }', /unknown action/],
    ['on round_end(r) { return native }', /expected a selector/],
    ['on round_end(r) { if r.width {} }', /must be boolean/],
    ['on round_end(r) { if r.width && r.matched > 0 {} }', /boolean operands/],
    ['on round_end(r) { emit x {a:0} emit x {b:0} }', /inconsistent event/],
    ['on round_end(r) { emit x {a:1, a:0} }', /duplicate event/],
    ['on round_end(r) { emit x {a:0} emit x {a:0.5} }', /inconsistent event/],
    ['on round_end(r) { emit x {a:1} } on round_end(s) {}', /duplicate hook/],
    ['on activation_summary(r) {}', /operator descriptor/],
    ['on nope(r) {}', /unknown hook/],
  ]) assert.throws(() => program(body), expected, body)
  for (const [from,to,expected] of [
    ['threshold = 1.5', 'unused = 1', /unknown parameter/],
    ['output rejection stream', 'output missing stream', /undeclared output/],
    ['use CodeSampler', 'use Unknown', /unknown program/],
    ['use CodeSampler', 'use AcceptanceMetrics', /duplicate use/],
    ['metrics: AcceptanceMetrics.result', 'metrics: CodeSampler.result', /result/],
  ]) assert.throws(() => compile(code.replace(from,to)), expected)
  assert.throws(() => compile(`
    program A { on select_verify_width(r) { return native } }
    program B { on select_verify_width(r) { return pick(4) } }
    mode C {use A use B}`), /conflicting action owners/)
})

test('source is data, with no calls into JavaScript', () => {
  for (const body of ['eval("1")','process.exit(1)','require("fs")','while(true) {}','import("fs")']) {
    assert.throws(() => observe(body), /unknown assignment target/)
  }
})

test('the runtime register, instruction and attachment budgets apply to the entire program or mode', () => {
  const event = size => 'emit values {' + Array.from({length:size}, (_,i) => 'x' + i + ':r.width').join(',') + '}'
  assert.equal(ops(observe(event(32)).artifact).at(-1).emit.length, 32)
  assert.throws(() => observe(event(33)), /register budget/)
  const total = n => program(`
    on request_start(r) { ${'emit start {x:0} '.repeat(64)} }
    on round_end(r) { ${'emit info {x:0} '.repeat(n)} }`)
  assert.equal(total(64).artifact.handlers.length, 2)
  assert.throws(() => total(65), /instruction budget/)
  const clauses = Array.from({length:32}, () => '(r.width > 1 || r.matched > 1)').join(' && ')
  assert.throws(() => observe('if ' + clauses + ' { emit x {n:1} }'), /instruction budget/)
  const names = Array.from({length:17}, (_,i) => 'P' + i)
  const defs = names.map(n => 'program ' + n + ' {on request_start(r) { emit x {n:0} }}').join('\n')
  assert.throws(() => compile(defs + 'mode Many { use ' + names.join(' use ') + '}'), /attachment budget/)
})

test('CTK logit lowering agrees with the Rust admission fixture', () => {
  const json = readFileSync(new URL('../../crates/inference-programs/tests/logits.json', import.meta.url), 'utf8')
  assert.equal(JSON.stringify(compile(fixture('logits.inference'))), json.trim())
  const {artifact} = program(`on transform_logit(x) {
    return clamp((clamp(x.value, -1, 1) * -0.5)
      * 0.5, -2, 2)
  }`)
  assert.deepEqual(artifact.code.map(i => i.line), [2,2,3,2])
  assert.deepEqual(ops(artifact), [
    {clamp_bits:[3212836864,1065353216]}, {mul_bits:3204448256},
    {mul_bits:1056964608}, {clamp_bits:[3221225472,1073741824]},
  ])
  const {programs} = compile(`program X { param f:f32 on transform_logit(x){return x.value * f} }
    mode A {use X(f=0)} mode B {use X(f=-0)} mode C {use X(f=0)}`)
  assert.deepEqual(programs.map(p => ops(p.artifact)[0].mul_bits), [0,2147483648])
})

test('logit maps are bounded, exclusive, typed and pure', () => {
  const map = s => program('on transform_logit(x) { return ' + s + ' }')
  for (const s of ['x.value', 'x.value * 1.01', 'clamp(x.value, 3, 2)', 'x.value * 1e80',
    'x.value * x.value', 'r.value * 1', 'x.value + 1', 'x.index * 1', 'x.value' + ' * 1'.repeat(257)])
    assert.throws(() => map(s))
  assert.equal(map('x.value' + ' * 1'.repeat(256)).artifact.code.length, 256)
  assert.throws(() => program('param i:u32=1 on transform_logit(x){return x.value * i}'), /f32 parameter/)
  assert.throws(() => program('on transform_logit(x){emit stolen {v:x.value}}'), /expected return/)
  assert.throws(() => program('shadow transform_logit(x){return x.value * 1}'), /shadow/)
  assert.throws(() => compileTS('on("transform_logit", x => {})'), /typed inference/)
  assert.throws(() => compile(`program A {on transform_logit(x){return x.value * 1}}
    program B {on transform_logit(x){return x.value * 0.5}}
    mode Both {use A use B}`), /conflicting action owners/)
  const p = program('on transform_logit(x){return x.value * 0.5} on before_sample(s){s.mask(2)}')
  assert.equal(p.artifact.version, 2)
})

test('row pipeline, specialization, widening and named destinations', () => {
  const json = readFileSync(new URL('../../crates/inference-programs/tests/rows.json', import.meta.url), 'utf8')
  const source = fixture('rows.inference')
  assert.equal(JSON.stringify(compile(source)), json.trim())
  const doc = compile(source.replace('0.5','-0').replace('0.25','0'))
  assert.deepEqual(doc.programs.map(p => ops(p.artifact)[1].mul_bits), [2147483648,0])
  const p = program(`
    device counter rows
    device histogram gap(0.25,1.0)
    on logits(r) {
      let d = margin(top2(clamp(r.values*0.5,-1,1)))
      rows += 1
      gap.observe(d)
      if d < 0.25 { emit closeChoice {row:r.row,gap:d} }
    }`)
  assert.deepEqual(ops(p.artifact), [
    {rows_state:['rows',['gap',[[1070596096,0],[1072693248,0]]]]},
    {mul_bits:1056964608}, {clamp_bits:[3212836864,1065353216]}, 'top2','margin',
    {rows_count:'rows'}, {rows_histogram:'gap'}, {rows_event:['closeChoice',[1070596096,0]]},
  ])
  assert.deepEqual(p.events.logits, {channel:'closeChoice',fields:['head','row','gap']})
  assert.deepEqual({...p.result_types}, {rows:'counter',gap:'map'})
})

test('row operand kinds and statistics are checked before publication', () => {
  const input = 'device counter rows device histogram h(1,2) on logits(r) {let d = margin(top2(r.values)) rows += 1 h.observe(d)}'
  for (const [from,to,error] of [
    ['r.values','r.row',/top2 requires a row/],
    ['r.values','0.5',/top2 requires a row/],
    ['r.values','r.values*2',/magnitude/],
    ['device counter','counter',/device counter/],
    ['rows +=','h +=',/device counter/],
    ['h.observe','rows.observe',/device histogram/],
    ['(1,2)','(1,1)',/increasing/],
    ['(1,2)','(2,1)',/increasing/],
    ['(1,2)','(1,1e999)',/finite/],
    ['(1,2)','(' + Array.from({length:255},(_,i) => i).join(',') + ')',/statistic budget/],
    ['on logits','shadow logits',/shadow/],
  ]) assert.throws(() => program(input.replace(from,to)), error)
  assert.throws(() => compile('program A {' + input + '} program B {' + input + '} mode Both { use A use B }'), /owners/)
  assert.throws(() => compileTS('on("logits", x => {})'), /typed inference/)
})
