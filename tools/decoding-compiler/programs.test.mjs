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
