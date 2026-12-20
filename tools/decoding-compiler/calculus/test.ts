import test from 'node:test'
import assert from 'node:assert/strict'
import { Q, unit, seq, at, add, equal, prob, type Law, type Kernel } from './rational.ts'
import { H, states, table, checkJoint, draw, finish, maximal, verify, blockVerify, hot } from './model.ts'
import { flow, reconstruct, cutHolds, repeat, compare, seal } from './proof.ts'
import { Infer, compile } from './ir.ts'
import { balanced, speculative, privateCut } from './examples.ts'

test('both IRs preserve all 62 entries, including the auxiliary bit', () => {
  const src = speculative(),
    dst = compile(src)
  assert.equal(states.length, 62)
  assert.equal(dst.fn('round').values('residual')[0].origin()[0], src.fn('round').values('couple')[0])
  for (const name of ['round', 'adaptive']) {
    const k: Kernel = dst.run(name)
    assert.ok(cutHolds(finish, repeat(k), finish))
    for (const s of states) assert.ok(equal(k(s), reconstruct(s, k(s))))
  }
})

test('q=p and disjoint residual cases, including deterministic drafts', () => {
  for (const p of ['0', '1', '1/2', '1/3', '3/4']) {
    const m = Infer.module()
    m.fn('sample', [], (b) => b.ret(b.verify(b.couple(b.draft(p)), b.idle(), b.idle())))
    const k: Kernel = compile(m).run('sample')
    const expected = verify(maximal(prob(p)), unit, unit)
    compare(expected, k)
    if (p === '1/2') assert.equal(at(k('-'), '+0').toString(), '1/2')
  }
})

test('a proof can close over two individually biased branches', () => {
  compile(balanced())
  assert.throws(() => compile(balanced('1/4')), /FLOW entry -, edge ε -> 0.*residual -1\/4/)
})

test('RET and VERIFY enforce refinements independently of toolkit arity checking', () => {
  const bad = Infer.module()
  bad.fn('bad', [], (b) => b.ret(b.table('{}')))
  assert.throws(() => compile(bad), /expects Exact, got Raw/)
  const bad2 = Infer.module()
  bad2.fn('bad', [], (b) => b.ret(b.verify(b.draft('1/2'), b.draw(), b.idle())))
  assert.throws(() => compile(bad2), /expects Joint, got Proposal/)
  const bad3 = Infer.module()
  bad3.fn('bad', [], (b) => b.ret(b.seal(b.couple(b.draft('1/2')))))
  assert.throws(() => compile(bad3), /expects Plan, got Joint/)
})

test('marginal checks independently catch a bad draft or a bad target', () => {
  const fair = prob('1/2')
  assert.throws(
    () =>
      checkJoint(
        fair,
        () =>
          new Map([
            ['00', fair],
            ['01', fair],
          ]),
      ),
    /draft marginal/,
  )
  assert.throws(
    () =>
      checkJoint(
        fair,
        () =>
          new Map([
            ['00', fair],
            ['10', fair],
          ]),
      ),
    /target marginal/,
  )
})

test('invalid input cannot acquire a proof', () => {
  for (const invalid of [
    '{"-":{"-1":"1/2"}}',
    '{"-0":{"-1":"1"}}',
    '{"-":{"-0":"-1"}}',
    '{"-":{"-0":"1/0"}}',
    '{"-":{"-0":"2"}}',
    '{"-":{"-0":1}}',
    '{"-0000":{"+0000":"1"}}',
  ]) {
    const m = Infer.module()
    m.fn('bad', [], (b) => b.ret(b.seal(b.table(invalid))))
    assert.throws(() => compile(m), /bad .*table/)
  }
})

test('prefix support in a coupling is insufficient', () => {
  // Peek at the ordinary completion. Stop at 0 on 00..., at 01 on
  // 01..., and at 1 on 1.... Every returned string is a prefix.
  const k = table('{"-":{"-0":"1/3","-01":"1/6","-1":"1/2"}}')
  assert.throws(() => flow('-', k('-')), /edge 0 -> 00/)
  assert.equal(cutHolds(finish, k, finish), false)
})

test('the intermediate continuation in CUT may differ from W', () => {
  const flag = table('{"-":{"-":"1/2","+":"1/2"},"+":{"-":"1/2","+":"1/2"}}')
  const reveal = table('{"-":{"-0":"1"},"+":{"-1":"1"}}')
  const mid = seq(reveal, finish)
  assert.ok(!cutHolds(finish, reveal, finish))
  assert.ok(cutHolds(finish, flag, mid))
  assert.ok(cutHolds(mid, reveal, finish))
  assert.ok(cutHolds(finish, seq(flag, reveal), finish))
  const m = Infer.module()
  m.fn('cut', [], (b) =>
    b.ret(
      b.seal(
        b.chain(
          b.table('{"-":{"-":"1/2","+":"1/2"},"+":{"-":"1/2","+":"1/2"}}'),
          b.table('{"-":{"-0":"1"},"+":{"-1":"1"}}'),
        ),
      ),
    ),
  )
  compile(m)
})

test('validity is pointwise in the entry bit', () => {
  const m = Infer.module()
  m.fn('leak', [], (b) => b.ret(b.seal(b.table('{"+":{"-1":"1"}}'))))
  assert.throws(() => compile(m), /FLOW entry \+/)
})

test('progress is an additional requirement for the driver', () => {
  assert.ok(cutHolds(finish, unit, finish))
  assert.throws(() => repeat(unit), /no strict progress/)
  assert.ok(cutHolds(finish, repeat(draw), finish))
})

test('full equivalence is stronger than transcript equivalence', () => {
  const changeBit = table('{"-":{"+":"1"}}')
  assert.ok(cutHolds(finish, changeBit, finish))
  assert.throws(() => compare(unit, changeBit), /full state/)
})

test('grid of laws on all seven prefixes of length at most two', (t) => {
  const outcomes = ['-', '-0', '-1', '-00', '-01', '-10', '-11']
  let n = 0,
    exact = 0
  const row: Law = new Map()
  function enumerate(i: number, remaining: number) {
    if (i === outcomes.length) {
      ++n
      const k: Kernel = (s) => (s === '-' ? row : unit(s))
      const ok = equal(seq(k, finish)('-'), finish('-'))
      let accepted = true
      try {
        flow('-', row)
      } catch (e) {
        if (!String(e).includes('FLOW entry')) throw e
        accepted = false
      }
      assert.equal(accepted, ok)
      if (ok) {
        ++exact
        assert.ok(equal(reconstruct('-', row), row))
      }
      return
    }
    for (let w = i === outcomes.length - 1 ? remaining : 0; w <= remaining; ++w) {
      add(row, outcomes[i], new Q(BigInt(w), 12n))
      enumerate(i + 1, remaining - w)
      row.delete(outcomes[i])
    }
  }
  enumerate(0, 12)
  assert.equal(n, 18564)
  assert.equal(exact, 19)
  t.diagnostic(n + ' laws, ' + exact + ' exact, ' + (n - exact) + ' rejected')
})

test('the compiler checks a non-W cut and erases proof indices', () => {
  const dst = compile(privateCut())
  assert.equal(dst.fn('handoff').values('observer').length, 0)
  assert.equal(dst.fn('handoff').values('matmul').length, 1)
  assert.ok(equal(dst.run('handoff')('-'), draw('-')))
})
test('a valid private judgment cannot be published or cut at a wrong index', () => {
  for (const mode of ['false', 'cut', 'publish']) {
    const m = Infer.module()
    m.fn('private', [], (b) => {
      const w = b.reference(),
        l = b.table('{"-":{"-1":"1"}}'),
        mid = b.wp(l, w)
      const j = b.prove(mode === 'false' ? w : mid, l, w)
      b.ret(b.publish(mode === 'cut' ? b.cut(j, j) : j))
    })
    assert.throws(
      () => compile(m),
      mode === 'false' ? /invalid continuation/ : mode === 'cut' ? /index mismatch/ : /requires W/,
    )
  }
})

test('only point candidates lower to one target draw with an equality flag', () => {
  for (const p of ['0', '1', '1/2']) {
    const m = Infer.module()
    m.fn('one', [], (b) => b.ret(b.verify(b.couple(b.draft(p)), b.draw(), b.idle())))
    const f = compile(m).fn('one')
    assert.equal(f.values('fixedDraw').length, p === '1/2' ? 0 : 1)
    assert.equal(f.values('residual').length, p === '1/2' ? 1 : 0)
  }
})

const paths = ['000', '001', '010', '011', '100', '101', '110', '111']

test('fair block verification preserves terminal mass and the longest-success length law', () => {
  const drafts: Law = new Map(paths.map(path => [path, prob('1/8')]))
  const block = seal(blockVerify(drafts))
  assert.ok(cutHolds(finish, block, finish))
  const lengths: Law = new Map()
  for (const [t, p] of block('-')) add(lengths, String(t.length - 1), p)
  assert.ok(equal(lengths, new Map([
    ['2', prob('5/24')],
    ['3', prob('5/48')],
    ['4', prob('11/16')],
  ])))
})

test('point draft laws give the fixed-candidate target draw at every mismatch and bonus', () => {
  for (const path of paths) {
    const block = blockVerify(unit(path))
    for (const s of states) {
      let fixed = draw
      for (let i = H - s.length - 1; i >= 0; i--)
        fixed = verify(maximal(prob(path[i])), fixed, unit)
      assert.ok(equal(block(s), fixed(s)), path + ' from ' + s)
    }
  }
})

test('matching conditional draft laws accept the entire block, including zero residual rows', () => {
  const firstThree = seq(draw, seq(draw, draw))
  const drafts: Law = new Map()
  for (const [s, p] of firstThree('-')) drafts.set(s.slice(1), p)
  const block = seal(blockVerify(drafts))
  assert.ok(equal(block('-'), seq(firstThree, draw)('-')))
  assert.ok(cutHolds(finish, hot(block, draw), finish))
})

test('block verification needs complete nonnegative draft path masses', () => {
  assert.throws(() => blockVerify(unit('01')), /bad draft path/)
  assert.throws(() => blockVerify(unit('01x')), /bad draft path/)
  assert.throws(() => blockVerify(new Map([['000', prob('1/2')]])), /draft path mass/)
  assert.throws(() => blockVerify(new Map([['000', new Q(-1n)]])), /negative mass/)
})
