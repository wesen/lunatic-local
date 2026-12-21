// Compile a row reduction into a descriptor using the pinned toolkit.
import assert from "node:assert/strict"
import { tk } from "../../../../../../tools/compiler-toolkit/packages/toolkit/src/index.ts"

const source = tk.ir("rows").use(tk.frag.cfg, tk.frag.ssa)
  .op("scores", {args:0})
  .op("scale", {args:1, attrs:{k:"num"}})
  .op("topTwo", {args:1})
const target = tk.ir("row-plan").use(tk.frag.cfg, tk.frag.ssa)
  .op("readRow", {args:0, eval:()=>[]})
  .op("mul", {args:1, attrs:{k:"num"}, eval:([p],{k})=>[...p,["mul",k]]})
  .op("best", {args:1, eval:([p])=>[...p,["best2"]]})
const lower = tk.lower(source,target,"summarize")
  .op("scores",(_,b)=>b.readRow())
  .op("scale",(v,b,[x])=>b.mul(x,v.k))
  .op("topTwo",(_,b,[x])=>b.best(x))
const m = source.module()
m.fn("row",[],b=>b.ret(b.topTwo(b.scale(b.scores(),0.5))))
m.apply(tk.std.verifySSA)
const out = lower.run(m)
out.apply(tk.std.verifySSA)
const ops = out.run("row",[])
assert.deepEqual(ops,[["mul",0.5],["best2"]])
console.log("experimental descriptor",JSON.stringify(ops))
// Host algebra check. Every partition contains distinct vocabulary IDs.
const order = (a,b)=>b.score-a.score || a.id-b.id
const best = xs=>xs.sort(order).slice(0,2)
let trials=0
for (const n of [255,256,257,248320]) {
  const row = Array.from({length:n},(_,id)=>({id,score:Math.fround((id%7-3)*ops[0][1])}))
  const answer = best([...row])
  for (const lanes of [1,32,256]) {
    const groups = Array.from({length:lanes},()=>[])
    for (const v of row) groups[v.id%lanes].push(v)
    const merged = best(groups.flatMap(best))
    assert.deepEqual(merged,answer)
    trials++
  }
  console.log(n, JSON.stringify(answer))
}
console.log("partition checks", trials)
