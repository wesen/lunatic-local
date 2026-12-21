// Compile operator-authored declarations to existing inference-program instructions.
// No runtime evaluation of source. The Rust loader independently checks all artifacts.
import {readFileSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {bits, parseLogit} from './logit.mjs'
import {parseDevice, parseRows} from './rows.mjs'
import {Cursor} from './source.mjs'
import {compileHandler, fields} from './programs.mjs'
import {parseFunction, validateFunctions} from './functions.mjs'

const menu = new Map([
  ['select_verify_width', ['4','8','12','16']],
  ['select_batch', ['plain','spec']],
  ['select_proposer', ['plain','dflash','mtp','burst']],
])
const transforms = new Set(['before_sample', 'before_route', 'transform_logit'])
const floats = new Set(['temperature','top_p','min_p','ema','confidence','groups','distinct','p_min'])
const precedence = new Map([['||',1],['&&',2],['==',3],['!=',3],['<',4],['>',4],
  ['<=',4],['>=',4],['+',5],['-',5],['*',6]])
const aggregate = new Set(['counter','map','histogram'])

function name(p) {
  const at = p.location, key = p.id()
  if (key.length > 64) p.error('name exceeds 64 bytes', at)
  return key
}

function numericType(p) {
  if (p.take('u32')) return 'u32'
  if (p.take('f32')) return 'f32'
  p.error('expected u32 or f32')
}

function checked(p, type, n, at) {
  if (type === 'u32') {
    if (!Number.isInteger(n) || n < 0 || n > 0xffffffff) p.error('expected u32 value', at)
    return n
  }
  const v = Math.fround(n)
  if (!Number.isFinite(v)) p.error('expected finite f32 value', at)
  return v
}

// Each builder closes over the source position. Parameter values are bound only
// when a mode is specialized, before the CTK module is verified and emitted.
function build(line, kind, key, ...args) {
  // Short-circuit conditions can reference the same arm on multiple paths.
  // Share its CTK node within a module. Each path still emits its own code.
  let owner, node
  return (b, params) => {
    if (owner !== b) {
      node = b[kind](...args.map(f => f(b, params)), line, key)
      owner = b
    }
    return node
  }
}
const read = (line, ...args) => build(line, 'read', JSON.stringify(args))
const constant = (line, value) => {
  if (value === Math.fround(value)) return read(line, 'const', value)
  // An arbitrary u32 needs two exactly representable 16-bit halves.
  return build(line, 'binary', '+',
    build(line, 'binary', '*', read(line, 'const', value >>> 16), read(line, 'const', 65536)),
    read(line, 'const', value & 65535))
}
const sequence = (line, code) => code.reduce((a, v) => build(line, 'seq', '', a, v), build(line, 'empty', ''))
const scalar = (type, emit) => ({type, emit})
const branch = (line, cond) => ({type:'bool', test:(yes, no) => build(line, 'branch', '', cond, yes, no)})

function parseHandler(p, program, shadow) {
  const at = p.location, hook = p.id()
  if (!Object.hasOwn(fields, hook)) p.error('unknown hook ' + hook, at)
  if (hook === 'activation_summary') p.error('activation_summary requires an operator descriptor', at)
  if (program.handlers.has(hook)) p.error('duplicate hook ' + hook, at)
  const pure = transforms.has(hook)
  if (shadow && !menu.has(hook)) p.error('shadow requires a selector', at)
  p.expect('(')
  const row = p.id()
  if (program.symbols.has(row)) p.error('event binding conflicts with declaration ' + row, at)
  p.expect(')')
  if (hook === 'logits') {
    program.handlers.set(hook, {at, shadow, body:parseRows(p, program, row, checked, name)})
    return
  }
  if (hook === 'transform_logit') {
    program.handlers.set(hook, {at, shadow, body:parseLogit(p, program, row, checked)})
    return
  }
  const writer = hook === 'request_start' || hook === 'round_end'
  const reader = writer || hook === 'select_verify_width' || hook === 'request_end'
  let eventTypes, remembers = 0, triggers = 0

  function requireNumber(value, location, type) {
    if (!value.emit || (type === 'u32' && value.type !== type)) p.error('expected ' + (type || 'number'), location)
    return value.emit
  }
  function expr(min = 1) {
    const line = p.line, loc = p.location
    let v
    if (p.take('(')) {
      v = expr()
      p.expect(')')
    } else if (p.take('-')) {
      v = scalar('f32', build(line, 'binary', '-', constant(line, 0), requireNumber(expr(7), loc)))
    } else if (/^[.0-9]/.test(p.token)) {
      const n = p.number()
      const type = Number.isInteger(n) && n <= 0xffffffff ? 'u32' : 'f32'
      v = scalar(type, constant(line, checked(p, type, n, loc)))
    } else {
      const id = p.id()
      if (id === row) {
        p.expect('.')
        const field = p.id()
        if (field === 'has' && hook === 'select_verify_width') {
          p.expect('(')
          const width = requireNumber(expr(), loc, 'u32')
          p.expect(')')
          v = branch(line, build(line, 'binary', '>=', read(line, 'field', 'available'), width))
        } else {
          if (!fields[hook].includes(field)) p.error(hook + ' has no field ' + field, loc)
          const float = floats.has(field) && !hook.startsWith('expert_')
          v = scalar(float ? 'f32' : 'u32', read(line, 'field', field))
        }
      } else {
        const sym = program.symbols.get(id)
        if (sym?.kind === 'param') v = scalar(sym.type, (b, env) => constant(line, env.get(id))(b, env))
        else if (sym?.kind === 'state') {
          if (!reader) p.error('shared state is not visible at ' + hook, loc)
          v = scalar(sym.type, read(line, 'load', id))
        } else p.error('expected parameter or state, found ' + id, loc)
      }
    }
    while (precedence.get(p.token) >= min) {
      const op = p.next(), left = v, right = expr(precedence.get(op) + 1)
      if (op === '&&' || op === '||') {
        if (!left.test || !right.test) p.error('expected boolean operands', loc)
        v = {type:'bool', test:(a, b) => op === '&&'
          ? left.test(right.test(a, b), b) : left.test(a, right.test(a, b))}
      } else {
        const emit = build(line, 'binary', op, requireNumber(left, loc), requireNumber(right, loc))
        v = precedence.get(op) < 5 ? branch(line, emit)
          : scalar(left.type === 'u32' && right.type === 'u32' ? 'u32' : 'f32', emit)
      }
    }
    return v
  }

  function event(line, loc) {
    if (pure) p.error('a transform cannot publish events', loc)
    const channel = name(p), labels = [], types = []
    let args = build(line, 'empty', '')
    p.expect('{')
    do {
      const field = name(p)
      if (labels.includes(field)) p.error('duplicate event field ' + field, loc)
      labels.push(field)
      p.expect(':')
      const value = expr()
      types.push(value.type)
      args = build(line, 'eventValue', '', args, requireNumber(value, loc))
    } while (p.take(',') && p.token !== '}')
    p.expect('}')
    const shape = JSON.stringify([channel, labels, types])
    if (eventTypes && eventTypes !== shape) p.error('inconsistent event schema at ' + hook, loc)
    eventTypes = shape
    program.events[hook] = {channel, fields:labels}
    return build(line, 'emit', '', args)
  }

  function stmt(depth) {
    const line = p.line, loc = p.location
    if (p.take('if')) {
      const condition = expr()
      if (!condition.test) p.error('condition must be boolean', loc)
      const yes = block(depth + 1)
      const no = p.take('else') ? (p.token === 'if' ? stmt(depth + 1) : block(depth + 1))
        : build(line, 'empty', '')
      return condition.test(yes, no)
    }
    if (p.take('return')) {
      if (hook === 'request_end' && p.token === '{') {
        if (depth) p.error('aggregate result must be unconditional', loc)
        p.next()
        do {
          const field = name(p), type = program.symbols.get(field)?.kind
          if (!aggregate.has(type)) p.error('unknown aggregate ' + field, loc)
          if (program.results.includes(field)) p.error('duplicate result ' + field, loc)
          program.results.push(field)
          program.resultTypes[field] = type
        } while (p.take(',') && p.token !== '}')
        p.expect('}')
        p.take(';')
        if (p.token !== '}') p.error('result must terminate request_end')
        return null
      }
      if (!menu.has(hook)) p.error('expected a selector or aggregate result', loc)
      if (p.take('native')) return build(line, 'pick', 'native')
      p.expect('pick')
      p.expect('(')
      const quoted = /^['"]/.test(p.token)
      const literal = quoted ? p.string() : p.next()
      const sym = !quoted && program.symbols.get(literal)
      if (sym && (sym.kind !== 'param' || sym.type !== 'u32'))
        p.error('an action parameter must be u32', loc)
      p.expect(')')
      return (b, env) => {
        const action = String(sym ? env.get(literal) : literal)
        if (!menu.get(hook).includes(action)) p.error('unknown action ' + action + ' for ' + hook, loc)
        return b.pick(line, action)
      }
    }
    if (p.take('emit')) return event(line, loc)
    if (p.take('remember')) {
      if (hook !== 'round_end' || ++remembers > 1) p.error('one remember is allowed at round_end', loc)
      // Capture rows stay positional. Only immediate emit instructions have
      // named stream schemas in the catalog.
      let args = build(line, 'empty', '')
      p.expect('(')
      do {
        args = build(line, 'eventValue', '', args, requireNumber(expr(), loc))
      } while (p.take(','))
      p.expect(')')
      return build(line, 'remember', '', args)
    }
    if (p.take('trigger')) {
      if (hook !== 'round_end' || ++triggers > 1) p.error('one trigger is allowed at round_end', loc)
      p.expect('(')
      const reason = p.string()
      if (!/^[A-Za-z0-9_-]{1,64}$/.test(reason)) p.error('invalid capture trigger', loc)
      p.expect(')')
      return build(line, 'trigger', reason)
    }
    const id = p.id()
    if (id === row && pure) {
      p.expect('.')
      const edit = p.id()
      const pair = edit === 'bias' || (hook === 'before_route' && edit === 'rank_scale')
      if (!pair && (hook !== 'before_sample' || !['top_k','temperature','top_p','min_p','mask','square','fuse'].includes(edit)))
        p.error('unknown transform ' + edit + ' at ' + hook, loc)
      p.expect('(')
      const zero = constant(line, 0)
      const arg = ['square','fuse'].includes(edit) ? zero : requireNumber(expr(), loc,
        pair || ['mask','top_k'].includes(edit) ? 'u32' : 'f32')
      if (pair) p.expect(',')
      const second = pair ? requireNumber(expr(), loc) : zero
      p.expect(')')
      return build(line, 'edit', edit, arg, second)
    }
    const sym = program.symbols.get(id)
    if (sym?.kind === 'state') {
      if (!writer) p.error('only request_start and round_end may publish state', loc)
      const plus = p.take('+=')
      if (!plus) p.expect('=')
      const value = requireNumber(expr(), loc, sym.type)
      return build(line, 'store', id, plus ? build(line, 'binary', '+', read(line, 'load', id), value) : value)
    }
    if (!aggregate.has(sym?.kind)) p.error('unknown assignment target ' + id, loc)
    if (pure) p.error('a transform cannot update aggregates', loc)
    sym.updated = true
    let key = constant(line, 0)
    if (sym.kind !== 'counter') {
      p.expect('[')
      key = requireNumber(expr(), loc, 'u32')
      p.expect(']')
    }
    if (sym.kind === 'histogram') {
      p.expect('.')
      p.expect('observe')
      p.expect('(')
      const value = requireNumber(expr(), loc, 'u32')
      p.expect(')')
      return build(line, 'histogram', id, key, value)
    }
    p.expect('+=')
    return build(line, 'sum', id, key, requireNumber(expr(), loc, 'u32'))
  }

  function block(depth) {
    const line = p.line, code = []
    p.expect('{')
    while (!p.take('}')) {
      const statement = stmt(depth)
      if (statement) code.push(statement)
      p.take(';')
    }
    return code.length || depth ? sequence(line, code) : null
  }
  program.handlers.set(hook, {shadow, body:block(0), at})
}

function parseProgram(p) {
  const at = p.location, program = {name:name(p), at, symbols:new Map(), handlers:new Map(),
    events:Object.create(null), results:[], resultTypes:Object.create(null)}
  const initializers = []
  p.expect('{')
  while (!p.take('}')) {
    const here = p.location, kind = p.id()
    if (kind === 'device') {
      parseDevice(p, program, here, name)
    } else if (kind === 'on' || kind === 'shadow') {
      parseHandler(p, program, kind === 'shadow')
    } else {
      if (!['param','state'].includes(kind) && !aggregate.has(kind)) p.error('unknown declaration ' + kind, here)
      const key = name(p)
      if (program.symbols.has(key)) p.error('duplicate declaration ' + key, here)
      const sym = {kind, at:here}
      if (kind === 'param' || kind === 'state') {
        p.expect(':')
        sym.type = numericType(p)
        if (p.take('=')) sym.value = checked(p, sym.type, p.number(), here)
        if (kind === 'state' && sym.value) {
          const line = here.line + 1
          initializers.push(build(line, 'store', key, constant(line, sym.value)))
        }
      } else if (kind !== 'counter') {
        p.expect('(')
        p.id()
        p.expect(':')
        p.expect('u32')
        p.expect(')')
      }
      program.symbols.set(key, sym)
    }
    p.take(';')
  }
  if (initializers.length) {
    const start = program.handlers.get('request_start')
    if (start?.body) initializers.push(start.body)
    program.handlers.set('request_start', {at, shadow:false, body:sequence(at.line + 1, initializers)})
  }
  for (const [key, sym] of program.symbols) {
    if (sym.kind.startsWith('device ') && !sym.updated) p.error('unused device state ' + key, sym.at)
  }
  for (const field of program.results) {
    const sym = program.symbols.get(field)
    if (!sym.updated) p.error('no update for aggregate ' + field, sym.at)
  }
  return program
}

function parseMode(p) {
  const at = p.location, mode = {name:name(p), at, uses:new Map(), outputs:new Map()}
  p.expect('{')
  while (!p.take('}')) {
    const here = p.location
    if (p.take('use')) {
      const program = name(p), values = new Map()
      if (mode.uses.has(program)) p.error('duplicate use ' + program, here)
      if (p.take('(') && !p.take(')')) {
        do {
          const key = p.id()
          if (values.has(key)) p.error('duplicate argument ' + key)
          p.expect('=')
          values.set(key, p.number())
        } while (p.take(','))
        p.expect(')')
      }
      mode.uses.set(program, {values, at:here})
    } else {
      p.expect('output')
      const channel = name(p), delivery = p.id()
      if (mode.outputs.has(channel)) p.error('duplicate output ' + channel, here)
      mode.outputs.set(channel, {delivery, at:here})
    }
    p.take(';')
  }
  return mode
}

function specialize(p, program, params, name) {
  const handlers = []
  for (const [hook, {body, shadow, at}] of program.handlers) {
    if (!body && hook === 'request_end' && program.results.length) continue
    if (!body) p.error('empty handler ' + hook, at)
    let handler
    try {
      handler = hook === 'transform_logit' || hook === 'logits' ? body(params)
        : compileHandler(hook, shadow, b => body(b, params))
    } catch (e) {
      if (e.message.startsWith('line ')) p.error(e.message, at)
      throw e
    }
    for (const op of ['remember', 'trigger']) {
      if (handler.code.filter(i => i.op[op]).length > 1)
        p.error('only one ' + op + ' instruction after lowering conditions', at)
    }
    handlers.push(handler)
  }
  if (!handlers.length) p.error('program has no executable handler', program.at)
  if (handlers.reduce((n, h) => n + h.code.length, 0) > 256) p.error('instruction budget exceeded', program.at)
  const artifact = handlers.length === 1 ? handlers[0] : {version:2, handlers}
  if (Buffer.byteLength(JSON.stringify(artifact)) > 65536) p.error('artifact exceeds 65536 bytes', program.at)
  return {name, artifact, events:program.events, results:program.results, result_types:program.resultTypes}
}

export function compile(source, file = 'input.inference') {
  const p = new Cursor(source, file)
  const definitions = new Map(), modes = new Map(), functions = []
  while (p.token) {
    if (p.take('inference')) functions.push(parseFunction(p))
    else {
      const isMode = p.take('mode')
      if (!isMode) p.expect('program')
      const decl = isMode ? parseMode(p) : parseProgram(p)
      const table = isMode ? modes : definitions
      if (table.has(decl.name)) p.error('duplicate declaration ' + decl.name, decl.at)
      table.set(decl.name, decl)
    }
    p.take(';')
  }
  const programs = [], specializations = new Map(), reserved = new Set(definitions.keys())
  const bindings = Object.create(null), logicalModes = []
  function bind(program, {values, at}) {
    const args = new Map()
    for (const k of values.keys()) {
      if (program.symbols.get(k)?.kind !== 'param') p.error('unknown parameter ' + k, at)
    }
    for (const [key, sym] of program.symbols) if (sym.kind === 'param') {
      const n = values.get(key) ?? sym.value
      if (n === undefined) p.error('missing parameter ' + key, at)
      args.set(key, checked(p, sym.type, n, at))
    }
    if (!specializations.has(program)) specializations.set(program, new Map())
    const specs = specializations.get(program)
    // JSON numbers alone conflate positive and negative zero.
    const key = JSON.stringify([...args].map(([k,v]) =>
      [k, program.symbols.get(k).type === 'f32' ? bits(v) : v]))
    if (specs.has(key)) return specs.get(key)
    let actual = program.name
    if (specs.size) {
      let serial = specs.size + 1
      do {
        const suffix = '__' + serial++
        actual = program.name.slice(0, 64 - suffix.length) + suffix
      } while (reserved.has(actual))
      reserved.add(actual)
    }
    programs.push(specialize(p, program, args, actual))
    specs.set(key, actual)
    return actual
  }

  for (const mode of modes.values()) {
    if (mode.uses.size > 16) p.error('mode attachment budget exceeded', mode.at)
    const names = Object.create(null), owners = new Set(), channels = new Set(['text'])
    let metrics = false
    for (const [key, use] of mode.uses) {
      const program = definitions.get(key)
      if (!program) p.error('unknown program ' + key, use.at)
      for (const [hook, h] of program.handlers) {
        if (h.shadow || !(menu.has(hook) || transforms.has(hook) || hook === 'logits')) continue
        if (owners.has(hook)) p.error('conflicting action owners for ' + hook, use.at)
        owners.add(hook)
      }
      names[key] = bind(program, use)
      metrics ||= !!program.results.length
      for (const e of Object.values(program.events)) channels.add(e.channel)
    }
    for (const [key, {delivery, at}] of mode.outputs) {
      const exists = delivery === 'final' ? key === 'metrics' && metrics
        : delivery === 'stream' && channels.has(key)
      if (!exists) p.error('undeclared output ' + key + ' ' + delivery, at)
    }
    bindings[mode.name] = names
    logicalModes.push({name:mode.name, programs:[...mode.uses.keys()]})
  }
  for (const program of definitions.values()) {
    if (!specializations.has(program)) bind(program, {values:new Map(), at:program.at})
  }
  validateFunctions(functions, logicalModes, [...definitions.values()], bindings)
  return {programs, modes:logicalModes.map(m => ({
    name:m.name, programs:m.programs.map(k => bindings[m.name][k]),
  })), functions}
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const file = process.argv[2]
    if (!file) throw Error('usage: node inference.mjs FILE')
    console.log(JSON.stringify(compile(readFileSync(file, 'utf8'), file)))
  } catch (e) {
    console.error(e.message)
    process.exitCode = 1
  }
}
