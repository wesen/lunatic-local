import assert from 'node:assert/strict'
import test from 'node:test'
import { Cursor } from './source.mjs'
import { parseFunction, validateFunctions } from './functions.mjs'

const source = `inference GenerateCode(input: string) {
  model "qwen4"
  use FastCode
  prompt { system "You are a Rust programmer."
           user input }
  generate { max_tokens = 2048
             temperature = 0.6 }
  return { text: generation.text, metrics: AcceptanceMetrics.result, usage: generation.usage }
}`

const chain = `inference ReviewCode(topic: string, style: string) {
  use FastCode
  prompt { system style user topic }
  generate draft { max_tokens = 64 retry = 1 }
  use if draft.AcceptanceMetrics.result.accepted > 0 then FastCode else Review
  prompt { system 'Review only.' user draft.text }
  generate final { max_tokens = 128 }
  return { text: final.text, count: final.usage.completion_tokens,
           metrics: final.AcceptanceMetrics.result }
}`

function check(text) {
  const p = new Cursor(text)
  const functions = []
  while (p.token) {
    p.expect('inference')
    functions.push(parseFunction(p))
  }
  const name = 'AcceptanceMetrics'
  const modes = ['FastCode', 'Review'].map(name => ({name, programs: ['AcceptanceMetrics']}))
  modes.push({name: 'Other', programs: []})
  const programs = [{name, results: ['accepted', 'durations'],
    resultTypes: {accepted: 'counter', durations: 'histogram'}}]
  return validateFunctions(functions, modes, programs,
    {FastCode: {[name]: name}, Review: {[name]: name + '__2'}, Other: {}})
}

test('type the original GenerateCode syntax without evaluating the source', () => {
  const [fn] = check(source)
  assert.equal(fn.model, 'qwen4')
  assert.equal(fn.inputs.input, 'string')
  assert.equal(fn.return.metrics, 'generation.AcceptanceMetrics.result')
  assert.deepEqual(fn.returns.metrics, {accepted: 'number', durations: 'object'})
  assert.equal(fn.returns.usage, 'usage')
  const [step] = fn.steps
  assert.equal(step.name, 'generation')
  assert.deepEqual(step.messages, [
    {role: 'system', literal: 'You are a Rust programmer.'}, {role: 'user', ref: 'input'}])
  assert.deepEqual(step.parameters, {max_tokens: 2048, temperature: 0.6})
  assert.equal(step.retry, 0)
})

test('route by a prior result and keep the physical name for each mode', () => {
  const [, fn] = check(source + chain)
  assert.equal(fn.steps[0].retry, 1)
  assert.deepEqual(fn.steps[0].parameters, {max_tokens: 64})
  assert.equal(fn.steps[1].programs.Review.AcceptanceMetrics, 'AcceptanceMetrics__2')
  assert.equal(fn.steps[1].programs.FastCode.AcceptanceMetrics, 'AcceptanceMetrics')
  assert.equal(fn.returns.count, 'number')
  for (const op of ['==','!=','>','>=','<','<=']) {
    const [review] = check(chain.replace('> 0', op + ' 0'))
    assert.equal(review.steps[1].mode.op, op)
  }
})

test('resolve each branch, reject forward references and invalid result types', () => {
  for (const [from, to, message] of [
    ['else Review', 'else Other', /absent from mode Other/],
    ['then FastCode', 'then Unknown', /unknown mode/],
    ['result.accepted', 'result.durations', /numeric routing/],
    ['result.accepted', 'result.missing', /unknown result field/],
    ['user topic', 'user final.text', /forward reference/],
    ['user draft.text', 'user draft.usage', /string prompt/],
    ['generate final', 'generate draft', /duplicate binding/],
    ['retry = 1', 'retry = -1', /invalid generate setting retry/],
    ['retry = 1', 'retry = 1.5', /invalid generate setting retry/],
    ['retry = 1', 'retry = 1 retry = 1', /duplicate generate/],
    ['max_tokens = 64', 'max_tokens = 0', /invalid generate setting/],
    ['max_tokens = 64', '', /requires max_tokens/],
    ['user topic', 'user run()', /identifier/],
    ['style: string', 'topic: string', /duplicate field/],
  ]) assert.throws(() => check(chain.replace(from, to)), message)
  assert.throws(() => check(source + source), /duplicate inference/)
})
