// Exercise the current Relay reducer with two synthetic probe summaries
// whose evaluated-row counts come from archived worker receipts.
import { instruments } from "../../../../../../tools/decoding-compiler/workbench/src/metrics.ts"
import assert from "node:assert/strict"
import { readFileSync, readdirSync } from "node:fs"
const day = new URL("../../", import.meta.url)
const archive = readdirSync(day).find(x=>x.startsWith("DC-024--"))
const lines = readFileSync(new URL(archive+"/scripts/graph.jsonl",day),"utf8").trim().split("\n")
const invocations = lines.slice(0,2).map((s,i)=>{
  const r=JSON.parse(s)
  const rows=r.execution.logit_map.rows
  const id=String(i+1)
  const owner = {program:"Margins",revision:1}
  const plan = {...owner,site:"target_projection",units:"score",counter:"rows",
    map:[],histogram:"bins",edges:[0.25],channel:"sample",threshold:0.25}
  return { id, start:{type:"inference.start",id,probes:[plan]},
    events:[{...owner,hook:"logits",channel:"sample",value:{head:0,row:0,gap:0}}],
    results:[{...owner,probe:plan,probe_complete:true,device_lost:0,lost:0,dropped:0,saturated:false,
      value:{rows,bins:{0:1,1:rows-1}}}],
    complete:r }
})
const view=instruments({invocations})
const latest=view.results.Margins.rows
const total=invocations.reduce((n,c)=>n+c.results[0].value.rows,0)
assert.equal(latest,57)
assert.equal(total,106)
assert.equal(view.probes[0].rows,total)
assert.deepEqual(view.probes[0].bins,[2,104])
assert.deepEqual(view.events.sample.map(e=>e.invocation),["1","2"])
console.log("latest",latest,"turn total",total,"events",view.events.sample.length)
console.log("raw FP32 bytes",total*248320*4,"two u32 summaries per row",total*8)
