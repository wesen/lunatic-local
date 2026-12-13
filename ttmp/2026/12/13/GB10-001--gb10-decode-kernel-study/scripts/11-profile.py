"""Use the last complete target graph launches. Omit warm-up, prefill, repack, and tail m1."""
import re, sqlite3
from pathlib import Path
log=Path("ns.log").read_text()
for mode in ("plain","spec"):
    d=sqlite3.connect(f"file:{mode}.sqlite?mode=ro",uri=True)
    # Plain generation starts with the prefill prediction. Each pipeline graph contains a draft.
    n=127 if mode=="plain" else int(re.search(r'out=128 rounds=(\d+)',log)[1])
    d.execute("""create temp table runs as
       select correlationId cid, min(start) t, max(end)-min(start) duration,
       sum(value like 'ink2_mtp%') drafts, count(*) nodes
       from CUPTI_ACTIVITY_KIND_KERNEL join StringIds on shortName=id
       where graphNodeId is not null
       group by correlationId having sum(value='ink2_nvfp4_w13_m8')=44
       and (drafts>0)=? order by t desc limit ?""",(int(mode=="spec"),n))
    print(mode,d.execute("select count(*), min(nodes),max(nodes),min(drafts),max(drafts),avg(duration)/1e6 from runs").fetchone())
    assert d.execute("select count(*) from runs").fetchone()[0]==n
    rows=d.execute("""select value, count(*),sum(end-start)*1e-6, registersPerThread, staticSharedMemory
          from CUPTI_ACTIVITY_KIND_KERNEL join StringIds on shortName=id
          join runs on cid=correlationId group by value order by 3 desc""").fetchall()
    total=sum(row[2] for row in rows)
    print("kernel count ms_per_graph percent_of_summed_node_duration registers static_smem")
    for name,count,ms,reg,sm in rows:
        print(name,count,round(ms/n,4),round(100*ms/total,2),reg,sm)
