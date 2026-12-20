import assert from 'node:assert/strict'
import {compile} from './programs.mjs'
import {readFileSync} from 'node:fs'
const fixture = s => compile(readFileSync(new URL('programs/'+s+'.ts',import.meta.url),'utf8'))
assert.deepEqual(fixture('widths').code.map(i=>i.op), [
  {field:[0,'width']},{const:[1,1]},{add:['widths',0,1]}])
assert.equal(fixture('first').code[3].op.jump_false[1],10)
for (const s of ['process.exit()', 'while(true) {}','import("fs")','r.width++','if (r.missing > 1) {}']) {
  assert.throws(()=>compile('on("round_end", r=>{'+s+'})'))
}
assert.deepEqual(fixture('stream').code.at(-1).op.emit,[0,1,2,3,4,5])
assert.ok(fixture('acceptance').code.some(i=>i.op.histogram))
assert.ok(fixture('shadow').shadow)
assert.equal(fixture('native').code.at(-1).op.pick,'8')
assert.equal(fixture('batch').code[0].op.pick,'plain')
assert.throws(()=>compile('on("select_batch", r=>{return 3})'))
assert.ok(fixture('sampler').code.some(i=>i.op.edit?.[0]==='bias'))
assert.equal(fixture('square').code.at(-1).op.edit[0],'square')
assert.equal(fixture('mask').code.filter(i=>i.op.edit).length,4)
assert.throws(()=>compile('on("round_end", s=>{s.mask(0)})'))
assert.equal(fixture('router').hook,'before_route')
assert.ok(fixture('experts').code.some(i=>i.op.field?.[1]==='hits'))
assert.throws(()=>compile('on("before_route", r=>{r.mask(1)})'))
const feedback = fixture('feedback')
assert.equal(feedback.version,2)
assert.deepEqual(feedback.handlers.map(h=>h.hook), ['round_end','select_verify_width','request_end'])
assert.deepEqual(feedback.handlers[1].code[0].op.load,[0,'seen'])
assert.throws(()=>compile('on("round_end",r=>emit(1)); on("round_end",r=>emit(2))'),/duplicate hook/)
assert.equal(fixture('diagnostics').code.filter(i=>i.op.remember).length,1)
assert.equal(fixture('delivery').code.filter(i=>i.op.trigger)[0].op.trigger,'delivery_gap')
assert.throws(()=>compile('on("draft_end",r=>remember(r.position))'))
assert.throws(()=>compile('on("round_end",r=>trigger(r.position))'))

// The trace reader decodes positional values with this schema.
const schema=JSON.parse(readFileSync(new URL('../../crates/inference-programs/schema.json',import.meta.url)))
for (const {hook,code} of fixture('observatory').handlers) {
  const registers=new Map(code.filter(i=>i.op.field).map(i=>i.op.field))
  const ids=code.find(i=>i.op.emit).op.emit
  assert.deepEqual(ids.map(id=>registers.get(id)),schema[hook])
}
