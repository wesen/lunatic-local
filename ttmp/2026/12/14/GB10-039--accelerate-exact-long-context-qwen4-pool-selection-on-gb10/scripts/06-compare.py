"""Use the GB10-033 input, response and accepted-token definitions for the long indexer A/B."""
import runpy,sys,gzip,hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
api=runpy.run_path(str(next(here.parents[1].glob("GB10-033--*"))/"scripts/02-analyze.py"))
def parse(raw):
    index={}
    active=None
    for line in raw.splitlines():
        if line.startswith("TRIAL "):
            assert active is None
            _,mode,key,tree=line.split()
            assert tree==("hc38" if key.startswith("a") else "score39")
            active=mode,key
            assert active not in index
            index[active]=[]
        elif line=="ENDTRIAL":
            assert active is not None
            active=None
        elif active:
            api["add_case"](index[active],line)
    assert active is None
    assert list(index)==[("eager","a1"),("eager","b1")]+[("graph",k) for k in ("a1","b1","b2","a2")]
    return index
def validate(index):
    for (mode,arm),rows in index.items():
        assert len(rows)==2 and rows[0]["kind"]=="warmup" and rows[1]["name"]=="long_decode_aime26_15"
        assert rows[1]["limit"]==(4096 if mode=="eager" else 16384)
        for ref,row in zip(index[mode,"a1"],rows):
            i=api["compare"](ref,row)
            assert i==-1,(mode,arm,row["name"],i)
            if row["kind"]=="warmup":
                # add_case checks the stop ID when output ends before the cap.
                assert row["limit"]==8 and 0<row["n"]<=row["limit"]
            else:
                assert row["n"]==row["limit"]
            assert all(ref[k]==row[k] for k in ["rounds","draft","acc","stop"])
        print("MEASURE",mode,arm,api["summarize"](rows[1:]))
    for mode in ["eager","graph"]:
        def rates(variant):
            matches=[rows[1] for (m,k),rows in index.items() if m==mode and k[0]==variant]
            return [(x["n"]-1)/x["wall"] for x in matches],sum(x["n"]-1 for x in matches)/sum(x["wall"] for x in matches)
        (a,x),(b,y)=map(rates,["a","b"])
        print("RATE",mode,"before",x,"after",y,"improvement_pct",100*(y/x-1),"pairs",*[100*(v/u-1) for u,v in zip(a,b)])
    for variant in ["a1","b1"]:
        e,g=[index[m,variant][1]["output"] for m in ("eager","graph")]
        print("MATCHED_EAGER_PREFIX",variant,next((i for i,(u,v) in enumerate(zip(e,g)) if u!=v),len(e)),"of",len(e))
if __name__=="__main__":
    data=(here/sys.argv[1]).read_bytes()
    if sys.argv[1].endswith(".gz"):data=gzip.decompress(data)
    print("INPUT",hashlib.sha256(data).hexdigest())
    validate(parse(data.decode()))
