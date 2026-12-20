// Run from the repository root with node ttmp/2026/12/19/DC-013*/scripts/01-coupling.mjs.
// Compare ordinary-target completion after a single round, including both entry flags.
import assert from 'node:assert/strict'
import {
  H, states, draw, finish, checkJoint, maximal, verify, p1, mass, alphabet, blockVerify, hot,
} from '../../../../../../tools/decoding-compiler/calculus/model.ts'
import {
  Q, zero, one, unit, add, at, seq, equal, prob,
} from '../../../../../../tools/decoding-compiler/calculus/rational.ts'
import { seal } from '../../../../../../tools/decoding-compiler/calculus/proof.ts'

const half = prob('1/2')
function independent(s) {
  const law = new Map()
  for (const x of alphabet) for (const y of alphabet)
    add(law, x + y, half.mul(mass(p1(s.slice(1)), y)))
  return law
}

// Match the block verifier's proposal count. Reserve a fresh bonus even
// for a short entry. At the horizon draw itself is the identity.
function tokenRound(joint) {
  checkJoint(half, joint)
  const plans = [draw]
  for (let i = 1; i < H; i++) plans.push(verify(joint, plans[i - 1], unit))
  return s => plans[Math.max(0, H - s.length)](s)
}

function check(name, round) {
  seal(round)
  const complete = seq(round, finish)
  for (const s of states) assert.ok(equal(complete(s), finish(s)), name + ' from ' + s)
  const lengths = Array.from({ length: H }, () => zero)
  let length = zero
  for (const [exit, p] of round('-')) {
    const n = exit.length - 1
    lengths[n - 1] = lengths[n - 1].add(p)
    length = length.add(p.mul(new Q(BigInt(n))))
  }
  console.log(name, states.length, 'entries, expected outputs', String(length),
    'root P(length=1..4)', lengths.map(String).join(' '))
  return length
}

// Each independent fair candidate matches with probability 1/2 at any prefix.
let series = zero
for (let i = 0; i < H; i++) series = one.add(half.mul(series))
const fixed = tokenRound(independent)
assert.ok(check('independent', fixed).eq(series))

// Leviathan et al. https://proceedings.mlr.press/v202/leviathan23a.html
const coupled = maximal(half)
const maximalRound = tokenRound(coupled)
const yieldMax = check('maximal', maximalRound)
assert.equal(String(yieldMax), '41/12')

// Sun et al. https://arxiv.org/pdf/2403.10444#page=4
// Enumerate every draft trajectory once, before looking at target outcomes.
let drafts = unit('')
for (let i = 1; i < H; i++) {
  const next = new Map()
  for (const [prefix, p] of drafts) for (const x of alphabet)
    add(next, prefix + x, p.mul(half))
  drafts = next
}
const block = blockVerify(drafts)
const yieldBlock = check('block', block)
assert.equal(String(yieldBlock), '167/48')
assert.ok(yieldBlock.sub(yieldMax).eq(prob('1/16')))
console.log('block gain over maximal', String(yieldBlock.sub(yieldMax)), 'output per root round')

// A candidate list lacks the law needed for the likelihood ratio. A policy
// can select using the entry flag, before any unresolved draft is observed.
assert.throws(() => blockVerify(['0', '1', '0']), /joint draft law/)
seal(hot(block, maximalRound))
console.log('bare IDs rejected, selection on entry flag passed')

// Proposal §4.6. Conditional selection after seeing X invalidates two
// separately sound actions. At the root q=p, so the coupled draw equals X.
const selected = s => {
  if (s !== '-') return draw(s)
  const law = new Map()
  for (const [xy, p] of coupled(s)) {
    if (xy[0] === '1') add(law, '-' + xy[1], p)
    else for (const [state, w] of draw(s)) add(law, state, p.mul(w))
  }
  return law
}
const biased = at(selected('-'), '-1')
assert.ok(biased.eq(prob('3/4')))
assert.throws(() => seal(selected), /FLOW entry -/)
assert.ok(!equal(seq(selected, finish)('-'), finish('-')))
console.log('post-selection rejected, P(first token = 1)', String(biased), 'target', String(p1('')))
