// DC-021 uses the inference language cursor. This module never executes input.
const comparisons = new Set(['<', '<=', '>', '>=', '==', '!='])
const usageFields = ['prompt_tokens', 'completion_tokens', 'total_tokens', 'cached_tokens']

function path(p) {
  let ref = p.id()
  while (p.take('.')) ref += '.' + p.id()
  return ref
}

function fields(p, end, parse) {
  const values = Object.create(null)
  if (p.take(end)) return values
  do {
    const key = p.id()
    if (Object.hasOwn(values, key)) p.error('duplicate field ' + key)
    p.expect(':')
    values[key] = parse()
  } while (p.take(',') && p.token !== end)
  p.expect(end)
  return values
}

function mode(p) {
  if (!p.take('if')) return p.id()
  const ref = path(p)
  if (!comparisons.has(p.token)) p.error('expected numeric comparison')
  const op = p.next()
  const value = p.number()
  p.expect('then')
  const yes = p.id()
  p.expect('else')
  return {ref, op, value, then: yes, else: p.id()}
}

function group(p) {
  p.expect('use')
  const choice = mode(p)
  p.take(';')
  p.expect('prompt')
  p.expect('{')
  const messages = []
  while (!p.take('}')) {
    const role = p.id()
    if (!['system', 'user', 'assistant'].includes(role)) p.error('unknown prompt role ' + role)
    messages.push(/^['"]/.test(p.token) ? {role, literal: p.string()} : {role, ref: path(p)})
    p.take(';')
  }
  if (!messages.length) p.error('expected a prompt message')
  p.take(';')
  p.expect('generate')
  const name = p.token === '{' ? 'generation' : p.id()
  p.expect('{')
  const parameters = {}
  while (!p.take('}')) {
    const key = p.id()
    if (!['max_tokens', 'temperature', 'retry'].includes(key)) p.error('unknown generate setting ' + key)
    if (Object.hasOwn(parameters, key)) p.error('duplicate generate setting ' + key)
    p.expect('=')
    const value = p.number()
    if (key === 'temperature' ? !Number.isFinite(value) || value < 0
      : !Number.isSafeInteger(value) || value < (key === 'max_tokens' ? 1 : 0)) {
      p.error('invalid generate setting ' + key)
    }
    parameters[key] = value
    p.take(';')
  }
  if (!Object.hasOwn(parameters, 'max_tokens')) p.error('generate requires max_tokens')
  const {retry = 0, ...params} = parameters
  p.take(';')
  return {name, mode: choice, messages, parameters: params, retry}
}

// The caller has consumed "inference". Leave the next declaration untouched.
export function parseFunction(p) {
  const name = p.id()
  p.expect('(')
  const inputs = fields(p, ')', () => {
    p.expect('string')
    return 'string'
  })
  p.expect('{')
  const model = p.take('model') ? p.string() : 'default'
  p.take(';')
  const steps = []
  do {
    steps.push(group(p))
  } while (p.token === 'use')
  p.expect('return')
  p.expect('{')
  const result = fields(p, '}', () => path(p))
  if (!Object.keys(result).length) p.error('expected at least one return field')
  p.take(';')
  p.expect('}')
  return {name, inputs, model, steps, return: result}
}

// Resolve references after all modes have been collected. A mode-specific
// program name is a wire detail. Source paths always use the logical name.
export function validateFunctions(functions, modes, programs, specializedNames) {
  const byMode = new Map(modes.map(m => [m.name, m.programs]))
  const byProgram = new Map(programs.map(p => [p.name, p]))
  const names = new Set()
  for (const fn of functions) {
    const fail = msg => { throw Error(fn.name + ': ' + msg) }
    if (names.has(fn.name)) fail('duplicate inference function')
    names.add(fn.name)
    const bindings = new Map()
    function resolve(ref) {
      const parts = ref.split('.')
      if (parts.length === 1 && Object.hasOwn(fn.inputs, ref)) return [ref, 'string']
      if (parts[1] === 'result' && !(bindings.has(parts[0]) && parts[2] === 'result')) {
        parts.unshift('generation')
      }
      const [binding, field, member, key] = parts
      const step = bindings.get(binding)
      if (!step) fail('unknown or forward reference ' + ref)
      if (field === 'text' && parts.length === 2) return [ref, 'string']
      if (field === 'usage') {
        if (parts.length === 2) return [ref, 'usage']
        if (parts.length === 3 && usageFields.includes(member)) return [ref, 'number']
      }
      const program = byProgram.get(field)
      if (member !== 'result' || parts.length > 4 || !program?.results?.length) {
        fail('unknown generation result ' + ref)
      }
      for (const [mode, mapping] of Object.entries(step.programs)) {
        if (!byMode.get(mode).includes(field)) fail('program ' + field + ' is absent from mode ' + mode)
        mapping[field] = specializedNames[mode][field]
      }
      const result = Object.fromEntries(program.results.map(k =>
        [k, program.resultTypes[k] === 'counter' ? 'number' : 'object']))
      if (key !== undefined && !Object.hasOwn(result, key)) fail('unknown result field ' + ref)
      return [parts.join('.'), key === undefined ? result : result[key]]
    }
    for (const step of fn.steps) {
      if (bindings.has(step.name) || Object.hasOwn(fn.inputs, step.name)) fail('duplicate binding ' + step.name)
      const choice = step.mode
      const fixed = typeof choice === 'string'
      if (!fixed) {
        const [path, type] = resolve(choice.ref)
        if (type !== 'number') fail('expected numeric routing field ' + path)
        choice.ref = path
      }
      step.programs = Object.create(null)
      for (const mode of fixed ? [choice] : [choice.then, choice.else]) {
        if (!byMode.has(mode)) fail('unknown mode ' + mode)
        step.programs[mode] = Object.create(null)
      }
      for (const msg of step.messages) {
        if (msg.ref && resolve(msg.ref)[1] !== 'string') fail('expected string prompt value ' + msg.ref)
      }
      bindings.set(step.name, step)
    }
    fn.returns = Object.create(null)
    for (const [field, ref] of Object.entries(fn.return)) {
      const [path, type] = resolve(ref)
      fn.return[field] = path
      fn.returns[field] = type
    }
  }
  return functions
}
