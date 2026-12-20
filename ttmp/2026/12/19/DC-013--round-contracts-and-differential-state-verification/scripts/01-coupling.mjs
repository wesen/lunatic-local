// Finite version of Leviathan et al. on the companion archive's binary target.
// Reuse the exact checker. The bonus fills the last position when every draft hits.
import assert from 'node:assert/strict'
import {H, states, draw, finish, checkJoint, maximal, verify, p1, mass, alphabet} from '../../../../../../tools/decoding-compiler/calculus/model.ts'
import {Q, zero, one, unit, add, at, seq, equal, prob} from '../../../../../../tools/decoding-compiler/calculus/rational.ts'
import {seal} from '../../../../../../tools/decoding-compiler/calculus/proof.ts'

const half=prob('1/2')
function independent(s) {
  const law=new Map()
  for(const x of alphabet) for(const y of alphabet)
    add(law,x+y,half.mul(mass(p1(s.slice(1)),y)))
  return law
}
function check(name,joint) {
  checkJoint(half,joint)
  let round=draw
  for(let j=1;j<H;j++) round=verify(joint,round,unit)
  seal(round)
  const complete=seq(round,finish)
  for(const s of states) assert.ok(equal(complete(s),finish(s)),name+' '+s)
  let length=zero
  for(const [exit,p] of round('-')) length=length.add(p.mul(new Q(BigInt(exit.length-1))))
  console.log(name,states.length,'entries checked, expected outputs at empty prefix',length.toString())
  return length
}
// The match probability is 1/2 at every history with a fair independent draft.
let series=zero
for(let i=0;i<H;i++) series=one.add(half.mul(series))
assert.ok(check('independent',independent).eq(series))
const coupled=maximal(half)
const yieldMax=check('maximal',coupled)
assert.ok(yieldMax.sub(series).n>0n)

// Negative control for proposal §4.6. At the root q=p. Look at X, keep the
// coupled Y only on X=1, otherwise redraw. Both unconditional kernels were valid.
const selected = s => {
  if(s!=='-') return draw(s)
  const law=new Map()
  for (const [xy,p] of coupled(s)) {
    if(xy[0]==='1') add(law,'-'+xy[1],p)
    else for(const [state,w] of draw(s)) add(law,state,p.mul(w))
  }
  return law
}
const biased=at(selected('-'),'-1')
assert.ok(biased.eq(prob('3/4')))
assert.throws(()=>seal(selected),/FLOW/)
console.log('post-selection rejected, P(first token = 1)',biased.toString(),'target',p1('').toString())
