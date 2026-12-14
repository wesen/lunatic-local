"""Read with the same parser as D04 and compare the fixed path with the serialized control."""
import runpy,sys,statistics
from pathlib import Path
api=runpy.run_path(str(Path(__file__).with_name("00-repeat.py")))
pre,post=[api["parse"](api["read"](file),"TRIAL") for file in sys.argv[1:]]
def median(rows):
    return statistics.median(row["tps"] for row in rows[2:])
for family in ["flint","moe"]:
    old=pre[family]
    new=post[family]
    for pair in (old,new):
        assert [s for s,rows in pair]==["0","1","1","0"]
    for i,(_,rows) in enumerate(new):
        api["check"](family,"serial-control-vs-new-"+str(i+1),old[1][1],rows)
    on0,off0,off1,on1=[median(rows) for _,rows in new]
    control=statistics.mean(median(old[i][1]) for i in (1,2))
    on=(on0+on1)/2
    off=(off0+off1)/2
    print("COST",family,"original_serial",control,"patched_serial",off,"patched_pdl",on,
          "pct_vs_old_serial",100*(on/control-1),"pct_vs_new_serial",100*(on/off-1),
          "pairs_vs_new_serial",100*(on0/off0-1),100*(on1/off1-1))
